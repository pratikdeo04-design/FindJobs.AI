import sqlite3, re, json, urllib.request, datetime as dt
from urllib.parse import urlsplit
DB = "jobs.db"
PROFILE = {  # edit freely; verified facts only
 "tracks": {"legal": ["legal","associate","compliance","contract","paralegal","advocate","company law","due diligence","nda","litigation","governance"]},
 "locations": ["pune","mumbai","navi mumbai","thane","ahilyanagar","ahmednagar","remote"],
 "max_min_years": 2, "min_score": 50}
def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, url TEXT UNIQUE, dupkey TEXT UNIQUE,
      title, company, location, source, posted TEXT, score INT, band, status DEFAULT 'Discovered', descr, found_at)""")
    return c
def norm_url(u):
    p = urlsplit(u.strip()); return f"{p.netloc.lower().removeprefix('www.')}{p.path.rstrip('/')}"
def band(s): return ("Exceptional" if s>=95 else "Very strong" if s>=85 else "Strong" if s>=75
    else "Moderate" if s>=65 else "Weak" if s>=50 else "Not recommended")
def min_years(text):
    ys = [int(m.group(1)) for m in re.finditer(r"(\d+)\s*(?:\+|-|–|to)?\s*(?:\d+)?\s*(?:years|yrs)", text.lower())]
    return min(ys) if ys else None
def score(j, p=PROFILE):
    t, d = j["title"].lower(), (j.get("descr") or "").lower()
    kws = [k for ks in p["tracks"].values() for k in ks]
    s = 40 if any(k in t for k in kws) else 0
    s += min(20, 4*sum(k in d for k in kws))
    y = min_years(t + " " + d)
    if y is not None and y > p["max_min_years"]: return min(s, 40)   # needs real experience
    if any(w in (t+d) for w in ("fresher","graduate","entry level","entry-level","trainee","0-1","0-2")): s += 15
    loc = (j.get("location") or "").lower()
    if any(l in loc for l in p["locations"]): s += 15
    return min(s, 100)
def freshness(posted):
    if not posted: return "unknown"
    days = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(posted)).days
    return "24h" if days<1 else "48h" if days<2 else "3d" if days<3 else "7d" if days<7 else "14d" if days<14 else "older"
def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent":"personal-job-agent"}), timeout=20))
def fetch_greenhouse(board):
    for r in get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")["jobs"]:
        yield dict(url=r["absolute_url"], title=r["title"], company=board, location=r["location"]["name"],
                   posted=r.get("updated_at"), descr=re.sub("<[^>]+>"," ",r.get("content","")), source="greenhouse")
def fetch_lever(co):
    for r in get(f"https://api.lever.co/v0/postings/{co}?mode=json"):
        ts = dt.datetime.fromtimestamp(r["createdAt"]/1000, dt.timezone.utc).isoformat()
        yield dict(url=r["hostedUrl"], title=r["text"], company=co, location=r["categories"].get("location",""),
                   posted=ts, descr=r.get("descriptionPlain",""), source="lever")
def save(jobs, p=PROFILE):
    c, n = db(), 0
    for j in jobs:
        sc = score(j, p)
        if sc < p["min_score"]: continue
        key = f"{j['company'].lower()}|{re.sub(r'\W+','',j['title'].lower())}|{(j['location'] or '').lower()}"
        try:
            c.execute("INSERT INTO jobs(url,dupkey,title,company,location,source,posted,score,band,descr,found_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (norm_url(j["url"]), key, j["title"], j["company"], j["location"], j["source"], j["posted"], sc, band(sc), j["descr"], dt.datetime.now().isoformat())); n += 1
        except sqlite3.IntegrityError: pass   # duplicate
    c.commit(); return n
