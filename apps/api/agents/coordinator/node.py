"""Coordinator node deciding which specialist agent handles a turn."""

from __future__ import annotations

from typing import Any

from agents._base import TutorState
from core.llm_client import LLMClient, LLMClientError


def _heuristic_intent(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ("quiz me", "test me", "give me a question", "mcq")):
        return "quiz"
    if any(k in lower for k in ("gap report", "where am i weak", "diagnose")):
        return "diagnose"
    if any(k in lower for k in ("study plan", "revision plan", "schedule")):
        return "plan"
    return "tutor"


async def coordinator_node(state: TutorState, llm: LLMClient) -> dict[str, Any]:
    """Use LLMClient.route_intent() when unambiguous, falling back to heuristics if offline."""
    if state.get("intent"):
        return {"intent": state["intent"]}
    user_msg = state.get("user_message", "")
    try:
        intent = await llm.route_intent(user_msg)
    except (LLMClientError, Exception):
        intent = _heuristic_intent(user_msg)
    return {"intent": intent}


def route_by_intent(state: TutorState) -> str:
    """Conditional edge function for LangGraph StateGraph."""
    return state.get("intent", "tutor")
