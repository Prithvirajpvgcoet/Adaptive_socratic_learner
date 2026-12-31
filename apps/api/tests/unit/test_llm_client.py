"""Unit tests for the unified LLMClient inside apps/api."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest
from pydantic import BaseModel

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from core.llm_client import FreeModelPolicyError, LLMClient, LLMClientError, LLMSettings  # noqa: E402


class QuizSchema(BaseModel):
    question: str
    difficulty: str


def _openrouter_settings(**overrides: object) -> LLMSettings:
    base = dict(
        provider="openrouter",
        openrouter_api_key="or-test-key",
        openrouter_consent_accepted=True,
        openrouter_free_only=True,
        backoff_base_seconds=0.01,
    )
    base.update(overrides)
    return LLMSettings(**base)  # type: ignore[arg-type]


def test_blocks_openrouter_without_consent() -> None:
    with pytest.raises(LLMClientError, match="OPENROUTER_CONSENT_ACCEPTED"):
        LLMClient(settings=_openrouter_settings(openrouter_consent_accepted=False))


def test_blocks_paid_model_when_free_only_enabled() -> None:
    with pytest.raises(FreeModelPolicyError, match="Blocked non-free OpenRouter model"):
        LLMClient(settings=_openrouter_settings(openrouter_fallbacks=["openai/gpt-4o-mini"]))


def test_ollama_generate_json_retries_once() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        body = "invalid" if calls == 1 else json.dumps({"question": "Why BST?", "difficulty": "explain"})
        return httpx.Response(200, json={"message": {"content": body}})

    async def _run() -> QuizSchema:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = LLMClient(settings=LLMSettings(provider="ollama"), http_client=http)
            return await client.generate_json([{"role": "user", "content": "Q"}], schema=QuizSchema)

    item = asyncio.run(_run())
    assert calls == 2
    assert item.question == "Why BST?"


def test_openrouter_429_backoff_and_free_fallbacks() -> None:
    attempts = 0
    sent_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        payload = json.loads(request.content.decode())
        sent_models.extend(payload.get("models", []))
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0.01"}, json={"error": "rate_limit"})
        return httpx.Response(
            200,
            json={"model": "google/gemma-4-31b-it:free", "choices": [{"message": {"content": "Left subtree."}}]},
        )

    async def _run() -> dict[str, object]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = LLMClient(settings=_openrouter_settings(), http_client=http)
            return await client.chat([{"role": "user", "content": "BST"}], task="tutor")

    res = asyncio.run(_run())
    assert attempts == 2
    assert all(m.endswith(":free") for m in sent_models)
    assert "Left" in str(res["content"])


def test_openrouter_route_decide_and_rerank() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(
                200,
                json={
                    "model": "scaledown/toolcall:free",
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {"function": {"name": "route_to_agent", "arguments": '{"intent": "quiz"}'}}
                                ]
                            }
                        }
                    ],
                },
            )
        if request.url.path.endswith("/alpha/decisions"):
            return httpx.Response(200, json={"probabilities": {"correct": 0.88, "partial": 0.12}})
        if request.url.path.endswith("/rerank"):
            return httpx.Response(200, json={"results": [{"index": 1}, {"index": 0}]})
        raise AssertionError(f"Unexpected path {request.url.path}")

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = LLMClient(settings=_openrouter_settings(), http_client=http)
            intent = await client.route_intent("Quiz me")
            probs = await client.decide_rubric("Evaluate", ["correct", "partial"])
            order = await client.rerank("BST", ["A", "B"], top_n=2)
            return intent, probs, order

    intent, probs, order = asyncio.run(_run())
    assert intent == "quiz"
    assert probs["correct"] == pytest.approx(0.88)
    assert order == [1, 0]
