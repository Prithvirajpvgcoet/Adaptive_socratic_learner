"""Hybrid Retrieval: BM25 + dense cosine + NetworkX graph-neighbor expansion fused by RRF."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from rank_bm25 import BM25Okapi
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.graph import get_neighbor_concept_names
from core.llm_client import LLMClient, LLMClientError
from db.models import Chunk, Source
from ingestion.embedder import cosine_similarity, embed_texts
from ingestion.parsers import extract_youtube_video_id, format_timestamp

_WORD_RE = re.compile(r"[a-z0-9_]+")


@dataclass(slots=True)
class RetrievedChunk:
    """Ranked chunk with formatted source citation metadata."""

    chunk_id: int
    source_id: int
    text: str
    score: float
    citation: dict[str, Any]


def rrf(rank_lists: list[list[int]], k: int = 60) -> list[int]:
    """Fuse multiple ranked ID lists using Reciprocal Rank Fusion (Appendix B)."""
    scores: dict[int, float] = {}
    for ranking in rank_lists:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.__getitem__, reverse=True)


def build_citation(chunk: Chunk, source: Source) -> dict[str, Any]:
    """Build UI-ready citation metadata (YouTube timestamp, paid-course label, or page)."""
    video_id = extract_youtube_video_id(source.url or "") if source.source_type == "youtube" else None
    platform_label = chunk.platform_label or source.platform_label

    if source.source_type == "youtube" and chunk.start_time is not None:
        start_str = format_timestamp(chunk.start_time)
        end_str = format_timestamp(chunk.end_time or chunk.start_time)
        label = f"▶ {start_str}–{end_str} · {source.title}"
    elif platform_label:
        label = platform_label
    elif chunk.page is not None:
        label = f"{source.title} p.{chunk.page}"
    else:
        label = source.title

    return {
        "source_id": source.id,
        "source_type": source.source_type,
        "title": source.title,
        "label": label,
        "url": source.url,
        "video_id": video_id,
        "start_time": int(chunk.start_time) if chunk.start_time is not None else None,
        "end_time": int(chunk.end_time) if chunk.end_time is not None else None,
        "page": chunk.page,
        "platform_label": platform_label,
        "snippet": chunk.text[:200],
    }


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


async def hybrid_retrieve(
    db: AsyncSession,
    *,
    user_id: int,
    query: str,
    concept_id: int | None = None,
    top_k: int = 4,
    llm: LLMClient | None = None,
) -> list[RetrievedChunk]:
    """Retrieve top-k source chunks combining BM25, dense vectors, and graph neighbors via RRF."""
    rows = (
        await db.execute(
            select(Chunk, Source)
            .join(Source, Chunk.source_id == Source.id)
            .where(Chunk.user_id == user_id, Source.status == "ready")
        )
    ).all()

    if not rows:
        return []

    chunk_by_id: dict[int, tuple[Chunk, Source]] = {c.id: (c, s) for c, s in rows}
    chunks = [c for c, _ in rows]

    # 1. BM25 sparse lexical ranking
    corpus_tokens = [_tokenize(c.text) for c in chunks]
    query_tokens = _tokenize(query)
    if any(corpus_tokens) and query_tokens:
        bm25 = BM25Okapi(corpus_tokens)
        bm25_scores = bm25.get_scores(query_tokens)
        bm25_ranked = [
            chunks[i].id
            for i in sorted(range(len(chunks)), key=lambda idx: bm25_scores[idx], reverse=True)
            if bm25_scores[i] > 0
        ]
    else:
        bm25_ranked = []

    # 2. Dense vector similarity ranking
    query_vec = (await embed_texts([query]))[0]
    dense_pairs = [
        (c.id, cosine_similarity(query_vec, c.embedding))
        for c in chunks
        if c.embedding
    ]
    dense_pairs.sort(key=lambda pair: pair[1], reverse=True)
    dense_ranked = [cid for cid, score in dense_pairs if score > 0]

    # 3. Graph-neighbor concept expansion ranking
    graph_ranked: list[int] = []
    if concept_id is not None:
        neighbor_names = await get_neighbor_concept_names(db, concept_id)
        terms = {t for name in neighbor_names for t in _tokenize(name) if len(t) > 2}
        if terms:
            scored_graph = []
            for c in chunks:
                ctoks = set(_tokenize(c.text))
                overlap = len(terms & ctoks)
                if overlap > 0:
                    scored_graph.append((c.id, overlap))
            scored_graph.sort(key=lambda pair: pair[1], reverse=True)
            graph_ranked = [cid for cid, _ in scored_graph]

    fused_ids = rrf([bm25_ranked, dense_ranked, graph_ranked], k=60)
    if not fused_ids:
        fused_ids = [c.id for c in chunks[:top_k]]

    # Optional cross-encoder reranking when OpenRouter reranker is configured
    candidates = fused_ids[:20]
    if llm is not None and len(candidates) > 1:
        try:
            docs = [chunk_by_id[cid][0].text for cid in candidates]
            order = await llm.rerank(query, docs, top_n=min(top_k, len(candidates)))
            if order:
                candidates = [candidates[idx] for idx in order if 0 <= idx < len(candidates)]
        except LLMClientError:
            pass

    results: list[RetrievedChunk] = []
    for rank, cid in enumerate(candidates[:top_k], start=1):
        chunk, source = chunk_by_id[cid]
        results.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                source_id=source.id,
                text=chunk.text,
                score=round(1.0 / (60 + rank), 5),
                citation=build_citation(chunk, source),
            )
        )
    return results
