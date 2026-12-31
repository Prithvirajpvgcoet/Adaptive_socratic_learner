"""Notification & Analytics Hub router (Module 8): charts, PDF report, SMTP reminders."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.analytics import build_analytics_summary, generate_progress_report_pdf
from core.mailer import build_daily_digest, send_or_log_reminder
from db.base import get_db
from db.models import ReminderLog, User
from deps import get_current_user
from schemas.m8 import (
    AnalyticsSummaryOut,
    NotifyPrefsOut,
    NotifyPrefsPatchRequest,
    ReminderOut,
)

router = APIRouter(tags=["analytics-notifications"])


@router.get("/analytics/summary", response_model=AnalyticsSummaryOut)
async def get_analytics_summary(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AnalyticsSummaryOut:
    """Return mastery heat-map, mastery_history trend lines, scatter, accuracy, and streak."""
    return await build_analytics_summary(db, current_user.id)


@router.get("/analytics/report.pdf")
async def download_progress_report_pdf(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generate and download a one-click PDF progress report for the learner."""
    summary = await build_analytics_summary(db, current_user.id)
    pdf_bytes = generate_progress_report_pdf(summary, current_user.name)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="socratic_progress_report.pdf"'},
    )


@router.get("/notifications/preferences", response_model=NotifyPrefsOut)
async def get_notify_preferences(
    current_user: User = Depends(get_current_user),
) -> NotifyPrefsOut:
    """Return learner's daily reminder time and toggle state."""
    return NotifyPrefsOut(
        notify_time=current_user.notify_time,
        notify_enabled=current_user.notify_enabled,
    )


@router.patch("/notifications/preferences", response_model=NotifyPrefsOut)
async def update_notify_preferences(
    payload: NotifyPrefsPatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotifyPrefsOut:
    """Update learner's daily reminder schedule."""
    current_user.notify_time = payload.notify_time
    current_user.notify_enabled = payload.notify_enabled
    await db.commit()
    await db.refresh(current_user)
    return NotifyPrefsOut(
        notify_time=current_user.notify_time,
        notify_enabled=current_user.notify_enabled,
    )


@router.post("/notifications/send-now", response_model=ReminderOut)
async def send_digest_now(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReminderOut:
    """Immediately compose and send (or log in dev) today's study reminder email."""
    kind, subject, body = await build_daily_digest(db, current_user.id)
    log = await send_or_log_reminder(
        db, user=current_user, kind=kind, subject=subject, body=body
    )
    return ReminderOut(
        id=log.id,
        kind=log.kind,
        subject=log.subject,
        body_preview=log.body_preview,
        delivery_status=log.delivery_status,
        sent_at=log.sent_at,
    )


@router.get("/notifications/history", response_model=list[ReminderOut])
async def list_reminder_history(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ReminderOut]:
    """List recent reminder dispatches for the learner."""
    rows = list(
        (
            await db.scalars(
                select(ReminderLog)
                .where(ReminderLog.user_id == current_user.id)
                .order_by(ReminderLog.id.desc())
                .limit(20)
            )
        ).all()
    )
    return [
        ReminderOut(
            id=r.id,
            kind=r.kind,
            subject=r.subject,
            body_preview=r.body_preview,
            delivery_status=r.delivery_status,
            sent_at=r.sent_at,
        )
        for r in rows
    ]
