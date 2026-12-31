"""Integration tests for Module 8 Notification & Analytics Hub."""

from __future__ import annotations

import asyncio
import sys
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from db.base import init_db  # noqa: E402
from main import create_app  # noqa: E402


def test_m8_analytics_pdf_report_and_daily_reminder(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m8.db"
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
            json={"name": "M8 Student", "email": "m8@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        topics = client.get("/topics", headers=headers).json()
        topic_id = topics[0]["id"]

        # 1. Analytics summary & heatmap & trend_series
        summary = client.get("/analytics/summary", headers=headers).json()
        assert summary["total_concepts"] == 4
        assert len(summary["heatmap"]) == 4
        assert len(summary["trend_series"]) >= 1

        # 2. One-click PDF Progress Report
        pdf = client.get("/analytics/report.pdf", headers=headers)
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF-")

        # 3. Create a plan with exam in 3 days so send-now triggers deadline_3d nudge
        exam_3d = (date.today() + timedelta(days=3)).isoformat()
        client.post(
            "/plans",
            headers=headers,
            json={"topic_id": topic_id, "exam_date": exam_3d, "daily_minutes": 90},
        )

        # 4. Update reminder preferences & send digest now
        prefs = client.patch(
            "/notifications/preferences",
            headers=headers,
            json={"notify_time": "07:30", "notify_enabled": True},
        )
        assert prefs.status_code == 200
        assert prefs.json()["notify_time"] == "07:30"

        sent = client.post("/notifications/send-now", headers=headers)
        assert sent.status_code == 200
        rem = sent.json()
        assert rem["kind"] == "deadline_3d"
        assert rem["delivery_status"] == "logged_dev"
        assert "Today's Study Plan" in rem["body_preview"]

        hist = client.get("/notifications/history", headers=headers).json()
        assert len(hist) == 1
