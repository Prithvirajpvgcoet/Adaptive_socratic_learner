"""Pydantic schemas for Module 6 Bayesian Mastery & Gap Analysis."""

from __future__ import annotations

from pydantic import BaseModel, Field


class MisconceptionDiagnosis(BaseModel):
    label: str = Field(..., min_length=2)
    explanation: str = Field(..., min_length=2)


class GapItemOut(BaseModel):
    concept_id: int
    concept_name: str
    topic_id: int
    p_l: float
    attempts: int
    root_cause_concept_id: int | None = None
    root_cause_concept_name: str | None = None
    likely_misconception: str | None = None
    misconception_explanation: str | None = None
    calibration_flag: str = "calibrated"
    recommended_action: str


class CalibrationPointOut(BaseModel):
    concept_id: int
    concept_name: str
    self_confidence: int
    p_l: float
    flag: str  # overconfident | underconfident | calibrated


class GapReportOut(BaseModel):
    roadmap_id: int | None = None
    weak_concepts: list[GapItemOut] = Field(default_factory=list)
    calibration_points: list[CalibrationPointOut] = Field(default_factory=list)
    overconfident_count: int = 0
    extension_ready_concepts: list[str] = Field(default_factory=list)
