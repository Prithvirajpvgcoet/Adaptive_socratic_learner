"""Pydantic request and response schemas for M2 multi-source ingestion & hybrid retrieval."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceCreateRequest(BaseModel):
    source_type: Literal["youtube", "notes", "course_paste"]
    title: str = Field(..., min_length=2, max_length=255)
    url: str | None = Field(default=None, max_length=1024)
    platform_label: str | None = Field(default=None, max_length=255)
    text: str | None = Field(default=None, max_length=150000)
    topic_id: int | None = None


class SourceOut(BaseModel):
    id: int
    source_type: str
    title: str
    url: str | None = None
    platform_label: str | None = None
    topic_id: int | None = None
    status: str
    error_message: str | None = None
    chunk_count: int = 0
    concepts: list[str] = Field(default_factory=list)
    created_at: datetime


class SourceStatusOut(BaseModel):
    id: int
    status: str
    error_message: str | None = None
    chunk_count: int = 0
    topic_id: int | None = None
    concepts: list[str] = Field(default_factory=list)


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    concept_id: int | None = None
    top_k: int = Field(default=4, ge=1, le=12)


class RetrievedChunkOut(BaseModel):
    chunk_id: int
    source_id: int
    text: str
    score: float
    citation: dict[str, Any]
