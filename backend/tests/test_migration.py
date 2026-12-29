import pytest
from sqlalchemy import create_engine, text

from app import bootstrap, models
from app.bootstrap import prepare_database
from app.database import SessionLocal, engine


def by_id(rows):
    return {r["id"]: r for r in rows}


def test_callhealth_ids_and_details_are_unchanged(admin):
    users = by_id(admin("GET", "/api/users?company=CallHealth"))
    assert (users[15]["name"], users[15]["rollNumber"], users[15]["team"]) == ("Deepika", "23E51A6783", "OCR")
    assert (users[22]["name"], users[22]["rollNumber"], users[22]["team"]) == ("Pallavi", "24E51A6633", "FHIR")
    assert users[30]["rollNumber"] == "24E51A6699"
    assert 32 not in users  # had no roll number
    logs = by_id(admin("GET", "/api/logs?company=CallHealth"))
    assert set(logs) >= {1, 2, 3, 4, 9, 10}
    assert logs[1]["hours"] == [1, 2, 3] and logs[1]["userId"] == 15


def test_succeed_rows_are_separate_and_logs_follow_their_student(admin):
    users = {u["rollNumber"]: u for u in admin("GET", "/api/users?company=Succeed%20International")}
    assert {"24E51A7001", "24E51A7002", "24E51A6633"} <= set(users)
    assert users["24E51A7002"]["id"] != 15
    assert users["24E51A6633"]["id"] == 22  # one account in both projects
    log = next(
        l for l in admin("GET", "/api/logs?company=succeed international") if l["rollNumber"] == "24E51A7001"
    )
    assert log["userId"] == users["24E51A7001"]["id"] and log["hours"] == [1, 2, 3, 4]


def test_no_migrated_account_is_staff_and_passwords_are_hashed():
    with SessionLocal() as db:
        users = db.query(models.User).filter(models.User.id < 60).all()
        assert {u.role for u in users} == {"student"}
        assert all(u.passwordHash.startswith("$2") for u in users)


def test_old_tables_are_untouched_and_restart_does_nothing():
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM callhealth_users")).scalar() == 5
        assert conn.execute(text("SELECT count(*) FROM callhealth_logs")).scalar() == 6
        before = conn.execute(text("SELECT count(*) FROM project_logs")).scalar()
    prepare_database()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM project_logs")).scalar() == before


def _legacy_database(monkeypatch, tmp_path):
    """A second database with only an old users table, so migrating it can't complete"""
    other = create_engine(f"sqlite:///{(tmp_path / 'other.db').as_posix()}")
    with other.begin() as conn:
        conn.execute(text('CREATE TABLE callhealth_users (id INTEGER PRIMARY KEY, name VARCHAR, "rollNumber" VARCHAR, '
                          'team VARCHAR, role VARCHAR, "createdAt" BIGINT, password VARCHAR)'))
        conn.execute(text("INSERT INTO callhealth_users VALUES (1, 'A', 'R1', '', 'student', 1, 'pw')"))
    monkeypatch.setattr(bootstrap, "engine", other)
    return other


def test_migration_refuses_to_run_from_a_developer_machine(monkeypatch, tmp_path):
    _legacy_database(monkeypatch, tmp_path)
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("ALLOW_LEGACY_MIGRATION")
    with pytest.raises(RuntimeError, match="ALLOW_LEGACY_MIGRATION"):
        prepare_database()


def test_failed_migration_saves_nothing(monkeypatch, tmp_path):
    other = _legacy_database(monkeypatch, tmp_path)
    with pytest.raises(Exception):
        prepare_database()
    with other.connect() as conn:
        for table in ("projects", "tracker_users", "project_memberships"):
            assert conn.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0
