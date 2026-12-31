"""Pydantic schemas for Module 5 Multimodal Assessment & OCR."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TestSheetRequest(BaseModel):
    concept_id: int
    num_questions: int = Field(default=3, ge=1, le=8)


class ConfirmTextRequest(BaseModel):
    confirmed_text: str = Field(..., min_length=2, max_length=8000)
    self_confidence: int | None = Field(default=None, ge=1, le=5)


class AssessmentOut(BaseModel):
    id: int
    concept_id: int
    question_text: str
    raw_text: str
    confirmed_text: str | None = None
    ocr_confidence: float
    low_confidence_tokens: list[str]
    segmented_answers: list[dict[str, str]]
    status: str
    grading_result: dict[str, Any] | None = None
    created_at: datetime
