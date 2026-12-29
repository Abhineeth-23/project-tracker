from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from .. import models, schemas
from ..auth import require_staff
from ..database import get_db

router = APIRouter(prefix="/api/overview", tags=["Global overview"])

SHORTAGE_BELOW = 75
OPEN_STATUSES = ("Pending", "In Progress")


def _round(value: float) -> int:
    """Round halves up, like Math.round in the project Reports tab"""
    return int(value + 0.5)


def _average(values: list[int]) -> int:
    return _round(sum(values) / len(values)) if values else 0


def _counts(query) -> dict[int, int]:
    return defaultdict(int, {project_id: count for project_id, count in query.all()})


@router.get("", response_model=schemas.OverviewResponse, dependencies=[Depends(require_staff)])
def get_overview(
    start: date, end: date, today: date, include_archived: bool = False, db: Session = Depends(get_db)
):
    """Every project and student in one place.

    Attendance uses the same rule as a project's Reports tab: days the student logged hours, out of the days
    anyone in that project submitted a log.
    """
    if start > end:
        raise HTTPException(status_code=400, detail="The start date must be before the end date.")
    if (end - start).days > 1100:
        raise HTTPException(status_code=400, detail="Please choose a range of three years or less.")
    first, last, today_str = start.isoformat(), end.isoformat(), today.isoformat()

    query = db.query(models.Project).order_by(models.Project.id)
    if not include_archived:
        query = query.filter_by(status="active")
    projects = query.all()
    ids = [p.id for p in projects]
    Log, Membership = models.Log, models.Membership

    members = (
        db.query(Membership)
        .options(joinedload(Membership.user))
        .filter(Membership.projectId.in_(ids), Membership.status == models.APPROVED)
        .all()
    )
    logs = (
        db.query(Log.projectId, Log.rollNumber, Log.date, Log.hours)
        .filter(Log.projectId.in_(ids), Log.date >= first, Log.date <= last)
        .all()
    )
    last_logs = {
        (pid, roll): day
        for pid, roll, day in db.query(Log.projectId, Log.rollNumber, func.max(Log.date))
        .filter(Log.projectId.in_(ids))
        .group_by(Log.projectId, Log.rollNumber)
    }
    logged_today = {
        (pid, roll)
        for pid, roll in db.query(Log.projectId, Log.rollNumber).filter(
            Log.projectId.in_(ids), Log.date == today_str
        )
    }
    teams = _counts(db.query(models.Team.projectId, func.count()).group_by(models.Team.projectId))
    pending = _counts(
        db.query(Membership.projectId, func.count())
        .filter(Membership.status == models.PENDING)
        .group_by(Membership.projectId)
    )
    suggestions = _counts(
        db.query(Log.projectId, func.count())
        .filter(
            func.coalesce(Log.suggestionDescription, "") != "",
            func.coalesce(Log.suggestionStatus, "Pending").in_(OPEN_STATUSES),
        )
        .group_by(Log.projectId)
    )

    log_dates, log_counts, total_hours = defaultdict(set), defaultdict(int), defaultdict(int)
    hours_by_day = defaultdict(lambda: defaultdict(int))
    student_days = defaultdict(lambda: defaultdict(int))
    for pid, roll, day, slots in logs:
        hours = len(slots) if isinstance(slots, list) else 0
        log_dates[pid].add(day)
        log_counts[pid] += 1
        total_hours[pid] += hours
        hours_by_day[day][pid] += hours
        student_days[pid, roll][day] += hours

    calendar_days = (end - start).days + 1
    working_days = {pid: len(log_dates[pid]) or calendar_days for pid in ids}
    names = {p.id: p.name for p in projects}

    students = []
    for m in members:
        key = (m.projectId, m.user.rollNumber)
        days = student_days.get(key, {})
        present = sum(1 for h in days.values() if h > 0)
        students.append(
            schemas.StudentStats(
                rollNumber=m.user.rollNumber,
                name=m.user.name,
                projectId=m.projectId,
                company=names[m.projectId],
                team=m.team,
                presentDays=present,
                workingDays=working_days[m.projectId],
                totalHours=sum(days.values()),
                attendance=_round(present / working_days[m.projectId] * 100),
                loggedToday=key in logged_today,
                lastLogDate=last_logs.get(key),
            )
        )
    students.sort(key=lambda s: (s.company.lower(), -s.attendance, -s.totalHours, s.rollNumber))

    stats = []
    for p in projects:
        own = [s for s in students if s.projectId == p.id]
        stats.append(
            schemas.ProjectStats(
                **schemas.ProjectResponse.model_validate(p).model_dump(),
                teams=teams[p.id],
                students=len(own),
                pendingRequests=pending[p.id],
                loggedToday=sum(s.loggedToday for s in own),
                totalHours=total_hours[p.id],
                logCount=log_counts[p.id],
                workingDays=len(log_dates[p.id]),
                avgAttendance=_average([s.attendance for s in own]),
                shortage=sum(s.attendance < SHORTAGE_BELOW for s in own),
                openSuggestions=suggestions[p.id],
                lastLogDate=max((d for (pid, _), d in last_logs.items() if pid == p.id and d), default=None),
            )
        )

    return schemas.OverviewResponse(
        totals=schemas.OverviewTotals(
            projects=len(projects),
            students=len({s.rollNumber for s in students}),
            loggedToday=len({s.rollNumber for s in students if s.loggedToday}),
            totalHours=sum(p.totalHours for p in stats),
            avgAttendance=_average([s.attendance for s in students]),
            openSuggestions=sum(p.openSuggestions for p in stats),
            pendingRequests=sum(p.pendingRequests for p in stats),
        ),
        projects=stats,
        students=students,
        trend=[schemas.TrendPoint(date=day, hours=dict(by)) for day, by in sorted(hours_by_day.items())],
    )
