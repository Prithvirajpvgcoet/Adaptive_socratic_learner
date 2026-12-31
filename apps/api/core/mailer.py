"""Module 8 SMTP / MailHog daily reminder builder & APScheduler background job."""

from __future__ import annotations

import smtplib
from datetime import date
from email.message import EmailMessage

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.base import get_session_factory
from db.models import Concept, PlanTask, ReminderLog, StudyPlan, User
from settings import get_settings

_scheduler: AsyncIOScheduler | None = None


async def build_daily_digest(
    db: AsyncSession, user_id: int, target_date: date | None = None
) -> tuple[str, str, str]:
    """Compose today's study digest and check for 7/3/1-day exam deadline nudges."""
    today = target_date or date.today()
    tasks = list(
        (
            await db.scalars(
                select(PlanTask)
                .where(
                    PlanTask.user_id == user_id,
                    PlanTask.scheduled_date == today,
                    PlanTask.done.is_(False),
                )
                .order_by(PlanTask.priority_score.desc())
            )
        ).all()
    )
    concepts = {
        c.id: c.name
        for c in (await db.scalars(select(Concept))).all()
    }

    plans = list((await db.scalars(select(StudyPlan).where(StudyPlan.user_id == user_id))).all())
    nudge_kind = "daily_digest"
    nudge_line = ""
    for p in plans:
        days_left = (p.exam_date - today).days
        if days_left in {7, 3, 1}:
            nudge_kind = f"deadline_{days_left}d"
            nudge_line = f"DEADLINE ALERT: Only {days_left} day(s) remaining until your exam ({p.exam_date})!\n\n"
            break

    if tasks:
        task_lines = "\n".join(
            f"- [{t.task_kind.replace('_', ' ')}] {concepts.get(t.concept_id, 'Concept')} ({t.minutes} min)"
            for t in tasks
        )
    else:
        task_lines = "- No pending scheduled tasks for today. Open Socratic Tutor to practice a weak concept!"

    subject = (
        f"[Socratic Tutor] {nudge_kind.replace('_', ' ').title()} — Today's Study Tasks ({today.isoformat()})"
    )
    body = f"{nudge_line}Today's Study Plan ({today.isoformat()}):\n{task_lines}\n"
    return nudge_kind, subject, body


def _smtp_send_sync(to_email: str, subject: str, body: str) -> None:
    cfg = get_settings()
    msg = EmailMessage()
    msg["From"] = cfg.smtp_from
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=5) as server:
        if cfg.smtp_user and cfg.smtp_password:
            server.starttls()
            server.login(cfg.smtp_user, cfg.smtp_password)
        server.send_message(msg)


async def send_or_log_reminder(
    db: AsyncSession,
    *,
    user: User,
    kind: str,
    subject: str,
    body: str,
) -> ReminderLog:
    """Send reminder via SMTP if enabled, otherwise log cleanly in dev mode."""
    cfg = get_settings()
    delivery_status = "logged_dev"
    if cfg.smtp_enabled:
        try:
            _smtp_send_sync(user.email, subject, body)
            delivery_status = "sent"
        except Exception:
            delivery_status = "failed"

    log = ReminderLog(
        user_id=user.id,
        kind=kind,
        subject=subject[:250],
        body_preview=body[:1000],
        delivery_status=delivery_status,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)
    return log


async def _scheduled_digest_tick() -> None:
    """Hourly APScheduler tick dispatching digests to users whose notify_time hour matches."""
    from datetime import datetime

    current_hour = datetime.now().strftime("%H")
    factory = get_session_factory()
    async with factory() as db:
        users = list((await db.scalars(select(User).where(User.notify_enabled.is_(True)))).all())
        for user in users:
            if user.notify_time.startswith(current_hour):
                kind, subject, body = await build_daily_digest(db, user.id)
                await send_or_log_reminder(db, user=user, kind=kind, subject=subject, body=body)


def start_notification_scheduler() -> None:
    """Start APScheduler background job during FastAPI lifespan."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AsyncIOScheduler()
        _scheduler.add_job(_scheduled_digest_tick, "interval", hours=1, id="daily_digest_tick")
        _scheduler.start()


def stop_notification_scheduler() -> None:
    """Stop APScheduler cleanly on shutdown."""
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
