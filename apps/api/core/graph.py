"""NetworkX concept-graph helpers for DAG validation, topological order, and neighbor expansion."""

from __future__ import annotations

import networkx as nx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.bkt import DEFAULT_P_L0, MASTERY_GATE
from db.models import Concept, ConceptEdge, Mastery, Topic


async def assert_concept_unlocked(
    db: AsyncSession, topic_id: int, concept_id: int, user_id: int
) -> None:
    """Raise PermissionError if topic is in guided mode and prerequisites are below gate."""
    topic = await db.scalar(select(Topic).where(Topic.id == topic_id))
    if topic is None or topic.mode != "guided":
        return

    concepts = list((await db.scalars(select(Concept).where(Concept.topic_id == topic_id))).all())
    edges = list((await db.scalars(select(ConceptEdge).where(ConceptEdge.topic_id == topic_id))).all())
    mastery_rows = (await db.scalars(select(Mastery).where(Mastery.user_id == user_id))).all()
    mastery_map = {m.concept_id: m.p_l for m in mastery_rows}
    states = compute_lock_states(concepts, edges, mastery_map, topic.mode)
    if states.get(concept_id) == "locked":
        by_id = {c.id: c.name for c in concepts}
        missing = [
            by_id[e.from_concept_id]
            for e in edges
            if e.to_concept_id == concept_id
            and mastery_map.get(e.from_concept_id, DEFAULT_P_L0) < MASTERY_GATE
            and e.from_concept_id in by_id
        ]
        raise PermissionError(
            f"Locked in Guided mode. Reach {int(MASTERY_GATE * 100)}% mastery on prerequisites first: "
            + ", ".join(missing or ["previous concept"])
        )


async def load_topic_graph(db: AsyncSession, topic_id: int) -> nx.DiGraph:
    """Load concepts and edges for a topic into a NetworkX DiGraph."""
    g = nx.DiGraph()
    concepts = (await db.scalars(select(Concept).where(Concept.topic_id == topic_id))).all()
    for c in concepts:
        g.add_node(c.id, name=c.name, difficulty=c.difficulty)

    edges = (await db.scalars(select(ConceptEdge).where(ConceptEdge.topic_id == topic_id))).all()
    for e in edges:
        if e.from_concept_id in g and e.to_concept_id in g:
            g.add_edge(e.from_concept_id, e.to_concept_id, relation=e.relation)
    return ensure_dag(g)


def ensure_dag(g: nx.DiGraph) -> nx.DiGraph:
    """Break any accidental cycles so topological_sort always succeeds."""
    while not nx.is_directed_acyclic_graph(g):
        cycle = nx.find_cycle(g, orientation="original")
        u, v, _ = cycle[-1]
        g.remove_edge(u, v)
    return g


def compute_concept_levels(g: nx.DiGraph) -> dict[int, int]:
    """Assign each node a topological layer (0 = root with no prerequisites)."""
    dag = ensure_dag(g.copy())
    levels: dict[int, int] = {}
    for node in nx.topological_sort(dag):
        preds = list(dag.predecessors(node))
        levels[node] = max((levels[p] + 1 for p in preds), default=0)
    return levels


def topological_order(g: nx.DiGraph) -> list[int]:
    """Return node IDs in prerequisite-first topological order."""
    return list(nx.topological_sort(ensure_dag(g.copy())))


def compute_lock_states(
    concepts: list[Concept],
    edges: list[ConceptEdge],
    mastery_map: dict[int, float],
    mode: str,
    gate: float = MASTERY_GATE,
) -> dict[int, str]:
    """Compute 'locked' | 'open' | 'mastered' for every concept in Free or Guided mode."""
    prereqs_of: dict[int, list[int]] = {c.id: [] for c in concepts}
    for e in edges:
        if e.relation == "prerequisite" and e.to_concept_id in prereqs_of:
            prereqs_of[e.to_concept_id].append(e.from_concept_id)

    states: dict[int, str] = {}
    for c in concepts:
        p_l = mastery_map.get(c.id, DEFAULT_P_L0)
        if p_l >= gate:
            states[c.id] = "mastered"
        elif mode == "guided":
            preds = prereqs_of.get(c.id, [])
            if all(mastery_map.get(pid, DEFAULT_P_L0) >= gate for pid in preds):
                states[c.id] = "open"
            else:
                states[c.id] = "locked"
        else:
            states[c.id] = "open"
    return states


async def get_neighbor_concept_names(db: AsyncSession, concept_id: int) -> list[str]:
    """Return names of prerequisite and dependent concepts linked to concept_id."""
    concept = await db.scalar(select(Concept).where(Concept.id == concept_id))
    if concept is None:
        return []

    g = await load_topic_graph(db, concept.topic_id)
    if concept_id not in g:
        return [concept.name]

    neighbor_ids = set(g.predecessors(concept_id)) | set(g.successors(concept_id))
    names = [concept.name]
    for nid in neighbor_ids:
        name = g.nodes[nid].get("name")
        if name:
            names.append(name)
    return names
