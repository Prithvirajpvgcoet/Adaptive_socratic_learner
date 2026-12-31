"""Starter curriculum seed helper (Data Structures -> BST, matching Slide 20)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.bkt import DEFAULT_P_L0
from db.models import Concept, ConceptEdge, Mastery, MasteryHistory, Topic

DEFAULT_DSA_CONCEPTS = [
    {
        "name": "Arrays",
        "description": "Contiguous fixed-size memory blocks supporting O(1) index access.",
        "difficulty": "beginner",
        "order_index": 0,
        "initial_p_l": 0.92,
        "reference_notes": (
            "DSA Notes, p.4: Arrays store elements in contiguous memory locations. "
            "Random access by index is O(1), while inserting or deleting in the middle costs O(n) shifts."
        ),
    },
    {
        "name": "Linked Lists",
        "description": "Pointer-linked nodes enabling O(1) insertion/deletion given a node reference.",
        "difficulty": "beginner",
        "order_index": 1,
        "initial_p_l": 0.84,
        "reference_notes": (
            "DSA Notes, p.8: A singly linked list stores value + next pointer per node. "
            "Lookup is O(n) sequential traversal; inserting at the head is O(1)."
        ),
    },
    {
        "name": "Binary Search Trees",
        "description": "Ordered binary trees where left < node < right for every subtree.",
        "difficulty": "intermediate",
        "order_index": 2,
        "initial_p_l": 0.45,
        "reference_notes": (
            "DSA Notes, p.12: In a Binary Search Tree (BST), all keys in the left subtree are "
            "strictly smaller than the node's key, and all keys in the right subtree are larger. "
            "The minimum value sits at the leftmost node; balanced search/insert runs in O(log n), "
            "degrading to O(n) on skewed trees."
        ),
    },
    {
        "name": "AVL Trees",
        "description": "Self-balancing BST maintaining height difference |h_L - h_R| <= 1 via rotations.",
        "difficulty": "advanced",
        "order_index": 3,
        "initial_p_l": DEFAULT_P_L0,
        "reference_notes": (
            "DSA Notes, p.19: AVL Trees enforce balance factor in {-1, 0, +1} at every node "
            "using LL, RR, LR, and RL rotations so lookup, insert, and delete remain O(log n)."
        ),
    },
]


async def ensure_starter_topic(db: AsyncSession, user_id: int) -> Topic:
    """Create the default Data Structures topic and concepts for a user if absent."""
    existing = await db.scalar(select(Topic).where(Topic.user_id == user_id))
    if existing is not None:
        return existing

    topic = Topic(user_id=user_id, title="Data Structures", mode="free")
    db.add(topic)
    await db.flush()

    created_concepts: list[Concept] = []
    for idx, spec in enumerate(DEFAULT_DSA_CONCEPTS):
        concept = Concept(
            topic_id=topic.id,
            name=spec["name"],
            description=spec["description"],
            difficulty=spec["difficulty"],
            order_index=spec["order_index"],
            level=idx,
            est_minutes=35,
            misconceptions=[
                f"Confusing {spec['name']} time complexity in best vs worst case"
            ],
            reference_notes=spec["reference_notes"],
        )
        db.add(concept)
        await db.flush()
        created_concepts.append(concept)

        p_l = float(spec["initial_p_l"])
        db.add(Mastery(user_id=user_id, concept_id=concept.id, p_l=p_l, attempts=0))
        db.add(
            MasteryHistory(
                user_id=user_id,
                concept_id=concept.id,
                p_l=p_l,
                source_event="initial_seed",
            )
        )

    for i in range(len(created_concepts) - 1):
        db.add(
            ConceptEdge(
                topic_id=topic.id,
                from_concept_id=created_concepts[i].id,
                to_concept_id=created_concepts[i + 1].id,
                relation="prerequisite",
            )
        )

    await db.commit()
    await db.refresh(topic)
    return topic
