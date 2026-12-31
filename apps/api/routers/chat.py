"""Socratic Tutor chat router: session loading, LangGraph turn execution, and SSE streaming."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agents.graph import build_tutor_graph
from agents.socratic_tutor.node import build_tutor_messages
from core.bkt import DEFAULT_P_L0
from core.graph import assert_concept_unlocked
from core.llm_client import LLMClient, LLMClientError
from core.retrieval import hybrid_retrieve
from core.safety import sanitize_learner_text
from db.base import get_db
from db.models import Concept, Mastery, Message, Topic, TutorSession, User
from deps import get_current_user, get_llm_client
from schemas.m1 import CitationOut, MessageOut, TutorSessionOut, TutorTurnRequest, TutorTurnResponse

router = APIRouter(prefix="/tutor", tags=["tutor"])


async def _load_concept_and_session(
    db: AsyncSession, user_id: int, concept_id: int, mode: str = "free"
) -> tuple[Concept, TutorSession, float]:
    concept = await db.scalar(
        select(Concept)
        .join(Topic, Concept.topic_id == Topic.id)
        .where(Concept.id == concept_id, Topic.user_id == user_id)
    )
    if concept is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Concept not found.")

    try:
        await assert_concept_unlocked(db, concept.topic_id, concept.id, user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    session = await db.scalar(
        select(TutorSession)
        .where(TutorSession.user_id == user_id, TutorSession.concept_id == concept_id)
        .order_by(TutorSession.id.desc())
    )
    if session is None:
        session = TutorSession(user_id=user_id, concept_id=concept_id, mode=mode)
        db.add(session)
        await db.commit()
        await db.refresh(session)

    mastery = await db.scalar(
        select(Mastery).where(Mastery.user_id == user_id, Mastery.concept_id == concept_id)
    )
    p_l = mastery.p_l if mastery else DEFAULT_P_L0
    return concept, session, p_l


async def _load_history(db: AsyncSession, session_id: int) -> list[Message]:
    return list(
        (
            await db.scalars(
                select(Message)
                .where(Message.session_id == session_id)
                .order_by(Message.id.asc())
            )
        ).all()
    )


@router.get("/session/{concept_id}", response_model=TutorSessionOut)
async def get_session(
    concept_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TutorSessionOut:
    """Load or initialize the learner's Socratic session for a concept."""
    _, session, _ = await _load_concept_and_session(db, current_user.id, concept_id)
    msgs = await _load_history(db, session.id)
    return TutorSessionOut(
        session_id=session.id,
        concept_id=concept_id,
        probe_count=session.probe_count,
        hint_level=session.hint_level,
        messages=[
            MessageOut(
                id=m.id,
                role=m.role,
                text=m.text,
                citations=m.citations,
                created_at=m.created_at,
            )
            for m in msgs
        ],
    )


@router.post("/turn", response_model=TutorTurnResponse)
async def tutor_turn(
    payload: TutorTurnRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> TutorTurnResponse:
    """Run one Coordinator -> Specialist LangGraph turn and persist messages."""
    concept, session, p_l = await _load_concept_and_session(
        db, current_user.id, payload.concept_id, payload.mode
    )
    clean_msg = sanitize_learner_text(payload.message)
    past = await _load_history(db, session.id)
    history = [{"role": m.role, "content": m.text} for m in past]

    hits = await hybrid_retrieve(
        db,
        user_id=current_user.id,
        query=f"{concept.name} {clean_msg}",
        concept_id=concept.id,
        top_k=3,
        llm=llm,
    )
    retrieved_context = "\n\n".join(f"[{h.citation['label']}]\n{h.text}" for h in hits)
    retrieved_citations = [h.citation for h in hits]

    graph = build_tutor_graph(llm)
    try:
        result = await graph.ainvoke(
            {
                "user_message": clean_msg,
                "concept_name": concept.name,
                "concept_description": concept.description,
                "reference_notes": concept.reference_notes,
                "retrieved_context": retrieved_context,
                "retrieved_citations": retrieved_citations,
                "mastery_p_l": p_l,
                "probe_count": session.probe_count,
                "hint_level": session.hint_level,
                "history": history,
            }
        )
    except LLMClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM backend unavailable: {exc}",
        ) from exc

    citations = result.get("citations", [])
    reply_text = result.get("reply", "")
    next_probe = result.get("next_probe_count", session.probe_count)
    next_hint = result.get("next_hint_level", session.hint_level)

    db.add(Message(session_id=session.id, role="user", text=clean_msg, citations=[]))
    db.add(Message(session_id=session.id, role="assistant", text=reply_text, citations=citations))
    session.probe_count = next_probe
    session.hint_level = next_hint
    await db.commit()

    return TutorTurnResponse(
        session_id=session.id,
        intent=result.get("intent", "tutor"),
        reply=reply_text,
        citations=[CitationOut(**c) for c in citations],
        probe_count=next_probe,
        hint_level=next_hint,
        mastery_p_l=p_l,
        quiz_question=result.get("quiz_question"),
    )


@router.post("/turn/stream")
async def tutor_turn_stream(
    payload: TutorTurnRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    llm: LLMClient = Depends(get_llm_client),
) -> StreamingResponse:
    """Stream Socratic Tutor reply tokens over Server-Sent Events (SSE)."""
    concept, session, p_l = await _load_concept_and_session(
        db, current_user.id, payload.concept_id, payload.mode
    )
    clean_msg = sanitize_learner_text(payload.message)
    past = await _load_history(db, session.id)
    hits = await hybrid_retrieve(
        db,
        user_id=current_user.id,
        query=f"{concept.name} {clean_msg}",
        concept_id=concept.id,
        top_k=3,
        llm=llm,
    )
    retrieved_context = "\n\n".join(f"[{h.citation['label']}]\n{h.text}" for h in hits)
    retrieved_citations = [h.citation for h in hits]

    messages, next_probe, next_hint = build_tutor_messages(
        {
            "user_message": clean_msg,
            "concept_name": concept.name,
            "concept_description": concept.description,
            "reference_notes": concept.reference_notes,
            "retrieved_context": retrieved_context,
            "mastery_p_l": p_l,
            "probe_count": session.probe_count,
            "hint_level": session.hint_level,
            "history": [{"role": m.role, "content": m.text} for m in past],
        }
    )

    citations = retrieved_citations or (
        [{"source_type": "notes", "label": f"{concept.name} Notes", "snippet": concept.reference_notes[:160]}]
        if concept.reference_notes
        else []
    )

    async def event_stream() -> AsyncIterator[str]:
        chunks: list[str] = []
        try:
            async for delta in llm.stream_chat(messages, task="tutor"):
                chunks.append(delta)
                yield f"data: {json.dumps({'delta': delta})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"
            return

        full_reply = "".join(chunks).strip()
        if full_reply.lower().startswith("exactly right"):
            final_probe, final_hint = 0, 0
        else:
            final_probe, final_hint = next_probe, next_hint

        db.add(Message(session_id=session.id, role="user", text=clean_msg, citations=[]))
        db.add(Message(session_id=session.id, role="assistant", text=full_reply, citations=citations))
        session.probe_count = final_probe
        session.hint_level = final_hint
        await db.commit()

        yield f"data: {json.dumps({'done': True, 'citations': citations, 'probe_count': final_probe, 'hint_level': final_hint})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
