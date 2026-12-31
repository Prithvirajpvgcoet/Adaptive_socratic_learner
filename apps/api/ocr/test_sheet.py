"""Printable PDF test-sheet generator (ReportLab) closing the print -> write -> photo -> grade loop."""

from __future__ import annotations

import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def generate_printable_test_pdf(concept_name: str, questions: list[str]) -> bytes:
    """Render an A4 printable worksheet with lined answer space for handwritten practice."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    y = height - 48
    c.setFont("Helvetica-Bold", 14)
    c.drawString(48, y, "Adaptive Socratic Learning — Handwritten Practice Sheet")
    y -= 20
    c.setFont("Helvetica", 11)
    c.drawString(48, y, f"Concept: {concept_name}")
    y -= 16
    c.setFont("Helvetica-Oblique", 9)
    c.drawString(48, y, "Write answers clearly below each question, photograph, and upload in Module 5.")
    y -= 12
    c.line(48, y, width - 48, y)
    y -= 26

    for idx, q_text in enumerate(questions, start=1):
        if y < 140:
            c.showPage()
            y = height - 54

        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(48, y, f"Q{idx}. {q_text[:95]}")
        y -= 16
        if len(q_text) > 95:
            c.setFont("Helvetica", 10)
            c.drawString(64, y, q_text[95:190])
            y -= 16

        # Draw 4 ruled lines for handwritten response
        c.setStrokeColorRGB(0.82, 0.85, 0.90)
        for _ in range(4):
            y -= 22
            c.line(56, y, width - 48, y)
        c.setStrokeColorRGB(0, 0, 0)
        y -= 22

    c.save()
    return buf.getvalue()
