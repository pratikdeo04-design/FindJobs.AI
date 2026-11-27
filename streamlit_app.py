import pathlib, pandas as pd, streamlit as st
import core, docs, mail, auto
st.set_page_config(page_title="Job Agent", layout="wide")
S = st.secrets
if "profile" in S: docs.P.update(dict(S["profile"]))          # personal details from Secrets, not from the repo
if "app_password" in S:                                        # simple gate; also restrict viewers in Streamlit's Share menu
    if st.text_input("Password", type="password") != S["app_password"]: st.stop()
if "GMAIL_USER" in S:
    import os; os.environ["GMAIL_USER"] = S["GMAIL_USER"]; os.environ["GMAIL_APP_PASSWORD"] = S["GMAIL_APP_PASSWORD"]
mail.conn().close()
STATUSES = ["Discovered","Shortlisted","Preparing application","Awaiting approval","Applied","Email sent","Application verified","Follow-up scheduled",
  "Recruiter response","Interview scheduled","Assessment","Rejected","Withdrawn","Offer received","Closed"]
def rows(q, a=()): return [dict(r) for r in mail.conn().execute(q, a)]
t_jobs, t_board, t_find, t_mail, t_set, t_data = st.tabs(["Jobs", "Board", "Find jobs", "Outbox", "Settings", "Backup"])
with t_jobs:
    c1, c2 = st.columns(2); mn = c1.slider("Min score", 0, 100, 50); q = c2.text_input("Search")
    js = [j for j in rows("SELECT * FROM jobs WHERE score>=? ORDER BY score DESC", (mn,)) if q.lower() in (j["title"] + j["company"]).lower()]
    for j in js:
        j["freshness"] = core.freshness(j["posted"])
        with st.expander(f'{j["score"]} · {j["title"]} · {j["company"]} · {j["location"]} · {j["status"]}'):
            st.markdown(f'[Open job](https://{j["url"]}) · {j["band"]} · posted: {j["freshness"]} · source: {j["source"]}')
            ns = st.selectbox("Status", STATUSES, STATUSES.index(j["status"]), key=f's{j["id"]}')
            if ns != j["status"]:
                cn = mail.conn(); cn.execute("UPDATE jobs SET status=? WHERE id=?", (ns, j["id"])); cn.commit(); st.rerun()
            if st.button("Prepare application pack", key=f'p{j["id"]}'):
                with st.spinner("Building…"): r = docs.make_pack(j)
                for f in r["files"]:
                    st.download_button(f, (pathlib.Path(r["folder"]) / f).read_bytes(), file_name=f, key=f'd{j["id"]}{f}')
            ct = st.text_input("Recruiter email (published in the posting or given to you)", key=f'e{j["id"]}')
            if ct and st.button("Queue email draft", key=f'q{j["id"]}'):
                oid = mail.queue_application(j["id"], mail.add_contact(ct, j["company"])); st.success("Draft queued" if oid else "Already queued for this recruiter")
with t_board:
    cols = st.columns(4)
    for i, s in enumerate(STATUSES):
        items = rows("SELECT title,company,score FROM jobs WHERE status=?", (s,))
        if items:
            with cols[i % 4]:
                st.caption(f"{s} ({len(items)})")
                for x in items: st.write(f'**{x["score"]}** {x["title"]} — {x["company"]}')
with t_find:
    src = st.selectbox("Source", ["greenhouse", "lever"]); bd = st.text_input("Board / company name")
    if st.button("Discover") and bd:
        try: st.success(f'{core.save({"greenhouse": core.fetch_greenhouse, "lever": core.fetch_lever}[src](bd))} new jobs saved')
        except Exception as e: st.error(f"{type(e).__name__}: board not found or unreachable")
    s = auto.stats(); st.metric("Found today", s["found_today"]); st.write(pd.DataFrame(s["by_status"], columns=["Status", "Count"]))
with t_mail:
    for o in rows("SELECT o.id,o.kind,o.subject,o.status,c.email FROM outbox o JOIN contacts c ON c.id=o.contact_id WHERE o.status!='scheduled' ORDER BY o.id DESC"):
        a, b = st.columns([4, 2]); a.write(f'**{o["kind"]}** → {o["email"]} · {o["subject"]} · _{o["status"]}_')
        if o["status"] == "draft" and b.button("Approve", key=f'a{o["id"]}'): mail.approve(o["id"]); st.rerun()
        if o["status"] == "approved":
            if b.button("Dry-run send", key=f'ds{o["id"]}'): st.info(mail.send(o["id"]))
            if b.button("Send for real", key=f'rs{o["id"]}'): st.info(mail.send(o["id"], dry=False))
    if st.button("Generate due follow-up drafts"): st.write(len(mail.due_followups()), "drafts")
with t_set:
    cfg = auto.cfg(); st.caption("Auto-apply with a browser is not available on Streamlit Cloud; run it on your PC.")
    m = st.number_input("Mode (1-5)", 1, 5, cfg["mode"]); ms = st.number_input("Min score", 0, 100, cfg["min_score"])
    ex = st.text_input("Excluded companies (comma separated)", ", ".join(cfg["excluded_companies"]))
    if st.button("Save"): auto.save_cfg(dict(mode=m, min_score=ms, excluded_companies=[x.strip() for x in ex.split(",") if x.strip()])); st.success("Saved")
with t_data:
    st.warning("Streamlit Cloud forgets data when the app restarts. Download a backup regularly.")
    if pathlib.Path(core.DB).exists(): st.download_button("Download backup", pathlib.Path(core.DB).read_bytes(), "jobs.db")
    up = st.file_uploader("Restore backup (jobs.db)")
    if up and st.button("Restore"): pathlib.Path(core.DB).write_bytes(up.read()); st.success("Restored"); st.rerun()
