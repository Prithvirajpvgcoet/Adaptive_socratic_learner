"""Module 6 Gap Analysis: Misconception Diagnoser, root-cause ancestor walk, calibration."""

from __future__ import annotations

import networkx as nx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.bkt import DEFAULT_P_L0, MASTERY_GATE
from core.graph import load_topic_graph, topological_order
from core.llm_client import LLMClient, LLMClientError
from db.models import Answer, Concept, Mastery, MisconceptionEvent, Question, Topic
from schemas.m6 import CalibrationPointOut, GapItemOut, GapReportOut, MisconceptionDiagnosis


def classify_calibration(self_confidence: int | None, p_l: float) -> str:
    """Flag overconfidence (high confidence + low P(L)) or underconfidence."""
    if self_confidence is None:
        return "unrated"
    if self_confidence >= 4 and p_l < 0.50:
        return "overconfident"
    if self_confidence <= 2 and p_l >= 0.75:
        return "underconfident"
    return "calibrated"


def find_root_cause_prerequisite(
    g: nx.DiGraph,
    mastery_map: dict[int, float],
    concept_id: int,
    gate: float = MASTERY_GATE,
) -> tuple[int | None, str | None]:
    """Walk prerequisite ancestors and return the lowest-mastery ancestor below gate."""
    if concept_id not in g:
        return None, None
    ancestors = nx.ancestors(g, concept_id)
    if not ancestors:
        return None, None

    topo_rank = {nid: idx for idx, nid in enumerate(topological_order(g))}
    weak_ancestors = [
        (mastery_map.get(aid, DEFAULT_P_L0), topo_rank.get(aid, 999), aid)
        for aid in ancestors
        if mastery_map.get(aid, DEFAULT_P_L0) < gate
    ]
    if not weak_ancestors:
        return None, None

    weak_ancestors.sort(key=lambda item: (item[0], item[1]))
    root_id = weak_ancestors[0][2]
    return root_id, g.nodes[root_id].get("name")


async def diagnose_misconception(
    llm: LLMClient,
    *,
    concept: Concept,
    question_text: str,
    learner_response: str,
    key_points_missed: list[str],
) -> MisconceptionDiagnosis:
    """Pick the most likely misconception from concept.misconceptions + write 1-line reason."""
    candidates = list(concept.misconceptions or []) or [
        f"Incomplete mental model of {concept.name} invariants",
        f"Confusing {concept.name} boundary or complexity cases",
    ]

    # Optional pplx-decider classification when enabled on OpenRouter
    chosen_label = candidates[0]
    if llm.settings.provider == "openrouter" and "pplx-decider" in llm.resolve_model("grade"):
        try:
            probs = await llm.decide_rubric(
                f"Concept: {concept.name}\nQuestion: {question_text}\nWrong answer: {learner_response}",
                candidates,
            )
            if probs:
                chosen_label = max(probs.items(), key=lambda kv: kv[1])[0]
        except LLMClientError:
            pass

    messages = [
        {
            "role": "system",
            "content": (
                "You are a Misconception Diagnoser. Given a wrong answer and candidate misconceptions, "
                "pick the best matching label and write a 1-sentence explanation. "
                'Return ONLY JSON: {"label": "...", "explanation": "..."}'
            ),
        },
        {
            "role": "user",
            "content": (
                f"Concept: {concept.name}\n"
                f"Candidates: {candidates}\n"
                f"Question: {question_text}\n"
                f"Learner Answer: {learner_response}\n"
                f"Missed Key Points: {key_points_missed}"
            ),
        },
    ]
    diag_task = (
        "json"
        if llm.settings.provider == "openrouter" and "pplx-decider" in llm.resolve_model("grade")
        else "grade"
    )
    try:
        return await llm.generate_json(messages, schema=MisconceptionDiagnosis, task=diag_task, temperature=0.1)
    except (LLMClientError, Exception):
        missed = key_points_missed[0] if key_points_missed else f"core rule of {concept.name}"
        return MisconceptionDiagnosis(
            label=chosen_label,
            explanation=f"Answer missed '{missed}' while reasoning about {concept.name}.",
        )


async def build_gap_report(
    db: AsyncSession,
    *,
    user_id: int,
    roadmap_id: int | None = None,
) -> GapReportOut:
    """Build a complete Gap Report across weak concepts, root causes, misconceptions, and calibration."""
    topic_stmt = select(Topic).where(Topic.user_id == user_id)
    if roadmap_id is not None:
        topic_stmt = topic_stmt.where(Topic.id == roadmap_id)
    topics = list((await db.scalars(topic_stmt)).all())
    if not topics:
        return GapReportOut(roadmap_id=roadmap_id)

    topic_ids = [t.id for t in topics]
    concepts = list(
        (
            await db.scalars(
                select(Concept).where(Concept.topic_id.in_(topic_ids)).order_by(Concept.order_index.asc())
            )
        ).all()
    )
    concept_by_id = {c.id: c for c in concepts}

    mastery_rows = list((await db.scalars(select(Mastery).where(Mastery.user_id == user_id))).all())
    mastery_map = {m.concept_id: m.p_l for m in mastery_rows}
    attempts_map = {m.concept_id: m.attempts for m in mastery_rows}

    # Load Topic graphs once per topic
    graphs: dict[int, nx.DiGraph] = {}
    for tid in topic_ids:
        graphs[tid] = await load_topic_graph(db, tid)

    # Latest misconception per concept
    misc_rows = list(
        (
            await db.scalars(
                select(MisconceptionEvent)
                .where(MisconceptionEvent.user_id == user_id)
                .order_by(MisconceptionEvent.id.desc())
            )
        ).all()
    )
    latest_misc: dict[int, MisconceptionEvent] = {}
    for m in misc_rows:
        if m.concept_id not in latest_misc:
            latest_misc[m.concept_id] = m

    # Confidence calibration from rated answers
    ans_rows = (
        await db.execute(
            select(Answer, Question)
            .join(Question, Answer.question_id == Question.id)
            .where(Answer.user_id == user_id, Answer.self_confidence.is_not(None))
            .order_by(Answer.id.desc())
            .limit(40)
        )
    ).all()

    calibration_points: list[CalibrationPointOut] = []
    latest_flag_by_concept: dict[int, str] = {}
    overconfident_count = 0
    for ans, q in ans_rows:
        if q.concept_id not in concept_by_id or ans.self_confidence is None:
            continue
        p_l = mastery_map.get(q.concept_id, DEFAULT_P_L0)
        flag = classify_calibration(ans.self_confidence, p_l)
        if flag == "overconfident":
            overconfident_count += 1
        if q.concept_id not in latest_flag_by_concept:
            latest_flag_by_concept[q.concept_id] = flag
        calibration_points.append(
            CalibrationPointOut(
                concept_id=q.concept_id,
                concept_name=concept_by_id[q.concept_id].name,
                self_confidence=ans.self_confidence,
                p_l=p_l,
                flag=flag,
            )
        )

    weak_concepts: list[GapItemOut] = []
    extension_ready: list[str] = []
    for c in concepts:
        p_l = mastery_map.get(c.id, DEFAULT_P_L0)
        if p_l > 0.70:
            extension_ready.append(c.name)
        if p_l >= MASTERY_GATE:
            continue

        root_id, root_name = find_root_cause_prerequisite(graphs[c.topic_id], mastery_map, c.id)
        misc = latest_misc.get(c.id)
        if root_name:
            action = f"Review prerequisite '{root_name}' first, then re-test '{c.name}'."
        elif misc:
            action = f"Address misconception '{misc.label}' in Socratic Tutor."
        else:
            action = f"Practice '{c.name}' with 2-3 adaptive Quick Check questions."

        weak_concepts.append(
            GapItemOut(
                concept_id=c.id,
                concept_name=c.name,
                topic_id=c.topic_id,
                p_l=p_l,
                attempts=attempts_map.get(c.id, 0),
                root_cause_concept_id=root_id,
                root_cause_concept_name=root_name,
                likely_misconception=misc.label if misc else None,
                misconception_explanation=misc.explanation if misc else None,
                calibration_flag=latest_flag_by_concept.get(c.id, "calibrated"),
                recommended_action=action,
            )
        )

    weak_concepts.sort(key=lambda item: item.p_l)
    return GapReportOut(
        roadmap_id=roadmap_id,
        weak_concepts=weak_concepts,
        calibration_points=calibration_points[:20],
        overconfident_count=overconfident_count,
        extension_ready_concepts=extension_ready,
    )
