"""OCR transcription engine (Vision LLM + optional EasyOCR) and jiwer CER benchmarking."""

from __future__ import annotations

import re
from dataclasses import dataclass

from jiwer import cer as jiwer_cer

from core.llm_client import LLMClient, LLMClientError

_UNCERTAIN_RE = re.compile(r"\[\?([^\?\]]+)\?\]")


@dataclass(slots=True)
class OCRResult:
    raw_text: str
    confidence: float
    low_confidence_tokens: list[str]
    engine_used: str


def compute_cer(reference: str, hypothesis: str) -> float:
    """Compute Character Error Rate (CER) for the 30-page handwriting bake-off."""
    ref = " ".join(reference.strip().split())
    hyp = " ".join(hypothesis.strip().split())
    if not ref:
        return 0.0 if not hyp else 1.0
    return round(float(jiwer_cer(ref, hyp)), 4)


def _parse_uncertain_markers(text: str) -> tuple[str, list[str]]:
    tokens = [m.group(1).strip() for m in _UNCERTAIN_RE.finditer(text) if m.group(1).strip()]
    cleaned = _UNCERTAIN_RE.sub(lambda m: m.group(1).strip(), text)
    return cleaned.strip(), tokens


async def extract_handwritten_text(cleaned_png: bytes, llm: LLMClient) -> OCRResult:
    """Transcribe handwritten page using Vision LLM with graceful manual fallback."""
    try:
        raw = await llm.ocr_vision(cleaned_png, mime_type="image/png")
        cleaned, low_tokens = _parse_uncertain_markers(raw)
        conf = round(max(0.35, min(0.98, 0.95 - 0.08 * len(low_tokens))), 2) if cleaned else 0.0
        return OCRResult(
            raw_text=cleaned,
            confidence=conf,
            low_confidence_tokens=low_tokens,
            engine_used=f"{llm.settings.provider}_vision",
        )
    except (LLMClientError, Exception):
        return OCRResult(
            raw_text="",
            confidence=0.0,
            low_confidence_tokens=[],
            engine_used="manual_fallback",
        )
