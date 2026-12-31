"""Full-journey E2E test (Module 9): Topic -> Guided Gate -> Curation -> Tutor -> Quiz/OCR -> Gap -> Plan -> Analytics."""

from __future__ import annotations

import asyncio
import io
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from agents.content_generation.node import CandidateResource  # noqa: E402
from core.llm_client import LLMClient, LLMSettings  # noqa: E402
from db.base import get_session_factory, init_db  # noqa: E402
from deps import get_llm_client  # noqa: E402
from main import create_app  # noqa: E402


def _make_handwritten_png() -> bytes:
    img = Image.new("RGB", (460, 140), "white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 48), "Q1. Processes own isolated memory.", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _mock_full_journey_llm() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        msgs = body.get("messages", [])
        first_msg = msgs[0] if msgs else {}
        sys_prompt = first_msg.get("content", "") if isinstance(first_msg.get("content"), str) else ""
        user_msg = msgs[-1].get("content", "") if msgs else ""

        if "images" in first_msg or isinstance(first_msg.get("content"), list):
            return httpx.Response(200, json={"message": {"content": "Q1. Processes own isolated memory."}})

        if "Route the learner message" in sys_prompt:
            if "gap" in str(user_msg).lower():
                return httpx.Response(200, json={"message": {"content": "diagnose"}})
            return httpx.Response(200, json={"message": {"content": "tutor"}})

        if "Curriculum Roadmap Architect" in sys_prompt:
            payload = {
                "concepts": [
                    {
                        "name": "Processes",
                        "description": "Isolated execution units.",
                        "prerequisites": [],
                        "difficulty": "beginner",
                        "est_minutes": 30,
                        "common_misconceptions": ["Confusing threads and processes"],
                    },
                    {
                        "name": "Deadlocks",
                        "description": "Circular wait across locks.",
                        "prerequisites": ["Processes"],
                        "difficulty": "advanced",
                        "est_minutes": 45,
                        "common_misconceptions": ["Ignoring hold-and-wait"],
                    },
                ]
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Content Curation Engine" in sys_prompt:
            return httpx.Response(
                200,
                json={"message": {"content": json.dumps({"scores": [{"index": 0, "relevance_score": 0.94}]})}},
            )

        if "Extract 3 to 6 core technical concepts" in sys_prompt:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "content": json.dumps(
                            {
                                "concepts": [{"name": "Processes", "description": "OS process", "difficulty": "beginner"}],
                                "edges": [],
                            }
                        )
                    }
                },
            )

        if "Adaptive Quiz Generator" in sys_prompt:
            payload = {
                "q_type": "typed",
                "difficulty": "easy_recall",
                "question_text": "What isolates two OS processes from each other?",
                "options": [],
                "correct_answer": "Separate virtual address spaces.",
                "rubric_key_points": ["virtual address space", "memory isolation"],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Answer Evaluator" in sys_prompt:
            payload = {
                "correctness": 0.95,
                "completeness": 0.95,
                "is_correct": True,
                "feedback": "Correct! Virtual address spaces isolate processes.",
                "key_points_missed": [],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        return httpx.Response(
            200,
            json={"message": {"content": "Good — why do processes need separate address spaces?"}},
        )

    return httpx.MockTransport(handler)


def test_m9_complete_guided_journey_and_coordinator_routes(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m9_e2e.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    import agents.content_generation.node as cg_node
    import agents.course_planning.node as cp_node
    import db.base as db_base
    import ingestion.job_runner as job_runner
    import routers.assessments as assessments_router
    import routers.curation as curation_router
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None
    monkeypatch.setattr(assessments_router, "_UPLOAD_DIR", tmp_path / "uploads")

    async def fake_research(_t: str) -> str:
        return "Operating Systems processes and deadlocks."

    async def fake_search(_c: str, _t: str) -> list[CandidateResource]:
        return [
            CandidateResource(
                title="Process (computing) — Wikipedia",
                url="https://en.wikipedia.org/wiki/Process_(computing)",
                domain="en.wikipedia.org",
                resource_type="article",
                snippet="A process has its own virtual address space.",
            )
        ]

    monkeypatch.setattr(cp_node, "research_topic", fake_research)
    monkeypatch.setattr(cg_node, "search_trusted_candidates", fake_search)
    monkeypatch.setattr(
        curation_router,
        "_extract_web_text_sync",
        lambda _u: "An OS process maintains an isolated virtual address space.",
    )

    transport = _mock_full_journey_llm()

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

    exam = (date.today() + timedelta(days=10)).isoformat()

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "E2E Learner", "email": "e2e@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 1. Generate Guided roadmap
        rm = client.post(
            "/roadmaps",
            headers=headers,
            json={"title": "Operating Systems", "exam_date": exam, "mode": "guided"},
        ).json()
        topic_id = rm["topic_id"]
        proc = next(n for n in rm["nodes"] if n["name"] == "Processes")
        dead = next(n for n in rm["nodes"] if n["name"] == "Deadlocks")
        assert proc["lock_state"] == "open"
        assert dead["lock_state"] == "locked"

        # 2. Curate + ingest into M2 + Tutor cites Wikipedia
        res = client.get(f"/curation/concepts/{proc['id']}/resources", headers=headers).json()
        client.post(f"/curation/resources/{res[0]['id']}/add-to-sources", headers=headers)
        turn = client.post(
            "/tutor/turn",
            headers=headers,
            json={"concept_id": proc["id"], "message": "How do processes isolate memory?"},
        ).json()
        assert any("en.wikipedia.org" in (c.get("label") or "") for c in turn["citations"])

        # Coordinator diagnostic intent route works cleanly
        diag_turn = client.post(
            "/tutor/turn",
            headers=headers,
            json={"concept_id": proc["id"], "message": "Show my gap diagnosis"},
        ).json()
        assert diag_turn["intent"] == "diagnose"
        assert "Gap Report" in diag_turn["reply"]

        # 3. Master 'Processes' via Quiz + Handwritten OCR until P(L) >= 0.80 -> Deadlocks unlocks!
        for _ in range(2):
            q = client.post(
                "/quiz/next",
                headers=headers,
                json={"concept_id": proc["id"], "preferred_type": "typed"},
            ).json()
            client.post(
                "/quiz/answer",
                headers=headers,
                json={
                    "question_id": q["question_id"],
                    "learner_response": "Virtual address spaces isolate processes.",
                    "self_confidence": 5,
                },
            )

        up = client.post(
            "/assessments/upload",
            headers=headers,
            data={"concept_id": str(proc["id"])},
            files={"file": ("ans.png", _make_handwritten_png(), "image/png")},
        ).json()
        client.post(
            f"/assessments/{up['id']}/confirm-text",
            headers=headers,
            json={"confirmed_text": "Q1. Virtual address spaces isolate processes.", "self_confidence": 5},
        )

        # Verify Deadlocks unlocked in Guided mode!
        rm_after = client.get(f"/roadmaps/{topic_id}", headers=headers).json()
        proc_after = next(n for n in rm_after["nodes"] if n["name"] == "Processes")
        dead_after = next(n for n in rm_after["nodes"] if n["name"] == "Deadlocks")
        assert proc_after["lock_state"] == "mastered"
        assert dead_after["lock_state"] == "open"

        # 4. Gap Report -> Study Plan + .ics -> Reminder -> Analytics + PDF Report
        gaps = client.get(f"/gaps?roadmap_id={topic_id}", headers=headers).json()
        assert any(g["concept_name"] == "Deadlocks" for g in gaps["weak_concepts"])

        plan = client.post(
            "/plans",
            headers=headers,
            json={"topic_id": topic_id, "exam_date": exam, "daily_minutes": 90},
        ).json()
        assert client.get(f"/plans/{plan['id']}/ics", headers=headers).status_code == 200
        assert client.post("/notifications/send-now", headers=headers).status_code == 200
        assert client.get("/analytics/summary", headers=headers).json()["mastered_count"] >= 1
        assert client.get("/analytics/report.pdf", headers=headers).content.startswith(b"%PDF-")
