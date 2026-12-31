"""Module 8 Analytics aggregation and one-click PDF Progress Report generator."""

from __future__ import annotations

import io
from collections import defaultdict
from datetime import date, timedelta

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.bkt import DEFAULT_P_L0, MASTERY_GATE, mastery_status_label
from core.gap_analysis import classify_calibration
from db.models import Answer, Concept, Mastery, MasteryHistory, Question, Topic
from schemas.m8 import (
    AnalyticsSummaryOut,
    ConceptTrendOut,
    HeatmapCellOut,
    ScatterPointOut,
    TrendPointOut,
)


def _compute_streak(active_dates: set[date]) -> int:
    if not active_dates:
        return 0
    today = date.today()
    cursor = today if today in active_dates else (today - timedelta(days=1))
    streak = 0
    while cursor in active_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


async def build_analytics_summary(db: AsyncSession, user_id: int) -> AnalyticsSummaryOut:
    """Aggregate mastery heat-map, mastery_history trends, scatter, accuracy, and streak."""
    topics = list((await db.scalars(select(Topic).where(Topic.user_id == user_id))).all())
    topic_titles = {t.id: t.title for t in topics}
    topic_ids = list(topic_titles.keys())

    concepts = (
        list(
            (
                await db.scalars(
                    select(Concept)
                    .where(Concept.topic_id.in_(topic_ids))
                    .order_by(Concept.topic_id.asc(), Concept.order_index.asc())
                )
            ).all()
        )
        if topic_ids
        else []
    )
    concept_by_id = {c.id: c for c in concepts}

    mastery_rows = list((await db.scalars(select(Mastery).where(Mastery.user_id == user_id))).all())
    mastery_map = {m.concept_id: m for m in mastery_rows}

    heatmap: list[HeatmapCellOut] = []
    mastered_count = 0
    p_l_sum = 0.0
    for c in concepts:
        m = mastery_map.get(c.id)
        p_l = m.p_l if m else DEFAULT_P_L0
        attempts = m.attempts if m else 0
        p_l_sum += p_l
        if p_l >= MASTERY_GATE:
            mastered_count += 1
        heatmap.append(
            HeatmapCellOut(
                concept_id=c.id,
                concept_name=c.name,
                topic_title=topic_titles.get(c.topic_id, "Topic"),
                p_l=p_l,
                attempts=attempts,
                status=mastery_status_label(p_l),
            )
        )

    overall_mastery = round(p_l_sum / len(concepts), 4) if concepts else 0.0

    # Per-concept mastery_history trend lines
    history_rows = list(
        (
            await db.scalars(
                select(MasteryHistory)
                .where(MasteryHistory.user_id == user_id)
                .order_by(MasteryHistory.id.asc())
            )
        ).all()
    )
    grouped_hist: dict[int, list[MasteryHistory]] = defaultdict(list)
    active_dates: set[date] = set()
    for h in history_rows:
        grouped_hist[h.concept_id].append(h)
        if h.source_event.startswith("quiz"):
            active_dates.add(h.created_at.date())

    trend_series: list[ConceptTrendOut] = []
    for cid, rows in grouped_hist.items():
        if cid not in concept_by_id:
            continue
        pts = [
            TrendPointOut(
                step=idx + 1,
                p_l=r.p_l,
                source_event=r.source_event,
                timestamp=r.created_at,
            )
            for idx, r in enumerate(rows)
        ]
        trend_series.append(
            ConceptTrendOut(concept_id=cid, concept_name=concept_by_id[cid].name, points=pts)
        )

    # Quiz accuracy + confidence-vs-competence scatter
    ans_rows = (
        await db.execute(
            select(Answer, Question)
            .join(Question, Answer.question_id == Question.id)
            .where(Answer.user_id == user_id)
            .order_by(Answer.id.desc())
        )
    ).all()

    total_answers = len(ans_rows)
    correct_count = sum(1 for ans, _ in ans_rows if ans.is_correct)
    quiz_accuracy = round(correct_count / total_answers, 4) if total_answers else 0.0

    scatter: list[ScatterPointOut] = []
    for ans, q in ans_rows:
        active_dates.add(ans.created_at.date())
        if ans.self_confidence is not None and q.concept_id in concept_by_id:
            p_l = mastery_map[q.concept_id].p_l if q.concept_id in mastery_map else DEFAULT_P_L0
            scatter.append(
                ScatterPointOut(
                    concept_name=concept_by_id[q.concept_id].name,
                    self_confidence=ans.self_confidence,
                    p_l_pct=int(round(p_l * 100)),
                    flag=classify_calibration(ans.self_confidence, p_l),
                )
            )

    return AnalyticsSummaryOut(
        overall_mastery=overall_mastery,
        mastered_count=mastered_count,
        total_concepts=len(concepts),
        quiz_accuracy=quiz_accuracy,
        total_answers=total_answers,
        study_streak_days=_compute_streak(active_dates),
        heatmap=heatmap,
        trend_series=trend_series,
        calibration_scatter=scatter[:40],
    )


def generate_progress_report_pdf(summary: AnalyticsSummaryOut, user_name: str) -> bytes:
    """Render a 1-page PDF Progress Report for final review / demo."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4

    y = height - 48
    c.setFont("Helvetica-Bold", 15)
    c.drawString(48, y, "Adaptive Socratic Learning — Learner Progress Report")
    y -= 20
    c.setFont("Helvetica", 10.5)
    c.drawString(48, y, f"Learner: {user_name}   |   Generated: {date.today().isoformat()}")
    y -= 14
    c.line(48, y, width - 48, y)
    y -= 24

    c.setFont("Helvetica-Bold", 11.5)
    c.drawString(48, y, "Summary Metrics")
    y -= 18
    c.setFont("Helvetica", 10)
    c.drawString(
        48,
        y,
        f"Overall Mastery: {round(summary.overall_mastery * 100)}%   |   "
        f"Mastered: {summary.mastered_count}/{summary.total_concepts}   |   "
        f"Quiz Accuracy: {round(summary.quiz_accuracy * 100)}% ({summary.total_answers} answers)   |   "
        f"Streak: {summary.study_streak_days} day(s)",
    )
    y -= 26

    c.setFont("Helvetica-Bold", 11.5)
    c.drawString(48, y, "Concept Mastery Breakdown")
    y -= 18
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(48, y, "Concept")
    c.drawString(265, y, "Topic")
    c.drawString(410, y, "P(L)")
    c.drawString(465, y, "Status")
    y -= 12
    c.line(48, y, width - 48, y)
    y -= 14

    c.setFont("Helvetica", 9.5)
    for cell in summary.heatmap[:24]:
        if y < 60:
            c.showPage()
            y = height - 54
            c.setFont("Helvetica", 9.5)
        c.drawString(48, y, cell.concept_name[:34])
        c.drawString(265, y, cell.topic_title[:24])
        c.drawString(410, y, f"{round(cell.p_l * 100)}%")
        c.drawString(465, y, cell.status)
        y -= 15

    c.save()
    return buf.getvalue()
