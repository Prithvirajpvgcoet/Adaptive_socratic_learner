"""Pydantic schemas for Module 8 Notification & Analytics Hub."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class HeatmapCellOut(BaseModel):
    concept_id: int
    concept_name: str
    topic_title: str
    p_l: float
    attempts: int
    status: str


class TrendPointOut(BaseModel):
    step: int
    p_l: float
    source_event: str
    timestamp: datetime


class ConceptTrendOut(BaseModel):
    concept_id: int
    concept_name: str
    points: list[TrendPointOut]


class ScatterPointOut(BaseModel):
    concept_name: str
    self_confidence: int
    p_l_pct: int
    flag: str


class AnalyticsSummaryOut(BaseModel):
    overall_mastery: float
    mastered_count: int
    total_concepts: int
    quiz_accuracy: float
    total_answers: int
    study_streak_days: int
    heatmap: list[HeatmapCellOut] = Field(default_factory=list)
    trend_series: list[ConceptTrendOut] = Field(default_factory=list)
    calibration_scatter: list[ScatterPointOut] = Field(default_factory=list)


class NotifyPrefsOut(BaseModel):
    notify_time: str
    notify_enabled: bool


class NotifyPrefsPatchRequest(BaseModel):
    notify_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    notify_enabled: bool


class ReminderOut(BaseModel):
    id: int
    kind: str
    subject: str
    body_preview: str
    delivery_status: str
    sent_at: datetime
