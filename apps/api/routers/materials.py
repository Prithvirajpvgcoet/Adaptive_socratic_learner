"""Multi-source ingestion & hybrid retrieval router (YouTube, Course Paste, Notes, PDF)."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.llm_client import LLMClient
from core.retrieval import hybrid_retrieve
from db.base import get_db
from db.models import Chunk, Concept, Source, User
from deps import get_current_user, get_llm_client
from ingestion.job_runner import run_ingestion_background
from ingestion.parsers import (
    TranscriptUnavailableError,
    parse_pdf_bytes,
    parse_plain_text,
    parse_youtube_transcript,
)
from schemas.m2 import RetrieveRequest, RetrievedChunkOut, SourceCreateRequest, SourceOut, SourceStatusOut

router = APIRouter(tags=["sources"])


async def _source_meta(db: AsyncSession, source: Source) -> tuple[int, list[str]]:
    chunk_count = int(
        (await db.scalar(select(func.count(Chunk.id)).where(Chunk.source_id == source.id))) or 0
    )
    concepts = list(
        (await db.scalars(select(Concept.name).where(Concept.source_id == source.id))).all()
    )
    return chunk_count, concepts


@router.post("/sources", response_model=SourceOut, status_code=status.HTTP_202_ACCEPTED)
async def create_source(
    payload: SourceCreateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SourceOut:
    """Ingest a YouTube link, personal notes, or pasted Udemy/Coursera course text."""
    try:
        if payload.source_type == "youtube":
            if not payload.url:
                raise ValueError("YouTube link URL is required.")
            segments = parse_youtube_transcript(payload.url, fallback_text=payload.text)
        elif payload.source_type == "course_paste":
            if not payload.text:
                raise ValueError("Course text or syllabus excerpt is required.")
            label = (payload.platform_label or "Course Section").strip()
            segments = parse_plain_text(payload.text, platform_label=label)
        else:
            if not payload.text:
                raise ValueError("Notes text cannot be empty.")
            segments = parse_plain_text(payload.text, platform_label=payload.platform_label)
    except TranscriptUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    source = Source(
        user_id=current_user.id,
        topic_id=payload.topic_id,
        source_type=payload.source_type,
        title=payload.title.strip(),
        url=payload.url.strip() if payload.url else None,
        platform_label=payload.platform_label.strip() if payload.platform_label else None,
        status="pending",
    )
    db.add(source)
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
        error_message=source.error_message,
        created_at=source.created_at,
    )


@router.post("/sources/upload-pdf", response_model=SourceOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_pdf_source(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(""),
    topic_id: int | None = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SourceOut:
    """Ingest a textbook or lecture PDF file via pypdf."""
    filename = file.filename or "document.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only .pdf files are supported.")

    raw = await file.read()
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="PDF must be <= 15 MB.")

    try:
        segments = parse_pdf_bytes(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    source = Source(
        user_id=current_user.id,
        topic_id=topic_id,
        source_type="pdf",
        title=(title.strip() or filename)[:255],
        status="pending",
    )
    db.add(source)
    await db.commit()
    await db.refresh(source)

    background_tasks.add_task(run_ingestion_background, source.id, segments)
    return SourceOut(
        id=source.id,
        source_type=source.source_type,
        title=source.title,
        topic_id=source.topic_id,
        status=source.status,
        created_at=source.created_at,
    )


@router.get("/sources", response_model=list[SourceOut])
async def list_sources(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SourceOut]:
    """List all ingested sources belonging to the learner."""
    rows = (
        await db.scalars(
            select(Source).where(Source.user_id == current_user.id).order_by(Source.id.desc())
        )
    ).all()
    out: list[SourceOut] = []
    for src in rows:
        chunk_count, concepts = await _source_meta(db, src)
        out.append(
            SourceOut(
                id=src.id,
                source_type=src.source_type,
                title=src.title,
                url=src.url,
                platform_label=src.platform_label,
                topic_id=src.topic_id,
                status=src.status,
                error_message=src.error_message,
                chunk_count=chunk_count,
                concepts=concepts,
                created_at=src.created_at,
            )
        )
    return out


@router.get("/sources/{source_id}/status", response_model=SourceStatusOut)
async def get_source_status(
    source_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SourceStatusOut:
    """Poll background ingestion status and extracted concepts."""
    src = await db.scalar(
        select(Source).where(Source.id == source_id, Source.user_id == current_user.id)
    )
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")
    chunk_count, concepts = await _source_meta(db, src)
    return SourceStatusOut(
        id=src.id,
        status=src.status,
        error_message=src.error_message,
        chunk_count=chunk_count,
        topic_id=src.topic_id,
        concepts=concepts,
    )


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    source_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete an ingested source and its chunks."""
    src = await db.scalar(
        select(Source).where(Source.id == source_id, Source.user_id == current_user.id)
    )
    if src is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found.")
    await db.delete(src)
    await db.commit()


@router.post("/retrieve", response_model=list[RetrievedChunkOut])
async def retrieve_chunks(
    payload: RetrieveRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> list[RetrievedChunkOut]:
    """Run hybrid BM25 + dense + graph-neighbor RRF retrieval over the learner's sources."""
    hits = await hybrid_retrieve(
        db,
        user_id=current_user.id,
        query=payload.query,
        concept_id=payload.concept_id,
        top_k=payload.top_k,
        llm=llm,
    )
    return [
        RetrievedChunkOut(
            chunk_id=h.chunk_id,
            source_id=h.source_id,
            text=h.text,
            score=h.score,
            citation=h.citation,
        )
        for h in hits
    ]
