"""Mastery router exposing current BKT P(L) and refinement history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.bkt import DEFAULT_P_L0, difficulty_for_mastery, mastery_status_label
from core.gap_analysis import build_gap_report
from db.base import get_db
from db.models import Concept, Mastery, MasteryHistory, Topic, User
from deps import get_current_user
from schemas.m1 import MasteryOut, MasteryPointOut
from schemas.m6 import GapReportOut

router = APIRouter(prefix="/mastery", tags=["mastery"])
gaps_router = APIRouter(tags=["gaps"])


async def _get_owned_concept(db: AsyncSession, concept_id: int, user_id: int) -> Concept:
    concept = await db.scalar(
        select(Concept)
        .join(Topic, Concept.topic_id == Topic.id)
        .where(Concept.id == concept_id, Topic.user_id == user_id)
    )
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")
    return concept


@router.get("/{concept_id}", response_model=MasteryOut)
async def get_mastery(
    concept_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MasteryOut:
    """Return current BKT mastery P(L), recommended difficulty, and full history."""
    concept = await _get_owned_concept(db, concept_id, current_user.id)
    mastery = await db.scalar(
        select(Mastery).where(Mastery.user_id == current_user.id, Mastery.concept_id == concept_id)
    )
    p_l = mastery.p_l if mastery else DEFAULT_P_L0
    attempts = mastery.attempts if mastery else 0

    history_rows = (
        await db.scalars(
            select(MasteryHistory)
            .where(MasteryHistory.user_id == current_user.id, MasteryHistory.concept_id == concept_id)
            .order_by(MasteryHistory.id.asc())
        )
    ).all()

    return MasteryOut(
        concept_id=concept.id,
        concept_name=concept.name,
        p_l=p_l,
        attempts=attempts,
        status=mastery_status_label(p_l),
        recommended_difficulty=difficulty_for_mastery(p_l),
        history=[
            MasteryPointOut(p_l=h.p_l, source_event=h.source_event, created_at=h.created_at)
            for h in history_rows
        ],
    )


@router.get("/history/{concept_id}", response_model=list[MasteryPointOut])
async def get_mastery_history(
    concept_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MasteryPointOut]:
    """Return append-only mastery_history entries for refinement trend charts."""
    await _get_owned_concept(db, concept_id, current_user.id)
    rows = (
        await db.scalars(
            select(MasteryHistory)
            .where(MasteryHistory.user_id == current_user.id, MasteryHistory.concept_id == concept_id)
            .order_by(MasteryHistory.id.asc())
        )
    ).all()
    return [MasteryPointOut(p_l=h.p_l, source_event=h.source_event, created_at=h.created_at) for h in rows]


@gaps_router.get("/gaps", response_model=GapReportOut)
async def get_gap_report(
    roadmap_id: int | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GapReportOut:
    """Return Module 6 Gap Report: weak concepts, root-cause prerequisites, misconceptions, calibration."""
    return await build_gap_report(db, user_id=current_user.id, roadmap_id=roadmap_id)
