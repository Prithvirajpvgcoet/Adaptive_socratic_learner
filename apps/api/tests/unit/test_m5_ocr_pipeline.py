"""Unit tests for Module 5 OpenCV preprocessing, segmentation, CER, and PDF test sheet."""

from __future__ import annotations

import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

API_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(API_DIR))

from ocr.ocr_engine import compute_cer  # noqa: E402
from ocr.preprocess import preprocess_handwriting_image  # noqa: E402
from ocr.segmenter import segment_answers_by_question  # noqa: E402
from ocr.test_sheet import generate_printable_test_pdf  # noqa: E402


def _make_sample_png() -> bytes:
    img = Image.new("RGB", (420, 140), "white")
    draw = ImageDraw.Draw(img)
    draw.text((24, 48), "Q1. Left subtree holds smaller keys.", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_preprocess_returns_valid_png_and_metrics() -> None:
    cleaned, meta = preprocess_handwriting_image(_make_sample_png())
    assert cleaned.startswith(b"\x89PNG")
    assert meta["width"] > 0 and meta["height"] > 0


def test_segment_answers_by_question() -> None:
    raw = "Q1. Left subtree is smaller.\nQ2. Sorted inserts skew the tree to O(n)."
    segs = segment_answers_by_question(raw)
    assert len(segs) == 2
    assert segs[0]["question_num"] == "Q1"
    assert segs[1]["question_num"] == "Q2"


def test_compute_cer_and_printable_pdf() -> None:
    assert compute_cer("binary search tree", "binary search tree") == 0.0
    assert compute_cer("binary search tree", "binary serch tree") > 0.0

    pdf = generate_printable_test_pdf("Binary Search Trees", ["Where is the minimum key?"])
    assert pdf.startswith(b"%PDF-")
