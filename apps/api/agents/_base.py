"""Shared LangGraph state and prompt loading helpers for M1 specialist agents."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal, TypedDict

AGENTS_DIR = Path(__file__).resolve().parent


class TutorState(TypedDict, total=False):
    """State passed through the LangGraph Coordinator -> Specialist graph."""

    intent: Literal["tutor", "quiz", "diagnose", "plan"]
    user_message: str
    concept_name: str
    concept_description: str
    reference_notes: str
    retrieved_context: str
    retrieved_citations: list[dict[str, Any]]
    mastery_p_l: float
    probe_count: int
    hint_level: int
    history: list[dict[str, str]]
    # Outputs
    reply: str
    citations: list[dict[str, Any]]
    next_probe_count: int
    next_hint_level: int
    quiz_question: dict[str, Any]


def load_prompt(agent_folder: str) -> str:
    """Read prompt.md for a given agent subfolder."""
    path = AGENTS_DIR / agent_folder / "prompt.md"
    return path.read_text(encoding="utf-8").strip()
