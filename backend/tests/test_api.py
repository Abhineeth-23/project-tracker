from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import Api, staff, student
from sqlalchemy import text

from app import auth
from app.database import engine

CH, SI = "CallHealth", "Succeed International"


@pytest.fixture(autouse=True)
def reset_throttle():
    auth._failures.clear()


@pytest.fixture(scope="module")
def project():
    staff("admin")("POST", "/api/projects", json={"name": "  Third   Project ", "teams": ["Alpha", "Alpha", "Beta"]})
    return "Third Project"


def new_student(roll, company=CH, team=""):
    return Api(Api()("POST", "/api/users/register", json=signup(roll, invite(company), team=team))["token"])


def invite(company=CH, **extra):
    return staff("admin")("POST", "/api/invites", json={"company": company, **extra})["token"]


def signup(roll, token, **extra):
    return {"name": roll, "rollNumber": roll, "password": "secret1", "invite": token, **extra}


def log(company, date="2026-12-10", **extra):
    return {"company": company, "date": date, "hours": [1, 2], "todayLog": "a", "tomorrowGoal": "b", **extra}


# --- Dynamic projects ---
def test_new_project_works_like_the_others(project, anon, admin):
    assert project in [p["name"] for p in anon("GET", "/api/projects")]
    assert [t["name"] for t in anon("GET", f"/api/teams?company={project}")] == ["Alpha", "Beta"]
    me = new_student("NEW1", project, "Alpha")
    me("POST", "/api/logs", json=log(project))
    admin("POST", "/api/holidays", json={"date": "2027-01-01", "name": "New Year", "company": project})
    admin("POST", "/api/mom/text", json={"date": "2026-12-01", "agenda": "x", "content": "y", "company": project})
    assert [l["team"] for l in me("GET", f"/api/logs?company={project}")] == ["Alpha"]
    assert len(me("GET", f"/api/holidays/?company={project}")) == 1
    assert len(me("GET", f"/api/mom/?company={project}")) == 1
    assert "NEW1" not in [u["rollNumber"] for u in admin("GET", f"/api/users?company={CH}")]


def test_unknown_or_missing_project_is_an_error_not_callhealth(anon, admin):
    anon("GET", "/api/teams?company=Nope", 404)
    anon("GET", "/api/teams", 400)
    admin("GET", "/api/logs?company=Nope", 404)
    admin("GET", "/api/logs", 400)


def test_project_names_are_unique_ignoring_case(admin):
    admin("POST", "/api/projects", 400, json={"name": "callhealth"})
    admin("POST", "/api/projects", 422, json={"name": "   "})
    admin("POST", "/api/projects", 422, json={"name": "Bad colour", "color": "red;}"})


def test_archived_project_is_closed_but_keeps_its_data(admin, anon):
    pid = admin("POST", "/api/projects", json={"name": "Old", "teams": []})["id"]
    me = new_student("ARCH1", "Old")
    me("POST", "/api/logs", json=log("Old"))
    link = invite("Old")
    admin("PUT", f"/api/projects/{pid}", json={"status": "archived"})
    assert "Old" not in [p["name"] for p in anon("GET", "/api/projects")]
    assert "Old" in [p["name"] for p in admin("GET", "/api/projects/all")]
    me("POST", "/api/logs", 409, json=log("Old"))
    assert len(me("GET", "/api/logs?company=Old")) == 1
    anon("POST", "/api/users/register", 400, json=signup("ARCH2", link))
    anon("GET", f"/api/invites/{link}", 404)
    admin("POST", "/api/invites", 400, json={"company": "Old"})
    admin("PUT", f"/api/projects/{pid}", json={"name": "Old Renamed", "status": "active"})
    assert me("GET", "/api/users/me")["company"] == "Old Renamed"


def test_ids_from_another_project_are_not_touched(admin):
    team = admin("GET", f"/api/teams?company={CH}")[0]
    admin("DELETE", f"/api/teams/{team['id']}?company={SI}", 404)
    admin("PATCH", f"/api/logs/1/suggestion-status?company={SI}", 404, json={"status": "Resolved"})
    admin("DELETE", f"/api/holidays/1?company={SI}", 404)
    admin("DELETE", f"/api/mom/1?company={SI}", 404)
    admin("DELETE", f"/api/users/15?company={SI}", 404)


# --- More than one project per student ---
def test_second_project_needs_admin_approval(project, admin, viewer):
    me = new_student("MULTI1")
    me("GET", f"/api/logs?company={project}", 403)
    request = me("POST", "/api/memberships", json={"company": project, "team": "Beta"})
    assert request["status"] == "pending" and request["currentProjects"] == [CH]
    me("POST", "/api/memberships", 400, json={"company": project})
    me("GET", f"/api/logs?company={project}", 403)
    me("POST", "/api/logs", 403, json=log(project))
    me("PATCH", f"/api/memberships/{request['id']}", 403, json={"status": "approved"})
    viewer("PATCH", f"/api/memberships/{request['id']}", 403, json={"status": "approved"})
    assert "MULTI1" not in [u["rollNumber"] for u in admin("GET", f"/api/users?company={project}")]

    assert "MULTI1" in [r["rollNumber"] for r in admin("GET", "/api/memberships/pending")]
    admin("PATCH", f"/api/memberships/{request['id']}", json={"status": "approved"})
    admin("PATCH", f"/api/memberships/{request['id']}", 404, json={"status": "rejected"})
    assert me("POST", "/api/logs", json=log(project))["team"] == "Beta"
    assert [(p["company"], p["status"]) for p in me("GET", "/api/users/me")["projects"]] == [
        (CH, "approved"), (project, "approved"),
    ]


def test_rejected_request_gives_no_access_and_can_be_retried(project, admin):
    me = new_student("REJ1")
    rid = me("POST", "/api/memberships", json={"company": project})["id"]
    admin("PATCH", f"/api/memberships/{rid}", json={"status": "rejected"})
    me("GET", f"/api/logs?company={project}", 403)
    assert me("POST", "/api/memberships", json={"company": project})["status"] == "pending"


def test_registering_twice_cannot_skip_approval(project, anon):
    new_student("TWICE1")
    link = invite(project)
    anon("POST", "/api/users/register", 400, json=signup("twice1", link))
    anon("POST", "/api/users/register", json=signup("TWICE2", link))  # the failed attempt didn't use the invite up


# --- Registration is by invite only ---
def test_registering_needs_a_valid_invite(anon):
    old_form = {"name": "x", "rollNumber": "INV0", "company": CH, "password": "secret1"}
    assert "invite only" in anon("POST", "/api/users/register", 403, json=old_form)["detail"]
    anon("POST", "/api/users/register", 403, json=signup("INV0", "made-up"))
    anon("GET", "/api/invites/made-up", 404)


def test_invite_decides_the_project_and_team(project, anon):
    link = invite(project, team="Beta")
    assert anon("GET", f"/api/invites/{link}") == {"company": project, "team": "Beta", "teams": []}
    me = anon("POST", "/api/users/register", json=signup("INV1", link, company=CH, team="Alpha"))
    assert [(p["company"], p["team"], p["status"]) for p in me["projects"]] == [(project, "Beta", "approved")]

    link = invite(project)
    assert anon("GET", f"/api/invites/{link}")["teams"] == ["Alpha", "Beta"]
    anon("POST", "/api/users/register", 400, json=signup("INV2", link, team="Nope"))
    assert anon("POST", "/api/users/register", json=signup("INV2", link, team="Alpha"))["team"] == "Alpha"


def test_invite_stops_after_its_uses_or_expiry_or_when_revoked(project, admin, anon):
    link = invite(project, maxUses=2)
    for roll in ("USE1", "USE2"):
        anon("POST", "/api/users/register", json=signup(roll, link))
    anon("POST", "/api/users/register", 403, json=signup("USE3", link))
    assert link not in [i["token"] for i in admin("GET", f"/api/invites?company={project}")]

    expired = invite(project)
    with engine.begin() as conn:
        conn.execute(text('UPDATE project_invites SET "expiresAt" = 1 WHERE token = :t'), {"t": expired})
    anon("POST", "/api/users/register", 403, json=signup("USE3", expired))

    revoked = admin("POST", "/api/invites", json={"company": project})
    admin("DELETE", f"/api/invites/{revoked['id']}")
    anon("POST", "/api/users/register", 403, json=signup("USE3", revoked["token"]))


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="SQLite has no row locks")
def test_simultaneous_registrations_cannot_exceed_the_limit(project, anon):
    link = invite(project, maxUses=2)
    with ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(
            lambda i: anon.http.post("/api/users/register", json=signup(f"RUSH{i}", link)).status_code, range(6)
        ))
    assert sorted(codes) == [200] * 2 + [403] * 4


def test_deleting_a_team_keeps_its_invites_working(project, admin, anon):
    team = admin("POST", "/api/teams", json={"name": "Brief", "company": project})
    link = invite(project, team="Brief")
    admin("DELETE", f"/api/teams/{team['id']}?company={project}")
    assert anon("POST", "/api/users/register", json=signup("BRIEF1", link))["team"] == ""


def test_only_the_admin_sees_and_makes_invites(project, anon, viewer):
    for api, code in ((anon, 401), (viewer, 403), (new_student("PEEK1"), 403)):
        api("GET", f"/api/invites?company={project}", code)
        api("POST", "/api/invites", code, json={"company": project})
        api("DELETE", "/api/invites/1", code)


def test_admin_can_add_and_remove_an_existing_student(project, admin):
    me = new_student("ADD1")
    body = {"name": "ignored", "rollNumber": "add1", "company": project, "team": "Alpha", "password": "different1"}
    uid = admin("POST", "/api/users/admin-create-student", json=body)["id"]
    student("ADD1", "secret1")  # the password did not change
    admin("POST", "/api/users/admin-create-student", 400, json=body)
    admin("DELETE", f"/api/users/{uid}?company={project}")
    assert me("GET", "/api/users/me")["company"] == CH  # the account survives
    admin("DELETE", f"/api/users/{uid}?company={CH}")
    me("GET", "/api/users/me", 401)


# --- One log per day ---
def test_a_day_can_only_be_logged_once_per_project(project, admin):
    me = new_student("ONCE1")
    first = me("POST", "/api/logs", json=log(CH))
    me("POST", "/api/logs", 409, json=log(CH))
    me("POST", "/api/logs", json=log(CH, "2026-12-11"))
    rid = me("POST", "/api/memberships", json={"company": project})["id"]
    admin("PATCH", f"/api/memberships/{rid}", json={"status": "approved"})
    me("POST", "/api/logs", json=log(project))  # the same day in another project is fine
    mine = [l for l in me("GET", f"/api/logs?company={CH}") if l["rollNumber"] == "ONCE1"]
    assert sorted(l["date"] for l in mine) == ["2026-12-10", "2026-12-11"]
    assert me("PUT", f"/api/logs/{first['id']}?company={CH}", json=log(CH, hours=[5]))["hours"] == [5]


@pytest.mark.skipif(engine.dialect.name != "postgresql", reason="SQLite has no row locks")
def test_simultaneous_submits_save_one_log():
    me = new_student("RACE1")
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: me.http.post("/api/logs", json=log(CH)).status_code, range(8)))
    assert sorted(codes) == [200] + [409] * 7


def test_updating_a_log_saves_or_keeps_its_suggestion():
    me = new_student("SUGG1")
    url = f"/api/logs/{me('POST', '/api/logs', json=log(CH))['id']}?company={CH}"
    assert me("PUT", url, json=log(CH, suggestionDescription="Dark mode"))["suggestionDescription"] == "Dark mode"
    assert me("PUT", url, json=log(CH))["suggestionDescription"] == "Dark mode"
    assert me("PUT", url, json=log(CH, suggestionDescription=""))["suggestionDescription"] == ""


# --- Security ---
@pytest.mark.parametrize("path", ["logs", "users", "holidays", "mom", "projects/all", "memberships/pending",
                                  "overview", "users/me", "mom/1/link"])
def test_reads_need_a_login(anon, path):
    anon("GET", f"/api/{path}?company={CH}&start=2026-12-01&end=2026-12-31&today=2026-12-31", 401)


WRITES = [
    ("POST", "/api/projects", {"name": "Hacked"}),
    ("PUT", "/api/projects/1", {"name": "Hacked"}),
    ("POST", "/api/teams", {"name": "Hacked", "company": CH}),
    ("DELETE", f"/api/teams/1?company={CH}", None),
    ("POST", "/api/holidays/", {"date": "2027-02-02", "name": "H", "company": CH}),
    ("DELETE", f"/api/holidays/1?company={CH}", None),
    ("POST", "/api/mom/text", {"date": "2027-02-02", "agenda": "a", "content": "c", "company": CH}),
    ("DELETE", f"/api/mom/1?company={CH}", None),
    ("PUT", f"/api/users/15?company={CH}", {"name": "Hacked"}),
    ("DELETE", f"/api/users/15?company={CH}", None),
    ("POST", "/api/users/admin-create-student", {"name": "a", "rollNumber": "H", "company": CH, "password": "secret1"}),
    ("PATCH", f"/api/logs/1/suggestion-status?company={CH}", {"status": "Resolved"}),
]


@pytest.mark.parametrize("method,url,body", WRITES)
def test_only_the_admin_can_change_things(anon, viewer, method, url, body):
    anon(method, url, 401, json=body)
    viewer(method, url, 403, json=body)
    student("23E51A6783", "deepika-pw")(method, url, 403, json=body)


def test_students_are_limited_to_their_own_logs_and_projects(admin):
    me = student("23E51A6783", "deepika-pw")
    me("PUT", f"/api/logs/3?company={CH}", 404, json=log(CH))
    me("GET", f"/api/logs?company={SI}", 403)
    me("GET", f"/api/users?company={CH}", 403)
    me("GET", "/api/overview?start=2026-12-01&end=2026-12-31&today=2026-12-31", 403)
    # A forged identity in the body is ignored
    made = me("POST", "/api/logs", json=log(CH, "2026-10-01", rollNumber="24E51A6633", name="Pallavi", userId=22))
    assert (made["rollNumber"], made["name"], made["userId"]) == ("23E51A6783", "Deepika", 15)
    me("PATCH", "/api/users/me/team", 400, json={"company": CH, "team": "Management"})
    assert me("PATCH", "/api/users/me/team", json={"company": CH, "team": "FHIR"})["projects"][0]["team"] == "FHIR"
    me("PATCH", "/api/users/me/team", json={"company": CH, "team": "OCR"})


def test_role_cannot_be_changed_and_password_never_leaves(admin):
    r = admin("PUT", f"/api/users/15?company={CH}", json={"role": "admin", "name": "Deepika"})
    assert r["role"] == "student" and not any("pass" in k.lower() for k in r)


def test_password_reset_ends_old_sessions(admin):
    me = new_student("RESET1")
    uid = me("GET", "/api/users/me")["id"]
    admin("PUT", f"/api/users/{uid}?company={CH}", json={"password": "brand-new"})
    me("GET", "/api/users/me", 401)
    student("RESET1", "brand-new")


def test_tampered_and_wrong_kind_tokens_are_rejected():
    import jwt

    forged = jwt.encode({"typ": "staff", "sub": "admin", "pw": "x", "exp": 9999999999}, "guess" * 10, "HS256")
    unsigned = jwt.encode({"typ": "staff", "sub": "admin", "pw": "x", "exp": 9999999999}, None, "none")
    for token in (forged, unsigned, "junk", auth.file_ticket(1)):
        Api(token)("GET", "/api/projects/all", 401)


def test_repeated_wrong_passwords_are_blocked(anon):
    for name in ("admin", "nobody"):
        for _ in range(10):
            anon("POST", "/api/users/admin-login", 401, json={"username": name, "password": "wrong"})
        anon("POST", "/api/users/admin-login", 429, json={"username": name, "password": "admin-password"})


def test_files_open_only_through_a_link_for_that_file(admin, anon, project):
    form = {"date": "2026-12-01", "agenda": "a", "company": CH}
    mom = admin("POST", "/api/mom/upload", data=form, files={"file": ("../../evil.txt", b"hello")})
    assert mom["file_name"] == "evil.txt"
    url = student("23E51A6783", "deepika-pw")("GET", f"/api/mom/{mom['id']}/link?company={CH}")["url"]
    assert anon("GET", url).content == b"hello"
    anon("GET", f"/api/mom/download/{mom['id']}", 401)
    anon("GET", url.replace(f"/{mom['id']}?", "/1?"), 403)
    new_student("FILE1", project)("GET", f"/api/mom/{mom['id']}/link?company={CH}", 403)


# --- Global overview ---
def test_overview_numbers(viewer):
    r = viewer("GET", "/api/overview?start=2026-12-01&end=2026-12-03&today=2026-12-02")
    projects = {p["name"]: p for p in r["projects"]}
    ch = projects[CH]
    # Logs on 3 dates by anyone, including a student who has since left
    assert (ch["workingDays"], ch["totalHours"], ch["logCount"]) == (3, 8, 5)
    assert ch["openSuggestions"] == 1  # "Resolved" is not open
    students = {(s["rollNumber"], s["company"]): s for s in r["students"]}
    deepika = students["23E51A6783", CH]
    assert (deepika["presentDays"], deepika["attendance"], deepika["totalHours"]) == (2, 67, 4)
    assert deepika["loggedToday"] and deepika["lastLogDate"] >= "2026-12-02"
    # A log without hours is not attendance
    assert students["24E51A6633", CH]["presentDays"] == 1
    # Pallavi has a row per project but is one student
    assert ("24E51A6633", SI) in students
    assert r["totals"]["students"] == len({roll for roll, _ in students}) < len(students)
    assert r["totals"]["totalHours"] == sum(p["totalHours"] for p in r["projects"]) == 12
    assert r["trend"][0] == {"date": "2026-12-01", "hours": {"1": 5, "2": 4}}


def test_overview_rejects_bad_ranges(viewer):
    viewer("GET", "/api/overview?start=2026-12-05&end=2026-12-01&today=2026-12-01", 400)
    viewer("GET", "/api/overview?start=junk&end=2026-12-01&today=2026-12-01", 422)
