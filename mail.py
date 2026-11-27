import sqlite3, re, os, smtplib, pathlib, datetime as dt
from email.message import EmailMessage
import core, docs
DAILY_CAP = 10
STOP = ("Recruiter response", "Interview scheduled", "Rejected", "Withdrawn", "Closed", "Offer received")
def conn():
    c = core.db()
    c.executescript("""CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY, name, company, position, email UNIQUE,
      source, verification, optout INT DEFAULT 0);
     CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, job_id INT, contact_id INT, kind, subject, body,
      attachments, status DEFAULT 'draft', due, sent_at, UNIQUE(job_id, contact_id, kind));""")
    return c
def add_contact(email, company, name="", position="", source="candidate_provided", verification="unverified"):
    c = conn(); c.execute("INSERT OR IGNORE INTO contacts(name,company,position,email,source,verification) VALUES(?,?,?,?,?,?)",
      (name, company, position, email.lower(), source, verification)); c.commit()
    return c.execute("SELECT id FROM contacts WHERE email=?", (email.lower(),)).fetchone()[0]
def contacts_from_job(job_id):  # only emails literally published in the posting; nothing is guessed
    c = conn(); j = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    found = set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]+", j["descr"] or ""))
    return [add_contact(e, j["company"], source="job_posting", verification="published in posting") for e in found]
def queue_application(job_id, contact_id):
    c = conn(); j = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    pack = docs.make_pack(dict(j)); e = docs.email(dict(j)); f = pathlib.Path(pack["folder"])
    try:
        cur = c.execute("INSERT INTO outbox(job_id,contact_id,kind,subject,body,attachments) VALUES(?,?,?,?,?,?)",
          (job_id, contact_id, "application", e["subject"], e["body"], f"{f/'resume.pdf'};{f/'cover_letter.txt'}"))
    except sqlite3.IntegrityError:
        c.rollback(); c.close(); return None   # same job + same recruiter already queued/sent
    c.commit(); return cur.lastrowid
def approve(oid):
    c = conn(); c.execute("UPDATE outbox SET status='approved' WHERE id=? AND status='draft'", (oid,)); c.commit()
def schedule_followups(c, o):
    today = dt.date.today()
    for kind, days in (("followup1", 6), ("followup2", 12)):
        c.execute("INSERT OR IGNORE INTO outbox(job_id,contact_id,kind,subject,body,status,due) VALUES(?,?,?,?,?,?,?)",
          (o["job_id"], o["contact_id"], kind, "Re: " + o["subject"], "", "scheduled", str(today + dt.timedelta(days=days))))
def send(oid, dry=True):
    c = conn(); o = c.execute("SELECT * FROM outbox WHERE id=?", (oid,)).fetchone(); ct = c.execute("SELECT * FROM contacts WHERE id=?", (o["contact_id"],)).fetchone()
    if o["status"] != "approved": return "blocked: not approved"
    if ct["optout"]: return "blocked: recruiter opted out"
    if c.execute("SELECT count(*) FROM outbox WHERE status='sent' AND date(sent_at)=date('now')").fetchone()[0] >= DAILY_CAP: return "blocked: daily cap"
    if dry: return f"dry run OK: would send '{o['subject']}' to {ct['email']}"
    m = EmailMessage(); m["From"] = os.environ["GMAIL_USER"]; m["To"] = ct["email"]; m["Subject"] = o["subject"]; m.set_content(o["body"])
    for p in filter(None, (o["attachments"] or "").split(";")):
        pth = pathlib.Path(p); m.add_attachment(pth.read_bytes(), maintype="application", subtype="octet-stream", filename=pth.name)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:     # app password lives in env var, never in the DB
        s.login(os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"]); s.send_message(m)
    c.execute("UPDATE outbox SET status='sent', sent_at=datetime('now') WHERE id=?", (oid,))
    c.execute("UPDATE jobs SET status='Email sent' WHERE id=?", (o["job_id"],))
    if o["kind"] == "application": schedule_followups(c, o)
    c.commit(); return "sent"
def due_followups():  # turns due, still-relevant follow-ups into drafts for approval
    c = conn(); out = []
    for o in c.execute("SELECT * FROM outbox WHERE status='scheduled' AND due<=date('now')").fetchall():
        j = c.execute("SELECT * FROM jobs WHERE id=?", (o["job_id"],)).fetchone(); ct = c.execute("SELECT * FROM contacts WHERE id=?", (o["contact_id"],)).fetchone()
        if j["status"] in STOP or ct["optout"]:
            c.execute("UPDATE outbox SET status='cancelled' WHERE id=?", (o["id"],)); continue
        body = (f"Dear Hiring Team,\n\nI am following up on my application for the {j['title']} role at {j['company']}. "
                f"I remain very interested and would be glad to share anything further.\n\nRegards,\n{docs.P['name']}\n{docs.P['phone']}")
        c.execute("UPDATE outbox SET status='draft', body=? WHERE id=?", (body, o["id"])); out.append(o["id"])
    c.commit(); return out
