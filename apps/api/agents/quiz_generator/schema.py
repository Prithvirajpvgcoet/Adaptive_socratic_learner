"""Pydantic schema for generated adaptive quiz items."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class GeneratedQuizItem(BaseModel):
    q_type: Literal["mcq", "typed"] = "mcq"
    difficulty: Literal["easy_recall", "explain", "application"] = "easy_recall"
    question_text: str = Field(..., min_length=5)
    options: list[str] = Field(default_factory=list)
    correct_answer: str = Field(..., min_length=1)
    rubric_key_points: list[str] = Field(default_factory=list)
