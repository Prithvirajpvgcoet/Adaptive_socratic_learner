"""Integration tests for Module 6 Gap Analysis: root-cause walk, misconceptions, calibration, extensions."""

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
from main import create_app  # noqa: E402


def _mock_m6_llm_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        msgs = body.get("messages", [])
        sys_prompt = msgs[0].get("content", "") if msgs else ""
        user_msg = msgs[-1].get("content", "") if msgs else ""

        if "Curriculum Roadmap Architect" in sys_prompt:
            payload = {
                "concepts": [
                    {
                        "name": "Mutual Exclusion",
                        "description": "Ensuring only one thread enters a critical section.",
                        "prerequisites": [],
                        "difficulty": "beginner",
                        "est_minutes": 35,
                        "common_misconceptions": ["Assuming volatile alone guarantees mutual exclusion"],
                    },
                    {
                        "name": "Deadlocks",
                        "description": "Circular wait across held resources.",
                        "prerequisites": ["Mutual Exclusion"],
                        "difficulty": "advanced",
                        "est_minutes": 45,
                        "common_misconceptions": ["Thinking circular wait alone causes deadlock without hold-and-wait"],
                    },
                ]
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Adaptive Quiz Generator" in sys_prompt:
            if "Connected Course Concept" in user_msg:
                payload = {
                    "q_type": "typed",
                    "difficulty": "application",
                    "question_text": "How does contiguous Arrays memory contrast with Linked Lists pointer traversal?",
                    "options": [],
                    "correct_answer": "Arrays enable O(1) indexed lookup via contiguous offsets while Linked Lists use O(n) pointer chasing.",
                    "rubric_key_points": ["contiguous vs pointers", "O(1) vs O(n)"],
                }
            else:
                payload = {
                    "q_type": "typed",
                    "difficulty": "easy_recall",
                    "question_text": "What are the four Coffman conditions for a deadlock?",
                    "options": [],
                    "correct_answer": "Mutual exclusion, hold and wait, no preemption, circular wait.",
                    "rubric_key_points": ["mutual exclusion", "hold and wait", "no preemption", "circular wait"],
                }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Answer Evaluator" in sys_prompt:
            good = "contiguous" in user_msg.lower()
            payload = {
                "correctness": 0.9 if good else 0.15,
                "completeness": 0.9 if good else 0.15,
                "is_correct": good,
                "feedback": "Good synthesis." if good else "Missed mutual exclusion and hold-and-wait conditions.",
                "key_points_missed": [] if good else ["mutual exclusion", "hold and wait"],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Misconception Diagnoser" in sys_prompt:
            payload = {
                "label": "Thinking circular wait alone causes deadlock without hold-and-wait",
                "explanation": "Learner omitted mutual exclusion and hold-and-wait prerequisites.",
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        return httpx.Response(200, json={"message": {"content": "tutor"}})

    return httpx.MockTransport(handler)


def test_m6_root_cause_misconception_calibration_and_extension_qmatrix(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m6.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    import agents.course_planning.node as cp_node
    import db.base as db_base
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None

    async def fake_research(_t: str) -> str:
        return "OS synchronization covers mutual exclusion and deadlocks."

    monkeypatch.setattr(cp_node, "research_topic", fake_research)

    app = create_app()
    transport = _mock_m6_llm_transport()

    async def override_llm():
        async with httpx.AsyncClient(transport=transport) as http:
            yield LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)

    app.dependency_overrides[get_llm_client] = override_llm
    asyncio.run(init_db())

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "M6 Student", "email": "m6@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 1. Create OS roadmap (Mutual Exclusion -> Deadlocks)
        rm = client.post(
            "/roadmaps",
            headers=headers,
            json={"title": "Operating Systems", "mode": "free"},
        ).json()
        topic_id = rm["topic_id"]
        deadlocks = next(n for n in rm["nodes"] if n["name"] == "Deadlocks")

        # 2. Fail Deadlocks question with 5/5 confidence -> misconception + overconfident
        q_dead = client.post(
            "/quiz/next",
            headers=headers,
            json={"concept_id": deadlocks["id"], "preferred_type": "typed"},
        ).json()
        ans = client.post(
            "/quiz/answer",
            headers=headers,
            json={
                "question_id": q_dead["question_id"],
                "learner_response": "Just circular wait.",
                "self_confidence": 5,
            },
        ).json()
        assert ans["is_correct"] is False
        assert ans["calibration_flag"] == "overconfident"
        assert "circular wait" in (ans["misconception_label"] or "").lower()

        # 3. Gap Report names Mutual Exclusion as root cause for Deadlocks
        report = client.get(f"/gaps?roadmap_id={topic_id}", headers=headers).json()
        assert report["overconfident_count"] >= 1
        deadlock_gap = next(g for g in report["weak_concepts"] if g["concept_name"] == "Deadlocks")
        assert deadlock_gap["root_cause_concept_name"] == "Mutual Exclusion"
        assert deadlock_gap["likely_misconception"] is not None

        # 4. Extension question on high-mastery concept (Arrays P(L)=0.92 -> Linked Lists)
        topics = client.get("/topics", headers=headers).json()
        arrays = next(c for c in topics[0]["concepts"] if c["name"] == "Arrays")
        linked = next(c for c in topics[0]["concepts"] if c["name"] == "Linked Lists")
        ll_before = linked["mastery_p_l"]

        ext_q = client.post(
            "/quiz/next",
            headers=headers,
            json={"concept_id": arrays["id"], "preferred_type": "auto"},
        ).json()
        assert ext_q["q_type"] == "extension"
        assert set(ext_q["concept_ids"]) == {arrays["id"], linked["id"]}

        # Answering extension question updates BOTH concepts via Q-matrix
        client.post(
            "/quiz/answer",
            headers=headers,
            json={
                "question_id": ext_q["question_id"],
                "learner_response": "Arrays use contiguous memory for O(1) indexing whereas Linked Lists traverse pointers.",
                "self_confidence": 4,
            },
        )
        ll_after = client.get(f"/mastery/{linked['id']}", headers=headers).json()["p_l"]
        assert ll_after > ll_before
