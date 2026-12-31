"""Roadmap & Concept Generator router (Module 3): create, inspect, mode-switch, and edit DAG."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agents.course_planning.node import build_and_save_roadmap, sync_topic_levels_and_order
from agents.course_planning.schema import (
    RoadmapCreateRequest,
    RoadmapEdgeOut,
    RoadmapModePatchRequest,
    RoadmapNodeOut,
    RoadmapNodePatchRequest,
    RoadmapOut,
)
from core.bkt import DEFAULT_P_L0, mastery_status_label
from core.graph import compute_lock_states
from core.llm_client import LLMClient
from db.base import get_db
from db.models import Concept, ConceptEdge, Mastery, MasteryHistory, Topic, User
from deps import get_current_user, get_llm_client

router = APIRouter(prefix="/roadmaps", tags=["roadmaps"])


async def _serialize_roadmap(db: AsyncSession, topic: Topic, user_id: int) -> RoadmapOut:
    concepts = list(
        (
            await db.scalars(
                select(Concept).where(Concept.topic_id == topic.id).order_by(Concept.order_index.asc())
            )
        ).all()
    )
    edges = list(
        (await db.scalars(select(ConceptEdge).where(ConceptEdge.topic_id == topic.id))).all()
    )
    mastery_rows = (await db.scalars(select(Mastery).where(Mastery.user_id == user_id))).all()
    mastery_map = {m.concept_id: m.p_l for m in mastery_rows}
    lock_states = compute_lock_states(concepts, edges, mastery_map, topic.mode)

    prereqs_by_to: dict[int, list[int]] = {c.id: [] for c in concepts}
    for e in edges:
        if e.relation == "prerequisite" and e.to_concept_id in prereqs_by_to:
            prereqs_by_to[e.to_concept_id].append(e.from_concept_id)

    nodes_out = []
    total_mins = 0
    for c in concepts:
        p_l = mastery_map.get(c.id, DEFAULT_P_L0)
        total_mins += c.est_minutes
        nodes_out.append(
            RoadmapNodeOut(
                id=c.id,
                name=c.name,
                description=c.description,
                difficulty=c.difficulty,
                level=c.level,
                order_index=c.order_index,
                est_minutes=c.est_minutes,
                mastery_p_l=p_l,
                status=mastery_status_label(p_l),
                lock_state=lock_states.get(c.id, "open"),  # type: ignore[arg-type]
                prerequisites=prereqs_by_to.get(c.id, []),
                misconceptions=c.misconceptions or [],
            )
        )

    edges_out = [
        RoadmapEdgeOut(
            id=e.id,
            from_concept_id=e.from_concept_id,
            to_concept_id=e.to_concept_id,
            relation=e.relation,
        )
        for e in edges
    ]

    return RoadmapOut(
        topic_id=topic.id,
        title=topic.title,
        mode=topic.mode,
        exam_date=topic.exam_date,
        total_est_minutes=total_mins,
        nodes=nodes_out,
        edges=edges_out,
    )


async def _get_owned_topic(db: AsyncSession, topic_id: int, user_id: int) -> Topic:
    topic = await db.scalar(select(Topic).where(Topic.id == topic_id, Topic.user_id == user_id))
    if topic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Roadmap topic not found.")
    return topic


@router.post("", response_model=RoadmapOut, status_code=status.HTTP_201_CREATED)
async def create_roadmap(
    payload: RoadmapCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> RoadmapOut:
    """Research a subject, build a prerequisite DAG, and store a new roadmap."""
    topic = await build_and_save_roadmap(
        db,
        llm,
        user_id=current_user.id,
        title=payload.title,
        exam_date=payload.exam_date,
        mode=payload.mode,
    )
    return await _serialize_roadmap(db, topic, current_user.id)


@router.get("/{topic_id}", response_model=RoadmapOut)
async def get_roadmap(
    topic_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoadmapOut:
    """Fetch a roadmap DAG with live BKT mastery and Free/Guided lock states."""
    topic = await _get_owned_topic(db, topic_id, current_user.id)
    return await _serialize_roadmap(db, topic, current_user.id)


@router.patch("/{topic_id}/mode", response_model=RoadmapOut)
async def update_roadmap_mode(
    topic_id: int,
    payload: RoadmapModePatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoadmapOut:
    """Switch between Free Topic and Guided Short Course modes or update exam_date."""
    topic = await _get_owned_topic(db, topic_id, current_user.id)
    topic.mode = payload.mode
    if payload.exam_date is not None:
        topic.exam_date = payload.exam_date
    await db.commit()
    await db.refresh(topic)
    return await _serialize_roadmap(db, topic, current_user.id)


@router.patch("/{topic_id}/nodes", response_model=RoadmapOut)
async def patch_roadmap_nodes(
    topic_id: int,
    payload: RoadmapNodePatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RoadmapOut:
    """Add, rename, or remove a node in the roadmap while preserving DAG order."""
    topic = await _get_owned_topic(db, topic_id, current_user.id)

    if payload.action == "add":
        if not payload.name:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Node name is required.")
        concept = Concept(
            topic_id=topic.id,
            name=payload.name.strip(),
            description=(payload.description or f"Custom node for {payload.name.strip()}").strip(),
            difficulty=payload.difficulty,
            est_minutes=payload.est_minutes,
            reference_notes=payload.description or payload.name.strip(),
        )
        db.add(concept)
        await db.flush()
        db.add(Mastery(user_id=current_user.id, concept_id=concept.id, p_l=DEFAULT_P_L0, attempts=0))
        db.add(
            MasteryHistory(
                user_id=current_user.id,
                concept_id=concept.id,
                p_l=DEFAULT_P_L0,
                source_event="manual_add",
            )
        )
        for pid in payload.prerequisite_ids:
            prereq = await db.scalar(
                select(Concept).where(Concept.id == pid, Concept.topic_id == topic.id)
            )
            if prereq and prereq.id != concept.id:
                db.add(
                    ConceptEdge(
                        topic_id=topic.id,
                        from_concept_id=prereq.id,
                        to_concept_id=concept.id,
                        relation="prerequisite",
                    )
                )

    elif payload.action == "rename":
        if payload.concept_id is None or not payload.name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="concept_id and name are required for rename.",
            )
        concept = await db.scalar(
            select(Concept).where(Concept.id == payload.concept_id, Concept.topic_id == topic.id)
        )
        if concept is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")
        concept.name = payload.name.strip()
        if payload.description is not None:
            concept.description = payload.description.strip()

    elif payload.action == "remove":
        if payload.concept_id is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="concept_id is required.")
        concept = await db.scalar(
            select(Concept).where(Concept.id == payload.concept_id, Concept.topic_id == topic.id)
        )
        if concept is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Node not found.")
        await db.delete(concept)

    await db.flush()
    await sync_topic_levels_and_order(db, topic.id)
    await db.commit()
    return await _serialize_roadmap(db, topic, current_user.id)
