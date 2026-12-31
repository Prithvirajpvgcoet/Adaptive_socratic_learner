"""Integration tests for Module 4 Content Curation Engine and M2 one-click ingestion."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from agents.content_generation.node import CandidateResource  # noqa: E402
from core.llm_client import LLMClient, LLMSettings  # noqa: E402
from db.base import get_session_factory, init_db  # noqa: E402
from deps import get_llm_client  # noqa: E402
from main import create_app  # noqa: E402


def _mock_m4_llm_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        msgs = body.get("messages", [])
        sys_prompt = msgs[0].get("content", "") if msgs else ""

        if "Content Curation Engine" in sys_prompt:
            payload = {
                "scores": [
                    {"index": 0, "relevance_score": 0.95},
                    {"index": 1, "relevance_score": 0.88},
                ]
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Extract 3 to 6 core technical concepts" in sys_prompt:
            payload = {
                "concepts": [
                    {"name": "BST Invariant", "description": "Left < Root < Right property.", "difficulty": "beginner"}
                ],
                "edges": [],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Route the learner message" in sys_prompt:
            return httpx.Response(200, json={"message": {"content": "tutor"}})

        return httpx.Response(
            200,
            json={"message": {"content": "Great — based on Wikipedia's BST overview, where do smaller keys go?"}},
        )

    return httpx.MockTransport(handler)


def test_m4_curate_mark_done_and_add_to_tutor_sources(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m4.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    import agents.content_generation.node as cg_node
    import db.base as db_base
    import ingestion.job_runner as job_runner
    import routers.curation as curation_router
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None

    async def fake_search(_concept: str, _topic: str) -> list[CandidateResource]:
        return [
            CandidateResource(
                title="Binary search tree — Wikipedia",
                url="https://en.wikipedia.org/wiki/Binary_search_tree",
                domain="en.wikipedia.org",
                resource_type="article",
                snippet="A binary search tree satisfies the invariant left < node < right.",
            ),
            CandidateResource(
                title="BST Lectures — MIT OCW",
                url="https://ocw.mit.edu/courses/6-006-bst",
                domain="ocw.mit.edu",
                resource_type="course",
                snippet="MIT OpenCourseWare notes on balanced search trees.",
            ),
        ]

    monkeypatch.setattr(cg_node, "search_trusted_candidates", fake_search)
    monkeypatch.setattr(
        curation_router,
        "_extract_web_text_sync",
        lambda _url: "Binary search tree invariant guarantees left subtree keys are smaller than root.",
    )

    transport = _mock_m4_llm_transport()

    async def fake_bg(source_id: int, segments):
        factory = get_session_factory()
        async with factory() as db:
            async with httpx.AsyncClient(transport=transport) as http:
                llm = LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)
                await job_runner.process_source_with_session(db, source_id=source_id, segments=segments, llm=llm)

    monkeypatch.setattr(curation_router, "run_ingestion_background", fake_bg)

    app = create_app()

    async def override_llm():
        async with httpx.AsyncClient(transport=transport) as http:
            yield LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)

    app.dependency_overrides[get_llm_client] = override_llm
    asyncio.run(init_db())

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "M4 Learner", "email": "m4@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        topics = client.get("/topics", headers=headers).json()
        bst = next(c for c in topics[0]["concepts"] if c["name"] == "Binary Search Trees")

        # 1. Fetch curated resources -> >= 2 trusted items, sorted by score
        res_list = client.get(f"/curation/concepts/{bst['id']}/resources", headers=headers).json()
        assert len(res_list) >= 2
        assert res_list[0]["domain"] == "en.wikipedia.org"
        assert res_list[0]["relevance_score"] >= res_list[1]["relevance_score"]

        # 2. Mark done toggle
        done_resp = client.patch(
            f"/curation/resources/{res_list[0]['id']}/done",
            headers=headers,
            json={"is_done": True},
        )
        assert done_resp.status_code == 200
        assert done_resp.json()["is_done"] is True

        # 3. One-click Add to my sources -> M2 ingests -> Tutor cites curated source
        add_resp = client.post(
            f"/curation/resources/{res_list[0]['id']}/add-to-sources",
            headers=headers,
        )
        assert add_resp.status_code == 202
        source_id = add_resp.json()["id"]
        status_resp = client.get(f"/sources/{source_id}/status", headers=headers).json()
        assert status_resp["status"] == "ready"

        turn = client.post(
            "/tutor/turn",
            headers=headers,
            json={"concept_id": bst["id"], "message": "What is the binary search tree invariant?"},
        )
        assert turn.status_code == 200
        cits = turn.json()["citations"]
        assert any("en.wikipedia.org" in (c.get("label") or "") for c in cits)
