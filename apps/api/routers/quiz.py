"""Adaptive Quiz router: generate difficulty-calibrated questions and grade with BKT updates."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from agents.answer_evaluator.node import evaluate_answer
from agents.quiz_generator.node import generate_extension_question, generate_quiz_item
from core.bkt import DEFAULT_P_L0, bkt_update, difficulty_for_mastery, mastery_status_label
from core.gap_analysis import classify_calibration, diagnose_misconception
from core.graph import assert_concept_unlocked
from core.llm_client import LLMClient, LLMClientError
from core.safety import sanitize_learner_text
from core.scheduler import update_stability
from db.base import get_db
from db.models import (
    Answer,
    Concept,
    ConceptEdge,
    Mastery,
    MasteryHistory,
    MisconceptionEvent,
    Question,
    Topic,
    User,
)
from deps import get_current_user, get_llm_client
from schemas.m1 import QuizAnswerRequest, QuizAnswerResponse, QuizNextRequest, QuizQuestionOut

router = APIRouter(prefix="/quiz", tags=["quiz"])


@router.post("/next", response_model=QuizQuestionOut)
async def next_quiz(
    payload: QuizNextRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> QuizQuestionOut:
    """Generate and persist the next adaptive question based on current mastery P(L)."""
    concept = await db.scalar(
        select(Concept)
        .join(Topic, Concept.topic_id == Topic.id)
        .where(Concept.id == payload.concept_id, Topic.user_id == current_user.id)
    )
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    try:
        await assert_concept_unlocked(db, concept.topic_id, concept.id, current_user.id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    mastery = await db.scalar(
        select(Mastery).where(Mastery.user_id == current_user.id, Mastery.concept_id == concept.id)
    )
    p_l = mastery.p_l if mastery else DEFAULT_P_L0

    recent_rows = (
        await db.scalars(
            select(Question.text)
            .where(Question.concept_id == concept.id)
            .order_by(Question.id.desc())
            .limit(4)
        )
    ).all()

    q_concept_ids = [concept.id]
    q_type_stored: str | None = None
    try:
        # Cross-source / neighbor extension question when P(L) > 0.70
        neighbor: Concept | None = None
        if payload.preferred_type == "auto" and p_l > 0.70:
            edge = await db.scalar(
                select(ConceptEdge).where(
                    or_(
                        ConceptEdge.from_concept_id == concept.id,
                        ConceptEdge.to_concept_id == concept.id,
                    )
                )
            )
            if edge is not None:
                neighbor_id = (
                    edge.to_concept_id if edge.from_concept_id == concept.id else edge.from_concept_id
                )
                neighbor = await db.scalar(select(Concept).where(Concept.id == neighbor_id))

        if neighbor is not None:
            generated = await generate_extension_question(
                llm,
                concept_name=concept.name,
                neighbor_name=neighbor.name,
                reference_notes=concept.reference_notes or concept.description,
                neighbor_notes=neighbor.reference_notes or neighbor.description,
            )
            q_concept_ids = [concept.id, neighbor.id]
            q_type_stored = "extension"
        else:
            generated = await generate_quiz_item(
                llm,
                concept_name=concept.name,
                reference_notes=concept.reference_notes or concept.description,
                mastery_p_l=p_l,
                preferred_type=payload.preferred_type,
                recent_questions=list(recent_rows),
            )
            q_type_stored = generated.q_type
    except LLMClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM backend unavailable: {exc}",
        ) from exc

    q = Question(
        concept_id=concept.id,
        concept_ids=q_concept_ids,
        q_type=q_type_stored,
        difficulty=generated.difficulty,
        text=generated.question_text,
        options=generated.options,
        correct_answer=generated.correct_answer,
        rubric_key_points=generated.rubric_key_points,
    )
    db.add(q)
    await db.commit()
    await db.refresh(q)

    return QuizQuestionOut(
        question_id=q.id,
        concept_id=concept.id,
        concept_ids=q.concept_ids or [concept.id],
        q_type=q.q_type,  # type: ignore[arg-type]
        difficulty=q.difficulty,
        question_text=q.text,
        options=q.options,
        mastery_p_l=p_l,
    )


@router.post("/answer", response_model=QuizAnswerResponse)
async def submit_answer(
    payload: QuizAnswerRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> QuizAnswerResponse:
    """Evaluate a learner's quiz answer, persist feedback, and update BKT mastery + history."""
    question = await db.scalar(select(Question).where(Question.id == payload.question_id))
    if question is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")

    concept = await db.scalar(
        select(Concept)
        .join(Topic, Concept.topic_id == Topic.id)
        .where(Concept.id == question.concept_id, Topic.user_id == current_user.id)
    )
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    try:
        await assert_concept_unlocked(db, concept.topic_id, concept.id, current_user.id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    clean_answer = sanitize_learner_text(payload.learner_response)

    try:
        evaluation = await evaluate_answer(
            llm,
            concept_name=concept.name,
            question_text=question.text,
            q_type=question.q_type,
            expected_answer=question.correct_answer,
            rubric_key_points=question.rubric_key_points,
            learner_response=clean_answer,
        )
    except LLMClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM backend unavailable: {exc}",
        ) from exc

    # Q-matrix update across primary + any linked extension concepts
    target_concept_ids = list(dict.fromkeys(question.concept_ids or [concept.id]))
    prev_p_l = DEFAULT_P_L0
    new_p_l = DEFAULT_P_L0

    for cid in target_concept_ids:
        m_row = await db.scalar(
            select(Mastery).where(Mastery.user_id == current_user.id, Mastery.concept_id == cid)
        )
        if m_row is None:
            m_row = Mastery(user_id=current_user.id, concept_id=cid, p_l=DEFAULT_P_L0, attempts=0)
            db.add(m_row)
            await db.flush()
        before = m_row.p_l
        after = bkt_update(before, evaluation.is_correct)
        m_row.p_l = after
        m_row.stability_days = update_stability(m_row.stability_days, evaluation.is_correct)
        m_row.attempts += 1
        db.add(
            MasteryHistory(
                user_id=current_user.id,
                concept_id=cid,
                p_l=after,
                source_event=f"quiz:{question.q_type}",
            )
        )
        if cid == concept.id:
            prev_p_l = before
            new_p_l = after

    answer_row = Answer(
        question_id=question.id,
        user_id=current_user.id,
        input_type=question.q_type,
        learner_response=clean_answer,
        is_correct=evaluation.is_correct,
        correctness=evaluation.correctness,
        completeness=evaluation.completeness,
        feedback_text=evaluation.feedback,
        key_points_missed=evaluation.key_points_missed,
        self_confidence=payload.self_confidence,
    )
    db.add(answer_row)
    await db.flush()

    misc_label: str | None = None
    misc_explanation: str | None = None
    if not evaluation.is_correct:
        diag = await diagnose_misconception(
            llm,
            concept=concept,
            question_text=question.text,
            learner_response=clean_answer,
            key_points_missed=evaluation.key_points_missed,
        )
        misc_label = diag.label
        misc_explanation = diag.explanation
        db.add(
            MisconceptionEvent(
                user_id=current_user.id,
                answer_id=answer_row.id,
                concept_id=concept.id,
                label=diag.label,
                explanation=diag.explanation,
            )
        )

    await db.commit()
    await db.refresh(answer_row)

    return QuizAnswerResponse(
        answer_id=answer_row.id,
        question_id=question.id,
        concept_id=concept.id,
        is_correct=evaluation.is_correct,
        correctness=evaluation.correctness,
        completeness=evaluation.completeness,
        feedback=evaluation.feedback,
        key_points_missed=evaluation.key_points_missed,
        previous_p_l=prev_p_l,
        updated_p_l=new_p_l,
        status=mastery_status_label(new_p_l),
        next_difficulty=difficulty_for_mastery(new_p_l),
        misconception_label=misc_label,
        misconception_explanation=misc_explanation,
        calibration_flag=classify_calibration(payload.self_confidence, new_p_l),
    )
