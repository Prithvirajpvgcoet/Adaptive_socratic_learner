"""Background ingestion pipeline: parse -> chunk -> embed -> extract concept graph."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.llm_client import LLMClient
from db.base import get_session_factory
from db.models import Chunk, Source
from ingestion.chunker import chunk_segments
from ingestion.embedder import embed_texts
from ingestion.kg_builder import extract_and_store_concepts
from ingestion.parsers import ParsedSegment


async def process_source_with_session(
    db: AsyncSession,
    *,
    source_id: int,
    segments: list[ParsedSegment],
    llm: LLMClient,
) -> list[str]:
    """Execute full M2 ingestion on an existing AsyncSession (testable & background-safe)."""
    source = await db.scalar(select(Source).where(Source.id == source_id))
    if source is None:
        return []

    source.status = "processing"
    source.error_message = None
    await db.commit()

    try:
        chunks = chunk_segments(segments)
        if not chunks:
            raise ValueError("No indexable text chunks could be produced from this source.")

        vectors = await embed_texts([c.text for c in chunks])
        for chunk, vec in zip(chunks, vectors, strict=True):
            db.add(
                Chunk(
                    source_id=source.id,
                    user_id=source.user_id,
                    chunk_index=chunk.chunk_index,
                    text=chunk.text,
                    start_time=chunk.start_time,
                    end_time=chunk.end_time,
                    page=chunk.page,
                    platform_label=chunk.platform_label or source.platform_label,
                    embedding=vec,
                )
            )

        full_text = "\n\n".join(c.text for c in chunks)
        topic_id, concept_names = await extract_and_store_concepts(
            db,
            llm,
            user_id=source.user_id,
            source_id=source.id,
            source_title=source.title,
            full_text=full_text,
            topic_id=source.topic_id,
        )
        source.topic_id = topic_id
        source.raw_text = full_text[:20000]
        source.status = "ready"
        await db.commit()
        return concept_names
    except Exception as exc:
        await db.rollback()
        source = await db.scalar(select(Source).where(Source.id == source_id))
        if source is not None:
            source.status = "failed"
            source.error_message = str(exc)[:500]
            await db.commit()
        return []


async def run_ingestion_background(source_id: int, segments: list[ParsedSegment]) -> None:
    """FastAPI BackgroundTasks entrypoint opening a fresh DB session and LLMClient."""
    factory = get_session_factory()
    async with factory() as db:
        async with LLMClient() as llm:
            await process_source_with_session(db, source_id=source_id, segments=segments, llm=llm)
