from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Day = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]
NewPassword = Annotated[str, StringConstraints(min_length=6, max_length=72)]


class FromORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Projects ---
class ProjectCreate(BaseModel):
    name: Name
    description: str = ""
    color: HexColor = "#193099"
    accent: HexColor = "#6fb733"
    teams: List[Name] = []


class ProjectUpdate(BaseModel):
    name: Optional[Name] = None
    description: Optional[str] = None
    color: Optional[HexColor] = None
    accent: Optional[HexColor] = None
    status: Optional[Literal["active", "archived"]] = None


class ProjectResponse(FromORM):
    id: int
    name: str
    description: str
    color: str
    accent: str
    status: str


class ProjectStaffResponse(ProjectResponse):
    rollOrder: Optional[List[str]] = None


# --- Users ---
class UserCreate(BaseModel):
    """The project comes from the invite, and so does the team if the invite sets one."""
    invite: str = ""
    name: Name
    rollNumber: Name
    team: Optional[str] = ""
    password: NewPassword


class AdminStudentCreate(BaseModel):
    """The password is only needed for a brand-new account, not when adding an existing student."""
    name: Name
    rollNumber: Name
    team: Optional[str] = ""
    company: str
    password: Optional[NewPassword] = None


class UserLogin(BaseModel):
    rollNumber: str
    password: str


class AdminLogin(BaseModel):
    username: str
    password: str


class UserUpdate(BaseModel):
    name: Optional[Name] = None
    rollNumber: Optional[Name] = None
    team: Optional[str] = None
    password: Optional[NewPassword] = None


class UserResponse(BaseModel):
    id: int
    name: Optional[str] = ""
    rollNumber: str
    team: Optional[str] = ""
    company: str
    role: str


class MyProject(BaseModel):
    membershipId: int
    company: str
    team: Optional[str] = ""
    status: str
    color: str
    accent: str
    archived: bool


class SessionResponse(BaseModel):
    """The logged-in user. company/team describe their first approved project."""
    id: int
    name: Optional[str] = ""
    rollNumber: str
    role: str
    team: Optional[str] = ""
    company: Optional[str] = None
    projects: List[MyProject] = []
    token: Optional[str] = None


# --- Memberships ---
class MembershipRequest(BaseModel):
    company: str
    team: Optional[str] = ""


class MembershipDecision(BaseModel):
    status: Literal["approved", "rejected"]


class MembershipResponse(BaseModel):
    id: int
    userId: int
    name: Optional[str] = ""
    rollNumber: str
    company: str
    team: Optional[str] = ""
    status: str
    requestedAt: Optional[int] = None
    currentProjects: List[str] = []


# --- Invites ---
class InviteCreate(BaseModel):
    company: str
    team: Optional[str] = ""
    maxUses: int = Field(default=1, ge=1, le=500)
    days: int = Field(default=7, ge=1, le=90)


class InviteResponse(FromORM):
    id: int
    token: str
    company: str
    team: str
    maxUses: int
    uses: int
    expiresAt: int


class InvitePublic(BaseModel):
    """What the registration form shows. teams is empty when the invite already sets the team."""
    company: str
    team: str
    teams: List[str]


# --- Logs ---
class LogCreate(BaseModel):
    """Who wrote the log comes from the login, not from the request body."""
    company: Optional[str] = None
    hours: Optional[List[int]] = []
    todayLog: Optional[str] = ""
    tomorrowGoal: Optional[str] = ""
    date: Day
    suggestionType: Optional[str] = None
    suggestionDescription: Optional[str] = None
    suggestionDeadline: Optional[str] = None


class LogResponse(FromORM):
    id: int
    userId: Optional[int] = None
    name: Optional[str] = ""
    rollNumber: Optional[str] = ""
    team: Optional[str] = ""
    company: str
    hours: Optional[List[int]] = []
    todayLog: Optional[str] = ""
    tomorrowGoal: Optional[str] = ""
    date: Optional[str] = ""
    timestamp: Optional[int] = None
    suggestionType: Optional[str] = None
    suggestionDescription: Optional[str] = None
    suggestionDeadline: Optional[str] = None
    suggestionStatus: Optional[str] = "Pending"


class SuggestionStatusUpdate(BaseModel):
    status: Literal["Pending", "In Progress", "Resolved", "Rejected"]


# --- Holidays ---
class HolidayCreate(BaseModel):
    date: Day
    name: Name
    company: str


class HolidayResponse(FromORM):
    id: int
    date: Optional[str] = ""
    name: Optional[str] = ""
    company: str


# --- Minutes of meeting ---
class MoMCreateText(BaseModel):
    date: Day
    agenda: str
    attendees: Optional[str] = ""
    content: str
    company: str


class MoMResponse(FromORM):
    id: int
    date: Optional[str] = ""
    agenda: Optional[str] = ""
    created_by: Optional[str] = ""
    attendees: Optional[str] = None
    content: Optional[str] = None
    file_name: Optional[str] = None
    company: str


# --- Teams ---
class TeamCreate(BaseModel):
    name: Name
    company: str


class TeamResponse(FromORM):
    id: int
    name: str
    company: str


# --- Global overview ---
class ProjectStats(ProjectResponse):
    teams: int
    students: int
    pendingRequests: int
    loggedToday: int
    totalHours: int
    logCount: int
    workingDays: int
    avgAttendance: int
    shortage: int
    openSuggestions: int
    lastLogDate: Optional[str] = None


class StudentStats(BaseModel):
    rollNumber: str
    name: Optional[str] = ""
    projectId: int
    company: str
    team: Optional[str] = ""
    presentDays: int
    workingDays: int
    totalHours: int
    attendance: int
    loggedToday: bool
    lastLogDate: Optional[str] = None


class OverviewTotals(BaseModel):
    projects: int
    students: int
    loggedToday: int
    totalHours: int
    avgAttendance: int
    openSuggestions: int
    pendingRequests: int


class TrendPoint(BaseModel):
    date: str
    hours: dict[int, int] = Field(description="Hours per project id")


class OverviewResponse(BaseModel):
    totals: OverviewTotals
    projects: List[ProjectStats]
    students: List[StudentStats]
    trend: List[TrendPoint]
