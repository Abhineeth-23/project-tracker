import time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import Principal, membership_in, readable_project, require_admin, require_student
from ..database import get_db

router = APIRouter(prefix="/api/logs", tags=["Logs"])


@router.get("", response_model=List[schemas.LogResponse], include_in_schema=False)
@router.get("/", response_model=List[schemas.LogResponse])
def get_logs(project: models.Project = Depends(readable_project), db: Session = Depends(get_db)):
    return db.query(models.Log).filter_by(projectId=project.id).order_by(models.Log.timestamp.desc()).all()


def _writable(principal: Principal, company: Optional[str], db: Session) -> models.Membership:
    membership = membership_in(principal, models.get_project(db, company))
    if membership.project.status != "active":
        raise HTTPException(status_code=409, detail=f"{membership.company} is archived, so logs can't be changed.")
    return membership


@router.post("", response_model=schemas.LogResponse, include_in_schema=False)
@router.post("/", response_model=schemas.LogResponse)
def create_log(log: schemas.LogCreate, principal: Principal = Depends(require_student), db: Session = Depends(get_db)):
    membership = _writable(principal, log.company, db)
    # Locking the membership makes two simultaneous submits take turns, so the second one sees the first
    db.query(models.Membership.id).filter_by(id=membership.id).with_for_update().one()
    if (
        db.query(models.Log.id)
        .filter_by(projectId=membership.projectId, rollNumber=principal.user.rollNumber, date=log.date)
        .first()
    ):
        raise HTTPException(
            status_code=409, detail=f"You already have a log for {log.date}. Submit again to update it."
        )
    new_log = models.Log(
        projectId=membership.projectId,
        userId=principal.user.id,
        name=principal.user.name,
        rollNumber=principal.user.rollNumber,
        team=membership.team or "",
        hours=log.hours or [],
        todayLog=log.todayLog or "",
        tomorrowGoal=log.tomorrowGoal or "",
        date=log.date,
        timestamp=int(time.time() * 1000),
        suggestionType=log.suggestionType,
        suggestionDescription=log.suggestionDescription,
        suggestionDeadline=log.suggestionDeadline,
        suggestionStatus="Pending",
    )
    db.add(new_log)
    db.commit()
    return new_log


@router.put("/{log_id}", response_model=schemas.LogResponse)
def update_log(
    log_id: int,
    log_update: schemas.LogCreate,
    company: Optional[str] = None,
    principal: Principal = Depends(require_student),
    db: Session = Depends(get_db),
):
    """Update one of your own logs"""
    membership = _writable(principal, company or log_update.company, db)
    db_log = (
        db.query(models.Log)
        .filter_by(id=log_id, projectId=membership.projectId, rollNumber=principal.user.rollNumber)
        .first()
    )
    if not db_log:
        raise HTTPException(status_code=404, detail="Log not found")
    db_log.hours = log_update.hours or []
    db_log.todayLog = log_update.todayLog
    db_log.tomorrowGoal = log_update.tomorrowGoal
    for field in ("suggestionType", "suggestionDescription", "suggestionDeadline"):
        if field in log_update.model_fields_set:
            setattr(db_log, field, getattr(log_update, field))
    db.commit()
    return db_log


@router.patch(
    "/{log_id}/suggestion-status", response_model=schemas.LogResponse, dependencies=[Depends(require_admin)]
)
def update_suggestion_status(
    log_id: int,
    status_update: schemas.SuggestionStatusUpdate,
    company: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Update the status of a suggestion/feature request"""
    project = models.get_project(db, company)
    db_log = db.query(models.Log).filter_by(id=log_id, projectId=project.id).first()
    if not db_log:
        raise HTTPException(status_code=404, detail="Log not found")
    db_log.suggestionStatus = status_update.status
    db.commit()
    return db_log
