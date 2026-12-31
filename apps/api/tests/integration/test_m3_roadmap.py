"""Integration tests for Module 3 Roadmap & Concept Generator (DAG, Guided locks, node edits)."""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from core.llm_client import LLMClient, LLMSettings  # noqa: E402
from db.base import init_db  # noqa: E402
from deps import get_llm_client  # noqa: E402
from main import create_app  # noqa: E402


def _mock_m3_llm_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        msgs = body.get("messages", [])
        sys_prompt = msgs[0].get("content", "") if msgs else ""

        if "Curriculum Roadmap Architect" in sys_prompt:
            # Include an intentional cycle (Deadlocks -> Processes) to verify DAG repair
            payload = {
                "concepts": [
                    {
                        "name": "Processes & Threads",
                        "description": "OS execution units and context switching.",
                        "prerequisites": ["Deadlocks"],
                        "difficulty": "beginner",
                        "est_minutes": 40,
                        "common_misconceptions": ["Confusing threads with independent process address spaces"],
                    },
                    {
                        "name": "CPU Scheduling",
                        "description": "FCFS, SJF, and Round Robin scheduling policies.",
                        "prerequisites": ["Processes & Threads"],
                        "difficulty": "intermediate",
                        "est_minutes": 45,
                        "common_misconceptions": ["Assuming Round Robin always minimizes average waiting time"],
                    },
                    {
                        "name": "Mutual Exclusion",
                        "description": "Synchronization primitives preventing race conditions.",
                        "prerequisites": ["Processes & Threads"],
                        "difficulty": "intermediate",
                        "est_minutes": 50,
                        "common_misconceptions": ["Busy waiting vs blocking mutexes"],
                    },
                    {
                        "name": "Deadlocks",
                        "description": "Coffman conditions, prevention, and Banker's algorithm.",
                        "prerequisites": ["Mutual Exclusion", "CPU Scheduling"],
                        "difficulty": "advanced",
                        "est_minutes": 55,
                        "common_misconceptions": ["Thinking circular wait alone causes deadlock without hold-and-wait"],
                    },
                ]
            }
            return httpx.Response(200, json={"message": {"content": json.dumps(payload)}})

        return httpx.Response(200, json={"message": {"content": "tutor"}})

    return httpx.MockTransport(handler)


def test_m3_roadmap_dag_guided_locks_and_node_editing(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m3.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    import agents.course_planning.node as cp_node
    import db.base as db_base
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None

    async def fake_research(_topic: str) -> str:
        return "Operating Systems covers processes, CPU scheduling, synchronization, and deadlocks."

    monkeypatch.setattr(cp_node, "research_topic", fake_research)

    app = create_app()
    transport = _mock_m3_llm_transport()

    async def override_llm():
        async with httpx.AsyncClient(transport=transport) as http:
            yield LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)

    app.dependency_overrides[get_llm_client] = override_llm
    asyncio.run(init_db())

    exam = (date.today() + timedelta(days=21)).isoformat()

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "M3 Student", "email": "m3@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 1. Create Guided roadmap for Operating Systems
        resp = client.post(
            "/roadmaps",
            headers=headers,
            json={"title": "Operating Systems", "exam_date": exam, "mode": "guided"},
        )
        assert resp.status_code == 201
        roadmap = resp.json()
        topic_id = roadmap["topic_id"]
        nodes_by_name = {n["name"]: n for n in roadmap["nodes"]}

        assert 2 <= len(roadmap["nodes"]) <= 25
        assert nodes_by_name["Processes & Threads"]["lock_state"] == "open"
        assert nodes_by_name["Deadlocks"]["lock_state"] == "locked"
        assert nodes_by_name["Deadlocks"]["level"] > nodes_by_name["Processes & Threads"]["level"]

        # 2. Locked concept cannot be studied in Guided mode
        locked_attempt = client.post(
            "/tutor/turn",
            headers=headers,
            json={"concept_id": nodes_by_name["Deadlocks"]["id"], "message": "Explain deadlock"},
        )
        assert locked_attempt.status_code == 403
        assert "locked" in locked_attempt.json()["detail"].lower()

        # 3. Switch to Free mode -> Deadlocks unlocks immediately
        free_resp = client.patch(
            f"/roadmaps/{topic_id}/mode",
            headers=headers,
            json={"mode": "free"},
        )
        assert free_resp.status_code == 200
        free_nodes = {n["name"]: n for n in free_resp.json()["nodes"]}
        assert free_nodes["Deadlocks"]["lock_state"] == "open"

        # 4. Add, Rename, and Remove a node
        added = client.patch(
            f"/roadmaps/{topic_id}/nodes",
            headers=headers,
            json={
                "action": "add",
                "name": "Virtual Memory",
                "prerequisite_ids": [free_nodes["Processes & Threads"]["id"]],
            },
        ).json()
        vm = next(n for n in added["nodes"] if n["name"] == "Virtual Memory")

        renamed = client.patch(
            f"/roadmaps/{topic_id}/nodes",
            headers=headers,
            json={"action": "rename", "concept_id": vm["id"], "name": "Paging & Virtual Memory"},
        ).json()
        assert any(n["name"] == "Paging & Virtual Memory" for n in renamed["nodes"])

        removed = client.patch(
            f"/roadmaps/{topic_id}/nodes",
            headers=headers,
            json={"action": "remove", "concept_id": vm["id"]},
        ).json()
        assert all(n["id"] != vm["id"] for n in removed["nodes"])
