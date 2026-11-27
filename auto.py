import json, pathlib, re, os, imaplib, email, datetime as dt
import core, docs, mail, apply as ap
CFG = pathlib.Path("settings.json")
DEFAULT = dict(mode=2, min_score=65, max_per_day=5, max_per_company=2, excluded_companies=[], excluded_titles=[],
  window=[9, 18], boards=[], dry_run=True)   # boards: [{"source":"greenhouse","board":"name"}]
def cfg():
    return {**DEFAULT, **(json.loads(CFG.read_text()) if CFG.exists() else {})}
def save_cfg(d): CFG.write_text(json.dumps({**cfg(), **d}, indent=1)); return cfg()
def run_cycle():
    s = cfg(); c = mail.conn()
    c.execute("CREATE TABLE IF NOT EXISTS applog(job_id INT, company, at TEXT DEFAULT CURRENT_TIMESTAMP)")
    out = dict(found=0, errors=[], prepared=0, acted=[])
    for b in s["boards"]:                                   # one failing source never stops the others
        try: out["found"] += core.save({"greenhouse": core.fetch_greenhouse, "lever": core.fetch_lever}[b["source"]](b["board"]))
        except Exception as e: out["errors"].append(f'{b}: {type(e).__name__}')
    if s["mode"] < 2: return out
    rows = c.execute("SELECT * FROM jobs WHERE status IN ('Discovered','Shortlisted') AND score>=? ORDER BY score DESC LIMIT 20", (s["min_score"],)).fetchall()
    for j in rows:
        if j["company"].lower() in [x.lower() for x in s["excluded_companies"]] or any(x.lower() in j["title"].lower() for x in s["excluded_titles"]): continue
        if s["mode"] == 2: c.execute("UPDATE jobs SET status='Shortlisted' WHERE id=?", (j["id"],)); continue
        folder = pathlib.Path(docs.make_pack(dict(j))["folder"]); out["prepared"] += 1
        if s["mode"] in (3, 4):
            c.execute("UPDATE jobs SET status=? WHERE id=?", ("Preparing application" if s["mode"] == 3 else "Awaiting approval", j["id"])); continue
        # mode 5: caps + time window, then act
        if not s["window"][0] <= dt.datetime.now().hour < s["window"][1]: continue
        day = c.execute("SELECT count(*) FROM applog WHERE date(at)=date('now')").fetchone()[0]
        comp = c.execute("SELECT count(*) FROM applog WHERE company=?", (j["company"],)).fetchone()[0]
        if day >= s["max_per_day"] or comp >= s["max_per_company"]: continue
        ct = c.execute("SELECT * FROM contacts WHERE lower(company)=lower(?) AND optout=0 LIMIT 1", (j["company"],)).fetchone()
        if ct:
            oid = mail.queue_application(j["id"], ct["id"]); mail.approve(oid) if oid else None
            r = mail.send(oid, dry=s["dry_run"]) if oid else "already queued"
        else:
            r = ap.apply(j["id"], str(folder / "resume.pdf"), str(folder / "cover_letter.txt"), submit=not s["dry_run"])
        out["acted"].append((j["id"], str(r)[:80]))
        if not s["dry_run"] and (r == "sent" or (isinstance(r, dict) and r.get("status") == "verified")):
            c.execute("INSERT INTO applog(job_id,company) VALUES(?,?)", (j["id"], j["company"]))
    c.commit(); return out
RULES = [("Offer received", r"offer letter|pleased to offer|we are happy to offer"), ("Rejected", r"regret to inform|unfortunately|not (be )?moving forward|not selected|other candidates"),
         ("Interview scheduled", r"interview|schedule a call|available for a call"), ("Assessment", r"assessment|test link|coding challenge|written test")]
def classify(text):
    t = text.lower()
    return next((st for st, pat in RULES if re.search(pat, t)), "Recruiter response")
def handle_message(sender, subject, body):
    c = mail.conn(); ct = c.execute("SELECT * FROM contacts WHERE email=?", (sender.lower(),)).fetchone()
    if not ct: return None                                       # ignore mail from non-recruiters
    o = c.execute("SELECT job_id FROM outbox WHERE contact_id=? AND status='sent' ORDER BY sent_at DESC", (ct["id"],)).fetchone()
    if not o: return None
    st = classify(subject + " " + body); c.execute("UPDATE jobs SET status=? WHERE id=?", (st, o["job_id"])); c.commit()
    return (o["job_id"], st)        # offers/interviews only update status - nothing is ever accepted or signed automatically
def check_replies(limit=30):
    m = imaplib.IMAP4_SSL("imap.gmail.com"); m.login(os.environ["GMAIL_USER"], os.environ["GMAIL_APP_PASSWORD"]); m.select("INBOX")
    res = []
    for n in m.search(None, "UNSEEN")[1][0].split()[-limit:]:
        msg = email.message_from_bytes(m.fetch(n, "(BODY.PEEK[])")[1][0][1])
        body = next((p.get_payload(decode=True).decode(errors="ignore") for p in msg.walk() if p.get_content_type() == "text/plain"), "")
        r = handle_message(email.utils.parseaddr(msg["From"])[1], msg["Subject"] or "", body)
        if r: res.append(r)
    m.logout(); return res
def stats():
    c = mail.conn(); q = lambda s: [tuple(r) for r in c.execute(s)]
    return dict(by_status=q("SELECT status,count(*) FROM jobs GROUP BY 1"), by_source=q("SELECT source,count(*) FROM jobs GROUP BY 1"),
      by_band=q("SELECT band,count(*) FROM jobs GROUP BY 1"), emails_sent=q("SELECT count(*) FROM outbox WHERE status='sent'")[0][0],
      found_today=q("SELECT count(*) FROM jobs WHERE date(found_at)=date('now')")[0][0])
