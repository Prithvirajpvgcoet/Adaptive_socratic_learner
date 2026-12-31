"""Socratic Tutor LangGraph node with 3-probe chaining and 3-level hint ladder."""

from __future__ import annotations

from typing import Any

from agents._base import TutorState, load_prompt
from agents.socratic_tutor.schema import TutorTurnOutput
from core.llm_client import LLMClient

MAX_PROBES = 3
MAX_HINT_LEVEL = 3


def compute_next_ladder_state(
    user_message: str,
    probe_count: int,
    hint_level: int,
    *,
    answered_satisfactorily: bool = False,
) -> tuple[int, int]:
    """Advance probe_count (up to 3) and hint_level (0..3) deterministically."""
    lower = user_message.lower()
    asked_for_hint = any(
        phrase in lower for phrase in ("hint", "don't know", "dont know", "stuck", "help me", "not sure")
    )

    if answered_satisfactorily:
        return 0, 0
    if asked_for_hint or probe_count >= MAX_PROBES:
        return min(probe_count + 1, MAX_PROBES), min(hint_level + 1, MAX_HINT_LEVEL)
    return probe_count + 1, hint_level


def _build_ladder_instruction(probe_count: int, hint_level: int) -> str:
    if hint_level == 1:
        return "Policy step: HINT LEVEL 1 (Nudge). Give a small clue and ask the learner to retry."
    if hint_level == 2:
        return "Policy step: HINT LEVEL 2 (Bigger Hint). Give a concrete example/partial step and ask them to finish."
    if hint_level >= 3:
        return "Policy step: HINT LEVEL 3 (Short Explanation). Give a brief 2-3 sentence explanation and ask a check question."
    return f"Policy step: PROBE {probe_count}/{MAX_PROBES}. Ask a Socratic follow-up question; do not give the full answer."


def build_tutor_messages(state: TutorState) -> tuple[list[dict[str, str]], int, int]:
    """Assemble prompt messages and next (probe_count, hint_level) for chat or streaming."""
    concept = state.get("concept_name", "the topic")
    notes = state.get("retrieved_context") or state.get("reference_notes", "") or state.get("concept_description", "")
    mastery = state.get("mastery_p_l", 0.20)
    probe = state.get("probe_count", 0)
    hint = state.get("hint_level", 0)
    user_msg = state.get("user_message", "")

    next_probe, next_hint = compute_next_ladder_state(user_msg, probe, hint)
    ladder_note = _build_ladder_instruction(next_probe, next_hint)

    system_prompt = (
        f"{load_prompt('socratic_tutor')}\n\n"
        f"Concept: {concept}\n"
        f"Current Learner Mastery P(L): {mastery:.2f}\n"
        f"{ladder_note}\n"
        f"Reference Notes:\n{notes}"
    )

    messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    for item in state.get("history", [])[-8:]:
        messages.append({"role": item["role"], "content": item["content"]})
    messages.append({"role": "user", "content": user_msg})
    return messages, next_probe, next_hint


async def socratic_tutor_node(state: TutorState, llm: LLMClient) -> dict[str, Any]:
    """Run one Socratic Tutor turn and attach grounded reference citations."""
    messages, next_probe, next_hint = build_tutor_messages(state)
    concept = state.get("concept_name", "Concept")
    notes = state.get("reference_notes", "")

    # Request concise structured or plain response; plain chat keeps tone natural
    res = await llm.chat(messages, task="tutor", temperature=0.35, max_tokens=360)
    reply_text = res["content"].strip()

    # Reset probe/hint ladder if the reply explicitly confirms mastery of the sub-point
    if reply_text.lower().startswith("exactly right") or "well reasoned" in reply_text.lower():
        next_probe, next_hint = 0, 0

    citations = list(state.get("retrieved_citations") or [])
    if not citations and notes:
        citations.append(
            {
                "source_type": "notes",
                "label": f"{concept} Notes",
                "snippet": notes[:160],
            }
        )

    return {
        "reply": reply_text,
        "citations": citations,
        "next_probe_count": next_probe,
        "next_hint_level": next_hint,
        "model": res.get("model", ""),
    }
