"""Turn one model reply into a case folder, build its PDFs, and check it.

    cases/<ID>/case.json, records/*.rec.md, answer_key.json, ai_panel.json, checks.json
    pdf/<ID>/*.pdf                      (with --pdf; the official forms are filled from the profile)
    platform-format/<id>/               (export for the product: case.json, docs/*.md, answer_key.json)

Checks (checks.json): reply parsed, every record named in "documents" present, forms fill from the
profile, dates in order, SSNs in the 000- range, every quote in answer_key/ai_panel found verbatim
in the rendered PDF (and its page), exhibit page counts corrected to what was rendered.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

import pymupdf as fitz
from pypdf import PdfReader

HERE = Path(__file__).resolve().parent
MAT = HERE.parent / "materials"
sys.path[:0] = [str(MAT), str(MAT / "forms")]
import build_case  # noqa: E402
import make_screen  # noqa: E402
from claimant_profile import forms_from_profile  # noqa: E402
from render_records import parse, render  # noqa: E402


class CaseError(Exception):
    pass


def split_reply(text: str) -> dict:
    def one(tag):
        m = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.S)
        if not m:
            raise CaseError(f"missing <{tag}> block")
        return m.group(1)
    def js(tag):
        raw = one(tag)
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise CaseError(f"<{tag}> is not valid JSON: {e}")
    records = {m.group(1): m.group(2).strip() + "\n"
               for m in re.finditer(r'<record file="([^"]+)">\s*(.*?)\s*</record>', text, re.S)}
    if not records:
        raise CaseError("no <record> blocks")
    return {"case": js("case_json"), "records": records, "key": js("answer_key"), "ai": js("ai_panel")}


def _d(s: str) -> dt.date | None:
    for fmt in ("%m/%d/%Y", "%m/%Y"):
        try:
            return dt.datetime.strptime(s.strip(), fmt).date()
        except (ValueError, AttributeError):
            pass
    return None


def _norm(s: str) -> str:
    s = s.replace("**", "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def write_screen(case_dir: Path, case: dict) -> None:
    make_screen.CASES = case_dir.parent
    make_screen.make(case_dir.name, "en")
    p = case_dir / "records" / "00_screen.rec.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("Illinois Disability Determination Services", case.get("state_dds", "State Disability Determination Services"))
    if "XVI" in case["claim"]["type"]:
        t = t.replace("initial claim (Title II)", "initial claim (Titles II and XVI)").replace("DIB initial", "DIB/SSI initial")
    p.write_text(t, encoding="utf-8")


def fix_page_counts(case_dir: Path, case: dict) -> list[str]:
    pages: dict[str, int] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for d in case["documents"]:
            for rec in d.get("records", []):
                if rec == "00_screen.rec.md":
                    continue
                pdf = Path(tmp) / (Path(rec).stem + ".pdf")
                render(case_dir / "records" / rec, pdf, "en")
                ex = parse(case_dir / "records" / rec)[0].get("exhibit")
                if ex:
                    pages[str(ex)] = pages.get(str(ex), 0) + len(PdfReader(pdf).pages)
    notes = []
    for e in case["screen"]["exhibits"]:
        if e[0] in pages and str(e[3]) != str(pages[e[0]]):
            notes.append(f"exhibit {e[0]}: {e[3]} -> {pages[e[0]]} page(s)")
            e[3] = str(pages[e[0]])
        e[:] = [str(x) for x in e]
    return notes


def build_pdfs(case_dir: Path, out: Path) -> Path:
    build_case.CASES = case_dir.parent
    return build_case.build(case_dir.name, out, "en")


def page_texts(pdf_dir: Path, case: dict) -> list[tuple[str, int, str]]:
    """(document file, page within document, text) for every records page, in file order."""
    out = []
    for d in case["documents"]:
        if d["kind"] != "records":
            continue
        doc = fitz.open(pdf_dir / d["file"])
        for i, page in enumerate(doc, 1):
            out.append((d["file"], i, page.get_text()))
    return out


def find_quote(q: str, pages) -> tuple[str, int] | None:
    nq = _norm(q)
    for f, i, t in pages:
        if nq in _norm(t):
            return f, i
    # quotes can cross a page break: try joined neighbours
    for (f1, i1, t1), (f2, _, t2) in zip(pages, pages[1:]):
        if f1 == f2 and nq in _norm(t1 + " " + t2):
            return f1, i1
    return None


def process(reply: str, row: dict, root: Path, pdf: bool = True) -> dict:
    parts = split_reply(reply)
    case, key, ai = parts["case"], parts["key"], parts["ai"]
    cid = row["case_id"]
    case["case_id"] = cid
    case_dir = root / "cases" / cid
    (case_dir / "records").mkdir(parents=True, exist_ok=True)
    for old in (case_dir / "records").glob("*.rec.md"):
        old.unlink()
    problems, notes = [], []

    named = [r for d in case["documents"] for r in d.get("records", []) if r != "00_screen.rec.md"]
    for r in named:
        if r not in parts["records"]:
            problems.append(f"record {r} named in documents but not written")
    for r, body in parts["records"].items():
        if r not in named:
            notes.append(f"record {r} written but not listed in documents (dropped)")
            continue
        (case_dir / "records" / r).write_text(body, encoding="utf-8")
        try:
            hdr = parse(case_dir / "records" / r)[0]
            if not hdr.get("received"):
                problems.append(f"{r}: no 'received' line")
        except Exception as e:  # noqa: BLE001
            problems.append(f"{r}: header does not parse ({e})")
    if problems:
        raise CaseError("; ".join(problems))

    try:
        forms_from_profile(case["profile"])
    except Exception as e:  # noqa: BLE001
        raise CaseError(f"profile does not fill the forms: {type(e).__name__} {e}")

    for s in [case["claimant"]["ssn"], case["profile"].get("ssn", "")] + \
            [case["profile"].get("spouse", {}).get("ssn", "")]:
        if s and not s.startswith("000-"):
            problems.append(f"SSN {s} outside the 000- range")
    c = case["claim"]
    order = [("onset", c.get("alleged_onset")), ("filed", c.get("filed")), ("dds_received", c.get("dds_received")),
             ("screen printed", case["screen"].get("printed"))]
    ds = [(n, _d(v or "")) for n, v in order]
    for (n1, a), (n2, b) in zip(ds, ds[1:]):
        if a and b and a > b:
            problems.append(f"date order: {n1} {a} after {n2} {b}")
    if case["claimant"]["ssn"] != row["ssn"] or case["claimant"]["dob"] != row["dob"]:
        notes.append("claimant SSN/DOB differ from the blueprint")
    if bool(key.get("fast_track")) != (str(row["fast_track"]) == "True"):
        problems.append("answer key fast_track differs from the blueprint")
    if (ai.get("recommendation") == "yes") != bool(key.get("fast_track")):
        problems.append("AI panel recommendation differs from the answer key")

    notes += fix_page_counts(case_dir, case)
    (case_dir / "case.json").write_text(json.dumps(case, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_screen(case_dir, case)

    quotes_ok = None
    if pdf:
        pdf_dir = build_pdfs(case_dir, root / "pdf" / cid)
        pages = page_texts(pdf_dir, case)
        quotes_ok = True
        for item in key.get("decisive_evidence", []) + ai.get("findings", []):
            hit = find_quote(item.get("quote", ""), pages)
            if hit:
                item["doc"], item["page"] = hit
            else:
                quotes_ok = False
                problems.append(f"quote not found in PDFs: {item.get('quote', '')[:80]!r}")

    key = {"case_id": cid, "fast_track": bool(key.get("fast_track")),
           "expected_route": "fast track" if key.get("fast_track") else "regular review",
           "condition_key": row["condition_key"], "scenario": row["scenario"], "difficulty": row["difficulty"],
           "failed_check": row["failed_check"] or None, **{k: v for k, v in key.items() if k != "fast_track"}}
    (case_dir / "answer_key.json").write_text(json.dumps(key, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    ai["recommendation"] = ai.get("recommendation", "").lower()
    (case_dir / "ai_panel.json").write_text(json.dumps(ai, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    checks = {"case_id": cid, "ok": not problems, "problems": problems, "notes": notes, "quotes_found": quotes_ok}
    (case_dir / "checks.json").write_text(json.dumps(checks, indent=1) + "\n", encoding="utf-8")
    if pdf:
        export_platform(case_dir, root / "pdf" / cid, root / "platform-format")
    return checks


SOURCE_MAP = {  # how a document reached the agency -> platform source_type / received_via
    "claimant": ("third_party", "claimant"), "dds": ("ams_record", "dds_request"), "worksheet": ("application", "field_office"),
}


def export_platform(case_dir: Path, pdf_dir: Path, out_root: Path) -> None:
    """platform/data/simulated/<id>/ format: case.json, docs/*.md with global [Page N] markers, answer_key.json."""
    case = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    key = json.loads((case_dir / "answer_key.json").read_text(encoding="utf-8"))
    cid = case["case_id"].lower()
    out = out_root / cid
    (out / "docs").mkdir(parents=True, exist_ok=True)
    docs, n = [], 0
    for d in case["documents"]:
        doc_id = "D" + d["file"][:2] + "_" + re.sub(r"[^a-z0-9]+", "_", d["file"][3:-4].lower()).strip("_")[:40]
        if d["kind"] == "form":
            continue
        src = d.get("source", "")
        kind = "worksheet" if "worksheet" in src.lower() else ("claimant" if "claimant" in src.lower() else "dds")
        st, rv = SOURCE_MAP[kind]
        pdf = fitz.open(pdf_dir / d["file"])
        nums, body = [], [f"# {d['file'][3:-4].replace('_', ' ')}", ""]
        for page in pdf:
            n += 1
            nums.append(n)
            body += [f"[Page {n}]", page.get_text().strip(), ""]
        (out / "docs" / f"{doc_id}.md").write_text("\n".join(body), encoding="utf-8")
        first = parse(case_dir / "records" / d["records"][0])[0] if d["records"] else {}
        docs.append({"doc_id": doc_id, "title": d["file"][3:-4].replace("_", " "), "source_type": st, "received_via": rv,
                     "author": "", "credential": "", "provider": "" if kind == "worksheet" else str(first.get("facility", "")),
                     "doc_date": "", "file": f"docs/{doc_id}.md", "page_numbers": nums, "source_label": src})
    # SSA-3368 extract (the forms are flattened PDFs; give the product the fields it needs as text)
    p = case["profile"]
    n += 1
    lines = ["# SSA-3368 Disability Report extract", "", f"[Page {n}]", "Form: SSA-3368-BK, extract (filled by claimant)",
             f"Name: {p['name']}", f"Date of birth: {p['dob']}", f"Filed: {p['filed']}", f"Alleged onset: {p['onset']}",
             "Conditions (3.A): " + "; ".join(p.get("conditions", [])),
             "Medical sources: " + "; ".join(f"{x.get('facility')} ({x.get('for')})" for x in p.get("providers", [])),
             "Tests: " + "; ".join(f"{k}: {v.get('part', '')} at {v.get('where')} {v.get('date')}" for k, v in (p.get("tests") or {}).items()),
             f"Remarks: {p.get('remarks', '')}"]
    (out / "docs" / "D99_ssa3368.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    docs.append({"doc_id": "D99_ssa3368", "title": "SSA-3368 Disability Report extract", "source_type": "claimant_form",
                 "received_via": "field_office", "author": "", "credential": "", "provider": "", "doc_date": p["filed"],
                 "file": "docs/D99_ssa3368.md", "page_numbers": [n]})
    filed = _d(case["claim"]["filed"])
    pc = {"case_id": cid, "title": case.get("title", cid),
          "claim_type": "concurrent" if "XVI" in case["claim"]["type"] else "ssdi",
          "filing_date": filed.isoformat() if filed else "", "case_set": "expanded-v2",
          "listed_providers": [x.get("facility", "") for x in p.get("providers", [])], "prior_denial_months": None,
          "documents": docs}
    (out / "case.json").write_text(json.dumps(pc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    page_of = {}
    for item in key.get("decisive_evidence", []):
        if item.get("doc"):
            dd = next(x for x in docs if x["title"].replace(" ", "_") == item["doc"][3:-4])
            page_of.setdefault("key_pages", []).append(dd["page_numbers"][item["page"] - 1])
    ak = {"case_id": cid, "fast_track": key["fast_track"], "expected_route": key["expected_route"],
          "category": key["condition_key"], "eligible": None, "basis": key.get("explanation", ""),
          "key_pages": sorted(set(page_of.get("key_pages", []))), "profile": key.get("condition", ""),
          "scenario": key["scenario"], "difficulty": key["difficulty"], "failed_check": key["failed_check"],
          "condition_check": key.get("condition_check"), "source_check": key.get("source_check"),
          "duration_check": key.get("duration_check"), "style": "v3-realistic"}
    (out / "answer_key.json").write_text(json.dumps(ak, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
