# HITAM Live Project Tracker

Daily logs, attendance, meetings and reports for student project teams, across any number of projects.

- **Students** register with an invite link, log their work, and can ask to join more than one project. The administrator approves each extra one.
- **The administrator** sees every project on one dashboard, can open any project, and adds or archives projects.
- **Registration is by invite only.** The administrator creates links under Users & Teams in a project, each for a set number
  of students and days, and can revoke them.
- **The viewer** sees the same dashboards, read-only.

**Stack:** Vue 3 and Vite (`frontend/`), FastAPI and PostgreSQL (`backend/`), Supabase Storage for meeting files.

## Run it locally

Backend, on http://localhost:8000:

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env         # then fill it in
uvicorn app.main:app --reload
```

With `DATABASE_URL` left out it uses a local SQLite file.

Frontend, on http://localhost:5173:

```bash
cd frontend
npm install
npm run dev
```

`VITE_API_BASE_URL` in `frontend/.env.development` points it at the backend.

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

They use a throwaway SQLite database. Set `TEST_DATABASE_URL` to an **empty** Postgres database to run them there.

## Deploying

1. Set `AUTH_SECRET`, `ADMIN_PASSWORD` and `VIEWER_PASSWORD` on the backend service (see `backend/.env.example`).
   It won't start without the first two.
2. Deploy the backend and frontend together: the old frontend can't talk to the new backend.

The first deploy copies the old `callhealth_*` and `succeed_*` tables into the shared ones and checks the result. If
anything doesn't match, nothing is saved and the app doesn't start, so the old version keeps running. Logs saved while
the two versions swap over stay in the old tables, so deploy when nobody is submitting.

The old tables are left as a backup. They hold passwords in plain text, so drop them, along with the older `users`
table, once you're happy with the new version.
