import re
import time
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import JSON, BigInteger, Column, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Session, relationship

from .database import Base

APPROVED = "approved"
PENDING = "pending"
REJECTED = "rejected"

INVITE_CLOSED = "This invite link has expired or has already been used. Ask the administrator for a new one."

DEFAULT_COLOR = "#193099"
DEFAULT_ACCENT = "#6fb733"


class Project(Base):
    """A project (company workspace). Everything else is scoped to one by projectId."""
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    description = Column(String, default="", nullable=False)
    color = Column(String, default=DEFAULT_COLOR, nullable=False)
    accent = Column(String, default=DEFAULT_ACCENT, nullable=False)
    status = Column(String, default="active", nullable=False)  # active | archived
    rollOrder = Column(JSON, default=list)  # roll numbers listed first in attendance exports
    createdAt = Column(BigInteger)


class User(Base):
    """One account per student, however many projects they belong to."""
    __tablename__ = "tracker_users"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    rollNumber = Column(String, unique=True, index=True, nullable=False)
    role = Column(String, default="student", nullable=False)
    passwordHash = Column(String, nullable=False)
    createdAt = Column(BigInteger)
    memberships = relationship(
        "Membership", back_populates="user", cascade="all, delete-orphan", order_by="Membership.id"
    )


class ProjectScoped:
    @property
    def company(self):
        return self.project.name


class Membership(Base, ProjectScoped):
    __tablename__ = "project_memberships"
    __table_args__ = (UniqueConstraint("projectId", "userId"),)
    id = Column(Integer, primary_key=True)
    projectId = Column(Integer, ForeignKey("projects.id"), index=True, nullable=False)
    userId = Column(Integer, ForeignKey("tracker_users.id", ondelete="CASCADE"), index=True, nullable=False)
    team = Column(String, default="")
    status = Column(String, default=PENDING, nullable=False)
    requestedAt = Column(BigInteger)
    decidedAt = Column(BigInteger, nullable=True)
    project = relationship("Project")
    user = relationship("User", back_populates="memberships")


class Team(Base, ProjectScoped):
    __tablename__ = "project_teams"
    __table_args__ = (UniqueConstraint("projectId", "name"),)
    id = Column(Integer, primary_key=True)
    projectId = Column(Integer, ForeignKey("projects.id"), index=True, nullable=False)
    name = Column(String, nullable=False)
    project = relationship("Project")


class Invite(Base, ProjectScoped):
    """A link that lets up to maxUses new students register for one project."""
    __tablename__ = "project_invites"
    id = Column(Integer, primary_key=True)
    token = Column(String, unique=True, nullable=False)
    projectId = Column(Integer, ForeignKey("projects.id"), index=True, nullable=False)
    team = Column(String, default="", nullable=False)  # empty: the student picks
    maxUses = Column(Integer, default=1, nullable=False)
    uses = Column(Integer, default=0, nullable=False)
    createdAt = Column(BigInteger, nullable=False)
    expiresAt = Column(BigInteger, nullable=False)
    project = relationship("Project")


class Log(Base, ProjectScoped):
    __tablename__ = "project_logs"
    id = Column(Integer, primary_key=True)
    projectId = Column(Integer, ForeignKey("projects.id"), index=True, nullable=False)
    userId = Column(Integer)
    name = Column(String)
    rollNumber = Column(String, index=True)
    team = Column(String)
    hours = Column(JSON)
    todayLog = Column(String)
    tomorrowGoal = Column(String)
    date = Column(String, index=True)
    timestamp = Column(BigInteger)
    suggestionType = Column(String, nullable=True)
    suggestionDescription = Column(String, nullable=True)
    suggestionDeadline = Column(String, nullable=True)
    suggestionStatus = Column(String, default="Pending")
    project = relationship("Project")


class Holiday(Base, ProjectScoped):
    __tablename__ = "project_holidays"
    id = Column(Integer, primary_key=True)
    projectId = Column(Integer, ForeignKey("projects.id"), index=True, nullable=False)
    date = Column(String, index=True)
    name = Column(String)
    project = relationship("Project")


class MoM(Base, ProjectScoped):
    __tablename__ = "project_moms"
    id = Column(Integer, primary_key=True)
    projectId = Column(Integer, ForeignKey("projects.id"), index=True, nullable=False)
    date = Column(String)
    agenda = Column(String)
    attendees = Column(String, nullable=True)
    content = Column(String, nullable=True)
    created_by = Column(String)
    file_name = Column(String, nullable=True)
    file_path = Column(String, nullable=True)
    project = relationship("Project")


def open_invites(db: Session):
    """Invites that can still be used"""
    return db.query(Invite).filter(Invite.uses < Invite.maxUses, Invite.expiresAt > int(time.time() * 1000))


def clean_name(name: Optional[str]) -> str:
    return re.sub(r"\s+", " ", name or "").strip()


def find_project(db: Session, company: Optional[str]) -> Optional[Project]:
    return db.query(Project).filter(func.lower(Project.name) == clean_name(company).lower()).first()


def get_project(db: Session, company: Optional[str]) -> Project:
    """Resolve a project by name. Unknown names are an error, never a fallback."""
    if not clean_name(company):
        raise HTTPException(status_code=400, detail="A project (company) is required.")
    project = find_project(db, company)
    if not project:
        raise HTTPException(status_code=404, detail=f"Project '{company}' not found.")
    return project
