"""FastAPI entrypoint for the Adaptive Socratic Learning Platform (M0 + M1)."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.llm_client import LLMClient, LLMClientError
from core.mailer import start_notification_scheduler, stop_notification_scheduler
from db.base import init_db
from routers import assessments, auth, chat, course, curation, dashboard, mastery, materials, plan, quiz, topics
from settings import get_settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    start_notification_scheduler()
    try:
        yield
    finally:
        stop_notification_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "env": settings.app_env, "llm_provider": settings.llm_provider}

    @app.get("/llm/ping", tags=["system"])
    async def llm_ping() -> dict[str, object]:
        try:
            async with LLMClient() as llm:
                res = await llm.ping()
                return {"ok": True, **res}
        except (LLMClientError, ValueError) as exc:
            return {
                "ok": False,
                "provider": settings.llm_provider,
                "detail": str(exc),
            }

    app.include_router(auth.router)
    app.include_router(topics.router)
    app.include_router(course.router)
    app.include_router(curation.router)
    app.include_router(assessments.router)
    app.include_router(materials.router)
    app.include_router(chat.router)
    app.include_router(quiz.router)
    app.include_router(mastery.router)
    app.include_router(mastery.gaps_router)
    app.include_router(plan.router)
    app.include_router(dashboard.router)
    return app


app = create_app()
