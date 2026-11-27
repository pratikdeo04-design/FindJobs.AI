import re, subprocess, pathlib
from docx import Document
from docx.shared import Pt, Inches
# Master profile: ONLY facts the candidate has stated. Edit/verify before use.
P = dict(name="Pratik Anand Dev", phone="8669118534", email="pratikdeo04@gmail.com",
 city="Ahilyanagar, Maharashtra", linkedin="https://www.linkedin.com/in/pratik-dev-0a9347434",
 education=["LL.B., Savitribai Phule Pune University, 2026 - 61.34%", "B.Com, Savitribai Phule Pune University, 2023 - 71.25%",
            "HSC, Maharashtra State Board, 2020 - 77.23%", "SSC, Maharashtra State Board, 2018 - 81.40%"],
 quals=["AIBE (All India Bar Examination) qualified, 2026",
        "LawSikho 21 Day Contract Drafting Program (certificate, 21 Oct 2026)"],
 experience=["Legal Intern, Lex Saarthi", "Legal Intern, Office of Adv. S.V.L Narsimha Rao",
             "Legal Intern, VidhiQue Foundation", "Legal Intern, Vakil Plus"],
 bullets=[  # (text, tags) - every line must be true
  ("Drafted a sale deed, lease deed, NDA and co-founders agreement as practice assignments", "contract drafting agreement nda commercial documentation"),
  ("Drafted a joint mutual-consent divorce petition under S. 13-B(1) Hindu Marriage Act", "drafting litigation petition family court"),
  ("Wrote a legal memorandum on enforceability of NDAs and non-competes in India", "nda contract research enforceability commercial"),
  ("Argued the Respondent side in moot court (NOHA v. State of India) and prepared the memorial", "moot court litigation advocacy research"),
  ("Researched and wrote on Article 21 / right to die and analysed Aruna Shanbaug v. Union of India", "legal research constitutional case analysis"),
  ("Prepared a legal research note on laws governing websites across jurisdictions", "legal research compliance regulatory technology"),
 ],
 skills=["Legal drafting", "Legal research", "Contract review", "Typing: English 40 wpm, Hindi/Marathi 30 wpm"])
STOP = set("the and for with our you are will this that from have has your their about work team role job".split())
def words(t): return {w for w in re.findall(r"[a-z]{3,}", t.lower()) if w not in STOP}
def tailor(job):
    jw = words(job["title"] + " " + (job.get("descr") or ""))
    ranked = sorted(P["bullets"], key=lambda b: -len(jw & words(b[0] + " " + b[1])))
    hits = sorted(jw & words(" ".join(b[0] + " " + b[1] for b in ranked[:4])))
    return [b[0] for b in ranked], hits
def resume_docx(job, path):
    bl, _ = tailor(job); d = Document()
    for s in d.sections: s.top_margin = s.bottom_margin = Inches(0.7); s.left_margin = s.right_margin = Inches(0.8)
    d.styles["Normal"].font.name = "Calibri"; d.styles["Normal"].font.size = Pt(10.5)
    d.add_heading(P["name"], 0)
    d.add_paragraph(f'{P["city"]} | {P["phone"]} | {P["email"]}\n{P["linkedin"]}')
    def sec(t, items, bullet=True):
        d.add_heading(t, 2)
        for i in items: d.add_paragraph(i, style="List Bullet" if bullet else None)
    sec("Education", P["education"], False); sec("Qualifications & Certifications", P["quals"])
    sec("Relevant Work", bl[:5]); sec("Legal Internships", P["experience"]); sec("Skills", P["skills"])
    d.save(path)
def cover_letter(job, hits):
    bl, _ = tailor(job)
    return (f'Dear Hiring Team,\n\nI am applying for the {job["title"]} position at {job["company"]}. I am a law graduate (LL.B., 2026) '
     f'and AIBE-qualified, and I have completed legal internships alongside hands-on drafting and research work.\n\n'
     f'Relevant to this role: {bl[0].rstrip(".")}; {bl[1][0].lower()+bl[1][1:].rstrip(".")}.\n\n'
     f'I would welcome the chance to discuss how I can contribute. My resume is attached.\n\nRegards,\n{P["name"]}\n{P["phone"]} | {P["email"]}')
def email(job):
    return dict(subject=f'Application for {job["title"]} - {P["name"]}',
      body=f'Dear Hiring Team,\n\nPlease find attached my resume and cover letter for the {job["title"]} role at {job["company"]}. '
           f'I am an AIBE-qualified law graduate with drafting and legal research experience. I would be glad to speak further.\n\nRegards,\n{P["name"]}\n{P["phone"]}')
def make_pack(job, out="packs"):
    out = pathlib.Path(out) / re.sub(r"\W+", "_", f'{job["company"]}_{job["title"]}')[:60]; out.mkdir(parents=True, exist_ok=True)
    _, hits = tailor(job); resume_docx(job, out / "resume.docx")
    (out / "cover_letter.txt").write_text(cover_letter(job, hits)); e = email(job)
    (out / "email.txt").write_text(f'Subject: {e["subject"]}\n\n{e["body"]}')
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(out), str(out / "resume.docx")], capture_output=True, timeout=120)
    return {"folder": str(out), "keyword_hits": hits, "files": sorted(p.name for p in out.iterdir())}
