from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_admin
from ..database import get_db

router = APIRouter(prefix="/api/teams", tags=["Teams"])


@router.get("", response_model=List[schemas.TeamResponse], include_in_schema=False)
@router.get("/", response_model=List[schemas.TeamResponse])
def get_teams(company: Optional[str] = None, db: Session = Depends(get_db)):
    """Public: team names only"""
    project = models.get_project(db, company)
    return db.query(models.Team).filter_by(projectId=project.id).order_by(models.Team.name.asc()).all()


@router.post("", response_model=schemas.TeamResponse, include_in_schema=False, dependencies=[Depends(require_admin)])
@router.post("/", response_model=schemas.TeamResponse, dependencies=[Depends(require_admin)])
def create_team(team_data: schemas.TeamCreate, db: Session = Depends(get_db)):
    project = models.get_project(db, team_data.company)
    name = models.clean_name(team_data.name)
    if db.query(models.Team).filter_by(projectId=project.id, name=name).first():
        raise HTTPException(status_code=400, detail=f"Team '{name}' already exists in {project.name}")
    team = models.Team(projectId=project.id, name=name)
    db.add(team)
    db.commit()
    return team


@router.delete("/{team_id}", dependencies=[Depends(require_admin)])
def delete_team(team_id: int, company: Optional[str] = None, db: Session = Depends(get_db)):
    project = models.get_project(db, company)
    team = db.query(models.Team).filter_by(id=team_id, projectId=project.id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    db.query(models.Membership).filter_by(projectId=project.id, team=team.name).update({"team": ""})
    db.query(models.Invite).filter_by(projectId=project.id, team=team.name).update({"team": ""})
    db.delete(team)
    db.commit()
    return {"message": "Team deleted successfully"}
