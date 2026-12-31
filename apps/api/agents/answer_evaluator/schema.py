"""Pydantic schema for rubric-graded learner answers (M1 + refinement feedback)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AnswerEvaluation(BaseModel):
    correctness: float = Field(..., ge=0.0, le=1.0)
    completeness: float = Field(..., ge=0.0, le=1.0)
    is_correct: bool
    feedback: str = Field(..., min_length=1)
    key_points_missed: list[str] = Field(default_factory=list)
