"""Answer Evaluator grading MCQ deterministically and typed answers via LLMClient."""

from __future__ import annotations

from agents._base import load_prompt
from agents.answer_evaluator.schema import AnswerEvaluation
from core.llm_client import LLMClient, LLMClientError


def _normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


async def evaluate_answer(
    llm: LLMClient,
    *,
    concept_name: str,
    question_text: str,
    q_type: str,
    expected_answer: str,
    rubric_key_points: list[str],
    learner_response: str,
) -> AnswerEvaluation:
    """Evaluate MCQ or typed learner answers and return structured refinement feedback."""
    if q_type == "mcq":
        matched = _normalize(learner_response) == _normalize(expected_answer)
        if matched:
            return AnswerEvaluation(
                correctness=1.0,
                completeness=1.0,
                is_correct=True,
                feedback=f"Correct! '{expected_answer}' accurately captures the rule for {concept_name}.",
                key_points_missed=[],
            )
        return AnswerEvaluation(
            correctness=0.0,
            completeness=0.0,
            is_correct=False,
            feedback=(
                f"Not quite — you chose '{learner_response}', whereas the expected answer is "
                f"'{expected_answer}'. Review how {concept_name} handles this case."
            ),
            key_points_missed=rubric_key_points or [expected_answer],
        )

    # Typed open-ended answer: optionally get calibrated probabilities from pplx-decider
    rubric_hint = ""
    if llm.settings.provider == "openrouter" and "pplx-decider" in llm.resolve_model("grade"):
        try:
            probs = await llm.decide_rubric(
                f"Question: {question_text}\nExpected: {expected_answer}\nStudent answer: {learner_response}",
                ["correct", "partial", "incorrect"],
            )
            rubric_hint = f"\nClassifier signal: {probs}"
        except LLMClientError:
            rubric_hint = ""

    messages = [
        {"role": "system", "content": load_prompt("answer_evaluator")},
        {
            "role": "user",
            "content": (
                f"Concept: {concept_name}\n"
                f"Question: {question_text}\n"
                f"Expected Answer: {expected_answer}\n"
                f"Rubric Key Points: {rubric_key_points}\n"
                f"Learner Answer: {learner_response}{rubric_hint}"
            ),
        },
    ]
    # Use json task model when grade model is pplx-decider (decisions-only endpoint)
    grade_task = (
        "json"
        if llm.settings.provider == "openrouter" and "pplx-decider" in llm.resolve_model("grade")
        else "grade"
    )
    return await llm.generate_json(messages, schema=AnswerEvaluation, task=grade_task, temperature=0.1)
