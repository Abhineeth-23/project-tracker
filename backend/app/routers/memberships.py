import time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import Principal, require_admin, require_staff, require_student
from ..database import get_db
from .users import _check_team

router = APIRouter(prefix="/api/memberships", tags=["Project memberships"])


def _response(m: models.Membership) -> schemas.MembershipResponse:
    return schemas.MembershipResponse(
        id=m.id,
        userId=m.userId,
        name=m.user.name,
        rollNumber=m.user.rollNumber,
        company=m.company,
        team=m.team,
        status=m.status,
        requestedAt=m.requestedAt,
        currentProjects=[o.company for o in m.user.memberships if o.status == models.APPROVED and o.id != m.id],
    )


@router.get("/pending", response_model=List[schemas.MembershipResponse], dependencies=[Depends(require_staff)])
def pending_requests(company: Optional[str] = None, db: Session = Depends(get_db)):
    """Requests waiting for the administrator, for one project or all of them"""
    query = db.query(models.Membership).filter_by(status=models.PENDING)
    if company:
        query = query.filter_by(projectId=models.get_project(db, company).id)
    return [_response(m) for m in query.order_by(models.Membership.requestedAt).all()]


@router.post("", response_model=schemas.MembershipResponse)
def request_to_join(
    data: schemas.MembershipRequest, principal: Principal = Depends(require_student), db: Session = Depends(get_db)
):
    """Ask to join another project. It stays pending until the administrator approves it."""
    project = models.get_project(db, data.company)
    if project.status != "active":
        raise HTTPException(status_code=400, detail=f"{project.name} is not accepting new members.")
    membership = db.query(models.Membership).filter_by(projectId=project.id, userId=principal.user.id).first()
    if membership and membership.status != models.REJECTED:
        state = "already a member of" if membership.status == models.APPROVED else "already waiting for approval in"
        raise HTTPException(status_code=400, detail=f"You are {state} {project.name}.")
    if not membership:
        membership = models.Membership(projectId=project.id, userId=principal.user.id)
        db.add(membership)
    membership.team = _check_team(db, project, data.team)
    membership.status = models.PENDING
    membership.requestedAt = int(time.time() * 1000)
    membership.decidedAt = None
    db.commit()
    return _response(membership)


@router.patch("/{membership_id}", response_model=schemas.MembershipResponse, dependencies=[Depends(require_admin)])
def decide_request(membership_id: int, data: schemas.MembershipDecision, db: Session = Depends(get_db)):
    membership = db.get(models.Membership, membership_id)
    if not membership or membership.status != models.PENDING:
        raise HTTPException(status_code=404, detail="This request is no longer pending.")
    membership.status = data.status
    membership.decidedAt = int(time.time() * 1000)
    db.commit()
    return _response(membership)
