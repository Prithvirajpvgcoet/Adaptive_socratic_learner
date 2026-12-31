"""Unified LLMClient supporting local Ollama (default) and OpenRouter :free cloud mode."""

from __future__ import annotations

import asyncio
import base64
import json
import random
import re
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from settings import Settings, get_settings

ProviderName = Literal["ollama", "openrouter"]
TaskKind = Literal["tutor", "json", "route", "grade", "vision", "rerank"]
TModel = TypeVar("TModel", bound=BaseModel)

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


class LLMClientError(RuntimeError):
    """Raised when an LLM request fails after configured retries/fallbacks."""


class FreeModelPolicyError(ValueError):
    """Raised when a non-:free OpenRouter model is configured under free-only mode."""


@dataclass(slots=True)
class LLMSettings:
    """Provider and task-model settings for LLMClient."""

    provider: ProviderName = "ollama"
    ollama_host: str = "http://localhost:11434"
    ollama_models: dict[TaskKind, str] = field(
        default_factory=lambda: {
            "tutor": "llama3.1:8b",
            "json": "qwen2.5:3b-instruct",
            "route": "qwen2.5:3b-instruct",
            "grade": "llama3.1:8b",
            "vision": "qwen2.5vl:7b",
            "rerank": "",
        }
    )

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_site_url: str = "http://localhost:5173"
    openrouter_app_name: str = "Adaptive-Socratic-Learning-Platform"
    openrouter_consent_accepted: bool = False
    openrouter_free_only: bool = True
    openrouter_models: dict[TaskKind, str] = field(
        default_factory=lambda: {
            "tutor": "nvidia/nemotron-3-ultra-550b-a55b:free",
            "json": "google/gemma-4-31b-it:free",
            "route": "scaledown/toolcall:free",
            "grade": "perplexity/pplx-decider-v1.3:free",
            "vision": "nvidia/nemotron-3.5-super-vl:free",
            "rerank": "nvidia/nemotron-3.5-rerank-8b:free",
        }
    )
    openrouter_fallbacks: list[str] = field(
        default_factory=lambda: [
            "google/gemma-4-31b-it:free",
            "google/gemma-4-26b-a4b-it:free",
            "nvidia/nemotron-3.5-lightning:free",
        ]
    )
    timeout_seconds: float = 90.0
    max_retries: int = 3
    backoff_base_seconds: float = 1.5

    @classmethod
    def from_app_settings(cls, cfg: Settings | None = None) -> LLMSettings:
        """Create LLMSettings from the application Settings object."""
        s = cfg or get_settings()
        fallbacks = [m.strip() for m in s.openrouter_fallback_models.split(",") if m.strip()]
        return cls(
            provider=s.llm_provider,
            ollama_host=s.ollama_host.rstrip("/"),
            ollama_models={
                "tutor": s.ollama_model_tutor,
                "json": s.ollama_model_json,
                "route": s.ollama_model_route,
                "grade": s.ollama_model_grade,
                "vision": s.ollama_model_vision,
                "rerank": "",
            },
            openrouter_api_key=s.openrouter_api_key.strip(),
            openrouter_base_url=s.openrouter_base_url.rstrip("/"),
            openrouter_site_url=s.openrouter_site_url,
            openrouter_app_name=s.openrouter_app_name,
            openrouter_consent_accepted=s.openrouter_consent_accepted,
            openrouter_free_only=s.openrouter_free_only,
            openrouter_models={
                "tutor": s.openrouter_model_tutor,
                "json": s.openrouter_model_json,
                "route": s.openrouter_model_route,
                "grade": s.openrouter_model_grade,
                "vision": s.openrouter_model_vision,
                "rerank": s.openrouter_model_rerank,
            },
            openrouter_fallbacks=fallbacks,
        )


def _strip_json_fences(text: str) -> str:
    return _CODE_FENCE_RE.sub("", text.strip()).strip()


def _validate_openrouter_model(model_id: str, free_only: bool) -> None:
    if model_id and free_only and not model_id.endswith(":free"):
        raise FreeModelPolicyError(
            f"Blocked non-free OpenRouter model {model_id!r} while OPENROUTER_FREE_ONLY=true."
        )


class LLMClient:
    """Single async client abstracting Ollama (local) and OpenRouter (:free cloud)."""

    def __init__(
        self,
        settings: LLMSettings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or LLMSettings.from_app_settings()
        self._owns_client = http_client is None
        self._http = http_client or httpx.AsyncClient(timeout=self.settings.timeout_seconds)
        self._validate_configuration()

    async def __aenter__(self) -> LLMClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._owns_client:
            await self._http.aclose()

    def _validate_configuration(self) -> None:
        if self.settings.provider != "openrouter":
            return
        if not self.settings.openrouter_api_key:
            raise LLMClientError("OPENROUTER_API_KEY is required when LLM_PROVIDER=openrouter.")
        if not self.settings.openrouter_consent_accepted:
            raise LLMClientError(
                "OPENROUTER_CONSENT_ACCEPTED must be true before sending learner data off-host."
            )
        for model_id in self.settings.openrouter_models.values():
            _validate_openrouter_model(model_id, self.settings.openrouter_free_only)
        for model_id in self.settings.openrouter_fallbacks:
            _validate_openrouter_model(model_id, self.settings.openrouter_free_only)

    def resolve_model(self, task: TaskKind, model_override: str | None = None) -> str:
        """Return the active model ID for a platform task."""
        if model_override:
            if self.settings.provider == "openrouter":
                _validate_openrouter_model(model_override, self.settings.openrouter_free_only)
            return model_override
        table = (
            self.settings.openrouter_models
            if self.settings.provider == "openrouter"
            else self.settings.ollama_models
        )
        return table[task]

    def _openrouter_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.settings.openrouter_api_key}",
            "HTTP-Referer": self.settings.openrouter_site_url,
            "X-Title": self.settings.openrouter_app_name,
            "Content-Type": "application/json",
        }

    async def _post_with_backoff(
        self,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
        *,
        retries_override: int | None = None,
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        max_retries = self.settings.max_retries if retries_override is None else retries_override
        for attempt in range(max_retries + 1):
            try:
                resp = await self._http.post(url, json=payload, headers=headers)
                if resp.status_code in {429, 502, 503, 504}:
                    retry_after = resp.headers.get("Retry-After")
                    delay = (
                        float(retry_after)
                        if retry_after and retry_after.replace(".", "", 1).isdigit()
                        else self.settings.backoff_base_seconds * (2**attempt) + random.uniform(0, 0.3)
                    )
                    if attempt < max_retries:
                        await asyncio.sleep(delay)
                        continue
                    resp.raise_for_status()
                resp.raise_for_status()
                return resp.json()
            except httpx.ConnectError as exc:
                # Fail fast when local Ollama or upstream host refuses connection
                last_error = exc
                break
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt >= max_retries:
                    break
                await asyncio.sleep(self.settings.backoff_base_seconds * (2**attempt))
        raise LLMClientError(f"Request to {url} failed: {last_error}") from last_error

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        task: TaskKind = "tutor",
        temperature: float = 0.3,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = None,
        response_format: dict[str, Any] | None = None,
        model_override: str | None = None,
    ) -> dict[str, Any]:
        """Execute a chat completion and return normalized {'content', 'tool_calls', 'model'}."""
        model = self.resolve_model(task, model_override)

        if self.settings.provider == "ollama":
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens},
            }
            if response_format and response_format.get("type") == "json_object":
                payload["format"] = "json"
            if tools:
                payload["tools"] = tools
            data = await self._post_with_backoff(f"{self.settings.ollama_host}/api/chat", payload)
            msg = data.get("message", {})
            return {
                "content": msg.get("content", ""),
                "tool_calls": msg.get("tool_calls", []),
                "model": model,
            }

        fallback_models = [m for m in self.settings.openrouter_fallbacks if m != model]
        for m in fallback_models:
            _validate_openrouter_model(m, self.settings.openrouter_free_only)

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if fallback_models and not tools:
            payload["models"] = [model, *fallback_models]
        if tools:
            payload["tools"] = tools
        if tool_choice is not None:
            payload["tool_choice"] = tool_choice
        if response_format:
            payload["response_format"] = response_format

        data = await self._post_with_backoff(
            f"{self.settings.openrouter_base_url}/chat/completions",
            payload,
            headers=self._openrouter_headers(),
        )
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message", {})
        return {
            "content": msg.get("content") or "",
            "tool_calls": msg.get("tool_calls") or [],
            "model": data.get("model", model),
        }

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        task: TaskKind = "tutor",
        temperature: float = 0.4,
        model_override: str | None = None,
    ) -> AsyncIterator[str]:
        """Yield incremental text deltas for FastAPI SSE streaming."""
        model = self.resolve_model(task, model_override)

        if self.settings.provider == "ollama":
            payload = {
                "model": model,
                "messages": messages,
                "stream": True,
                "options": {"temperature": temperature},
            }
            async with self._http.stream(
                "POST", f"{self.settings.ollama_host}/api/chat", json=payload
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    chunk = json.loads(line)
                    delta = chunk.get("message", {}).get("content", "")
                    if delta:
                        yield delta
            return

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }
        async with self._http.stream(
            "POST",
            f"{self.settings.openrouter_base_url}/chat/completions",
            json=payload,
            headers=self._openrouter_headers(),
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                raw = line[6:].strip()
                if raw == "[DONE]":
                    break
                chunk = json.loads(raw)
                delta = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content")
                if delta:
                    yield delta

    async def generate_json(
        self,
        messages: list[dict[str, Any]],
        schema: type[TModel],
        *,
        task: TaskKind = "json",
        temperature: float = 0.1,
        model_override: str | None = None,
    ) -> TModel:
        """Request JSON matching a Pydantic schema with one automatic repair retry."""
        working_messages = list(messages)
        last_err: Exception | None = None

        for attempt in range(2):
            res = await self.chat(
                working_messages,
                task=task,
                temperature=temperature,
                response_format={"type": "json_object"},
                model_override=model_override,
            )
            cleaned = _strip_json_fences(res["content"])
            try:
                return schema.model_validate_json(cleaned)
            except (ValidationError, json.JSONDecodeError) as exc:
                last_err = exc
                if attempt == 0:
                    working_messages.append({"role": "assistant", "content": res["content"]})
                    working_messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Invalid JSON ({exc}). Return ONLY valid JSON matching schema: "
                                f"{json.dumps(schema.model_json_schema())}"
                            ),
                        }
                    )
        raise LLMClientError(f"Failed to produce valid {schema.__name__}: {last_err}")

    async def route_intent(
        self,
        user_message: str,
        intents: tuple[str, ...] = ("tutor", "quiz", "diagnose", "plan"),
    ) -> str:
        """Route a learner request to a specialist agent via tool calling or text fallback."""
        tool_def = [
            {
                "type": "function",
                "function": {
                    "name": "route_to_agent",
                    "description": "Select the specialist agent to handle the learner request.",
                    "parameters": {
                        "type": "object",
                        "properties": {"intent": {"type": "string", "enum": list(intents)}},
                        "required": ["intent"],
                    },
                },
            }
        ]
        messages = [
            {
                "role": "system",
                "content": f"Route the learner message to exactly one intent: {', '.join(intents)}.",
            },
            {"role": "user", "content": user_message},
        ]
        res = await self.chat(
            messages,
            task="route",
            temperature=0.0,
            max_tokens=64,
            tools=tool_def,
            tool_choice={"type": "function", "function": {"name": "route_to_agent"}},
        )
        for call in res.get("tool_calls", []):
            args = call.get("function", {}).get("arguments", {})
            if isinstance(args, str):
                args = json.loads(args)
            intent = args.get("intent")
            if intent in intents:
                return intent

        cleaned = _strip_json_fences(res.get("content", "")).lower()
        for intent in intents:
            if intent in cleaned:
                return intent
        return intents[0]

    async def decide_rubric(self, prompt: str, choices: list[str]) -> dict[str, float]:
        """Return calibrated choice probabilities via OpenRouter Decisions API or JSON fallback."""
        model = self.resolve_model("grade")
        if self.settings.provider == "openrouter" and "pplx-decider" in model:
            payload = {
                "model": model,
                "input": [{"role": "user", "content": prompt}],
                "decision": {"type": "choice", "choices": choices},
            }
            data = await self._post_with_backoff(
                f"{self.settings.openrouter_base_url}/alpha/decisions",
                payload,
                headers=self._openrouter_headers(),
            )
            return data.get("probabilities", {})

        class ChoiceScores(BaseModel):
            probabilities: dict[str, float]

        parsed = await self.generate_json(
            [
                {
                    "role": "system",
                    "content": (
                        f"Score the likelihood (0..1, summing to 1) of each choice {choices}. "
                        'Return JSON: {"probabilities": {"choice": 0.5}}'
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            schema=ChoiceScores,
            task="grade",
        )
        return parsed.probabilities

    async def rerank(self, query: str, documents: list[str], *, top_n: int = 8) -> list[int]:
        """Reorder retrieved document indices using OpenRouter /rerank or identity passthrough."""
        if not documents:
            return []
        model = self.resolve_model("rerank")
        if self.settings.provider != "openrouter" or not model:
            return list(range(min(top_n, len(documents))))

        payload = {
            "model": model,
            "query": query,
            "documents": documents,
            "top_n": min(top_n, len(documents)),
        }
        data = await self._post_with_backoff(
            f"{self.settings.openrouter_base_url}/rerank",
            payload,
            headers=self._openrouter_headers(),
        )
        return [item["index"] for item in data.get("results", [])]

    async def ocr_vision(
        self,
        image_bytes: bytes,
        instruction: str = (
            "Transcribe all handwritten text accurately, preserving question numbers (e.g. Q1, Q2). "
            "Wrap any illegible or uncertain word in [?word?]."
        ),
        mime_type: str = "image/png",
    ) -> str:
        """Transcribe handwritten page bytes using local Ollama vision or OpenRouter VL."""
        b64 = base64.b64encode(image_bytes).decode("ascii")
        if self.settings.provider == "ollama":
            messages: list[dict[str, Any]] = [
                {"role": "user", "content": instruction, "images": [b64]}
            ]
        else:
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": instruction},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                    ],
                }
            ]
        res = await self.chat(messages, task="vision", temperature=0.0, max_tokens=2048)
        return res["content"].strip()

    async def get_openrouter_quota(self) -> dict[str, Any] | None:
        """Inspect remaining OpenRouter free-tier quota via GET /api/v1/key."""
        if self.settings.provider != "openrouter":
            return None
        resp = await self._http.get(
            f"{self.settings.openrouter_base_url}/key",
            headers=self._openrouter_headers(),
        )
        resp.raise_for_status()
        return resp.json().get("data", {})

    async def ping(self) -> dict[str, Any]:
        """Verify LLM reachability for /llm/ping without wasting free daily quota."""
        if self.settings.provider == "ollama":
            try:
                resp = await self._http.get(f"{self.settings.ollama_host}/api/tags", timeout=3.0)
                resp.raise_for_status()
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                return {
                    "provider": "ollama",
                    "model": self.resolve_model("tutor"),
                    "reply": f"reachable ({len(models)} models)",
                }
            except httpx.HTTPError as exc:
                raise LLMClientError(
                    f"Ollama unreachable at {self.settings.ollama_host}: {exc}"
                ) from exc

        try:
            quota = await self.get_openrouter_quota()
            remaining = quota.get("limit_remaining") if isinstance(quota, dict) else None
            return {
                "provider": "openrouter",
                "model": self.resolve_model("tutor"),
                "reply": f"key valid (remaining: {remaining})" if remaining is not None else "key valid",
            }
        except httpx.HTTPError as exc:
            raise LLMClientError(f"OpenRouter key check failed: {exc}") from exc
