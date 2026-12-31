"""Extract concepts and prerequisite edges from ingested text into Postgres + NetworkX."""

from __future__ import annotations

import re
from collections import Counter

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.bkt import DEFAULT_P_L0
from core.llm_client import LLMClient, LLMClientError
from db.models import Concept, ConceptEdge, Mastery, MasteryHistory, Topic

_STOPWORDS = {
    "about", "after", "again", "against", "between", "could", "every", "first",
    "found", "great", "other", "should", "since", "still", "their", "there",
    "these", "thing", "think", "those", "through", "under", "using", "where",
    "which", "while", "would", "because", "before", "being", "below", "video",
    "lecture", "section", "notes", "chapter", "example", "means", "called",
}


class ExtractedConcept(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="")
    difficulty: str = Field(default="intermediate")


class ExtractedEdge(BaseModel):
    from_name: str
    to_name: str


class ExtractedGraph(BaseModel):
    concepts: list[ExtractedConcept] = Field(default_factory=list)
    edges: list[ExtractedEdge] = Field(default_factory=list)


def _heuristic_extract(text: str, source_title: str) -> ExtractedGraph:
    """Deterministic fallback extracting key capitalized phrases or frequent technical terms."""
    # Look for capitalized multi-word terms first (e.g. "Binary Search", "Hash Table")
    phrases = re.findall(r"\b[A-Z][a-zA-Z0-9]+(?:\s+[A-Z][a-zA-Z0-9]+){0,2}\b", text)
    counts = Counter(p.strip() for p in phrases if len(p.strip()) > 3 and p.lower() not in _STOPWORDS)

    if not counts:
        words = [
            w.lower()
            for w in re.findall(r"\b[a-zA-Z]{5,}\b", text)
            if w.lower() not in _STOPWORDS
        ]
        counts = Counter(w.title() for w in words)

    names = [name for name, _ in counts.most_common(4)]
    if not names:
        names = [source_title[:80] or "Core Concept"]

    concepts = [
        ExtractedConcept(
            name=name,
            description=f"Key concept extracted from '{source_title}'.",
            difficulty="intermediate",
        )
        for name in names
    ]
    edges = [
        ExtractedEdge(from_name=concepts[i].name, to_name=concepts[i + 1].name)
        for i in range(len(concepts) - 1)
    ]
    return ExtractedGraph(concepts=concepts, edges=edges)


async def extract_and_store_concepts(
    db: AsyncSession,
    llm: LLMClient,
    *,
    user_id: int,
    source_id: int,
    source_title: str,
    full_text: str,
    topic_id: int | None = None,
) -> tuple[int, list[str]]:
    """Extract concepts + prerequisite edges and persist them under a Topic."""
    snippet = full_text[:5000]
    messages = [
        {
            "role": "system",
            "content": (
                "Extract 3 to 6 core technical concepts and prerequisite edges from the study material. "
                "Return ONLY JSON: "
                '{"concepts": [{"name": "...", "description": "...", "difficulty": "beginner|intermediate|advanced"}], '
                '"edges": [{"from_name": "Prerequisite", "to_name": "Dependent"}]}'
            ),
        },
        {"role": "user", "content": f"Source Title: {source_title}\n\nContent:\n{snippet}"},
    ]

    try:
        extracted = await llm.generate_json(messages, schema=ExtractedGraph, task="json", temperature=0.1)
        if not extracted.concepts:
            extracted = _heuristic_extract(full_text, source_title)
    except (LLMClientError, Exception):
        extracted = _heuristic_extract(full_text, source_title)

    topic: Topic | None = None
    if topic_id is not None:
        topic = await db.scalar(select(Topic).where(Topic.id == topic_id, Topic.user_id == user_id))
    if topic is None:
        topic = await db.scalar(
            select(Topic).where(Topic.user_id == user_id, Topic.title == source_title)
        )
    if topic is None:
        topic = Topic(user_id=user_id, title=source_title[:180], mode="free")
        db.add(topic)
        await db.flush()

    existing_concepts = (
        await db.scalars(select(Concept).where(Concept.topic_id == topic.id))
    ).all()
    by_lower = {c.name.lower(): c for c in existing_concepts}
    next_order = len(existing_concepts)
    created_names: list[str] = []

    for item in extracted.concepts[:6]:
        key = item.name.strip().lower()
        if not key:
            continue
        if key in by_lower:
            concept = by_lower[key]
        else:
            concept = Concept(
                topic_id=topic.id,
                source_id=source_id,
                name=item.name.strip()[:190],
                description=item.description.strip() or f"Extracted from {source_title}",
                difficulty=item.difficulty if item.difficulty in {"beginner", "intermediate", "advanced"} else "intermediate",
                order_index=next_order,
                reference_notes=full_text[:600],
            )
            db.add(concept)
            await db.flush()
            db.add(Mastery(user_id=user_id, concept_id=concept.id, p_l=DEFAULT_P_L0, attempts=0))
            db.add(
                MasteryHistory(
                    user_id=user_id,
                    concept_id=concept.id,
                    p_l=DEFAULT_P_L0,
                    source_event="source_extract",
                )
            )
            by_lower[key] = concept
            next_order += 1
            created_names.append(concept.name)

    for edge in extracted.edges:
        src = by_lower.get(edge.from_name.strip().lower())
        dst = by_lower.get(edge.to_name.strip().lower())
        if src and dst and src.id != dst.id:
            dup = await db.scalar(
                select(ConceptEdge).where(
                    ConceptEdge.from_concept_id == src.id,
                    ConceptEdge.to_concept_id == dst.id,
                    ConceptEdge.relation == "prerequisite",
                )
            )
            if dup is None:
                db.add(
                    ConceptEdge(
                        topic_id=topic.id,
                        from_concept_id=src.id,
                        to_concept_id=dst.id,
                        relation="prerequisite",
                        source_id=source_id,
                    )
                )

    await db.flush()
    return topic.id, created_names or [c.name for c in extracted.concepts[:6]]
