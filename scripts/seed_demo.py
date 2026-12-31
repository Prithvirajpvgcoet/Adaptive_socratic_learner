"""Seed a demo learner account and starter Data Structures concepts."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "apps" / "api"
sys.path.insert(0, str(API_DIR))

from sqlalchemy import select  # noqa: E402

from core.safety import hash_password  # noqa: E402
from db.base import get_session_factory, init_db  # noqa: E402
from db.models import User  # noqa: E402
from db.seed import ensure_starter_topic  # noqa: E402


async def main() -> None:
    await init_db()
    factory = get_session_factory()
    async with factory() as db:
        user = await db.scalar(select(User).where(User.email == "demo@socratic.edu"))
        if user is None:
            user = User(
                name="Demo Learner",
                email="demo@socratic.edu",
                password_hash=hash_password("demo1234"),
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
        topic = await ensure_starter_topic(db, user.id)
        print(f"Seeded user={user.email} topic={topic.title}")


if __name__ == "__main__":
    asyncio.run(main())
