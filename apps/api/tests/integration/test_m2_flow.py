"""End-to-end M2 integration tests: YouTube, Course Paste, Hybrid RRF, and Tutor Citations."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from core.llm_client import LLMClient, LLMSettings  # noqa: E402
from db.base import init_db  # noqa: E402
from deps import get_llm_client  # noqa: E402
from ingestion.parsers import ParsedSegment, TranscriptUnavailableError  # noqa: E402
from main import create_app  # noqa: E402


def _mock_m2_llm_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        msgs = body.get("messages", [])
        sys_prompt = msgs[0].get("content", "") if msgs else ""

        if "Route the learner message" in sys_prompt:
            return httpx.Response(200, json={"message": {"content": "tutor"}})

        if "Extract 3 to 6 core technical concepts" in sys_prompt:
            payload = {
                "concepts": [
                    {"name": "Hash Collisions", "description": "Handling two keys mapping to one bucket.", "difficulty": "intermediate"},
                    {"name": "Linear Probing", "description": "Open addressing probe step.", "difficulty": "intermediate"},
                ],
                "edges": [{"from_name": "Hash Collisions", "to_name": "Linear Probing"}],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        return httpx.Response(
            200,
            json={"message": {"content": "Good observation — what happens to lookup time if a hash cluster grows?"}},
        )

    return httpx.MockTransport(handler)


def _setup_app(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "test_m2.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    import db.base as db_base
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None

    app = create_app()
    transport = _mock_m2_llm_transport()

    async def override_llm():
        async with httpx.AsyncClient(transport=transport) as http:
            yield LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)

    app.dependency_overrides[get_llm_client] = override_llm
    asyncio.run(init_db())
    return app


def test_m2_youtube_course_paste_and_tutor_citations(tmp_path: Path, monkeypatch) -> None:
    app = _setup_app(tmp_path, monkeypatch)

    # Mock YouTube transcript fetch cleanly (no live network call in unit/CI test)
    import routers.materials as materials_router

    def fake_youtube(_url: str, fallback_text: str | None = None):
        return [
            ParsedSegment(
                text="Hash collisions occur when two keys hash to the same bucket index. Linear probing checks the next empty slot.",
                start_time=272.0,
                end_time=370.0,
            )
        ]

    monkeypatch.setattr(materials_router, "parse_youtube_transcript", fake_youtube)

    # Also patch run_ingestion_background to reuse our mocked LLMClient instead of calling localhost Ollama
    import ingestion.job_runner as job_runner
    from db.base import get_session_factory

    transport = _mock_m2_llm_transport()

    async def fake_bg(source_id: int, segments):
        factory = get_session_factory()
        async with factory() as db:
            async with httpx.AsyncClient(transport=transport) as http:
                llm = LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)
                await job_runner.process_source_with_session(db, source_id=source_id, segments=segments, llm=llm)

    monkeypatch.setattr(materials_router, "run_ingestion_background", fake_bg)

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "M2 Learner", "email": "m2@pvg.edu", "password": "password123"},
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 1. Ingest YouTube link
        yt_resp = client.post(
            "/sources",
            headers=headers,
            json={
                "source_type": "youtube",
                "title": "Hashing & Probing Lecture",
                "url": "https://www.youtube.com/watch?v=pYT9F8_LFTM",
            },
        )
        assert yt_resp.status_code == 202
        yt_id = yt_resp.json()["id"]

        status_resp = client.get(f"/sources/{yt_id}/status", headers=headers).json()
        assert status_resp["status"] == "ready"
        assert status_resp["chunk_count"] >= 1
        assert "Hash Collisions" in status_resp["concepts"]

        # 2. Ingest Udemy course paste with section label
        course_resp = client.post(
            "/sources",
            headers=headers,
            json={
                "source_type": "course_paste",
                "title": "Chaining vs Open Addressing",
                "platform_label": "Udemy: Section 3, Lecture 5",
                "text": "Separate chaining stores a linked list in each bucket to resolve hash collisions cleanly.",
            },
        )
        assert course_resp.status_code == 202
        course_id = course_resp.json()["id"]
        assert client.get(f"/sources/{course_id}/status", headers=headers).json()["status"] == "ready"

        # 3. Hybrid retrieve returns both YouTube timestamp chip and Udemy label
        hits = client.post(
            "/retrieve",
            headers=headers,
            json={"query": "hash collisions linear probing", "top_k": 4},
        ).json()
        labels = [h["citation"]["label"] for h in hits]
        assert any("▶ 4:32–6:10" in lbl for lbl in labels)
        assert any("Udemy: Section 3, Lecture 5" in lbl for lbl in labels)

        # 4. Tutor turn on extracted concept cites the YouTube timestamp!
        topics = client.get("/topics", headers=headers).json()
        all_concepts = [c for t in topics for c in t["concepts"]]
        hc = next(c for c in all_concepts if c["name"] == "Hash Collisions")

        turn = client.post(
            "/tutor/turn",
            headers=headers,
            json={"concept_id": hc["id"], "message": "How does linear probing handle hash collisions?"},
        )
        assert turn.status_code == 200
        cits = turn.json()["citations"]
        assert any(c["source_type"] == "youtube" and c["start_time"] == 272 for c in cits)


def test_youtube_without_captions_returns_422_fallback_prompt(tmp_path: Path, monkeypatch) -> None:
    app = _setup_app(tmp_path, monkeypatch)
    import routers.materials as materials_router

    def disabled_youtube(_url: str, fallback_text: str | None = None):
        raise TranscriptUnavailableError("Captions disabled; please paste transcript.")

    monkeypatch.setattr(materials_router, "parse_youtube_transcript", disabled_youtube)

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "NoCap", "email": "nocap@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        resp = client.post(
            "/sources",
            headers=headers,
            json={
                "source_type": "youtube",
                "title": "Silent Video",
                "url": "https://www.youtube.com/watch?v=pYT9F8_LFTM",
            },
        )
        assert resp.status_code == 422
        assert "paste transcript" in resp.json()["detail"].lower()
