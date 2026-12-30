from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .bootstrap import prepare_database
from .routers import holidays, invites, logs, memberships, mom, overview, projects, teams, users

prepare_database()

app = FastAPI(title="HITAM Project Tracker")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://project-tracker-k3h2.onrender.com",
        "https://project-tracker-nb5j.onrender.com",
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (projects, users, invites, memberships, teams, logs, holidays, mom, overview):
    app.include_router(module.router)

@app.get("/")
def health_check():
    return {"status":"API is running securely!"}

@app.get("/keep-alive")
def keep_alive():
    return {"status": "I am awake!"}
