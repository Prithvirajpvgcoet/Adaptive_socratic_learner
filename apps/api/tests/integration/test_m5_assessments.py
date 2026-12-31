"""Integration tests for Module 5 Multimodal Assessment & OCR flow."""

from __future__ import annotations

import asyncio
import io
import json
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from core.llm_client import LLMClient, LLMSettings  # noqa: E402
from db.base import init_db  # noqa: E402
from deps import get_llm_client  # noqa: E402
from main import create_app  # noqa: E402


def _make_handwritten_png() -> bytes:
    img = Image.new("RGB", (500, 180), "white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 40), "Q1. Sorted insertions create a skewed tree.", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _mock_m5_llm_transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode())
        msgs = body.get("messages", [])
        first_msg = msgs[0] if msgs else {}

        # Vision OCR request (Ollama sends 'images' key on user message)
        if "images" in first_msg or (isinstance(first_msg.get("content"), list)):
            return httpx.Response(
                200,
                json={"message": {"content": "Q1. Sorted insertions create a [?skewed?] tree of height n."}},
            )

        # Answer Evaluator request
        eval_payload = {
            "correctness": 0.92,
            "completeness": 0.90,
            "is_correct": True,
            "feedback": "Accurate handwritten explanation of BST skewness.",
            "key_points_missed": [],
        }
        return httpx.Response(200, json={"message": {"content": json.dumps(eval_payload)}})

    return httpx.MockTransport(handler)


def test_m5_printable_sheet_upload_review_and_bkt_grade(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "test_m5.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")

    import db.base as db_base
    import routers.assessments as assessments_router
    import settings as app_settings

    app_settings.get_settings.cache_clear()
    db_base._engine = None
    db_base._session_factory = None
    monkeypatch.setattr(assessments_router, "_UPLOAD_DIR", tmp_path / "uploads")

    app = create_app()
    transport = _mock_m5_llm_transport()

    async def override_llm():
        async with httpx.AsyncClient(transport=transport) as http:
            yield LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)

    app.dependency_overrides[get_llm_client] = override_llm
    asyncio.run(init_db())

    with TestClient(app) as client:
        reg = client.post(
            "/auth/register",
            json={"name": "M5 Student", "email": "m5@pvg.edu", "password": "password123"},
        )
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        topics = client.get("/topics", headers=headers).json()
        bst = next(c for c in topics[0]["concepts"] if c["name"] == "Binary Search Trees")

        # 1. Printable PDF test sheet
        pdf_resp = client.post(
            "/assessments/test-sheet",
            headers=headers,
            json={"concept_id": bst["id"], "num_questions": 2},
        )
        assert pdf_resp.status_code == 200
        assert pdf_resp.content.startswith(b"%PDF-")

        # 2. Upload handwritten photo -> OpenCV + OCR + low-confidence highlight
        up = client.post(
            "/assessments/upload",
            headers=headers,
            data={"concept_id": str(bst["id"]), "question_text": "Why does BST degrade to O(n)?"},
            files={"file": ("sheet.png", _make_handwritten_png(), "image/png")},
        )
        assert up.status_code == 201
        item = up.json()
        assert item["status"] == "pending_review"
        assert "skewed" in item["low_confidence_tokens"]
        assert item["segmented_answers"][0]["question_num"] == "Q1"

        # 3. Confirm/correct text -> grades & updates BKT mastery
        confirmed = client.post(
            f"/assessments/{item['id']}/confirm-text",
            headers=headers,
            json={
                "confirmed_text": "Q1. Sorted insertions create a skewed tree of height n.",
                "self_confidence": 4,
            },
        )
        assert confirmed.status_code == 200
        graded = confirmed.json()
        assert graded["status"] == "graded"
        assert graded["grading_result"]["is_correct"] is True
        assert graded["grading_result"]["updated_p_l"] > graded["grading_result"]["previous_p_l"]
