"""Question-number segmentation for handwritten answer sheets."""

from __future__ import annotations

import re

_Q_MARKER_RE = re.compile(
    r"(?:^|\n)\s*(?:Q(?:uestion)?\s*(\d+)\s*[:.)\-]|(\d+)\s*[.)])\s+",
    re.IGNORECASE,
)


def segment_answers_by_question(raw_text: str) -> list[dict[str, str]]:
    """Split transcribed handwriting into [{'question_num': 'Q1', 'text': '...'}]."""
    text = raw_text.strip()
    if not text:
        return []

    matches = list(_Q_MARKER_RE.finditer(text))
    if not matches:
        return [{"question_num": "Q1", "text": text}]

    segments: list[dict[str, str]] = []
    for idx, match in enumerate(matches):
        q_num = match.group(1) or match.group(2) or str(idx + 1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            segments.append({"question_num": f"Q{q_num}", "text": body})

    return segments or [{"question_num": "Q1", "text": text}]
