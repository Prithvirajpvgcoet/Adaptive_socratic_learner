"""Pydantic request and response schemas for M0/M1 API routes."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    name: str
    email: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    openrouter_consent: bool


class ConceptOut(BaseModel):
    id: int
    topic_id: int
    name: str
    description: str
    difficulty: str
    order_index: int
    level: int = 0
    est_minutes: int = 30
    mastery_p_l: float
    status: str
    lock_state: Literal["locked", "open", "mastered"] = "open"


class TopicOut(BaseModel):
    id: int
    title: str
    mode: str
    exam_date: date | None = None
    concepts: list[ConceptOut]


class TutorTurnRequest(BaseModel):
    concept_id: int
    message: str = Field(..., min_length=1, max_length=4000)
    mode: Literal["free", "guided"] = "free"


class CitationOut(BaseModel):
    source_type: str
    label: str
    snippet: str
    source_id: int | None = None
    title: str | None = None
    url: str | None = None
    video_id: str | None = None
    start_time: int | None = None
    end_time: int | None = None
    page: int | None = None
    platform_label: str | None = None


class MessageOut(BaseModel):
    id: int
    role: str
    text: str
    citations: list[dict[str, Any]]
    created_at: datetime


class TutorSessionOut(BaseModel):
    session_id: int
    concept_id: int
    probe_count: int
    hint_level: int
    messages: list[MessageOut]


class TutorTurnResponse(BaseModel):
    session_id: int
    intent: str
    reply: str
    citations: list[CitationOut]
    probe_count: int
    hint_level: int
    mastery_p_l: float
    quiz_question: dict[str, Any] | None = None


class QuizNextRequest(BaseModel):
    concept_id: int
    preferred_type: Literal["auto", "mcq", "typed"] = "auto"


class QuizQuestionOut(BaseModel):
    question_id: int
    concept_id: int
    concept_ids: list[int] = Field(default_factory=list)
    q_type: Literal["mcq", "typed", "extension"]
    difficulty: str
    question_text: str
    options: list[str]
    mastery_p_l: float


class QuizAnswerRequest(BaseModel):
    question_id: int
    learner_response: str = Field(..., min_length=1, max_length=4000)
    self_confidence: int | None = Field(default=None, ge=1, le=5)


class QuizAnswerResponse(BaseModel):
    answer_id: int
    question_id: int
    concept_id: int
    is_correct: bool
    correctness: float
    completeness: float
    feedback: str
    key_points_missed: list[str]
    previous_p_l: float
    updated_p_l: float
    status: str
    next_difficulty: str
    misconception_label: str | None = None
    misconception_explanation: str | None = None
    calibration_flag: str = "unrated"


class MasteryPointOut(BaseModel):
    p_l: float
    source_event: str
    created_at: datetime


class MasteryOut(BaseModel):
    concept_id: int
    concept_name: str
    p_l: float
    attempts: int
    status: str
    recommended_difficulty: str
    history: list[MasteryPointOut] = Field(default_factory=list)
