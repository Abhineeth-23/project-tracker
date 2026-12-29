"""Runs against a throwaway database: SQLite by default, or an EMPTY one named in TEST_DATABASE_URL."""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp(prefix="tracker-tests-")
os.environ.update(
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{Path(_tmp, 'test.db').as_posix()}",
    AUTH_SECRET="test-secret-" + "x" * 40,
    ADMIN_USERNAME="admin",
    ADMIN_PASSWORD="admin-password",
    VIEWER_USERNAME="viewer",
    VIEWER_PASSWORD="viewer-password",
    ALLOW_LEGACY_MIGRATION="1",
    SUPABASE_URL="",  # never touch the real bucket
    SUPABASE_KEY="",
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.chdir(_tmp)  # uploads/ is relative

from sqlalchemy import text  # noqa: E402

from app.database import engine  # noqa: E402

ID = "SERIAL PRIMARY KEY" if engine.dialect.name == "postgresql" else "INTEGER PRIMARY KEY"
USERS = [  # id, name, roll, team, role, password
    (15, "Deepika", "23E51A6783", "OCR", "student", "deepika-pw"),
    (22, "Pallavi", "24E51A6633", "FHIR", "student", "pallavi-pw"),
    (30, "Lower Case", " 24e51a6699 ", "", "user", "lower-pw"),
    (31, "Escalated", "24E51A6000", "OCR", "admin", "esc-pw"),
    (32, "No Roll", None, "OCR", "student", "x"),
]
SUCCEED_USERS = [
    (1, "Sam", "24E51A7001", "Full Stack", "student", "sam-pw"),
    (15, "Same Id", "24E51A7002", "AI & ML", "student", "same-pw"),
    (16, "Pallavi", "24E51A6633", "AI & ML", "student", "other-pw"),
]
LOGS = [  # id, userId, name, roll, team, hours, date, suggestion, status
    (1, 15, "Deepika", "23E51A6783", "OCR", [1, 2, 3], "2026-12-01", "Add search", "Pending"),
    (2, 15, "Deepika", "23E51A6783", "OCR", [1], "2026-12-02", None, "Pending"),
    (3, 22, "Pallavi", "24E51A6633", "FHIR", [1, 2], "2026-12-01", "Done idea", "Resolved"),
    (4, 22, "Pallavi", "24E51A6633", "FHIR", [], "2026-12-02", None, None),
    (9, 99, "Left", "OLDSTUDENT", "OCR", [4, 5], "2026-12-03", None, "Pending"),
    (10, 30, "Lower Case", "24e51a6699", "OCR", None, "2026-11-01", None, "Pending"),
]
SUCCEED_LOGS = [(1, 1, "Sam", "24E51A7001", "Full Stack", [1, 2, 3, 4], "2026-12-01", None, "Pending")]


def _legacy_tables(conn):
    for prefix, users, logs, teams in (
        ("callhealth", USERS, LOGS, ["OCR", "FHIR"]),
        ("succeed", SUCCEED_USERS, SUCCEED_LOGS, ["Full Stack", "AI & ML"]),
    ):
        for ddl in (
            f'CREATE TABLE {prefix}_users (id {ID}, name VARCHAR, "rollNumber" VARCHAR UNIQUE, team VARCHAR, '
            f'role VARCHAR, "createdAt" BIGINT, password VARCHAR, company VARCHAR)',
            f"CREATE TABLE {prefix}_teams (id {ID}, name VARCHAR UNIQUE, company VARCHAR)",
            f'CREATE TABLE {prefix}_logs (id {ID}, "userId" INTEGER, name VARCHAR, "rollNumber" VARCHAR, '
            f'team VARCHAR, hours JSON, "todayLog" VARCHAR, "tomorrowGoal" VARCHAR, date VARCHAR, timestamp BIGINT, '
            f"suggestiontype VARCHAR, suggestiondescription VARCHAR, suggestiondeadline VARCHAR, "
            f"suggestionstatus VARCHAR, company VARCHAR)",
            f"CREATE TABLE {prefix}_holidays (id {ID}, date VARCHAR, name VARCHAR, company VARCHAR)",
            f"CREATE TABLE {prefix}_moms (id {ID}, date VARCHAR, agenda VARCHAR, attendees VARCHAR, content VARCHAR, "
            f"created_by VARCHAR, file_name VARCHAR, file_path VARCHAR, company VARCHAR)",
        ):
            conn.execute(text(ddl))
        for u in users:
            conn.execute(
                text(f"INSERT INTO {prefix}_users VALUES (:a,:b,:c,:d,:e,1,:f,'x')"), dict(zip("abcdef", u))
            )
        for i, team in enumerate(teams, 1):
            conn.execute(text(f"INSERT INTO {prefix}_teams VALUES (:i,:t,'x')"), {"i": i, "t": team})
        for l in logs:
            values = dict(zip("abcdefghi", l), f=json.dumps(l[5]))
            conn.execute(
                text(f"INSERT INTO {prefix}_logs VALUES (:a,:b,:c,:d,:e,:f,'did','next',:g,1,'Suggestion',:h,NULL,:i,'x')"),
                values,
            )
        conn.execute(text(f"INSERT INTO {prefix}_holidays VALUES (1,'2026-12-25','Christmas','x')"))
        conn.execute(
            text(f"INSERT INTO {prefix}_moms VALUES (1,'2026-12-01',:a,'','<p>hi</p>','Admin',NULL,NULL,'x')"),
            {"a": f"{prefix} kickoff"},
        )


with engine.begin() as _conn:
    _legacy_tables(_conn)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402  (importing it runs the migration)


class Api:
    """A client logged in as one person"""

    def __init__(self, token=None):
        self.http = TestClient(app, headers={"Authorization": f"Bearer {token}"} if token else {})

    def __call__(self, method, url, expect=200, **kwargs):
        r = self.http.request(method, url, follow_redirects=False, **kwargs)
        assert r.status_code == expect, f"{method} {url} -> {r.status_code}: {r.text}"
        return r.json() if "json" in r.headers.get("content-type", "") else r


def staff(name):
    r = Api()("POST", "/api/users/admin-login", json={"username": name, "password": f"{name}-password"})
    return Api(r["token"])


def student(roll, password):
    return Api(Api()("POST", "/api/users/login", json={"rollNumber": roll, "password": password})["token"])


@pytest.fixture
def anon():
    return Api()


@pytest.fixture
def admin():
    return staff("admin")


@pytest.fixture
def viewer():
    return staff("viewer")
