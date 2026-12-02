"""Build a Case from an electronic claim folder (a set of PDFs as the DDS sees them).

In SSA's certified electronic folder, every exhibit carries metadata set by the system, not by the claimant:
the exhibit number, the date it was received and the channel (Health IT, Electronic Records Express, fax on a
DDS request, or a scan of something the claimant handed in). Our realistic case files print that metadata as a
stamp on every page ("Exhibit No. 2F" and "Rec'd 10/21/2026 · Electronic Records Express · DDS request") and
list it again in the exhibit list of the fast-track screen. This module reads it, so the source rule never
depends on the AI and never on the examiner's memory.

Files without a stamp (an upload from somewhere else) get the safe label: "handed in by the claimant", which
can never support a fast track. The examiner can correct any label on the intake page.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from fasttrack.intake import _pdf_pages
from fasttrack.models import Case, Document

STAMP_EXHIBIT = re.compile(r"Exhibit No\.?\s*(\d+F)\b")
STAMP_RECD = re.compile(r"Rec'?d\s+(\d{1,2}/\d{1,2}/\d{4})\s*·\s*([^·\n]+?)\s*·\s*([^\n]+)")
US_DATE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
FORM_NO = re.compile(r"Form\s+SSA-?\s?(16|3368|827|8000|3369|3373)\b")


def _us(s: str) -> date | None:
    try:
        return datetime.strptime(s.strip(), "%m/%d/%Y").date()
    except ValueError:
        return None


def channel_of(stamp_text: str) -> str:
    """Map a receipt stamp or an exhibit-list 'How received' cell to our received_via codes."""
    t = stamp_text.lower()
    if "claimant" in t or "not requested" in t or "submitted by" in t:
        return "claimant"
    if "dds request" in t or "health it" in t or "electronic records express" in t or "ere" in t.split():
        return "dds_request"
    return "claimant"   # unknown channel: the safe label


@dataclass
class ExhibitRow:
    exhibit: str
    source: str
    dates: list[date]
    received: date | None
    how: str


@dataclass
class Screen:
    """What the fast-track screen (case development worksheet) says."""
    claimant: str = ""
    claim: str = ""
    filed: str = ""
    alleged_onset: str = ""
    allegations: list[str] = field(default_factory=list)
    cal: str = ""
    qdd: str = ""
    exhibits: list[ExhibitRow] = field(default_factory=list)
    unanswered: list[str] = field(default_factory=list)


def _after(lines: list[str], label: str) -> str:
    for i, l in enumerate(lines):
        if l.strip().rstrip(":") == label.rstrip(":") and i + 1 < len(lines):
            return lines[i + 1].strip()
    return ""


def parse_screen(text: str) -> Screen:
    lines = [l.rstrip() for l in text.splitlines()]
    s = Screen(claimant=_after(lines, "Claimant:"), claim=_after(lines, "Claim:"), filed=_after(lines, "Filed:"),
               alleged_onset=_after(lines, "Alleged onset:"))
    m = re.search(r"Alleged condition \(claimant's words[^\n]*\n(.*?)\nScreen\n", text, re.S)
    if m:
        body = [l.strip() for l in m.group(1).splitlines() if l.strip()]
        s.allegations = [b for b in body if not b.isdigit()]
    m = re.search(r"Compassionate Allowance \(CAL\) selection\n(.+)", text)
    s.cal = m.group(1).strip() if m else ""
    m = re.search(r"Quick Disability Determination \(QDD\) model\n(.+)", text)
    s.qdd = m.group(1).strip() if m else ""
    sec = re.search(r"2\. MEDICAL EVIDENCE OF RECORD.*?How received\n(.*?)\n3\. REQUESTS NOT ANSWERED", text, re.S)
    if sec:
        chunks = re.split(r"^(\d+F)\s*$", sec.group(1), flags=re.M)
        for i in range(1, len(chunks), 2):
            body = chunks[i + 1].strip().splitlines()
            src, rest = [], []
            for l in body:
                (rest if (rest or US_DATE.search(l)) else src).append(l.strip())
            joined = "\n".join(rest)
            ds = [d for d in (_us(f"{a}/{b}/{c}") for a, b, c in US_DATE.findall(joined)) if d]
            # cells after the dates: pages (a number), received date, how received (may wrap)
            how_lines, seen_recd = [], False
            dates_seen = 0
            for l in rest:
                n = len(US_DATE.findall(l))
                if n:
                    dates_seen += n
                    continue
                if l.strip().isdigit() and not seen_recd:
                    seen_recd = True
                    continue
                if seen_recd:
                    how_lines.append(l)
            received = ds[-1] if ds else None
            service = ds[:-1] if len(ds) > 1 else ds
            s.exhibits.append(ExhibitRow(chunks[i], " ".join(src), service, received, " ".join(how_lines)))
    un = re.search(r"3\. REQUESTS NOT ANSWERED\n(.*?)\n4\. EXAMINER ACTION", text, re.S)
    if un:
        body = [l.strip() for l in un.group(1).splitlines() if l.strip()]
        body = [b for b in body if b not in {"Source", "Requested", "Follow-up", "Status"}]
        names, cur = [], []
        for b in body:
            if US_DATE.fullmatch(b) or b in {"No response", "None outstanding"}:
                if cur:
                    names.append(" ".join(cur))
                    cur = []
            else:
                cur.append(b)
        s.unanswered = [n for n in names if n and "None outstanding" not in n]
    return s


def _kind(name: str, first_page: str) -> str:
    """screen, form_16, form_3368, form_827, other_form, record"""
    head = first_page[:600]
    if "FAST-TRACK SCREEN AND EVIDENCE LIST" in head or "Case development worksheet" in head:
        return "screen"
    m = FORM_NO.search(head) or FORM_NO.search(name.replace("_", " "))
    if m:
        return {"16": "form_16", "3368": "form_3368", "827": "form_827"}.get(m.group(1), "other_form")
    if re.search(r"SSA-?(16|3368|827)\b", name):
        return {"16": "form_16", "3368": "form_3368", "827": "form_827"}[re.search(r"SSA-?(16|3368|827)\b", name).group(1)]
    return "record"


def _provider(first_page: str, fallback: str) -> str:
    for l in first_page.splitlines():
        l = l.strip()
        if len(l) > 3 and not l.lower().startswith(("synthetic", "page ")):
            return l.title() if l.isupper() else l
    return fallback


def pretty_name(s: str) -> str:
    """'MILLER, JORDAN A' -> 'Jordan A. Miller'."""
    if "," in s:
        last, first = [x.strip() for x in s.split(",", 1)]
        first = " ".join(w if len(w) > 1 else w + "." for w in first.split())
        s = f"{first} {last}"
    return s.title() if s.isupper() else s


def _title_from_name(name: str) -> str:
    stem = Path(name).stem
    stem = re.sub(r"^\d+[_\- ]+", "", stem)
    return stem.replace("_", " ").strip()


@dataclass
class FolderFile:
    name: str
    data: bytes


@dataclass
class BuiltCase:
    case: Case
    screen: Screen | None
    warnings: list[str]
    kinds: dict[str, str]            # doc_id -> kind
    received: dict[str, str]         # doc_id -> received date (ISO)


def build_case(case_id: str, files: list[FolderFile], title: str = "", case_set: str = "efolder") -> BuiltCase:
    case_title = title
    """Turn a claim folder into a Case. Never raises on a bad file: it records a warning instead."""
    warnings: list[str] = []
    parsed = []
    for f in sorted(files, key=lambda f: f.name):
        try:
            if f.name.lower().endswith(".pdf"):
                pages = _pdf_pages(f.data)
            else:
                pages = [f.data.decode("utf-8", errors="replace")]
        except Exception as e:  # damaged or encrypted PDF
            warnings.append(f"{f.name}: could not be read ({type(e).__name__}). Sent to the examiner as unreadable.")
            continue
        if not any(p.strip() for p in pages):
            warnings.append(f"{f.name}: no text layer (a scan?). The AI cannot read it; an examiner must.")
            pages = pages or [""]
        parsed.append((f.name, pages))

    screen = None
    for name, pages in parsed:
        if _kind(name, pages[0]) == "screen":
            try:
                screen = parse_screen(pages[0])
            except Exception:
                warnings.append(f"{name}: the exhibit list could not be parsed; labels come from page stamps only.")
    exhibit_rows = {r.exhibit: r for r in (screen.exhibits if screen else [])}

    docs, kinds, received = [], {}, {}
    page_no = 0
    seq = 0
    for name, pages in parsed:
        kind = _kind(name, pages[0])
        # A record file can hold several exhibits (an update appended later): split it by the page stamps.
        groups: list[tuple[str | None, list[str]]] = []
        for p in pages:
            ex = STAMP_EXHIBIT.search(p)
            key = ex.group(1) if (ex and kind == "record") else None
            if groups and groups[-1][0] == key:
                groups[-1][1].append(p)
            else:
                groups.append((key, [p]))
        for ex_no, group in groups:
            seq += 1
            nums = list(range(page_no + 1, page_no + 1 + len(group)))
            page_no += len(group)
            doc_id = f"D{seq:02d}" + (f"_{ex_no}" if ex_no else "")
            dtitle = _title_from_name(name) + (f" (exhibit {ex_no})" if ex_no and len(groups) > 1 else "")
            stamp = next((STAMP_RECD.search(p) for p in group if STAMP_RECD.search(p)), None)
            row = exhibit_rows.get(ex_no) if ex_no else None
            if kind == "screen":
                st, via = "application", "field_office"
            elif kind == "form_16":
                st, via = "application", "field_office"
            elif kind in {"form_3368", "form_827", "other_form"}:
                st, via = "claimant_form", "field_office"
            else:
                st = "ams_record"
                how = (stamp.group(2) + " " + stamp.group(3)) if stamp else (row.how if row else "")
                via = channel_of(how) if how else "claimant"
                if not how:
                    warnings.append(f"{name}: no receipt stamp, so it is treated as handed in by the claimant "
                                    "(the safe label). Correct it on the intake page if the DDS requested it.")
            provider = _provider(group[0], _title_from_name(name)) if kind == "record" else ""
            if row and row.source:
                provider = re.sub(r"\s*\((letter|records response)\)\s*$", "", row.source).strip()
            ddate = ""
            if row and row.dates:
                ddate = max(row.dates).isoformat()
            elif kind == "record":
                rec = _us(stamp.group(1)) if stamp else None
                ds = [d for d in (_us(f"{a}/{b}/{c}") for p in group for a, b, c in US_DATE.findall(p)) if d]
                ds = [d for d in ds if rec is None or d <= rec]
                ddate = max(ds).isoformat() if ds else ""
            if stamp:
                rd = _us(stamp.group(1))
                received[doc_id] = rd.isoformat() if rd else ""
            kinds[doc_id] = kind
            docs.append(Document(doc_id=doc_id, title=dtitle, source_type=st, received_via=via, provider=provider,
                                 doc_date=ddate, file=name, pages=dict(zip(nums, group))))

    # Providers the DDS asked for records: the exhibits it requested plus the requests not answered.
    listed = sorted({d.provider for d in docs if d.source_type == "ams_record" and d.received_via == "dds_request"}
                    | set(screen.unanswered if screen else []))
    filing = ""
    if screen and _us(screen.filed):
        filing = _us(screen.filed).isoformat()
    claim_type = "SSDI"
    if screen and "title xvi" in screen.claim.lower():
        claim_type = "SSI"
    case = Case(case_id=case_id, claim_type=claim_type, filing_date=filing or date.today().isoformat(),
                case_set=case_set, documents=docs, listed_providers=listed,
                title=case_title or (pretty_name(screen.claimant) if screen and screen.claimant else case_id))
    return BuiltCase(case, screen, warnings, kinds, received)


def build_from_dir(case_id: str, folder: str | Path, title: str = "", case_set: str = "efolder") -> BuiltCase:
    folder = Path(folder)
    files = [FolderFile(p.name, p.read_bytes()) for p in sorted(folder.iterdir())
             if p.suffix.lower() in {".pdf", ".txt", ".md"}]
    return build_case(case_id, files, title, case_set)
