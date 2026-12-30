import secrets
import time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_admin
from ..database import get_db
from .users import _check_team

router = APIRouter(prefix="/api/invites", tags=["Invites"])

DAY = 24 * 3600 * 1000


@router.get("", response_model=List[schemas.InviteResponse], dependencies=[Depends(require_admin)])
def list_invites(company: Optional[str] = None, db: Session = Depends(get_db)):
    """Invites of a project that can still be used. Admin only: anyone holding a token can register."""
    project = models.get_project(db, company)
    return models.open_invites(db).filter_by(projectId=project.id).order_by(models.Invite.id.desc()).all()


@router.post("", response_model=schemas.InviteResponse, dependencies=[Depends(require_admin)])
def create_invite(data: schemas.InviteCreate, db: Session = Depends(get_db)):
    project = models.get_project(db, data.company)
    if project.status != "active":
        raise HTTPException(status_code=400, detail=f"{project.name} is archived.")
    now = int(time.time() * 1000)
    invite = models.Invite(
        token=secrets.token_urlsafe(24),
        projectId=project.id,
        team=_check_team(db, project, data.team),
        maxUses=data.maxUses,
        createdAt=now,
        expiresAt=now + data.days * DAY,
    )
    db.add(invite)
    db.commit()
    return invite


@router.delete("/{invite_id}", dependencies=[Depends(require_admin)])
def revoke_invite(invite_id: int, db: Session = Depends(get_db)):
    """The link stops working. Students who already registered with it are not affected."""
    invite = db.get(models.Invite, invite_id)
    if not invite:
        raise HTTPException(status_code=404, detail="Invite not found")
    db.delete(invite)
    db.commit()
    return {"message": "Invite revoked"}


@router.get("/{token}", response_model=schemas.InvitePublic)
def read_invite(token: str, db: Session = Depends(get_db)):
    """Public: tells the registration form which project the link is for"""
    invite = models.open_invites(db).filter_by(token=token).first()
    if not invite or invite.project.status != "active":
        raise HTTPException(status_code=404, detail=models.INVITE_CLOSED)
    teams = []
    if not invite.team:
        teams = [t.name for t in db.query(models.Team).filter_by(projectId=invite.projectId).order_by(models.Team.name)]
    return schemas.InvitePublic(company=invite.company, team=invite.team, teams=teams)
