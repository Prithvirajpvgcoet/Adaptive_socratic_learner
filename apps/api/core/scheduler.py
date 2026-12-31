"""Module 7 Dynamic Task Scheduler: forgetting curve R=e^(-t/s), priority, replanning, .ics."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

import networkx as nx
from icalendar import Calendar, Event

from core.bkt import DEFAULT_P_L0, MASTERY_GATE
from core.graph import ensure_dag, topological_order
from db.models import Concept, ConceptEdge, PlanTask, StudyPlan


@dataclass(slots=True)
class ScheduledTaskSpec:
    concept_id: int
    scheduled_date: date
    minutes: int
    task_kind: str
    priority_score: float


def retention_score(days_since_review: float, stability_days: float) -> float:
    """Compute memory retention R = e^(-t/s)."""
    t = max(0.0, float(days_since_review))
    s = max(0.25, float(stability_days))
    return round(math.exp(-t / s), 4)


def update_stability(stability_days: float, correct: bool) -> float:
    """Grow stability by 1.5x on pass and shrink by 0.6x on miss."""
    factor = 1.5 if correct else 0.6
    return round(max(0.5, min(60.0, stability_days * factor)), 2)


def compute_priority(p_l: float, importance: int, days_left: int, retention: float = 1.0) -> float:
    """Priority = (1 - P(L)) * importance / days_left, boosted when retention decays."""
    base = (max(0.05, 1.0 - p_l) * max(1, importance)) / max(1, days_left)
    return round(base * (1.0 + max(0.0, 1.0 - retention)), 4)


def generate_schedule(
    *,
    concepts: list[Concept],
    edges: list[ConceptEdge],
    mastery_map: dict[int, float],
    stability_map: dict[int, float],
    start_date: date,
    exam_date: date,
    daily_minutes: int,
    skip_concept_ids: set[int] | None = None,
) -> tuple[list[ScheduledTaskSpec], bool, str | None]:
    """Generate a capacity-respecting, topologically ordered, deadline-aware schedule."""
    if not concepts:
        return [], False, None

    total_days = max(1, (exam_date - start_date).days + 1)
    available_budget = total_days * daily_minutes

    g = nx.DiGraph()
    for c in concepts:
        g.add_node(c.id)
    for e in edges:
        if e.from_concept_id in g and e.to_concept_id in g:
            g.add_edge(e.from_concept_id, e.to_concept_id)
    dag = ensure_dag(g)
    topo_ids = topological_order(dag)

    by_id = {c.id: c for c in concepts}
    done_skip = skip_concept_ids or set()

    # Reserve last 15% of days (at least 1 day if total_days >= 4) for final revision
    revision_days = max(1, round(total_days * 0.15)) if total_days >= 4 else 0
    learn_days = max(1, total_days - revision_days)

    work_items: list[tuple[int, int, float, int]] = []
    required_minutes = 0
    for cid in topo_ids:
        if cid in done_skip:
            continue
        c = by_id[cid]
        p_l = mastery_map.get(cid, DEFAULT_P_L0)
        stability = stability_map.get(cid, 2.0)
        if p_l >= MASTERY_GATE:
            continue
        importance = 1 + len(nx.descendants(dag, cid))
        ret = retention_score(1.0, stability)
        prio = compute_priority(p_l, importance, total_days, ret)
        needed = max(15, int(round(c.est_minutes * (1.0 - p_l * 0.5))))
        required_minutes += needed
        work_items.append((cid, needed, prio, importance))

    # If everything is already >= 80%, schedule light spaced-repetition reviews
    if not work_items:
        for cid in topo_ids:
            if cid in done_skip:
                continue
            work_items.append((cid, 20, 0.2, 1))
            required_minutes += 20

    impossible = required_minutes > available_budget
    warning = (
        f"Required study (~{required_minutes} min) exceeds available capacity "
        f"({available_budget} min across {total_days} day(s)). Increase daily minutes or focus on root gaps."
        if impossible
        else None
    )

    # Allocate learning tasks in topological order across [0 .. learn_days - 1]
    day_remaining = [daily_minutes] * total_days
    tasks: list[ScheduledTaskSpec] = []
    day_idx = 0

    for cid, needed, prio, _ in work_items:
        rem = needed
        while rem > 0 and day_idx < learn_days:
            if day_remaining[day_idx] < 15:
                day_idx += 1
                continue
            alloc = min(rem, day_remaining[day_idx])
            tasks.append(
                ScheduledTaskSpec(
                    concept_id=cid,
                    scheduled_date=start_date + timedelta(days=day_idx),
                    minutes=alloc,
                    task_kind="learn",
                    priority_score=prio,
                )
            )
            day_remaining[day_idx] -= alloc
            rem -= alloc
            if day_remaining[day_idx] < 15:
                day_idx += 1

    # Schedule spaced-repetition reviews for weak items on remaining learn capacity
    if learn_days >= 3:
        for cid, _, prio, _ in sorted(work_items, key=lambda x: x[2], reverse=True):
            for r_day in range(learn_days - 1, -1, -1):
                if day_remaining[r_day] >= 20:
                    tasks.append(
                        ScheduledTaskSpec(
                            concept_id=cid,
                            scheduled_date=start_date + timedelta(days=r_day),
                            minutes=20,
                            task_kind="spaced_review",
                            priority_score=round(prio * 0.9, 4),
                        )
                    )
                    day_remaining[r_day] -= 20
                    break

    # Fill reserved final 15% revision days with highest-priority concepts
    if revision_days > 0:
        rev_candidates = sorted(work_items, key=lambda x: x[2], reverse=True)
        c_idx = 0
        for r_day in range(learn_days, total_days):
            while day_remaining[r_day] >= 20 and rev_candidates:
                cid, _, prio, _ = rev_candidates[c_idx % len(rev_candidates)]
                alloc = min(30, day_remaining[r_day])
                tasks.append(
                    ScheduledTaskSpec(
                        concept_id=cid,
                        scheduled_date=start_date + timedelta(days=r_day),
                        minutes=alloc,
                        task_kind="final_revision",
                        priority_score=prio,
                    )
                )
                day_remaining[r_day] -= alloc
                c_idx += 1
                if c_idx >= len(rev_candidates) * 2:
                    break

    tasks.sort(key=lambda t: (t.scheduled_date, -t.priority_score))
    return tasks, impossible, warning


def export_plan_to_ics(
    plan: StudyPlan,
    tasks: list[PlanTask],
    concept_names: dict[int, str],
    topic_title: str,
) -> bytes:
    """Export study plan tasks as an RFC 5545 .ics calendar file."""
    cal = Calendar()
    cal.add("prodid", "-//Adaptive Socratic Learning Platform//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", f"Study Plan: {topic_title}")

    for task in tasks:
        ev = Event()
        cname = concept_names.get(task.concept_id, f"Concept #{task.concept_id}")
        kind_label = task.task_kind.replace("_", " ").title()
        ev.add("uid", f"socratic-plan-{plan.id}-task-{task.id}@socratic.local")
        ev.add("summary", f"[{kind_label}] {cname} ({task.minutes}m)")
        ev.add(
            "description",
            f"Topic: {topic_title}\nConcept: {cname}\nType: {kind_label}\nPriority: {task.priority_score}",
        )
        dt_start = datetime.combine(task.scheduled_date, time(18, 0), tzinfo=timezone.utc)
        ev.add("dtstart", dt_start)
        ev.add("dtend", dt_start + timedelta(minutes=task.minutes))
        cal.add_component(ev)

    return cal.to_ical()
