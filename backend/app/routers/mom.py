import os
import time
import shutil
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session
from typing import List, Optional
from supabase import create_client, Client

from .. import models, schemas
from ..auth import Principal, check_file_ticket, file_ticket, readable_project, require_admin
from ..database import get_db

router = APIRouter(prefix="/api/mom", tags=["Minutes of Meeting"])

# --- SUPABASE INITIALIZATION ---
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
BUCKET_NAME = "moms"

UPLOAD_DIR = "uploads/mom"
os.makedirs(UPLOAD_DIR, exist_ok=True)

if SUPABASE_URL and SUPABASE_KEY:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
else:
    supabase = None
    print("WARNING: Supabase keys not found in environment. Using local storage.")

@router.get("", response_model=List[schemas.MoMResponse], include_in_schema=False)
@router.get("/", response_model=List[schemas.MoMResponse])
def get_moms(project: models.Project = Depends(readable_project), db: Session = Depends(get_db)):
    """Fetch the project's MoMs, ordered by newest first"""
    return (
        db.query(models.MoM)
        .filter_by(projectId=project.id)
        .order_by(models.MoM.date.desc(), models.MoM.id.desc())
        .all()
    )

@router.post("/text", response_model=schemas.MoMResponse)
def create_text_mom(mom: schemas.MoMCreateText, admin: Principal = Depends(require_admin), db: Session = Depends(get_db)):
    """Create a new MoM using manual text entry"""
    project = models.get_project(db, mom.company)
    new_mom = models.MoM(
        projectId=project.id,
        date=mom.date,
        agenda=mom.agenda,
        attendees=mom.attendees,
        content=mom.content,
        created_by=admin.name
    )
    db.add(new_mom)
    db.commit()
    return new_mom

@router.post("/upload", response_model=schemas.MoMResponse)
def upload_file_mom(
    date: str = Form(...),
    agenda: str = Form(...),
    attendees: str = Form(""),
    company: str = Form(...),
    file: UploadFile = File(...),
    admin: Principal = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Create a new MoM by uploading a file"""
    project = models.get_project(db, company)
    original_name = os.path.basename((file.filename or "file").replace("\\", "/"))
    if supabase:
        file_path = f"{int(time.time())}_{original_name.replace(' ', '_')}"
        supabase.storage.from_(BUCKET_NAME).upload(
            path=file_path,
            file=file.file.read(),
            file_options={"content-type": file.content_type}
        )
    else:
        file_path = os.path.join(UPLOAD_DIR, f"{int(time.time())}_{original_name}")
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

    new_mom = models.MoM(
        projectId=project.id,
        date=date,
        agenda=agenda,
        attendees=attendees,
        file_path=file_path,
        file_name=original_name,
        created_by=admin.name
    )
    db.add(new_mom)
    db.commit()
    return new_mom

def _find_mom(db: Session, project: models.Project, mom_id: int) -> models.MoM:
    mom = db.query(models.MoM).filter_by(id=mom_id, projectId=project.id).first()
    if not mom:
        raise HTTPException(status_code=404, detail="MoM not found")
    return mom

@router.get("/{mom_id}/link")
def get_file_link(mom_id: int, project: models.Project = Depends(readable_project), db: Session = Depends(get_db)):
    """A five-minute link to the file, because a browser tab can't send the login token"""
    mom = _find_mom(db, project, mom_id)
    return {"url": f"/api/mom/download/{mom.id}?ticket={file_ticket(mom.id)}"}

@router.get("/download/{mom_id}")
def view_mom_file(mom_id: int, ticket: str = "", db: Session = Depends(get_db)):
    """View or download an uploaded MoM file"""
    check_file_ticket(ticket, mom_id)
    mom = db.get(models.MoM, mom_id)
    if not mom or not mom.file_path:
        raise HTTPException(status_code=404, detail="File record not found in database")
    
    if supabase:
        public_url = supabase.storage.from_(BUCKET_NAME).get_public_url(mom.file_path)
        return RedirectResponse(url=public_url)
    if not os.path.exists(mom.file_path):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path=mom.file_path, 
        filename=mom.file_name,
        content_disposition_type="inline" 
    )

@router.delete("/{mom_id}", dependencies=[Depends(require_admin)])
def delete_mom(mom_id: int, company: Optional[str] = None, db: Session = Depends(get_db)):
    """Delete an MoM record and its file"""
    mom = _find_mom(db, models.get_project(db, company), mom_id)
    if mom.file_path:
        if supabase:
            try:
                supabase.storage.from_(BUCKET_NAME).remove([mom.file_path])
            except Exception as e:
                print(f"Failed to delete file from Supabase: {e}")
        elif os.path.exists(mom.file_path):
            os.remove(mom.file_path)
        
    db.delete(mom)
    db.commit()
    return {"message": "MoM deleted successfully"}
