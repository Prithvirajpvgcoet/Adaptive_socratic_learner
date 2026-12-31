"""Pydantic schemas for Module 4 Content Curation Engine."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ResourceScoreItem(BaseModel):
    index: int = Field(..., ge=0)
    relevance_score: float = Field(..., ge=0.0, le=1.0)


class ResourceScoreList(BaseModel):
    scores: list[ResourceScoreItem] = Field(default_factory=list)


class ResourceDonePatchRequest(BaseModel):
    is_done: bool


class ResourceOut(BaseModel):
    id: int
    concept_id: int
    title: str
    url: str
    domain: str
    resource_type: str
    snippet: str
    relevance_score: float
    is_done: bool
    is_alive: bool
    ingested_source_id: int | None = None
    last_checked_at: datetime | None = None
    created_at: datetime
