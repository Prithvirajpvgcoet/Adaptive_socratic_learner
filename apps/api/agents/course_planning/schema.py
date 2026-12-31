"""Pydantic schemas for Module 3 Roadmap & Concept Generator."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class RoadmapConceptSpec(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="")
    prerequisites: list[str] = Field(default_factory=list)
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    est_minutes: int = Field(default=30, ge=10, le=240)
    common_misconceptions: list[str] = Field(default_factory=list)


class RoadmapPlanSpec(BaseModel):
    concepts: list[RoadmapConceptSpec] = Field(default_factory=list)


class RoadmapCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    exam_date: date | None = None
    mode: Literal["free", "guided"] = "free"


class RoadmapModePatchRequest(BaseModel):
    mode: Literal["free", "guided"]
    exam_date: date | None = None


class RoadmapNodePatchRequest(BaseModel):
    action: Literal["add", "rename", "remove"]
    concept_id: int | None = None
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    est_minutes: int = Field(default=30, ge=10, le=240)
    prerequisite_ids: list[int] = Field(default_factory=list)


class RoadmapNodeOut(BaseModel):
    id: int
    name: str
    description: str
    difficulty: str
    level: int
    order_index: int
    est_minutes: int
    mastery_p_l: float
    status: str
    lock_state: Literal["locked", "open", "mastered"]
    prerequisites: list[int]
    misconceptions: list[str] = Field(default_factory=list)


class RoadmapEdgeOut(BaseModel):
    id: int
    from_concept_id: int
    to_concept_id: int
    relation: str


class RoadmapOut(BaseModel):
    topic_id: int
    title: str
    mode: str
    exam_date: date | None = None
    total_est_minutes: int
    nodes: list[RoadmapNodeOut]
    edges: list[RoadmapEdgeOut]
