"""Schemas for Coordinator intent routing."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class CoordinatorRoute(BaseModel):
    intent: Literal["tutor", "quiz", "diagnose", "plan"]
