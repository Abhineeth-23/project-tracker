import hmac
import time
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session, joinedload

from .. import auth, models, schemas
from ..auth import Principal, membership_in, require_admin, require_staff, require_student
from ..config import STAFF
from ..database import get_db

router = APIRouter(prefix="/api/users", tags=["Users"])


def _now() -> int:
    return int(time.time() * 1000)


def _clean_roll(roll: str) -> str:
    return roll.strip().upper()


def _check_team(db: Session, project: models.Project, team: Optional[str]) -> str:
    team = (team or "").strip()
    if team and not db.query(models.Team).filter_by(projectId=project.id, name=team).first():
        raise HTTPException(status_code=400, detail=f"Team '{team}' does not exist in {project.name}.")
    return team


def _member(m: models.Membership) -> schemas.UserResponse:
    return schemas.UserResponse(
        id=m.user.id, name=m.user.name, rollNumber=m.user.rollNumber, role=m.user.role, team=m.team, company=m.company
    )


def _session(user: models.User, with_token: bool = False) -> schemas.SessionResponse:
    first = next((m for m in user.memberships if m.status == models.APPROVED), None)
    return schemas.SessionResponse(
        id=user.id,
        name=user.name,
        rollNumber=user.rollNumber,
        role=user.role,
        team=first.team if first else "",
        company=first.company if first else None,
        projects=[
            schemas.MyProject(
                membershipId=m.id,
                company=m.company,
                team=m.team,
                status=m.status,
                color=m.project.color,
                accent=m.project.accent,
                archived=m.project.status != "active",
            )
            for m in user.memberships
        ],
        token=auth.student_token(user) if with_token else None,
    )


@router.post("/register", response_model=schemas.SessionResponse)
def register_user(user_data: schemas.UserCreate, db: Session = Depends(get_db)):
    """Create an account in the invite's project. Further projects need admin approval."""
    invite = models.open_invites(db).filter_by(token=user_data.invite).first()
    if not invite:
        raise HTTPException(
            status_code=403,
            detail=models.INVITE_CLOSED if user_data.invite else "Registration is by invite only. Ask the "
            "administrator for an invite link.",
        )
    roll = _clean_roll(user_data.rollNumber)
    if db.query(models.User).filter_by(rollNumber=roll).first():
        raise HTTPException(
            status_code=400,
            detail="Roll number already registered. Log in and use 'My Projects' to join another project.",
        )
    project = invite.project
    if project.status != "active":
        raise HTTPException(status_code=400, detail=f"{project.name} is not open for registration.")
    user = models.User(
        name=user_data.name, rollNumber=roll, passwordHash=auth.hash_password(user_data.password), createdAt=_now()
    )
    user.memberships.append(
        models.Membership(
            projectId=project.id,
            team=_check_team(db, project, invite.team or user_data.team),
            status=models.APPROVED,
            requestedAt=_now(),
            decidedAt=_now(),
        )
    )
    db.add(user)
    # Counted in the database, so simultaneous registrations can't go over the limit
    if not models.open_invites(db).filter_by(id=invite.id).update(
        {"uses": models.Invite.uses + 1}, synchronize_session=False
    ):
        db.rollback()
        raise HTTPException(status_code=403, detail=models.INVITE_CLOSED)
    db.commit()
    return _session(user, with_token=True)


@router.post("/admin-create-student", response_model=schemas.UserResponse, dependencies=[Depends(require_admin)])
def admin_create_student(user_data: schemas.AdminStudentCreate, db: Session = Depends(get_db)):
    """Add a student to a project. A roll number that already has an account is added to this project too."""
    project = models.get_project(db, user_data.company)
    team = _check_team(db, project, user_data.team)
    roll = _clean_roll(user_data.rollNumber)
    user = db.query(models.User).filter_by(rollNumber=roll).first()
    if not user:
        if not user_data.password:
            raise HTTPException(status_code=400, detail="A password is required for a new student.")
        user = models.User(
            name=user_data.name, rollNumber=roll, passwordHash=auth.hash_password(user_data.password), createdAt=_now()
        )
        db.add(user)
        db.flush()

    membership = db.query(models.Membership).filter_by(projectId=project.id, userId=user.id).first()
    if membership and membership.status == models.APPROVED:
        raise HTTPException(status_code=400, detail=f"{roll} is already in {project.name}.")
    if not membership:
        membership = models.Membership(projectId=project.id, userId=user.id, requestedAt=_now())
        db.add(membership)
    membership.team = team
    membership.status = models.APPROVED
    membership.decidedAt = _now()
    db.commit()
    return _member(membership)


@router.post("/login", response_model=schemas.SessionResponse)
def login_user(credentials: schemas.UserLogin, request: Request, db: Session = Depends(get_db)):
    throttle = auth.LoginThrottle(request, credentials.rollNumber)
    throttle.check()
    user = db.query(models.User).filter_by(rollNumber=_clean_roll(credentials.rollNumber)).first()
    if not auth.verify_student(user, credentials.password):
        throttle.failed()
        raise HTTPException(status_code=401, detail="Invalid roll number or password.")
    throttle.succeeded()
    return _session(user, with_token=True)


@router.post("/admin-login")
def admin_login(credentials: schemas.AdminLogin, request: Request):
    """Login for the workspace administrator and viewers"""
    throttle = auth.LoginThrottle(request, f"staff:{credentials.username}")
    throttle.check()
    account = STAFF.get(credentials.username)
    if not account or not hmac.compare_digest(credentials.password.encode(), account[0].encode()):
        throttle.failed()
        raise HTTPException(status_code=401, detail="Invalid admin or viewer credentials")
    throttle.succeeded()
    _, role, name = account
    return {
        "id": 0 if role == "admin" else -1,
        "name": name,
        "rollNumber": role.upper(),
        "team": "Management",
        "role": role,
        "token": auth.staff_token(credentials.username),
    }


@router.get("/me", response_model=schemas.SessionResponse)
def get_me(principal: Principal = Depends(require_student)):
    """The logged-in student and all their projects"""
    return _session(principal.user)


@router.patch("/me/team", response_model=schemas.SessionResponse)
def change_my_team(
    data: schemas.MembershipRequest, principal: Principal = Depends(require_student), db: Session = Depends(get_db)
):
    """Students may change their own team, and nothing else about their account"""
    project = models.get_project(db, data.company)
    membership_in(principal, project).team = _check_team(db, project, data.team)
    db.commit()
    return _session(principal.user)


@router.get("", response_model=List[schemas.UserResponse], include_in_schema=False)
@router.get("/", response_model=List[schemas.UserResponse])
def get_users(company: Optional[str] = None, _: Principal = Depends(require_staff), db: Session = Depends(get_db)):
    """Approved students of a project"""
    project = models.get_project(db, company)
    members = (
        db.query(models.Membership)
        .options(joinedload(models.Membership.user))
        .filter_by(projectId=project.id, status=models.APPROVED)
        .order_by(models.Membership.userId)
        .all()
    )
    return [_member(m) for m in members]


def _find_member(db: Session, user_id: int, company: Optional[str]) -> models.Membership:
    project = models.get_project(db, company)
    m = db.query(models.Membership).filter_by(projectId=project.id, userId=user_id, status=models.APPROVED).first()
    if not m:
        raise HTTPException(status_code=404, detail="User not found")
    return m


@router.put("/{user_id}", response_model=schemas.UserResponse, dependencies=[Depends(require_admin)])
def update_user(
    user_id: int, user_update: schemas.UserUpdate, company: Optional[str] = None, db: Session = Depends(get_db)
):
    """Name, roll number and password apply to the whole account; team applies to this project"""
    membership = _find_member(db, user_id, company)
    user = membership.user
    if user_update.name is not None:
        user.name = user_update.name
    if user_update.rollNumber is not None:
        roll = _clean_roll(user_update.rollNumber)
        if db.query(models.User).filter(models.User.rollNumber == roll, models.User.id != user.id).first():
            raise HTTPException(status_code=400, detail=f"Roll number {roll} belongs to another student.")
        user.rollNumber = roll
    if user_update.team is not None and user_update.team != membership.team:
        membership.team = _check_team(db, membership.project, user_update.team)
    if user_update.password:
        user.passwordHash = auth.hash_password(user_update.password)
    db.commit()
    return _member(membership)


@router.delete("/{user_id}", dependencies=[Depends(require_admin)])
def remove_user(user_id: int, company: Optional[str] = None, db: Session = Depends(get_db)):
    """Remove a student from this project. The account goes too once they are in no other project."""
    membership = _find_member(db, user_id, company)
    user = membership.user
    if any(m.status == models.APPROVED for m in user.memberships if m.id != membership.id):
        user.memberships.remove(membership)
        message = f"Student removed from {membership.project.name}"
    else:
        db.delete(user)
        message = "Student deleted"
    db.commit()
    return {"message": message}
