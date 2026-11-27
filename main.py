import csv, io
from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
import core
app = FastAPI(title="Job Agent")
@app.post("/discover/{source}/{board}")
def discover(source: str, board: str):
    f = {"greenhouse": core.fetch_greenhouse, "lever": core.fetch_lever}[source]
    return {"saved": core.save(f(board))}
@app.get("/jobs")
def jobs(min_score: int = 0, status: str | None = None):
    q, a = "SELECT * FROM jobs WHERE score>=?", [min_score]
    if status: q += " AND status=?"; a.append(status)
    rows = [dict(r) for r in core.db().execute(q + " ORDER BY score DESC", a)]
    for r in rows: r["freshness"] = core.freshness(r["posted"])
    return rows
@app.patch("/jobs/{jid}")
def set_status(jid: int, status: str):
    c = core.db(); c.execute("UPDATE jobs SET status=? WHERE id=?", (status, jid)); c.commit(); return {"ok": True}
@app.get("/export.csv", response_class=PlainTextResponse)
def export():
    rows = core.db().execute("SELECT title,company,location,source,posted,score,status,url FROM jobs").fetchall()
    b = io.StringIO(); w = csv.writer(b); w.writerow(["title","company","location","source","posted","score","status","url"])
    w.writerows([tuple(r) for r in rows]); return b.getvalue()
import docs
@app.post("/jobs/{jid}/pack")
def pack(jid: int):
    r = core.db().execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    res = docs.make_pack(dict(r)); core.db().execute("UPDATE jobs SET status='Preparing application' WHERE id=?", (jid,)); return res
import mail
@app.post("/contacts")
def new_contact(email: str, company: str, name: str = "", position: str = ""): return {"id": mail.add_contact(email, company, name, position)}
@app.post("/jobs/{jid}/contacts/extract")
def extract(jid: int): return {"ids": mail.contacts_from_job(jid)}
@app.post("/jobs/{jid}/email/{cid}")
def queue(jid: int, cid: int): return {"outbox_id": mail.queue_application(jid, cid)}
@app.post("/outbox/{oid}/approve")
def ok(oid: int): mail.approve(oid); return {"ok": True}
@app.post("/outbox/{oid}/send")
def do_send(oid: int, dry: bool = True): return {"result": mail.send(oid, dry)}
@app.post("/followups/run")
def fu(): return {"drafts": mail.due_followups()}
import apply as ap
@app.post("/jobs/{jid}/apply")
def auto_apply(jid: int, resume: str, cover: str | None = None, submit: bool = False):
    return ap.apply(jid, resume, cover, submit)   # submit=false => fills form + screenshot only
import auto
@app.get("/settings")
def get_settings(): return auto.cfg()
@app.put("/settings")
def put_settings(body: dict): return auto.save_cfg(body)
@app.post("/cycle/run")
def cycle(): return auto.run_cycle()
@app.get("/stats")
def stats(): return auto.stats()
@app.post("/replies/check")
def replies(): return {"matched": auto.check_replies()}
@app.on_event("startup")
def start_scheduler():
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        s = BackgroundScheduler(); s.add_job(auto.run_cycle, "interval", hours=6); s.add_job(mail.due_followups, "interval", hours=1); s.start()
    except ImportError: pass     # pip install apscheduler to enable background runs
import pathlib
from fastapi.responses import FileResponse
@app.get("/outbox")
def outbox():
    return [dict(r) for r in mail.conn().execute("SELECT o.id,o.kind,o.subject,o.status,c.email FROM outbox o JOIN contacts c ON c.id=o.contact_id WHERE o.status!='scheduled' ORDER BY o.id DESC")]
@app.get("/", include_in_schema=False)
def home(): return FileResponse(pathlib.Path(__file__).parent / "static" / "index.html")

import os, secrets
from fastapi import Request
from fastapi.responses import PlainTextResponse
_S = pathlib.Path(__file__).parent / "static"
@app.middleware("http")
async def guard(request: Request, call_next):   # set JOBAGENT_TOKEN to lock the app when opened from a phone
    t = os.environ.get("JOBAGENT_TOKEN")
    if t and request.url.path not in ("/manifest.json", "/sw.js", "/icon-192.png", "/icon-512.png"):
        if secrets.compare_digest(request.query_params.get("key", ""), t):
            r = await call_next(request); r.set_cookie("k", t, httponly=True, samesite="strict", max_age=31536000); return r
        if not secrets.compare_digest(request.cookies.get("k", ""), t): return PlainTextResponse("Locked. Open the full link printed by phone.py", status_code=401)
    return await call_next(request)
for _n, _t in (("manifest.json", "application/manifest+json"), ("sw.js", "text/javascript"), ("icon-192.png", "image/png"), ("icon-512.png", "image/png")):
    app.add_api_route("/" + _n, (lambda n=_n, t=_t: FileResponse(_S / n, media_type=t)), include_in_schema=False)
