"""Dynamic Task Scheduler router (Module 7): create, replan, tick tasks, and .ics export."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.scheduler import export_plan_to_ics, generate_schedule
from db.base import get_db
from db.models import Concept, ConceptEdge, Mastery, PlanTask, StudyPlan, Topic, User
from deps import get_current_user
from schemas.m7 import PlanCreateRequest, PlanTaskOut, StudyPlanOut, TaskDonePatchRequest

router = APIRouter(tags=["plans"])


async def _serialize_plan(db: AsyncSession, plan: StudyPlan, user_id: int) -> StudyPlanOut:
    topic = await db.scalar(select(Topic).where(Topic.id == plan.topic_id))
    concepts = list((await db.scalars(select(Concept).where(Concept.topic_id == plan.topic_id))).all())
    concept_names = {c.id: c.name for c in concepts}

    tasks = list(
        (
            await db.scalars(
                select(PlanTask)
                .where(PlanTask.plan_id == plan.id, PlanTask.user_id == user_id)
                .order_by(PlanTask.scheduled_date.asc(), PlanTask.priority_score.desc(), PlanTask.id.asc())
            )
        ).all()
    )

    tasks_out = [
        PlanTaskOut(
            id=t.id,
            concept_id=t.concept_id,
            concept_name=concept_names.get(t.concept_id, f"Concept #{t.concept_id}"),
            scheduled_date=t.scheduled_date,
            minutes=t.minutes,
            task_kind=t.task_kind,
            priority_score=t.priority_score,
            done=t.done,
        )
        for t in tasks
    ]
    total_mins = sum(t.minutes for t in tasks)

    return StudyPlanOut(
        id=plan.id,
        topic_id=plan.topic_id,
        topic_title=topic.title if topic else "Topic",
        exam_date=plan.exam_date,
        daily_minutes=plan.daily_minutes,
        impossible_deadline=plan.impossible_deadline,
        warning_message=plan.warning_message,
        total_scheduled_minutes=total_mins,
        tasks=tasks_out,
        created_at=plan.created_at,
    )


async def _load_topic_inputs(db: AsyncSession, topic_id: int, user_id: int):
    topic = await db.scalar(select(Topic).where(Topic.id == topic_id, Topic.user_id == user_id))
    if topic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found.")
    concepts = list((await db.scalars(select(Concept).where(Concept.topic_id == topic.id))).all())
    edges = list((await db.scalars(select(ConceptEdge).where(ConceptEdge.topic_id == topic.id))).all())
    mastery_rows = list((await db.scalars(select(Mastery).where(Mastery.user_id == user_id))).all())
    mastery_map = {m.concept_id: m.p_l for m in mastery_rows}
    stability_map = {m.concept_id: m.stability_days for m in mastery_rows}
    return topic, concepts, edges, mastery_map, stability_map


@router.post("/plans", response_model=StudyPlanOut, status_code=status.HTTP_201_CREATED)
async def create_study_plan(
    payload: PlanCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StudyPlanOut:
    """Create a deadline-aware spaced-repetition study plan for a topic."""
    topic, concepts, edges, mastery_map, stability_map = await _load_topic_inputs(
        db, payload.topic_id, current_user.id
    )
    today = date.today()
    if payload.exam_date < today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="exam_date cannot be in the past.",
        )

    topic.exam_date = payload.exam_date
    specs, impossible, warning = generate_schedule(
        concepts=concepts,
        edges=edges,
        mastery_map=mastery_map,
        stability_map=stability_map,
        start_date=today,
        exam_date=payload.exam_date,
        daily_minutes=payload.daily_minutes,
    )

    plan = StudyPlan(
        user_id=current_user.id,
        topic_id=topic.id,
        exam_date=payload.exam_date,
        daily_minutes=payload.daily_minutes,
        impossible_deadline=impossible,
        warning_message=warning,
    )
    db.add(plan)
    await db.flush()

    for spec in specs:
        db.add(
            PlanTask(
                plan_id=plan.id,
                user_id=current_user.id,
                concept_id=spec.concept_id,
                scheduled_date=spec.scheduled_date,
                minutes=spec.minutes,
                task_kind=spec.task_kind,
                priority_score=spec.priority_score,
                done=False,
            )
        )

    await db.commit()
    await db.refresh(plan)
    return await _serialize_plan(db, plan, current_user.id)


@router.get("/plans", response_model=list[StudyPlanOut])
async def list_plans(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[StudyPlanOut]:
    """List all study plans for the learner."""
    rows = list(
        (
            await db.scalars(
                select(StudyPlan)
                .where(StudyPlan.user_id == current_user.id)
                .order_by(StudyPlan.id.desc())
            )
        ).all()
    )
    return [await _serialize_plan(db, p, current_user.id) for p in rows]


@router.get("/plans/{plan_id}", response_model=StudyPlanOut)
async def get_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StudyPlanOut:
    """Fetch a single study plan with all scheduled tasks."""
    plan = await db.scalar(
        select(StudyPlan).where(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id)
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found.")
    return await _serialize_plan(db, plan, current_user.id)


@router.post("/plans/{plan_id}/replan", response_model=StudyPlanOut)
async def replan_study_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StudyPlanOut:
    """Keep completed tasks, drop uncompleted tasks, and reschedule from today to exam_date."""
    plan = await db.scalar(
        select(StudyPlan).where(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id)
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found.")

    done_concept_ids = set(
        (
            await db.scalars(
                select(PlanTask.concept_id).where(
                    PlanTask.plan_id == plan.id,
                    PlanTask.done.is_(True),
                    PlanTask.task_kind == "learn",
                )
            )
        ).all()
    )
    await db.execute(
        delete(PlanTask).where(PlanTask.plan_id == plan.id, PlanTask.done.is_(False))
    )

    _, concepts, edges, mastery_map, stability_map = await _load_topic_inputs(
        db, plan.topic_id, current_user.id
    )
    specs, impossible, warning = generate_schedule(
        concepts=concepts,
        edges=edges,
        mastery_map=mastery_map,
        stability_map=stability_map,
        start_date=date.today(),
        exam_date=max(date.today(), plan.exam_date),
        daily_minutes=plan.daily_minutes,
        skip_concept_ids=done_concept_ids,
    )
    plan.impossible_deadline = impossible
    plan.warning_message = warning

    for spec in specs:
        db.add(
            PlanTask(
                plan_id=plan.id,
                user_id=current_user.id,
                concept_id=spec.concept_id,
                scheduled_date=spec.scheduled_date,
                minutes=spec.minutes,
                task_kind=spec.task_kind,
                priority_score=spec.priority_score,
                done=False,
            )
        )

    await db.commit()
    await db.refresh(plan)
    return await _serialize_plan(db, plan, current_user.id)


@router.patch("/plans/tasks/{task_id}", response_model=PlanTaskOut)
async def update_task_done(
    task_id: int,
    payload: TaskDonePatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlanTaskOut:
    """Tick a scheduled task complete or incomplete."""
    task = await db.scalar(
        select(PlanTask).where(PlanTask.id == task_id, PlanTask.user_id == current_user.id)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan task not found.")
    task.done = payload.done
    await db.commit()
    await db.refresh(task)

    concept = await db.scalar(select(Concept).where(Concept.id == task.concept_id))
    return PlanTaskOut(
        id=task.id,
        concept_id=task.concept_id,
        concept_name=concept.name if concept else f"Concept #{task.concept_id}",
        scheduled_date=task.scheduled_date,
        minutes=task.minutes,
        task_kind=task.task_kind,
        priority_score=task.priority_score,
        done=task.done,
    )


@router.get("/plans/{plan_id}/ics")
async def download_plan_ics(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export study plan events as a standard .ics file for Google/Outlook/Apple Calendar."""
    plan = await db.scalar(
        select(StudyPlan).where(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id)
    )
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found.")

    topic = await db.scalar(select(Topic).where(Topic.id == plan.topic_id))
    concepts = list((await db.scalars(select(Concept).where(Concept.topic_id == plan.topic_id))).all())
    concept_names = {c.id: c.name for c in concepts}
    tasks = list(
        (
            await db.scalars(
                select(PlanTask)
                .where(PlanTask.plan_id == plan.id)
                .order_by(PlanTask.scheduled_date.asc(), PlanTask.id.asc())
            )
        ).all()
    )
    ics_bytes = export_plan_to_ics(plan, tasks, concept_names, topic.title if topic else "Study Plan")
    return Response(
        content=ics_bytes,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="study_plan_{plan.id}.ics"'},
    )


@router.post("/calendar/connect")
async def connect_calendar(
    current_user: User = Depends(get_current_user),
) -> dict[str, str]:
    """Report calendar sync status (.ics always active; Google OAuth optional)."""
    return {
        "status": "ics_ready",
        "detail": (
            f"ICS calendar export is active for {current_user.email}. "
            "Download any plan via GET /plans/{id}/ics to import into Google Calendar."
        ),
    }
