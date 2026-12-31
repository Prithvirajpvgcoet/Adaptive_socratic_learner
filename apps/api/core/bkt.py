"""Bayesian Knowledge Tracing (BKT) engine and mastery-to-difficulty calibration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

DifficultyLevel = Literal["easy_recall", "explain", "application"]

DEFAULT_P_L0 = 0.20
DEFAULT_P_T = 0.15
DEFAULT_P_S = 0.10
DEFAULT_P_G = 0.20
MASTERY_GATE = 0.80


@dataclass(frozen=True, slots=True)
class BKTParams:
    """Standard 4-parameter Bayesian Knowledge Tracing configuration."""

    p_l0: float = DEFAULT_P_L0
    p_t: float = DEFAULT_P_T
    p_s: float = DEFAULT_P_S
    p_g: float = DEFAULT_P_G


def bkt_update(
    p_l: float,
    correct: bool,
    *,
    p_t: float = DEFAULT_P_T,
    p_s: float = DEFAULT_P_S,
    p_g: float = DEFAULT_P_G,
) -> float:
    """Update mastery probability P(L) after one observed answer (Slide 13 formula)."""
    clamped = max(0.001, min(0.999, p_l))
    if correct:
        denom = clamped * (1.0 - p_s) + (1.0 - clamped) * p_g
        post = (clamped * (1.0 - p_s)) / denom
    else:
        denom = clamped * p_s + (1.0 - clamped) * (1.0 - p_g)
        post = (clamped * p_s) / denom
    updated = post + (1.0 - post) * p_t
    return round(max(0.01, min(0.99, updated)), 4)


def difficulty_for_mastery(p_l: float) -> DifficultyLevel:
    """Map current mastery P(L) to adaptive question difficulty."""
    if p_l < 0.40:
        return "easy_recall"
    if p_l <= 0.70:
        return "explain"
    return "application"


def mastery_status_label(p_l: float, gate: float = MASTERY_GATE) -> str:
    """Human-readable status matching the UI header pill."""
    if p_l >= gate:
        return "Mastered"
    if p_l >= 0.50:
        return "On track"
    return "Needs practice"
