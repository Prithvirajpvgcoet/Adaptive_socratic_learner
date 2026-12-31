"""Multimodal Assessment & OCR router (Module 5): test-sheet PDF, upload, review, grade."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agents.answer_evaluator.node import evaluate_answer
from core.bkt import DEFAULT_P_L0, bkt_update, mastery_status_label
from core.llm_client import LLMClient, LLMClientError
from core.safety import sanitize_learner_text
from core.scheduler import update_stability
from db.base import get_db
from db.models import Assessment, Concept, Mastery, MasteryHistory, Question, Topic, User
from deps import get_current_user, get_llm_client
from ocr.ocr_engine import extract_handwritten_text
from ocr.preprocess import preprocess_handwriting_image
from ocr.segmenter import segment_answers_by_question
from ocr.test_sheet import generate_printable_test_pdf
from schemas.m5 import AssessmentOut, ConfirmTextRequest, TestSheetRequest

router = APIRouter(prefix="/assessments", tags=["assessments"])

_UPLOAD_DIR = Path(__file__).resolve().parents[3] / "data" / "uploads" / "assessments"
_ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}


async def _get_owned_concept(db: AsyncSession, concept_id: int, user_id: int) -> Concept:
    concept = await db.scalar(
        select(Concept)
        .join(Topic, Concept.topic_id == Topic.id)
        .where(Concept.id == concept_id, Topic.user_id == user_id)
    )
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")
    return concept


def _serialize_assessment(a: Assessment) -> AssessmentOut:
    return AssessmentOut(
        id=a.id,
        concept_id=a.concept_id,
        question_text=a.question_text,
        raw_text=a.raw_text,
        confirmed_text=a.confirmed_text,
        ocr_confidence=a.ocr_confidence,
        low_confidence_tokens=a.low_confidence_tokens,
        segmented_answers=a.segmented_answers,
        status=a.status,
        grading_result=a.grading_result,
        created_at=a.created_at,
    )


@router.post("/test-sheet")
async def create_test_sheet(
    payload: TestSheetRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generate a printable A4 handwritten practice sheet PDF for a concept."""
    concept = await _get_owned_concept(db, payload.concept_id, current_user.id)
    existing_qs = list(
        (
            await db.scalars(
                select(Question.text)
                .where(Question.concept_id == concept.id)
                .order_by(Question.id.desc())
                .limit(payload.num_questions)
            )
        ).all()
    )
    prompts = existing_qs or [
        f"Define {concept.name} and explain its core invariant.",
        f"Walk through an example of {concept.name} and its time complexity.",
        f"Describe one edge case or common pitfall when using {concept.name}.",
    ]
    pdf_bytes = generate_printable_test_pdf(concept.name, prompts[: payload.num_questions])
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="test_sheet_{concept.id}.pdf"'},
    )


@router.post("/upload", response_model=AssessmentOut, status_code=status.HTTP_201_CREATED)
async def upload_handwritten_assessment(
    file: UploadFile = File(...),
    concept_id: int = Form(...),
    question_text: str = Form(""),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> AssessmentOut:
    """Upload handwritten answer photo -> OpenCV cleanup -> OCR -> segment for learner review."""
    concept = await _get_owned_concept(db, concept_id, current_user.id)
    ext = Path(file.filename or "page.png").suffix.lower()
    if ext not in _ALLOWED_EXT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Upload PNG, JPG, or WEBP.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image must be <= 10 MB.")

    try:
        cleaned_png, _meta = preprocess_handwriting_image(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    _UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved_path = _UPLOAD_DIR / f"{uuid.uuid4().hex}.png"
    saved_path.write_bytes(cleaned_png)

    ocr_res = await extract_handwritten_text(cleaned_png, llm)
    segments = segment_answers_by_question(ocr_res.raw_text)
    prompt_text = question_text.strip() or f"Explain {concept.name} and its core properties."

    assessment = Assessment(
        user_id=current_user.id,
        concept_id=concept.id,
        image_path=str(saved_path),
        question_text=prompt_text,
        raw_text=ocr_res.raw_text,
        ocr_confidence=ocr_res.confidence,
        low_confidence_tokens=ocr_res.low_confidence_tokens,
        segmented_answers=segments,
        status="pending_review",
    )
    db.add(assessment)
    await db.commit()
    await db.refresh(assessment)
    return _serialize_assessment(assessment)


@router.post("/{assessment_id}/confirm-text", response_model=AssessmentOut)
async def confirm_and_grade_assessment(
    assessment_id: int,
    payload: ConfirmTextRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> AssessmentOut:
    """Confirm/correct extracted OCR text, grade with M1 rubric, and update BKT mastery."""
    assessment = await db.scalar(
        select(Assessment).where(Assessment.id == assessment_id, Assessment.user_id == current_user.id)
    )
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")

    concept = await _get_owned_concept(db, assessment.concept_id, current_user.id)
    confirmed = sanitize_learner_text(payload.confirmed_text, max_length=8000)

    try:
        evaluation = await evaluate_answer(
            llm,
            concept_name=concept.name,
            question_text=assessment.question_text,
            q_type="typed",
            expected_answer=concept.reference_notes or concept.description,
            rubric_key_points=[concept.description] if concept.description else [],
            learner_response=confirmed,
        )
    except LLMClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM backend unavailable: {exc}",
        ) from exc

    mastery = await db.scalar(
        select(Mastery).where(Mastery.user_id == current_user.id, Mastery.concept_id == concept.id)
    )
    if mastery is None:
        mastery = Mastery(user_id=current_user.id, concept_id=concept.id, p_l=DEFAULT_P_L0, attempts=0)
        db.add(mastery)
        await db.flush()

    prev_p_l = mastery.p_l
    new_p_l = bkt_update(prev_p_l, evaluation.is_correct)
    mastery.p_l = new_p_l
    mastery.stability_days = update_stability(mastery.stability_days, evaluation.is_correct)
    mastery.attempts += 1

    db.add(
        MasteryHistory(
            user_id=current_user.id,
            concept_id=concept.id,
            p_l=new_p_l,
            source_event="quiz:ocr",
        )
    )

    assessment.confirmed_text = confirmed
    assessment.segmented_answers = segment_answers_by_question(confirmed)
    assessment.status = "graded"
    assessment.grading_result = {
        "is_correct": evaluation.is_correct,
        "correctness": evaluation.correctness,
        "completeness": evaluation.completeness,
        "feedback": evaluation.feedback,
        "key_points_missed": evaluation.key_points_missed,
        "previous_p_l": prev_p_l,
        "updated_p_l": new_p_l,
        "status": mastery_status_label(new_p_l),
        "self_confidence": payload.self_confidence,
    }
    await db.commit()
    await db.refresh(assessment)
    return _serialize_assessment(assessment)


@router.get("", response_model=list[AssessmentOut])
async def list_assessments(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[AssessmentOut]:
    """List past handwritten OCR assessments for the learner."""
    rows = (
        await db.scalars(
            select(Assessment)
            .where(Assessment.user_id == current_user.id)
            .order_by(Assessment.id.desc())
        )
    ).all()
    return [_serialize_assessment(r) for r in rows]
