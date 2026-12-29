"""Creates the tables and, the first time, moves the old per-project tables into the shared ones.

Runs on every start, in one transaction. If anything doesn't add up it raises, nothing is saved and the app
doesn't start, so the previous deployment keeps running. The old tables are only ever read.

The move only runs on Render (or with ALLOW_LEGACY_MIGRATION=1). Started from a developer's machine against the
live database, it would copy the data while the old site was still adding to it, and miss whatever came later.
"""
import os
import time
from collections import Counter

from sqlalchemy import MetaData, Table, func, inspect, select, text
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session

from . import models
from .auth import hash_password
from .database import Base, engine

LOCK_ID = 7203401  # any constant: stops two workers migrating at once
UNUSABLE_PASSWORD = "!"

# Attendance exports have always listed these CallHealth students first, in this order.
CALLHEALTH_ROLL_ORDER = [
    "25E51M0503", "24E51A6634", "24E51A6614", "24E51A6633",
    "24E51A6628", "24E51A6641", "24E51A6609", "24E51A6665",
    "23E51A6650", "23E51A6783", "24E55A0312", "23E51A67C5",
    "23E51A0561", "23E51A0508", "23E51A6708", "23E51A6711",
    "24E55A6604", "23E51A0514", "23E51A6799", "23E51A0503",
    "24E51A6618", "24E51A6650", "23E51A05G4", "23E51A6673",
]

ORIGINAL_PROJECTS = [
    {
        "prefix": "callhealth",
        "name": "CallHealth",
        "description": "Digital Health Services, FHIR integrations, OCR automation, and clinical systems tracker.",
        "color": "#193099",
        "accent": "#6fb733",
        "rollOrder": CALLHEALTH_ROLL_ORDER,
        "teams": [
            "Blood Connect", "Prachtiz", "CHAV", "Automation", "Ambulance Connect", "Audit",
            "CHID", "FHIR", "MIRTH Connect", "Digi Yatra", "OCR", "ChatBot",
        ],
    },
    {
        "prefix": "succeed",
        "name": "Succeed International",
        "description": "Global Enterprise Software, Cloud Engineering, Full-Stack solutions, "
                       "and modern software delivery.",
        "color": "#1e40af",
        "accent": "#3b82f6",
        "rollOrder": [],
        "teams": ["Full Stack", "AI & ML", "Cloud Architecture", "QA & Testing"],
    },
]


def _roll(value) -> str:
    return (value or "").strip().upper()


def _hours(value) -> int:
    return len(value) if isinstance(value, list) else 0


class LegacyMigration:
    """CallHealth rows keep their ids. Succeed rows are shifted past them, because both sets started at 1."""

    def __init__(self, conn: Connection, db: Session):
        self.conn = conn
        self.db = db
        self.metadata = MetaData()
        self.accounts: dict[str, models.User] = {}
        self.expected: Counter = Counter()

    def rows(self, prefix: str, kind: str) -> list:
        table = Table(f"{prefix}_{kind}", self.metadata, autoload_with=self.conn)
        return self.conn.execute(select(table).order_by(table.c.id)).mappings().all()

    def offset(self, model) -> int:
        self.db.flush()
        return self.db.query(func.max(model.id)).scalar() or 0

    def run(self, projects: list[tuple[models.Project, str]]) -> None:
        for project, prefix in projects:
            self.copy_users(project, prefix)
            self.copy_teams(project, prefix)
            self.copy_logs(project, prefix)
            self.copy_rows(project, prefix, "holidays", models.Holiday, ["date", "name"])
            self.copy_rows(
                project, prefix, "moms", models.MoM,
                ["date", "agenda", "attendees", "content", "created_by", "file_name", "file_path"],
            )
        self.db.flush()
        self.verify([p for p, _ in projects])

    def copy_users(self, project, prefix):
        shift = self.offset(models.User)
        joined = set()
        for r in self.rows(prefix, "users"):
            roll = _roll(r["rollNumber"])
            if not roll:
                print(f"[migrate] WARNING: skipped {prefix}_users id={r['id']}: no roll number, so it could not log in")
                continue
            if r["role"] in ("admin", "viewer"):
                print(f"[migrate] WARNING: {prefix}_users id={r['id']} had role '{r['role']}' and is now a student")
            user = self.accounts.get(roll)
            if not user:
                user = models.User(
                    id=r["id"] + shift,
                    name=r["name"],
                    rollNumber=roll,
                    passwordHash=hash_password(r["password"]) if r["password"] else UNUSABLE_PASSWORD,
                    createdAt=r["createdAt"],
                )
                self.db.add(user)
                self.accounts[roll] = user
            if roll in joined:
                print(f"[migrate] WARNING: merged duplicate {prefix}_users id={r['id']} into account {user.id}")
                continue
            joined.add(roll)
            user.memberships.append(
                models.Membership(
                    projectId=project.id, team=(r["team"] or "").strip(), status=models.APPROVED,
                    requestedAt=r["createdAt"], decidedAt=r["createdAt"],
                )
            )
        self.expected[project.id, "members"] = len(joined)

    def copy_teams(self, project, prefix):
        shift = self.offset(models.Team)
        seen = set()
        for r in self.rows(prefix, "teams"):
            name = (r["name"] or "").strip()
            if name and name not in seen:
                seen.add(name)
                self.db.add(models.Team(id=r["id"] + shift, projectId=project.id, name=name))
        self.expected[project.id, "teams"] = len(seen)

    def copy_logs(self, project, prefix):
        shift = self.offset(models.Log)
        for r in self.rows(prefix, "logs"):
            roll = _roll(r["rollNumber"])
            account = self.accounts.get(roll)
            self.db.add(
                models.Log(
                    id=r["id"] + shift,
                    projectId=project.id,
                    userId=account.id if account else None,
                    name=r["name"],
                    rollNumber=roll,
                    team=r["team"],
                    hours=r["hours"],
                    todayLog=r["todayLog"],
                    tomorrowGoal=r["tomorrowGoal"],
                    date=r["date"],
                    timestamp=r["timestamp"],
                    suggestionType=r["suggestiontype"],
                    suggestionDescription=r["suggestiondescription"],
                    suggestionDeadline=r["suggestiondeadline"],
                    suggestionStatus=r["suggestionstatus"] or "Pending",
                )
            )
            self.expected[project.id, "logs"] += 1
            self.expected[project.id, "hours"] += _hours(r["hours"])

    def copy_rows(self, project, prefix, kind, model, columns):
        shift = self.offset(model)
        for r in self.rows(prefix, kind):
            self.db.add(model(id=r["id"] + shift, projectId=project.id, **{c: r[c] for c in columns}))
            self.expected[project.id, kind] += 1

    def verify(self, projects):
        kinds = {
            "members": models.Membership, "teams": models.Team, "logs": models.Log,
            "holidays": models.Holiday, "moms": models.MoM,
        }
        for project in projects:
            found = {k: self.db.query(m).filter_by(projectId=project.id).count() for k, m in kinds.items()}
            found["hours"] = sum(
                _hours(h) for (h,) in self.db.query(models.Log.hours).filter_by(projectId=project.id)
            )
            expected = {k: self.expected[project.id, k] for k in found}
            if found != expected:
                raise RuntimeError(f"Migration of {project.name} doesn't match: expected {expected}, found {found}")
            print(f"[migrate] {project.name}: {found}")


def _sync_sequences(conn: Connection) -> None:
    """Rows were inserted with explicit ids, so tell Postgres where to continue"""
    for table in Base.metadata.tables.values():
        conn.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('\"{table.name}\"', 'id'), "
                f'(SELECT COALESCE(MAX(id), 1) FROM "{table.name}"), (SELECT COUNT(*) > 0 FROM "{table.name}"))'
            )
        )


def _check_migration_allowed() -> None:
    if not (os.environ.get("RENDER") or os.environ.get("ALLOW_LEGACY_MIGRATION") == "1"):
        raise RuntimeError(
            "This database still has the old per-project tables. Deploy this version to migrate it, or use a "
            "different DATABASE_URL for local work. To migrate from here, stop the old site first and set "
            "ALLOW_LEGACY_MIGRATION=1."
        )


def prepare_database() -> None:
    with engine.begin() as conn:
        postgres = conn.dialect.name == "postgresql"
        if postgres:
            conn.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": LOCK_ID})
        Base.metadata.create_all(conn)
        db = Session(bind=conn, join_transaction_mode="create_savepoint")
        if db.query(models.Project).count():
            return

        has_legacy_tables = inspect(conn).has_table("callhealth_users")
        if has_legacy_tables:
            _check_migration_allowed()

        projects = []
        for spec in ORIGINAL_PROJECTS:
            fields = {k: v for k, v in spec.items() if k not in ("prefix", "teams")}
            project = models.Project(**fields, createdAt=int(time.time() * 1000))
            db.add(project)
            db.flush()
            projects.append((project, spec))

        if has_legacy_tables:
            LegacyMigration(conn, db).run([(p, spec["prefix"]) for p, spec in projects])
        else:
            for project, spec in projects:
                db.add_all(models.Team(projectId=project.id, name=name) for name in spec["teams"])
        db.commit()
        if postgres:
            _sync_sequences(conn)
