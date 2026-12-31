"""Application settings loaded from environment variables / .env files."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed configuration for API, database, JWT auth, and LLM routing."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_DIR / "infra" / ".env"), str(_ROOT_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"
    app_name: str = "Adaptive Socratic Learning Platform"
    secret_key: str = "dev-change-me-in-production-use-32-plus-chars"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    database_url: str = f"sqlite+aiosqlite:///{(_ROOT_DIR / 'apps' / 'api' / 'socratic.db').as_posix()}"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # LLM Provider Switch
    llm_provider: Literal["ollama", "openrouter"] = "ollama"
    openrouter_consent_accepted: bool = False
    openrouter_free_only: bool = True

    # Local Ollama
    ollama_host: str = "http://localhost:11434"
    ollama_model_tutor: str = "llama3.1:8b"
    ollama_model_json: str = "qwen2.5:3b-instruct"
    ollama_model_route: str = "qwen2.5:3b-instruct"
    ollama_model_grade: str = "llama3.1:8b"
    ollama_model_vision: str = "qwen2.5vl:7b"
    ollama_embed_model: str = "nomic-embed-text"
    chroma_persist_dir: str = str((_ROOT_DIR / "data" / "chroma").as_posix())

    # SMTP / MailHog Reminders (Module 8)
    smtp_enabled: bool = False
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@socratic.local"

    # OpenRouter :free cloud option
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_site_url: str = "http://localhost:5173"
    openrouter_app_name: str = "Adaptive-Socratic-Learning-Platform"
    openrouter_model_tutor: str = "nvidia/nemotron-3-ultra-550b-a55b:free"
    openrouter_model_json: str = "google/gemma-4-31b-it:free"
    openrouter_model_route: str = "scaledown/toolcall:free"
    openrouter_model_grade: str = "perplexity/pplx-decider-v1.3:free"
    openrouter_model_vision: str = "nvidia/nemotron-3.5-super-vl:free"
    openrouter_model_rerank: str = "nvidia/nemotron-3.5-rerank-8b:free"
    openrouter_fallback_models: str = (
        "google/gemma-4-31b-it:free,google/gemma-4-26b-a4b-it:free,nvidia/nemotron-3.5-lightning:free"
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
