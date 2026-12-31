"""Compiled LangGraph Coordinator -> Specialist StateGraph (Appendix C, Module 9 complete)."""

from __future__ import annotations

from functools import partial
from typing import Any

from langgraph.graph import END, StateGraph

from agents._base import TutorState
from agents.coordinator.node import coordinator_node, route_by_intent
from agents.quiz_generator.node import quiz_generator_node
from agents.socratic_tutor.node import socratic_tutor_node
from core.bkt import MASTERY_GATE
from core.llm_client import LLMClient


async def _diagnose_node(state: TutorState) -> dict[str, Any]:
    concept = state.get("concept_name", "this concept")
    p_l = state.get("mastery_p_l", 0.20)
    status = "mastered" if p_l >= MASTERY_GATE else "below the 80% mastery gate"
    return {
        "reply": (
            f"Diagnostic check for '{concept}': current mastery P(L) is {round(p_l * 100)}% ({status}). "
            "Open the Gap Report in the top bar to inspect root-cause prerequisites, logged misconceptions, "
            "and overconfidence flags."
        ),
        "citations": [],
    }


async def _plan_node(state: TutorState) -> dict[str, Any]:
    concept = state.get("concept_name", "this concept")
    p_l = state.get("mastery_p_l", 0.20)
    return {
        "reply": (
            f"Revision guidance for '{concept}' (P(L)={round(p_l * 100)}%): "
            "Open Study Plan in the top bar to generate a deadline-aware spaced-repetition schedule "
            "and export it to your calendar (.ics)."
        ),
        "citations": [],
    }


def build_tutor_graph(llm: LLMClient):
    """Compile the LangGraph StateGraph binding Coordinator to all specialist nodes."""
    g = StateGraph(TutorState)
    g.add_node("coordinator", partial(coordinator_node, llm=llm))
    g.add_node("tutor", partial(socratic_tutor_node, llm=llm))
    g.add_node("quiz", partial(quiz_generator_node, llm=llm))
    g.add_node("diagnose", _diagnose_node)
    g.add_node("plan", _plan_node)

    for name in ("tutor", "quiz", "diagnose", "plan"):
        g.add_edge(name, END)

    g.set_entry_point("coordinator")
    g.add_conditional_edges(
        "coordinator",
        route_by_intent,
        {"tutor": "tutor", "quiz": "quiz", "diagnose": "diagnose", "plan": "plan"},
    )
    return g.compile()
