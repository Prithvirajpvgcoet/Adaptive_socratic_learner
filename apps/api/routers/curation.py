"""Content Curation router (Module 4): curated trusted resources, link check, and M2 ingest."""

from __future__ import annotations

import asyncio

import trafilatura
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agents.content_generation.node import check_links_for_concept, curate_resources_for_concept
from agents.content_generation.schema import ResourceDonePatchRequest, ResourceOut
from core.llm_client import LLMClient
from db.base import get_db
from db.models import Concept, Resource, Source, Topic, User
from deps import get_current_user, get_llm_client
from ingestion.job_runner import run_ingestion_background
from ingestion.parsers import (
    extract_youtube_video_id,
    parse_plain_text,
    parse_youtube_transcript,
)
from schemas.m2 import SourceOut

router = APIRouter(prefix="/curation", tags=["curation"])


async def _get_owned_concept(db: AsyncSession, concept_id: int, user_id: int) -> tuple[Concept, Topic]:
    row = (
        await db.execute(
            select(Concept, Topic)
            .join(Topic, Concept.topic_id == Topic.id)
            .where(Concept.id == concept_id, Topic.user_id == user_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")
    return row[0], row[1]


def _serialize_resource(r: Resource) -> ResourceOut:
    return ResourceOut(
        id=r.id,
        concept_id=r.concept_id,
        title=r.title,
        url=r.url,
        domain=r.domain,
        resource_type=r.resource_type,
        snippet=r.snippet,
        relevance_score=r.relevance_score,
        is_done=r.is_done,
        is_alive=r.is_alive,
        ingested_source_id=r.ingested_source_id,
        last_checked_at=r.last_checked_at,
        created_at=r.created_at,
    )


def _extract_web_text_sync(url: str) -> str:
    try:
        downloaded = trafilatura.fetch_url(url)
        if downloaded:
            return (trafilatura.extract(downloaded, include_comments=False) or "").strip()
    except Exception:
        pass
    return ""


@router.get("/concepts/{concept_id}/resources", response_model=list[ResourceOut])
async def get_concept_resources(
    concept_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> list[ResourceOut]:
    """Return cached curated resources for a concept, or curate & cache 3-5 on first visit."""
    concept, topic = await _get_owned_concept(db, concept_id, current_user.id)
    rows = await curate_resources_for_concept(
        db, llm, user_id=current_user.id, concept=concept, topic_title=topic.title, force_refresh=False
    )
    return [_serialize_resource(r) for r in rows]


@router.post("/concepts/{concept_id}/refresh", response_model=list[ResourceOut])
async def refresh_concept_resources(
    concept_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> list[ResourceOut]:
    """Re-search and re-score trusted open-source resources for a concept."""
    concept, topic = await _get_owned_concept(db, concept_id, current_user.id)
    rows = await curate_resources_for_concept(
        db, llm, user_id=current_user.id, concept=concept, topic_title=topic.title, force_refresh=True
    )
    return [_serialize_resource(r) for r in rows]


@router.post("/concepts/{concept_id}/check-links", response_model=list[ResourceOut])
async def check_concept_links(
    concept_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ResourceOut]:
    """Run a broken-link check on all cached resources for a concept."""
    await _get_owned_concept(db, concept_id, current_user.id)
    rows = await check_links_for_concept(db, user_id=current_user.id, concept_id=concept_id)
    return [_serialize_resource(r) for r in rows]


@router.patch("/resources/{resource_id}/done", response_model=ResourceOut)
async def toggle_resource_done(
    resource_id: int,
    payload: ResourceDonePatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ResourceOut:
    """Mark a curated resource as completed or incomplete."""
    res = await db.scalar(
        select(Resource).where(Resource.id == resource_id, Resource.user_id == current_user.id)
    )
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found.")
    res.is_done = payload.is_done
    await db.commit()
    await db.refresh(res)
    return _serialize_resource(res)


@router.post("/resources/{resource_id}/add-to-sources", response_model=SourceOut, status_code=status.HTTP_202_ACCEPTED)
async def add_resource_to_sources(
    resource_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SourceOut:
    """One-click ingest a curated resource into Module 2 so the Socratic Tutor cites it."""
    res = await db.scalar(
        select(Resource).where(Resource.id == resource_id, Resource.user_id == current_user.id)
    )
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found.")

    if res.ingested_source_id is not None:
        existing = await db.scalar(select(Source).where(Source.id == res.ingested_source_id))
        if existing is not None:
            return SourceOut(
                id=existing.id,
                source_type=existing.source_type,
                title=existing.title,
                url=existing.url,
                platform_label=existing.platform_label,
                topic_id=existing.topic_id,
                status=existing.status,
                error_message=existing.error_message,
                created_at=existing.created_at,
            )

    concept = await db.scalar(select(Concept).where(Concept.id == res.concept_id))
    topic_id = concept.topic_id if concept else None

    video_id = extract_youtube_video_id(res.url)
    if video_id:
        source_type = "youtube"
        segments = parse_youtube_transcript(
            res.url, fallback_text=f"{res.title}\n\n{res.snippet}"
        )
        platform_label = None
    else:
        source_type = "notes"
        extracted = await asyncio.to_thread(_extract_web_text_sync, res.url)
        body_text = extracted or f"{res.title}\n\nReference URL: {res.url}\n\n{res.snippet}"
        platform_label = f"Curated ({res.domain})"
        segments = parse_plain_text(body_text, platform_label=platform_label)

    source = Source(
        user_id=current_user.id,
        topic_id=topic_id,
        source_type=source_type,
        title=res.title,
        url=res.url,
        platform_label=platform_label,
        status="pending",
    )
    db.add(source)
    await db.flush()
    res.ingested_source_id = source.id
    await db.commit()
    await db.refresh(source)

    background_tasks.add_task(run_ingestion_background, source.id, segments)
    return SourceOut(
        id=source.id,
        source_type=source.source_type,
        title=source.title,
        url=source.url,
        platform_label=source.platform_label,
        topic_id=source.topic_id,
        status=source.status,
        created_at=source.created_at,
    )
