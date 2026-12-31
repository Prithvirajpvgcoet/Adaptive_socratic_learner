"""Unit tests for Module 4 domain allow-list, deduplication, and resource classification."""

from __future__ import annotations

import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from agents.content_generation.node import (  # noqa: E402
    CandidateResource,
    _dedupe_candidates,
    classify_resource_type,
    is_trusted_url,
)


def test_trusted_domain_allowlist() -> None:
    assert is_trusted_url("https://en.wikipedia.org/wiki/Binary_search_tree") == (True, "en.wikipedia.org")
    assert is_trusted_url("https://ocw.mit.edu/courses/6-006/") == (True, "ocw.mit.edu")
    assert is_trusted_url("https://www.youtube.com/watch?v=abc12345678") == (True, "youtube.com")
    assert is_trusted_url("https://archive.nptel.ac.in/courses/106") == (True, "archive.nptel.ac.in")

    assert is_trusted_url("https://random-blog-spam.biz/bst")[0] is False
    assert is_trusted_url("javascript:alert(1)")[0] is False
    assert is_trusted_url("ftp://en.wikipedia.org/file")[0] is False


def test_dedupe_and_classify() -> None:
    items = [
        CandidateResource("A", "https://en.wikipedia.org/wiki/BST/", "en.wikipedia.org", "article", "s1"),
        CandidateResource("A dup", "https://en.wikipedia.org/wiki/BST", "en.wikipedia.org", "article", "s2"),
    ]
    deduped = _dedupe_candidates(items)
    assert len(deduped) == 1
    assert classify_resource_type("youtube.com") == "video"
    assert classify_resource_type("docs.python.org") == "docs"
    assert classify_resource_type("khanacademy.org") == "course"
