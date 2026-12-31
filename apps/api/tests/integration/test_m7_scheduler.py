"""Integration and math tests for Module 7 Dynamic Task Scheduler."""

from __future__ import annotations

import asyncio
import sys
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from core.scheduler import retention_score, update_stability  # noqa: E402
from db.base import init_db  # noqa: E402
from main import create_app  # noqa: E402


def test_forgetting_curve_and_stability_updates() -> None:
    assert retention_score(0.0, 2.0) == 1.0
    assert retention_score(2.0, 2.0) < retention_score(1.0, 2.0)
    assert update_stability(2.0, True) == 3.0
    assert update_stability(2.0, False) == 1.2


def test_m7_plan_capacity_impossible_deadline_replan_and_ics(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m7.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    import db.base as db_base
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None

    app = create_app()
    asyncio.run(init_db())

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "M7 Student", "email": "m7@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        topics = client.get("/topics", headers=headers).json()
        topic_id = topics[0]["id"]

        # 1. 14 days at 90 min/day -> fits within capacity + includes final_revision
        exam_ok = (date.today() + timedelta(days=13)).isoformat()
        plan_resp = client.post(
            "/plans",
            headers=headers,
            json={"topic_id": topic_id, "exam_date": exam_ok, "daily_minutes": 90},
        )
        assert plan_resp.status_code == 201
        plan = plan_resp.json()
        assert plan["impossible_deadline"] is False
        assert len(plan["tasks"]) >= 2
        assert any(t["task_kind"] == "final_revision" for t in plan["tasks"])

        # Verify daily scheduled minutes never exceed 90m/day
        by_day: dict[str, int] = {}
        for t in plan["tasks"]:
            by_day[t["scheduled_date"]] = by_day.get(t["scheduled_date"], 0) + t["minutes"]
        assert all(mins <= 90 for mins in by_day.values())

        # 2. Tick first task done and replan
        first_task_id = plan["tasks"][0]["id"]
        tick = client.patch(
            f"/plans/tasks/{first_task_id}",
            headers=headers,
            json={"done": True},
        )
        assert tick.status_code == 200
        assert tick.json()["done"] is True

        replanned = client.post(f"/plans/{plan['id']}/replan", headers=headers)
        assert replanned.status_code == 200
        assert any(t["id"] == first_task_id and t["done"] is True for t in replanned.json()["tasks"])

        # 3. Export .ics calendar
        ics_resp = client.get(f"/plans/{plan['id']}/ics", headers=headers)
        assert ics_resp.status_code == 200
        assert "text/calendar" in ics_resp.headers["content-type"]
        ics_text = ics_resp.text
        assert "BEGIN:VCALENDAR" in ics_text
        assert "BEGIN:VEVENT" in ics_text

        # 4. Impossible deadline: 1 day at 15 min/day triggers warning
        impossible = client.post(
            "/plans",
            headers=headers,
            json={"topic_id": topic_id, "exam_date": date.today().isoformat(), "daily_minutes": 15},
        ).json()
        assert impossible["impossible_deadline"] is True
        assert "exceeds available capacity" in (impossible["warning_message"] or "")
