"""Run one case through the locked pipeline and add the desk's own checks.

Reader modes
  replay   recorded reader output (no key, no cost, works offline). Looks in results/desk_cache/ first,
           then in the halfway recordings in results/reader_cache/ (Gemini 3.7 Flash).
  claude   live Claude reader (fasttrack.reader.ClaudeReader); needs ANTHROPIC_API_KEY
  gemini   live Gemini reader (fasttrack.reader.GeminiReader); needs GOOGLE_API_KEY

Whatever happens (no recording, no key, network down, a refusal, a malformed answer), the case goes to the
human queue with the reason written down. The desk never shows an error page instead of a case.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from fasttrack.models import Item, ReadResult, RULE_SOURCES
from fasttrack.pipeline import RunResult, run_case
from fasttrack.reader import PRICES

from .efolder import BuiltCase

PLATFORM = Path(__file__).resolve().parents[1]
DESK_CACHE = PLATFORM / "results" / "desk_cache"
HALFWAY_CACHE = PLATFORM / "results" / "reader_cache"


def secret(name: str) -> str:
    try:
        import streamlit as st
        v = st.secrets.get(name)
        if v:
            return str(v)
    except Exception:
        pass
    return os.environ.get(name, "")


V1_SETS = {"demo", "calibration", "stress", "test"}


def ruleset_for(case) -> str:
    """The earlier simulated cases were built for the locked v1 checklist; everything else uses rule card v2."""
    return "v1" if case.case_set in V1_SETS else "v2"


def live_modes() -> list[str]:
    out = []
    if secret("ANTHROPIC_API_KEY") or secret("CASEGEN_API_KEY"):
        out.append("claude")
    if secret("GOOGLE_API_KEY") or secret("GEMINI_API_KEY"):
        out.append("gemini")
    return out


# ----------------------------------------------------------------------------- recorded output

def recording_path(case_id: str) -> Path | None:
    for f in (DESK_CACHE / f"{case_id}.json", HALFWAY_CACHE / f"{case_id}.json"):
        if f.exists():
            return f
    return None


def has_recording(case_id: str) -> bool:
    return recording_path(case_id) is not None


def save_recording(case_id: str, read: ReadResult, model: str, ruleset: str = "v1") -> Path:
    DESK_CACHE.mkdir(parents=True, exist_ok=True)
    f = DESK_CACHE / f"{case_id}.json"
    data = dict(case_id=case_id, model=model, ruleset=ruleset, recorded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                read=asdict(read))
    f.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return f


class ReplayReader:
    def __init__(self, ruleset: str = "v1"):
        self.name = "Recorded reader output"
        self.ruleset = ruleset

    def read(self, case) -> ReadResult:
        f = recording_path(case.case_id)
        if f is None:
            raise RuntimeError("no recorded AI reading for this case")
        rec = json.loads(f.read_text(encoding="utf-8"))
        if rec.get("ruleset", "v1") != self.ruleset:   # never score a reading against the other checklist
            raise RuntimeError("no recorded AI reading for this case under the current rule card")
        r = rec["read"]
        items = [Item(field=i["field"], value=str(i["value"]), quote=i["quote"], page=int(i["page"])) for i in r["items"]]
        model = rec.get("model", "")
        when = rec.get("recorded_at", "")[:10]
        return ReadResult(items=items, instruction_flags=[dict(x) for x in r["instruction_flags"]],
                          evidence_for_approval=[{k: v for k, v in x.items() if k not in {"verified", "source_type"}}
                                                 for x in r["evidence_for_approval"]],
                          missing_evidence=list(r["missing_evidence"]),
                          reader=f"Recorded {model} output ({when})", seconds=r.get("seconds", 0.0),
                          input_tokens=r.get("input_tokens", 0), output_tokens=r.get("output_tokens", 0))


def make_reader(mode: str, ruleset: str = "v1"):
    if mode == "replay":
        return ReplayReader(ruleset)
    if mode == "claude":
        k = secret("ANTHROPIC_API_KEY") or secret("CASEGEN_API_KEY")
        if k and not os.environ.get("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = k
        if ruleset == "v2":
            from .rules_v2 import ClaudeReaderV2
            return ClaudeReaderV2()
        from fasttrack.reader import ClaudeReader
        return ClaudeReader(model=os.environ.get("DESK_CLAUDE_MODEL", "claude-sonnet-5-5"))
    if mode == "gemini":
        if ruleset == "v2":
            raise RuntimeError("the Gemini reader only knows the earlier v1 checklist; use Claude for this case")
        k = secret("GOOGLE_API_KEY") or secret("GEMINI_API_KEY")
        if k and not os.environ.get("GOOGLE_API_KEY"):
            os.environ["GOOGLE_API_KEY"] = k
        from fasttrack.reader import GeminiReader
        return GeminiReader()
    raise ValueError(mode)


# ----------------------------------------------------------------------------- the desk's checks

@dataclass
class Note:
    level: str    # "block" (keeps the case off the fast track), "warn", "info"
    title: str
    detail: str = ""


@dataclass
class DeskResult:
    case_id: str
    run: RunResult
    route: str                  # fast_track or human_queue (never deny)
    reasons: list[str]
    notes: list[Note]
    reader_ok: bool
    mode: str
    cost_usd: float = 0.0
    timeline: list[dict] = field(default_factory=list)   # {"date", "label", "page"}


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _months(a: date, b: date) -> float:
    return (b - a).days / 30.4


def desk_notes(b: BuiltCase, run: RunResult) -> list[Note]:
    case, notes = b.case, []
    for w in b.warnings:
        notes.append(Note("block" if ("cannot read" in w or "could not be read" in w or "no text layer" in w) else "warn",
                          "File problem", w))
    if b.screen:
        if b.screen.cal and "match" in b.screen.cal.lower() and "no match" not in b.screen.cal.lower():
            notes.append(Note("info", "CAL software matched the allegation",
                              f"{b.screen.cal}. A CAL or QDD flag reads the claimant's own words only; it is not a finding."))
        if b.screen.qdd and b.screen.qdd.lower().startswith("selected"):
            notes.append(Note("info", "QDD model selected the claim", "The QDD score reads the application only; it is not a finding."))
        for u in b.screen.unanswered:
            notes.append(Note("warn", "Records requested, no response", u))
    recs = [d for d in case.documents if d.source_type in RULE_SOURCES]
    dated = [(d, _d(d.doc_date)) for d in recs if _d(d.doc_date)]
    filed = _d(case.filing_date)
    if dated and filed:
        latest = max(x for _, x in dated)
        age = _months(latest, filed)
        if age > 12:
            notes.append(Note("warn", "Newest medical evidence is more than 12 months before filing",
                              f"Latest record {latest:%m/%d/%Y}. SSA sets no recency cut-off (POMS DI 22505.008B.6), "
                              "but current severity may need new records or a consultative exam (DI 22510.005)."))
    claimant_recs = [d for d in recs if d.received_via == "claimant"]
    for d in claimant_recs:
        notes.append(Note("info", "Record handed in by the claimant",
                          f"{d.title}: shown to the examiner, but it cannot support a fast track on its own "
                          "(source rule). The DDS can request the same record from the provider."))
    if not run.read.items and not run.read.missing_evidence[:1]:
        notes.append(Note("block", "The AI returned no findings", "An examiner reviews this file unaided."))
    if any(m.startswith("Reader failed") for m in run.read.missing_evidence):
        notes.append(Note("block", "AI reading not available", run.read.missing_evidence[0].replace("Reader failed: ", "")))
    return notes


def timeline(b: BuiltCase, run: RunResult) -> list[dict]:
    """Dates that matter for the duration rule, from verified rule-eligible findings and the records themselves."""
    ev = []
    for i in run.read.items:
        labels = {"injury_or_onset_date": "Injury / onset (record)", "alleged_onset_date": "Alleged onset (claimant)",
                  "sci.loss_start_date": "Complete loss of function began (record)",
                  "sci.latest_complete_loss_date": "Latest exam still showing complete loss (record)"}
        if i.verified and i.field in labels and _d(i.value):
            ev.append(dict(date=_d(i.value), label=labels[i.field], page=i.page))
    for d in b.case.documents:
        if d.source_type in RULE_SOURCES and _d(d.doc_date):
            ev.append(dict(date=_d(d.doc_date), label=f"Latest visit in {d.provider or d.title}",
                           page=min(d.pages) if d.pages else None))
    if _d(b.case.filing_date):
        ev.append(dict(date=_d(b.case.filing_date), label="Claim filed", page=None))
    seen, out = set(), []
    for e in sorted(ev, key=lambda e: e["date"]):
        k = (e["date"], e["label"])
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out


def run(b: BuiltCase, mode: str = "replay", safeguards: bool = True) -> DeskResult:
    ruleset = ruleset_for(b.case)
    try:
        reader = make_reader(mode, ruleset)
    except Exception as e:
        class _Dead:
            name = mode

            def read(self, case):
                raise RuntimeError(f"{mode} reader could not start: {e}")
        reader = _Dead()
    t0 = time.time()
    if ruleset == "v2":
        from .rules_v2 import run_case as run_v2
        rr = run_v2(b.case, reader)
    else:
        rr = run_case(b.case, reader, k=1, safeguards=safeguards)
    rr.seconds = time.time() - t0
    notes = desk_notes(b, rr)
    reasons = list(rr.routing.reasons)
    route = rr.routing.route
    blocks = [n for n in notes if n.level == "block"]
    if route == "fast_track" and blocks:
        route = "human_queue"
        reasons = [f"{n.title}: {n.detail}" for n in blocks]
    reader_ok = not any(m.startswith("Reader failed") for m in rr.read.missing_evidence)
    if not reader_ok:
        route = "human_queue"
        reasons = ["The AI could not read this folder, so an examiner reviews it unaided."]
    model = getattr(reader, "model", "")
    pin, pout = PRICES.get(model, (0, 0))
    cost = (rr.read.input_tokens * pin + rr.read.output_tokens * pout) / 1e6 if mode != "replay" else 0.0
    if mode != "replay" and reader_ok and rr.read.items:
        try:
            save_recording(b.case.case_id, rr.read, model or mode, ruleset)
        except Exception:
            pass
    assert route in {"fast_track", "human_queue"}   # the desk never denies
    return DeskResult(b.case.case_id, rr, route, reasons, notes, reader_ok, mode, cost, timeline(b, rr))
