"""Pydantic schemas for Module 7 Dynamic Task Scheduler."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class PlanCreateRequest(BaseModel):
    topic_id: int
    exam_date: date
    daily_minutes: int = Field(default=90, ge=15, le=480)


class TaskDonePatchRequest(BaseModel):
    done: bool


class PlanTaskOut(BaseModel):
    id: int
    concept_id: int
    concept_name: str
    scheduled_date: date
    minutes: int
    task_kind: str
    priority_score: float
    done: bool


class StudyPlanOut(BaseModel):
    id: int
    topic_id: int
    topic_title: str
    exam_date: date
    daily_minutes: int
    impossible_deadline: bool
    warning_message: str | None = None
    total_scheduled_minutes: int
    tasks: list[PlanTaskOut]
    created_at: datetime
