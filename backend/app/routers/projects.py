import time
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import require_admin, require_staff
from ..database import get_db

router = APIRouter(prefix="/api/projects", tags=["Projects"])


def _check_name(db: Session, name: str, own_id: int | None = None) -> str:
    name = models.clean_name(name)
    existing = models.find_project(db, name)
    if existing and existing.id != own_id:
        raise HTTPException(status_code=400, detail=f"A project named '{existing.name}' already exists.")
    return name


@router.get("", response_model=List[schemas.ProjectResponse])
def list_active_projects(db: Session = Depends(get_db)):
    """Public: the registration form needs this before anyone can log in"""
    return db.query(models.Project).filter(models.Project.status == "active").order_by(models.Project.id).all()


@router.get("/all", response_model=List[schemas.ProjectStaffResponse], dependencies=[Depends(require_staff)])
def list_all_projects(db: Session = Depends(get_db)):
    """Active and archived projects, for administrators and viewers"""
    return db.query(models.Project).order_by(models.Project.id).all()


@router.post("", response_model=schemas.ProjectResponse, dependencies=[Depends(require_admin)])
def create_project(data: schemas.ProjectCreate, db: Session = Depends(get_db)):
    project = models.Project(
        name=_check_name(db, data.name),
        description=data.description.strip(),
        color=data.color,
        accent=data.accent,
        createdAt=int(time.time() * 1000),
    )
    db.add(project)
    db.flush()
    for team in dict.fromkeys(models.clean_name(t) for t in data.teams):
        db.add(models.Team(projectId=project.id, name=team))
    db.commit()
    return project


@router.put("/{project_id}", response_model=schemas.ProjectResponse, dependencies=[Depends(require_admin)])
def update_project(project_id: int, data: schemas.ProjectUpdate, db: Session = Depends(get_db)):
    """Edit, archive or restore a project. Projects are never deleted, so logs can't be lost."""
    project = db.get(models.Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    changes = data.model_dump(exclude_none=True)
    if "name" in changes:
        changes["name"] = _check_name(db, changes["name"], project.id)
    for field, value in changes.items():
        setattr(project, field, value)
    db.commit()
    return project
