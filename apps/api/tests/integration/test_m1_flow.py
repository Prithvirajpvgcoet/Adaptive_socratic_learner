"""End-to-end M1 integration tests: auth -> topics -> Socratic tutor -> quiz -> BKT mastery."""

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


def _mock_llm_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        msgs = body.get("messages", [])
        sys_prompt = msgs[0].get("content", "") if msgs else ""
        user_msg = msgs[-1].get("content", "") if msgs else ""

        if "Route the learner message" in sys_prompt:
            return httpx.Response(200, json={"message": {"content": "tutor"}})

        if "Adaptive Quiz Generator" in sys_prompt:
            if "Question type: typed" in user_msg:
                payload = {
                    "q_type": "typed",
                    "difficulty": "explain",
                    "question_text": "Why does a BST degrade to O(n) on sorted insertions?",
                    "options": [],
                    "correct_answer": "Sorted keys create a skewed chain of height n.",
                    "rubric_key_points": ["skewed tree", "O(n) height"],
                }
            else:
                payload = {
                    "q_type": "mcq",
                    "difficulty": "easy_recall",
                    "question_text": "Where is the smallest key in a BST?",
                    "options": ["Root", "Far-left leaf node", "Far-right leaf node", "Random child"],
                    "correct_answer": "Far-left leaf node",
                    "rubric_key_points": ["left subtree holds smaller keys"],
                }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        if "Answer Evaluator" in sys_prompt:
            good = "skewed" in user_msg.lower() or "chain" in user_msg.lower()
            payload = {
                "correctness": 0.9 if good else 0.2,
                "completeness": 0.85 if good else 0.2,
                "is_correct": good,
                "feedback": (
                    "Solid explanation of skewed tree degradation."
                    if good
                    else "Missed that sorted insertions create a skewed tree of height n."
                ),
                "key_points_missed": [] if good else ["skewed tree", "height becomes n"],
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        return httpx.Response(
            200,
            json={
                "message": {
                    "content": "Good starting point — what happens when you insert a value smaller than the root?"
                }
            },
        )

    return httpx.MockTransport(handler)


def test_m1_end_to_end_session_and_mastery_movement(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m1.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    # Reset cached settings/engine for isolated test DB
    import db.base as db_base
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None

    app = create_app()
    transport = _mock_llm_transport()

    async def override_llm():
        async with httpx.AsyncClient(transport=transport) as http:
            yield LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)

    app.dependency_overrides[get_llm_client] = override_llm
    asyncio.run(init_db())

    with TestClient(app) as client:
        # 1. Register learner -> seeds Data Structures topic
        reg = client.post(
            "/auth/register",
            json={"name": "Test Student", "email": "test@pvg.edu", "password": "password123"},
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 2. Fetch topics & locate Binary Search Trees
        topics = client.get("/topics", headers=headers).json()
        bst = next(c for c in topics[0]["concepts"] if c["name"] == "Binary Search Trees")
        concept_id = bst["id"]
        initial_p_l = bst["mastery_p_l"]

        # 3. Run 4 Socratic turns to verify probing -> hint ladder
        for i in range(4):
            turn = client.post(
                "/tutor/turn",
                headers=headers,
                json={"concept_id": concept_id, "message": f"Attempt {i + 1}: maybe left?"},
            )
            assert turn.status_code == 200
            body = turn.json()
            assert "root" in body["reply"].lower()
            assert len(body["citations"]) >= 1
        assert turn.json()["probe_count"] == 3
        assert turn.json()["hint_level"] == 1

        # 4. Generate MCQ, answer WRONG -> mastery P(L) drops
        q1 = client.post(
            "/quiz/next",
            headers=headers,
            json={"concept_id": concept_id, "preferred_type": "mcq"},
        ).json()
        ans_wrong = client.post(
            "/quiz/answer",
            headers=headers,
            json={"question_id": q1["question_id"], "learner_response": "Root", "self_confidence": 5},
        ).json()
        assert ans_wrong["is_correct"] is False
        assert ans_wrong["updated_p_l"] < initial_p_l
        assert len(ans_wrong["key_points_missed"]) >= 1

        # 5. Generate typed question, answer RIGHT -> mastery P(L) increases
        q2 = client.post(
            "/quiz/next",
            headers=headers,
            json={"concept_id": concept_id, "preferred_type": "typed"},
        ).json()
        ans_right = client.post(
            "/quiz/answer",
            headers=headers,
            json={
                "question_id": q2["question_id"],
                "learner_response": "Sorted inputs form a skewed chain so height is n.",
                "self_confidence": 4,
            },
        ).json()
        assert ans_right["is_correct"] is True
        assert ans_right["updated_p_l"] > ans_wrong["updated_p_l"]

        # 6. Verify mastery_history recorded initial + 2 quiz updates
        mastery = client.get(f"/mastery/{concept_id}", headers=headers).json()
        assert mastery["attempts"] == 2
        assert len(mastery["history"]) == 3


def test_golden_qa_dataset_is_valid_20_cases() -> None:
    golden_path = API_DIR.parents[1] / "data" / "evals" / "gold_qa" / "m1_golden_cases.json"
    cases = json.loads(golden_path.read_text(encoding="utf-8"))
    assert len(cases) == 20
    assert all({"id", "concept", "q_type", "difficulty", "question", "expected"} <= set(c) for c in cases)
