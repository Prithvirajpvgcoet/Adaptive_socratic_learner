"""Unit tests for BKT mastery updates, difficulty scaling, and Socratic hint ladder."""

from __future__ import annotations

import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from agents.socratic_tutor.node import compute_next_ladder_state  # noqa: E402
from core.bkt import bkt_update, difficulty_for_mastery  # noqa: E402


def test_bkt_moves_up_on_correct_and_down_on_incorrect() -> None:
    p0 = 0.40
    p_up = bkt_update(p0, correct=True)
    p_down = bkt_update(p0, correct=False)
    assert p_up > p0
    assert p_down < p0


def test_difficulty_scales_with_mastery() -> None:
    assert difficulty_for_mastery(0.25) == "easy_recall"
    assert difficulty_for_mastery(0.55) == "explain"
    assert difficulty_for_mastery(0.82) == "application"


def test_socratic_probe_and_hint_ladder() -> None:
    probe, hint = 0, 0
    for _ in range(3):
        probe, hint = compute_next_ladder_state("It goes somewhere in the tree.", probe, hint)
    assert (probe, hint) == (3, 0)

    # 4th incomplete turn enters hint ladder level 1
    probe, hint = compute_next_ladder_state("Still not sure.", probe, hint)
    assert (probe, hint) == (3, 1)

    # Explicit hint request advances hint ladder
    probe, hint = compute_next_ladder_state("Give me a hint please", probe, hint)
    assert hint == 2

    # Mastery confirmation resets ladder
    probe, hint = compute_next_ladder_state("Left subtree!", probe, hint, answered_satisfactorily=True)
    assert (probe, hint) == (0, 0)
