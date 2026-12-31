"""Pydantic schema for structured Socratic Tutor responses."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TutorTurnOutput(BaseModel):
    reply: str = Field(..., min_length=1)
    guiding_question: str = Field(..., min_length=1)
    answered_satisfactorily: bool = False
    needs_hint: bool = False
