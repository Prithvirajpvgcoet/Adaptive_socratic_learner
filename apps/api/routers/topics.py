"""Topics and concepts router for M1 curriculum selection."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.bkt import DEFAULT_P_L0, mastery_status_label
from core.graph import compute_lock_states
from db.base import get_db
from db.models import ConceptEdge, Mastery, Topic, User
from db.seed import ensure_starter_topic
from deps import get_current_user
from schemas.m1 import ConceptOut, TopicOut

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get("", response_model=list[TopicOut])
async def list_topics(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[TopicOut]:
    """Return all topics and concepts for the learner with current BKT mastery and lock states."""
    await ensure_starter_topic(db, current_user.id)

    topics = (
        await db.scalars(
            select(Topic)
            .where(Topic.user_id == current_user.id)
            .options(selectinload(Topic.concepts))
        )
    ).all()

    mastery_rows = (
        await db.scalars(select(Mastery).where(Mastery.user_id == current_user.id))
    ).all()
    mastery_map = {m.concept_id: m.p_l for m in mastery_rows}

    result: list[TopicOut] = []
    for topic in topics:
        ordered = sorted(topic.concepts, key=lambda c: c.order_index)
        edges = list(
            (await db.scalars(select(ConceptEdge).where(ConceptEdge.topic_id == topic.id))).all()
        )
        lock_states = compute_lock_states(ordered, edges, mastery_map, topic.mode)
        concepts_out = []
        for c in ordered:
            p_l = mastery_map.get(c.id, DEFAULT_P_L0)
            concepts_out.append(
                ConceptOut(
                    id=c.id,
                    topic_id=c.topic_id,
                    name=c.name,
                    description=c.description,
                    difficulty=c.difficulty,
                    order_index=c.order_index,
                    level=c.level,
                    est_minutes=c.est_minutes,
                    mastery_p_l=p_l,
                    status=mastery_status_label(p_l),
                    lock_state=lock_states.get(c.id, "open"),  # type: ignore[arg-type]
                )
            )
        result.append(
            TopicOut(
                id=topic.id,
                title=topic.title,
                mode=topic.mode,
                exam_date=topic.exam_date,
                concepts=concepts_out,
            )
        )
    return result
