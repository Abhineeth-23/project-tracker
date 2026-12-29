from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..auth import readable_project, require_admin
from ..database import get_db

router = APIRouter(prefix="/api/holidays", tags=["Holidays"])


@router.get("", response_model=List[schemas.HolidayResponse], include_in_schema=False)
@router.get("/", response_model=List[schemas.HolidayResponse])
def get_holidays(project: models.Project = Depends(readable_project), db: Session = Depends(get_db)):
    """Fetch all declared holidays for the project"""
    return db.query(models.Holiday).filter_by(projectId=project.id).order_by(models.Holiday.date.desc()).all()


@router.post("", response_model=schemas.HolidayResponse, include_in_schema=False, dependencies=[Depends(require_admin)])
@router.post("/", response_model=schemas.HolidayResponse, dependencies=[Depends(require_admin)])
def create_holiday(holiday: schemas.HolidayCreate, db: Session = Depends(get_db)):
    """Declare a new holiday"""
    project = models.get_project(db, holiday.company)
    if db.query(models.Holiday).filter_by(projectId=project.id, date=holiday.date).first():
        raise HTTPException(status_code=400, detail=f"A holiday is already declared on this date for {project.name}.")
    new_holiday = models.Holiday(projectId=project.id, date=holiday.date, name=holiday.name)
    db.add(new_holiday)
    db.commit()
    return new_holiday


@router.delete("/{holiday_id}", dependencies=[Depends(require_admin)])
def delete_holiday(holiday_id: int, company: Optional[str] = None, db: Session = Depends(get_db)):
    """Delete a holiday"""
    project = models.get_project(db, company)
    holiday = db.query(models.Holiday).filter_by(id=holiday_id, projectId=project.id).first()
    if not holiday:
        raise HTTPException(status_code=404, detail="Holiday not found")
    db.delete(holiday)
    db.commit()
    return {"message": "Holiday removed successfully"}
