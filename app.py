import sqlite3
from contextlib import closing
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from pathlib import Path

app = FastAPI(title="AI-HQ")
DB = Path(__file__).with_name("hq.sqlite3")
ROLES = ["CEO", "CTO", "Developer", "QA", "Security", "Database", "PR Reviewer", "DevOps", "UI/UX", "Marketing"]
def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, agent TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued')")
    return db

class Task(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    agent: str

@app.get("/api/agents")
def agents():
    return ROLES

@app.get("/api/tasks")
def tasks():
    with closing(connect()) as db:
        return [dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY id DESC")]

@app.post("/api/tasks", status_code=201)
def create(task: Task):
    from fastapi import HTTPException
    if task.agent not in ROLES:
        raise HTTPException(422, "Unknown agent")
    with closing(connect()) as db, db:
        cursor = db.execute("INSERT INTO tasks(title,agent) VALUES (?,?)", (task.title,task.agent))
        return {"id":cursor.lastrowid,"status":"queued"}

@app.get("/", response_class=HTMLResponse)
def home():
    return Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
