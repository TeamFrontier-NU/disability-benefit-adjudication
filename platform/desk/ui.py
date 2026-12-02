"""Shared Streamlit pieces for the desk: styles, session state, cached runs, highlighting."""
from __future__ import annotations

import html
import re

import streamlit as st

from fasttrack.models import RULE_SOURCES

from . import engine, library, store
from .audit import arm_for

CSS = """
<style>
:root{--ft:#0f766e;--ft-bg:#e6f4f1;--hq:#1d4ed8;--hq-bg:#e8eefc;--warn:#b45309;--warn-bg:#fdf3e3;
      --bad:#b91c1c;--bad-bg:#fdecec;--muted:#5b6472;--line:#d9dee6;}
.block-container{padding-top:1.6rem;max-width:1350px}
.route{border-radius:10px;padding:14px 16px;margin:4px 0 10px 0;border:1px solid var(--line)}
.route.ft{background:var(--ft-bg);border-color:#9fd3c9}
.route.hq{background:var(--hq-bg);border-color:#b7c6f3}
.route .big{font-size:1.25rem;font-weight:700}
.route.ft .big{color:var(--ft)} .route.hq .big{color:var(--hq)}
.route .small{color:var(--muted);font-size:.9rem;margin-top:4px}
.chip{display:inline-block;padding:1px 8px;border-radius:999px;font-size:.78rem;margin:0 4px 3px 0;border:1px solid var(--line);background:#fff}
.chip.ok{border-color:#9fd3c9;background:var(--ft-bg);color:var(--ft)}
.chip.no{border-color:#f3c0c0;background:var(--bad-bg);color:var(--bad)}
.chip.warn{border-color:#f0d3a3;background:var(--warn-bg);color:var(--warn)}
.chip.hq{border-color:#b7c6f3;background:var(--hq-bg);color:var(--hq)}
.crit{padding:6px 0;border-bottom:1px solid #eef1f5}
.crit:last-child{border-bottom:none}
.quote{font-family:Georgia,serif;font-size:.92rem;background:#fafbfc;border-left:3px solid var(--line);padding:4px 8px;margin:4px 0}
.quote.ok{border-left-color:var(--ft)} .quote.claimant{border-left-color:var(--warn)} .quote.bad{border-left-color:var(--bad)}
.doc{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.82rem;white-space:pre-wrap;line-height:1.45;
     background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 14px;max-height:640px;overflow-y:auto}
.doc .pg{display:block;color:var(--muted);font-size:.75rem;border-top:1px dashed var(--line);margin:10px 0 4px 0;padding-top:4px}
mark.m-ok{background:#c8ebe3;padding:0 1px} mark.m-cl{background:#fde7b6;padding:0 1px} mark.m-tp{background:#f9cccc;padding:0 1px}
.kpi{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:#fff}
.kpi .v{font-size:1.35rem;font-weight:700} .kpi .l{color:var(--muted);font-size:.82rem}
.note{border-radius:8px;padding:8px 10px;margin:6px 0;font-size:.9rem}
.note.block{background:var(--bad-bg);border:1px solid #f3c0c0}
.note.warn{background:var(--warn-bg);border:1px solid #f0d3a3}
.note.info{background:#f4f6f9;border:1px solid var(--line)}
.legend span{margin-right:12px;font-size:.8rem}
@media (prefers-color-scheme: dark){
 .route.ft,.route.hq,.kpi,.doc,.chip,.quote,.note.info{background:transparent}
}
</style>
"""

SOURCE_LABEL = {
    "application": "Application (field office)",
    "claimant_form": "Claimant form",
    "ams_record": "Medical record",
    "ce_report": "Consultative exam",
    "third_party": "Third-party letter",
}
VIA_LABEL = {"field_office": "taken by the field office", "dds_request": "requested by the DDS",
             "claimant": "handed in by the claimant"}
RULE_PLAIN = {
    "11.08": "Spinal cord injury with complete loss of function in both legs (or arms), lasting 3 months",
    "13.14": "Small-cell lung cancer, or non-small-cell lung cancer that is inoperable, unresectable, recurrent or metastatic",
    "6.03": "Kidney disease treated with chronic dialysis",
    "grid": "Medical-vocational rule: age 50+ limited to sedentary work (or 55+ to light), no transferable skills",
    "12.x": "Mental disorders: always decided by an examiner",
}


def setup(title: str):
    st.markdown(CSS, unsafe_allow_html=True)
    st.title(title)


def examiner() -> str:
    return st.session_state.get("examiner", "").strip()


def mode() -> str:
    return st.session_state.get("reader_mode", "replay")


def settings():
    return dict(blind_share=float(store.get_setting("blind_share")), audit_share=float(store.get_setting("audit_share")),
                salt=str(store.get_setting("salt")))


def arm(case_id: str) -> str:
    """Blind or assisted. Reference cases (study, training, simulated library) are only drawn if the setting says so."""
    s = settings()
    e = entry(case_id)
    if e and e.source in {"study", "simulated"} and not store.get_setting("draw_reference"):
        return "assisted"
    return arm_for(case_id, s["salt"], s["blind_share"])


@st.cache_data(show_spinner=False)
def _entries_cached(_v: int):
    return library.entries()


def entries():
    return _entries_cached(st.session_state.get("lib_version", 0))


def refresh_library():
    st.session_state["lib_version"] = st.session_state.get("lib_version", 0) + 1
    st.session_state.pop("runs", None)


def entry(case_id):
    return next((e for e in entries() if e.case_id == case_id), None)


@st.cache_resource(show_spinner=False)
def _built(case_id: str, _v: int):
    return library.load(case_id)


def built(case_id: str):
    return _built(case_id, st.session_state.get("lib_version", 0))


def get_run(case_id: str, run_mode: str | None = None, safeguards: bool = True):
    """Cached per session. Replay is instant; a live read happens once per case and is kept."""
    run_mode = run_mode or mode()
    runs = st.session_state.setdefault("runs", {})
    key = (case_id, run_mode, safeguards)
    if key not in runs:
        b = built(case_id)
        runs[key] = engine.run(b, run_mode, safeguards)
        if run_mode != "replay":
            st.session_state.setdefault("live_log", []).append(dict(case=case_id, cost=runs[key].cost_usd))
            # the next replay of this case now uses the fresh recording
            runs.pop((case_id, "replay", safeguards), None)
    return runs[key]


def route_box(route: str, sub: str = ""):
    if route == "fast_track":
        st.markdown(f'<div class="route ft"><div class="big">Fast track</div><div class="small">{html.escape(sub)}</div></div>',
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="route hq"><div class="big">Regular review (human queue)</div>'
                    f'<div class="small">{html.escape(sub)}</div></div>', unsafe_allow_html=True)


def chip(text: str, kind: str = "") -> str:
    return f'<span class="chip {kind}">{html.escape(text)}</span>'


def doc_kind_class(doc) -> str:
    if doc is None:
        return "bad"
    if doc.source_type in RULE_SOURCES and doc.received_via == "dds_request":
        return "ok"
    if doc.source_type in RULE_SOURCES or doc.source_type == "third_party":
        return "bad"
    return "claimant"


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def highlight_page(text: str, quotes: list[tuple[str, str]]) -> str:
    """HTML for one page with quotes marked. quotes: (quote, css class). Whitespace-tolerant matching."""
    out = html.escape(text)
    for q, cls in sorted(quotes, key=lambda x: -len(x[0])):
        q = _norm_ws(q).strip(" .;:,\"'")
        if len(q) < 4:
            continue
        pat = r"\s+".join(re.escape(html.escape(w)) for w in q.split(" "))
        out = re.sub(f"({pat})", rf'<mark class="{cls}">\1</mark>', out, count=3, flags=re.I)
    return out


def note_box(n):
    st.markdown(f'<div class="note {n.level}"><b>{html.escape(n.title)}</b>'
                + (f"<br>{html.escape(n.detail)}" if n.detail else "") + "</div>", unsafe_allow_html=True)


def kpi(col, value, label):
    col.markdown(f'<div class="kpi"><div class="v">{html.escape(str(value))}</div><div class="l">{html.escape(label)}</div></div>',
                 unsafe_allow_html=True)
