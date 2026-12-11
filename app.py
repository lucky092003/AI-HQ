import os
from adapters import run_adapter
import json
import sqlite3
import urllib.request
import threading
from contextlib import closing, asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

DB = Path(__file__).with_name("hq.sqlite3")
ROLES = ["CEO", "CTO", "Developer", "QA", "Security", "Database", "PR Reviewer", "DevOps", "UI/UX", "Marketing"]
def connect():
    db = sqlite3.connect(DB, timeout=15)
    db.row_factory = sqlite3.Row
    return db

def initialize():
    with closing(connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, title TEXT NOT NULL, agent TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued')")
        columns = {r[1] for r in db.execute("PRAGMA table_info(tasks)")}
        for name, definition in [("result","TEXT"),("company_id","INTEGER NOT NULL DEFAULT 1"),("model","TEXT"),("tokens","INTEGER DEFAULT 0")]:
            if name not in columns:
                db.execute(f"ALTER TABLE tasks ADD COLUMN {name} {definition}")
        db.execute("CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE)")
        db.execute("INSERT OR IGNORE INTO companies VALUES(1,'Default workspace')")
        db.execute("CREATE TABLE IF NOT EXISTS agents(company_id INTEGER, role TEXT, model TEXT NOT NULL, instructions TEXT NOT NULL, PRIMARY KEY(company_id,role))")
        db.execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, task_id INTEGER, message TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)")
        db.execute("UPDATE tasks SET status='failed', result='Interrupted by server restart' WHERE status='running'")
        seed(db,1)

def seed(db,cid):
    for role in ROLES:
        db.execute("INSERT OR IGNORE INTO agents VALUES(?,?,?,?)",(cid,role,os.getenv("AI_HQ_MODEL","qwen2.5:3b"),"Act as a "+role+" specialist. Provide actionable analysis. Do not claim external actions were performed."))

def execute(task_id):
    with closing(connect()) as db, db:
        t = db.execute("SELECT t.*, a.instructions, a.model AS configured_model FROM tasks t JOIN agents a ON a.company_id=t.company_id AND a.role=t.agent WHERE t.id=?",(task_id,)).fetchone()
        if not t or t["status"] != "queued":
            return
        if db.execute("UPDATE tasks SET status='running', model=? WHERE id=? AND status='queued'",(t["configured_model"],task_id)).rowcount != 1:
            return
        db.execute("INSERT INTO events(task_id,message) VALUES(?,?)",(task_id,"Execution started"))
    try:
        if t["configured_model"] in ("codex", "claude"):
            result = run_adapter(t["configured_model"], t["instructions"] + "\nTask: " + t["title"])
            tokens = 0
            status = "completed"
        else:
            payload = json.dumps({"model":t["configured_model"],"messages":[{"role":"system","content":t["instructions"]},{"role":"user","content":t["title"]}],"stream":False,"options":{"num_predict":1024}}).encode()
            req = urllib.request.Request("http://127.0.0.1:11434/api/chat",data=payload,headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=180) as response:
                data=json.load(response)
            result=data["message"]["content"]
            tokens=int(data.get("prompt_eval_count",0))+int(data.get("eval_count",0))
            status="completed"
    except Exception as exc:
        result="Execution failed: "+str(exc)
        status="failed"
        tokens=0
    with closing(connect()) as db, db:
        db.execute("UPDATE tasks SET status=?,result=?,tokens=? WHERE id=?",(status,result,tokens,task_id))
        db.execute("INSERT INTO events(task_id,message) VALUES(?,?)",(task_id,status))

def worker(stop):
    while not stop.is_set():
        with closing(connect()) as db:
            row=db.execute("SELECT id FROM tasks WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
        if row:
            execute(row[0])
        else:
            stop.wait(2)

@asynccontextmanager
async def lifespan(app):
    initialize()
    stop=threading.Event()
    thread=threading.Thread(target=worker,args=(stop,),daemon=True)
    thread.start()
    yield
    stop.set()

app=FastAPI(title="AI-HQ",lifespan=lifespan)

class Task(BaseModel):
    title: str=Field(min_length=1,max_length=12000)
    agent: str
    company_id: int=1

class Company(BaseModel):
    name: str=Field(min_length=1,max_length=100)

class AgentConfig(BaseModel):
    model: str=Field(min_length=1,max_length=100)
    instructions: str=Field(min_length=1,max_length=12000)

@app.get("/api/companies")
def companies():
    with closing(connect()) as db:
        return [dict(r) for r in db.execute("SELECT * FROM companies")]

@app.post("/api/companies",status_code=201)
def create_company(body:Company):
    with closing(connect()) as db, db:
        try:
            cid=db.execute("INSERT INTO companies(name) VALUES(?)",(body.name.strip(),)).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409,"Company already exists")
        seed(db,cid)
        return {"id":cid}

@app.get("/api/agents")
def agents(company_id:int=1):
    with closing(connect()) as db:
        return [dict(r) for r in db.execute("SELECT * FROM agents WHERE company_id=?",(company_id,))]

@app.put("/api/agents/{role}")
def configure(role:str,body:AgentConfig,company_id:int=1):
    with closing(connect()) as db, db:
        if not db.execute("UPDATE agents SET model=?,instructions=? WHERE company_id=? AND role=?",(body.model,body.instructions,company_id,role)).rowcount:
            raise HTTPException(404,"Agent not found")
        return {"ok":True}

@app.get("/api/tasks")
def tasks(company_id:int=1):
    with closing(connect()) as db:
        return [dict(r) for r in db.execute("SELECT * FROM tasks WHERE company_id=? ORDER BY id DESC",(company_id,))]

@app.post("/api/tasks",status_code=201)
def create(task:Task):
    with closing(connect()) as db, db:
        if not db.execute("SELECT 1 FROM agents WHERE company_id=? AND role=?",(task.company_id,task.agent)).fetchone():
            raise HTTPException(422,"Unknown agent")
        cid=db.execute("INSERT INTO tasks(title,agent,company_id) VALUES(?,?,?)",(task.title,task.agent,task.company_id)).lastrowid
        return {"id":cid,"status":"queued"}

@app.get("/api/events")
def events(company_id:int=1):
    with closing(connect()) as db:
        return [dict(r) for r in db.execute("SELECT e.* FROM events e JOIN tasks t ON t.id=e.task_id WHERE t.company_id=? ORDER BY e.id DESC LIMIT 100",(company_id,))]

@app.get("/",response_class=HTMLResponse)
def home():
    return Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8")
