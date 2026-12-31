"""Adaptive Quiz Generator node calibrated by BKT mastery P(L)."""

from __future__ import annotations

from typing import Any

from agents._base import TutorState, load_prompt
from agents.quiz_generator.schema import GeneratedQuizItem
from core.bkt import difficulty_for_mastery
from core.llm_client import LLMClient


async def generate_quiz_item(
    llm: LLMClient,
    *,
    concept_name: str,
    reference_notes: str,
    mastery_p_l: float,
    preferred_type: str = "auto",
    recent_questions: list[str] | None = None,
) -> GeneratedQuizItem:
    """Generate one adaptive MCQ or typed question matching current mastery difficulty."""
    difficulty = difficulty_for_mastery(mastery_p_l)
    q_type = (
        preferred_type
        if preferred_type in {"mcq", "typed"}
        else ("mcq" if difficulty == "easy_recall" else "typed")
    )

    avoid_block = ""
    if recent_questions:
        avoid_block = "Avoid repeating these previous questions:\n- " + "\n- ".join(recent_questions[-4:])

    messages = [
        {"role": "system", "content": load_prompt("quiz_generator")},
        {
            "role": "user",
            "content": (
                f"Concept: {concept_name}\n"
                f"Target difficulty: {difficulty}\n"
                f"Question type: {q_type}\n"
                f"Reference notes:\n{reference_notes}\n\n"
                f"{avoid_block}\n"
                'Return JSON with keys: q_type, difficulty, question_text, options, correct_answer, rubric_key_points.'
            ),
        },
    ]
    item = await llm.generate_json(messages, schema=GeneratedQuizItem, task="json", temperature=0.25)
    item.q_type = q_type  # enforce requested question type
    item.difficulty = difficulty
    if q_type == "mcq" and len(item.options) >= 2 and item.correct_answer not in item.options:
        item.correct_answer = item.options[0]
    return item


async def generate_extension_question(
    llm: LLMClient,
    *,
    concept_name: str,
    neighbor_name: str,
    reference_notes: str,
    neighbor_notes: str,
) -> GeneratedQuizItem:
    """Generate an application-level extension question linking two graph-neighbor concepts."""
    messages = [
        {"role": "system", "content": load_prompt("quiz_generator")},
        {
            "role": "user",
            "content": (
                f"Primary Mastered Concept: {concept_name}\n"
                f"Connected Course Concept: {neighbor_name}\n"
                f"Target difficulty: application\n"
                f"Question type: typed\n"
                "Task: Ask ONE synthesis/application question connecting how "
                f"'{concept_name}' relates to or enables '{neighbor_name}'.\n"
                f"Primary Notes:\n{reference_notes[:400]}\n"
                f"Connected Notes:\n{neighbor_notes[:400]}\n"
                'Return JSON with keys: q_type, difficulty, question_text, options, correct_answer, rubric_key_points.'
            ),
        },
    ]
    item = await llm.generate_json(messages, schema=GeneratedQuizItem, task="json", temperature=0.25)
    item.q_type = "typed"
    item.difficulty = "application"
    return item


async def quiz_generator_node(state: TutorState, llm: LLMClient) -> dict[str, Any]:
    """LangGraph node generating a quiz item inside the chat/tutor workflow."""
    item = await generate_quiz_item(
        llm,
        concept_name=state.get("concept_name", "Concept"),
        reference_notes=state.get("reference_notes", "") or state.get("concept_description", ""),
        mastery_p_l=state.get("mastery_p_l", 0.20),
    )
    return {
        "reply": f"Quick Check ({item.difficulty}): {item.question_text}",
        "quiz_question": item.model_dump(),
        "citations": [],
    }
