"""FastAPI dependencies for authenticated user lookup and LLMClient injection."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.llm_client import LLMClient, LLMClientError
from core.safety import JWTError, decode_access_token
from db.base import get_db
from db.models import User

bearer_scheme = HTTPBearer(auto_error=False)


async def get_llm_client() -> AsyncIterator[LLMClient]:
    """Yield an LLMClient instance, surfacing configuration errors as HTTP 503."""
    try:
        client = LLMClient()
    except LLMClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    async with client:
        yield client


async def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve the logged-in User from the Bearer JWT token."""
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload.get("sub", ""))
    except (JWTError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
        ) from exc

    user = await db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found.",
        )
    return user
