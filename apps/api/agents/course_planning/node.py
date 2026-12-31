"""Roadmap & Concept DAG Generator node (Module 3)."""

from __future__ import annotations

from datetime import date

import networkx as nx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agents._base import load_prompt
from agents.course_planning.research import research_topic
from agents.course_planning.schema import RoadmapConceptSpec, RoadmapPlanSpec
from core.bkt import DEFAULT_P_L0
from core.graph import compute_concept_levels, ensure_dag, load_topic_graph, topological_order
from core.llm_client import LLMClient, LLMClientError
from db.models import Concept, ConceptEdge, Mastery, MasteryHistory, Topic


def _fallback_roadmap_spec(title: str, existing_names: list[str]) -> RoadmapPlanSpec:
    """Deterministic fallback curriculum if the LLM backend is unavailable."""
    base_steps = [
        RoadmapConceptSpec(
            name=f"{title} Foundations",
            description=f"Core definitions, notation, and motivation behind {title}.",
            prerequisites=[],
            difficulty="beginner",
            est_minutes=30,
            common_misconceptions=[f"Memorizing {title} definitions without understanding constraints"],
        ),
        RoadmapConceptSpec(
            name=f"{title} Core Mechanisms",
            description=f"Primary structures, rules, and operations used in {title}.",
            prerequisites=[f"{title} Foundations"],
            difficulty="intermediate",
            est_minutes=45,
            common_misconceptions=["Confusing time/space trade-offs in core operations"],
        ),
        RoadmapConceptSpec(
            name=f"{title} Edge Cases & Analysis",
            description=f"Analyzing failure modes, invariants, and complexity in {title}.",
            prerequisites=[f"{title} Core Mechanisms"],
            difficulty="intermediate",
            est_minutes=40,
            common_misconceptions=["Overlooking boundary conditions and worst-case inputs"],
        ),
        RoadmapConceptSpec(
            name=f"{title} Applied Problem Solving",
            description=f"Synthesizing {title} concepts on real exam and system design problems.",
            prerequisites=[f"{title} Edge Cases & Analysis"],
            difficulty="advanced",
            est_minutes=50,
            common_misconceptions=["Choosing an optimal-looking approach that violates invariants"],
        ),
    ]
    seen = {c.name.lower() for c in base_steps}
    for extra in existing_names[:5]:
        if extra.lower() not in seen:
            base_steps.append(
                RoadmapConceptSpec(
                    name=extra,
                    description=f"Concept imported from learner notes for {title}.",
                    prerequisites=[f"{title} Foundations"],
                    difficulty="intermediate",
                    est_minutes=30,
                )
            )
            seen.add(extra.lower())
    return RoadmapPlanSpec(concepts=base_steps)


def _validate_and_order_specs(specs: list[RoadmapConceptSpec]) -> tuple[list[RoadmapConceptSpec], list[tuple[str, str]]]:
    """Build a NetworkX DiGraph over concept names, enforce DAG, and return topo order."""
    capped = specs[:25]
    by_lower: dict[str, RoadmapConceptSpec] = {}
    for c in capped:
        key = c.name.strip().lower()
        if key and key not in by_lower:
            by_lower[key] = c

    g = nx.DiGraph()
    for key, spec in by_lower.items():
        g.add_node(key, spec=spec)

    for key, spec in by_lower.items():
        for prereq in spec.prerequisites:
            pkey = prereq.strip().lower()
            if pkey in by_lower and pkey != key:
                g.add_edge(pkey, key)

    dag = ensure_dag(g)
    ordered_keys = list(nx.topological_sort(dag))
    ordered_specs = [by_lower[k] for k in ordered_keys]
    edges = [(by_lower[u].name.strip(), by_lower[v].name.strip()) for u, v in dag.edges()]
    return ordered_specs, edges


async def sync_topic_levels_and_order(db: AsyncSession, topic_id: int) -> None:
    """Recompute topological order_index and level for every concept in a topic."""
    g = await load_topic_graph(db, topic_id)
    levels = compute_concept_levels(g)
    order = topological_order(g)
    order_pos = {cid: idx for idx, cid in enumerate(order)}

    concepts = (await db.scalars(select(Concept).where(Concept.topic_id == topic_id))).all()
    for c in concepts:
        c.level = levels.get(c.id, 0)
        c.order_index = order_pos.get(c.id, c.order_index)
    await db.flush()


async def build_and_save_roadmap(
    db: AsyncSession,
    llm: LLMClient,
    *,
    user_id: int,
    title: str,
    exam_date: date | None,
    mode: str,
) -> Topic:
    """Research a subject, structure a prerequisite DAG, merge existing source concepts, and save."""
    existing_source_concepts = (
        await db.scalars(
            select(Concept)
            .join(Topic, Concept.topic_id == Topic.id)
            .where(Topic.user_id == user_id, Concept.source_id.is_not(None))
        )
    ).all()
    existing_names = [c.name for c in existing_source_concepts]

    research_notes = await research_topic(title)
    deadline_hint = f"Exam date: {exam_date.isoformat()}" if exam_date else "No fixed exam date"
    merge_hint = (
        f"Concepts already extracted from learner sources to incorporate if relevant: {existing_names}"
        if existing_names
        else "No prior learner-extracted concepts."
    )

    messages = [
        {"role": "system", "content": load_prompt("course_planning")},
        {
            "role": "user",
            "content": (
                f"Target Topic: {title}\n"
                f"{deadline_hint}\n"
                f"{merge_hint}\n\n"
                f"Research Context:\n{research_notes or 'Use standard university CS/engineering syllabus.'}"
            ),
        },
    ]

    try:
        plan = await llm.generate_json(messages, schema=RoadmapPlanSpec, task="json", temperature=0.2)
        if len(plan.concepts) < 2:
            plan = _fallback_roadmap_spec(title, existing_names)
    except (LLMClientError, Exception):
        plan = _fallback_roadmap_spec(title, existing_names)

    ordered_specs, name_edges = _validate_and_order_specs(plan.concepts)

    topic = Topic(user_id=user_id, title=title.strip(), mode=mode, exam_date=exam_date)
    db.add(topic)
    await db.flush()

    created_by_lower: dict[str, Concept] = {}
    for idx, spec in enumerate(ordered_specs):
        notes_snippet = research_notes[:500] if research_notes else spec.description
        concept = Concept(
            topic_id=topic.id,
            name=spec.name.strip()[:190],
            description=spec.description.strip() or f"Study unit for {spec.name.strip()}",
            difficulty=spec.difficulty,
            order_index=idx,
            level=0,
            est_minutes=spec.est_minutes,
            misconceptions=spec.common_misconceptions[:4],
            reference_notes=f"{spec.name}: {spec.description}\n\n{notes_snippet}",
        )
        db.add(concept)
        await db.flush()
        created_by_lower[concept.name.lower()] = concept

        db.add(Mastery(user_id=user_id, concept_id=concept.id, p_l=DEFAULT_P_L0, attempts=0))
        db.add(
            MasteryHistory(
                user_id=user_id,
                concept_id=concept.id,
                p_l=DEFAULT_P_L0,
                source_event="roadmap_init",
            )
        )

    for u_name, v_name in name_edges:
        u = created_by_lower.get(u_name.lower())
        v = created_by_lower.get(v_name.lower())
        if u and v and u.id != v.id:
            db.add(
                ConceptEdge(
                    topic_id=topic.id,
                    from_concept_id=u.id,
                    to_concept_id=v.id,
                    relation="prerequisite",
                )
            )

    await db.flush()
    await sync_topic_levels_and_order(db, topic.id)
    await db.commit()
    await db.refresh(topic)
    return topic
