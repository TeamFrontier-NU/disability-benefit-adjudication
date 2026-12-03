"""Where the desk's cases come from. Every source returns the same Case object.

  study      the realistic claim folders of the participant study (C1-C6, training T1/Q1/Q2):
             official SSA-16, SSA-3368-BK and SSA-827 forms plus medical records, as PDFs
  simulated  the earlier generated cases (demo, calibration, stress); the test set is left out
  expanded   the larger case set, when its folder exists (platform format)
  imported   claim folders uploaded on the intake page
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fasttrack.intake import LocalFolderConnector
from fasttrack.models import Case

from .efolder import BuiltCase, FolderFile, build_case, build_from_dir

PLATFORM = Path(__file__).resolve().parents[1]
REPO = PLATFORM.parent
STUDY_CASES = REPO / "study" / "content" / "cases"
STUDY_TRAINING = REPO / "study" / "content" / "training"
SIMULATED = PLATFORM / "data" / "simulated"
IMPORTS = PLATFORM / "data" / "desk_imports"
KEYS = Path(__file__).with_name("data") / "study_keys.json"


def expanded_root() -> Path | None:
    for c in [os.environ.get("DESK_EXPANDED_CASES", ""), str(PLATFORM / "data" / "expanded"),
              "/mnt/project-files/05-expanded-cases/platform-format"]:
        if c and Path(c).is_dir() and any(Path(c).glob("*/case.json")):
            return Path(c)
    return None


@dataclass
class Entry:
    case_id: str
    title: str
    source: str            # study, simulated, expanded, imported
    group: str             # finer label for filters (e.g. "Study case", "Training", "calibration")
    reference: dict | None  # answer key: {"fast_track": bool, ...} or None
    imported_at: str = ""   # when an uploaded folder was added to the desk (UTC ISO); "" for the built-in sets


def _study_dirs() -> dict[str, Path]:
    out = {}
    for root in (STUDY_CASES, STUDY_TRAINING):
        if root.is_dir():
            for d in sorted(root.iterdir()):
                if d.is_dir() and re.fullmatch(r"[A-Z]\d", d.name) and any(d.glob("*.pdf")):
                    out[d.name] = d
    return out


@lru_cache(maxsize=1)
def _study_keys() -> dict:
    try:
        return json.loads(KEYS.read_text(encoding="utf-8"))
    except Exception:
        return {}


def entries() -> list[Entry]:
    out: list[Entry] = []
    keys = _study_keys()
    for cid, d in _study_dirs().items():
        b = _study_built(cid)
        out.append(Entry(cid, b.case.title if b else cid, "study",
                         "Training case" if cid[0] in "TQ" else "Study case", keys.get(cid)))
    if SIMULATED.is_dir():
        conn = LocalFolderConnector(SIMULATED)
        for c in conn.list_cases():
            if c["case_set"] == "test":
                continue   # the pre-registered test set is never browsed or re-run here
            out.append(Entry(c["case_id"], _doc_name(SIMULATED, c["case_id"]) or c["title"] or c["case_id"], "simulated",
                             c["case_set"], conn.answer_key(c["case_id"])))
    root = expanded_root()
    if root:
        conn = LocalFolderConnector(root)
        for c in conn.list_cases():
            # The generator's title describes the answer, so the desk shows the claimant's name instead.
            out.append(Entry(c["case_id"], _expanded_name(root, c["case_id"]), "expanded",
                             c.get("case_set") or "expanded", conn.answer_key(c["case_id"])))
    if IMPORTS.is_dir():
        for d in sorted(IMPORTS.iterdir()):
            m = d / "meta.json"
            if m.exists():
                meta = json.loads(m.read_text(encoding="utf-8"))
                out.append(Entry(d.name, meta.get("title", d.name), "imported", "Uploaded", None,
                                 meta.get("imported_at", "")))
    return out


@lru_cache(maxsize=64)
def _study_built(cid: str) -> BuiltCase | None:
    d = _study_dirs().get(cid)
    if not d:
        return None
    return build_from_dir(cid, d, case_set="study")


def _imported_built(cid: str) -> BuiltCase:
    d = IMPORTS / cid
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    files = [FolderFile(n, (d / "files" / n).read_bytes()) for n in meta["files"]]
    b = build_case(cid, files, meta.get("title", ""), case_set="imported")
    # Labels the examiner set on the intake page win over the automatic ones (and settle the "no stamp" warning).
    for doc in b.case.documents:
        lab = meta.get("labels", {}).get(doc.doc_id)
        if lab:
            b.warnings = [w for w in b.warnings if not (doc.file and w.startswith(doc.file) and "no receipt stamp" in w)]
            doc.source_type = lab.get("source_type", doc.source_type)
            doc.received_via = lab.get("received_via", doc.received_via)
            doc.provider = lab.get("provider", doc.provider)
            doc.doc_date = lab.get("doc_date", doc.doc_date)
    if meta.get("listed_providers") is not None:
        b.case.listed_providers = meta["listed_providers"]
    if meta.get("filing_date"):
        b.case.filing_date = meta["filing_date"]
    return b


_NAME = re.compile(r"^Name:\s*(.+?)\s*$", re.M)
_NUM_NAME = re.compile(r"^\s*\d+\.\s*Name:\s*(.+?)\s*(?:\(illustrative\))?\s*$", re.M)


@lru_cache(maxsize=512)
def _doc_name(root: Path, cid: str) -> str:
    """Mock claimant name printed in a simulated case's application extract ('' if none)."""
    try:
        for f in sorted((root / cid / "docs").glob("*")):
            m = _NUM_NAME.search(f.read_text(encoding="utf-8"))
            if m:
                return m.group(1).strip()
    except Exception:
        pass
    return ""


@lru_cache(maxsize=512)
def _expanded_name(root: Path, cid: str) -> str:
    """Claimant name from the SSA-3368 extract, never the generator's spoiler title."""
    try:
        for f in sorted((root / cid / "docs").glob("*3368*")):
            m = _NAME.search(f.read_text(encoding="utf-8"))
            if m:
                return m.group(1)
    except Exception:
        pass
    return f"Claimant {cid}"


def case_summary(cid: str) -> str:
    """The generator's description of an expanded case (shown only after a signed decision)."""
    root = expanded_root()
    try:
        return json.loads((root / cid / "case.json").read_text(encoding="utf-8")).get("title", "") if root else ""
    except Exception:
        return ""


def load(entry_or_id) -> BuiltCase:
    """A BuiltCase for any source (simulated cases get an empty screen and no warnings)."""
    cid = entry_or_id.case_id if isinstance(entry_or_id, Entry) else entry_or_id
    src = entry_or_id.source if isinstance(entry_or_id, Entry) else None
    if src in (None, "study") and cid in _study_dirs():
        return _study_built(cid)
    if src in (None, "imported") and (IMPORTS / cid / "meta.json").exists():
        return _imported_built(cid)
    for root in [SIMULATED, expanded_root()]:
        if root and (root / cid / "case.json").exists():
            case = LocalFolderConnector(root).load_case(cid)
            case.title = _expanded_name(root, cid) if root != SIMULATED else (_doc_name(root, cid) or case.title)
            return BuiltCase(case, None, [], {d.doc_id: ("record" if d.source_type in {"ams_record", "ce_report"}
                                                         else "form") for d in case.documents}, {})
    raise KeyError(f"Unknown case {cid}")


def save_import(cid: str, title: str, files: list[FolderFile], labels: dict, listed_providers: list[str] | None,
                filing_date: str = "") -> None:
    from datetime import datetime, timezone
    d = IMPORTS / cid
    (d / "files").mkdir(parents=True, exist_ok=True)
    for f in files:
        (d / "files" / f.name).write_bytes(f.data)
    meta = dict(title=title, files=[f.name for f in files], labels=labels, listed_providers=listed_providers,
                filing_date=filing_date, imported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    (d / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def filing_known(b: BuiltCase) -> bool:
    """True when the filing date comes from the claim itself (screen / SSA-16, case file, or typed at intake),
    False when the desk had to fall back to the day the folder was built."""
    m = IMPORTS / b.case.case_id / "meta.json"
    if m.exists():
        try:
            if json.loads(m.read_text(encoding="utf-8")).get("filing_date"):
                return True
        except Exception:
            pass
    if b.screen is None:
        return b.case.case_set != "imported"   # simulated and expanded cases carry a filing date in case.json
    from .efolder import _us
    return bool(_us(b.screen.filed or ""))


def condition_group(case: Case, ref: dict | None, items=None) -> str:
    """Coarse impairment group for the equity view: from the reference key, else from the reader's findings."""
    text = " ".join(str(v) for v in (ref or {}).values()).lower()
    if items:
        text += " " + " ".join(f"{i.field} {i.value}" for i in items if i.verified).lower()
    if re.search(r"spinal|sci_|11\.08|paraleg|quadripleg", text):
        return "Spinal cord"
    if re.search(r"lung|13\.14|carcinoma|cancer|leuk|glioblastoma|mesothelioma|sclc|hcc|gbm|meso|pancrea|esoph|stomach|breast", text):
        return "Cancer"
    if re.search(r"dialysis|kidney|renal|6\.03", text):
        return "Kidney"
    if re.search(r"\bals\b|amyotrophic|alzheimer|yoad", text):
        return "Neurological"
    if re.search(r"mental|schizo|depress|12\.0", text):
        return "Mental"
    return "Other"
