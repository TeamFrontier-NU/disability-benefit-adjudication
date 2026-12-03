"""Shared Streamlit pieces for the desk: styles, session state, cached runs, highlighting."""
from __future__ import annotations

import html
import re

import streamlit as st

from fasttrack.models import RULE_SOURCES

from . import demo_seed, engine, library, store
from .audit import arm_for

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;600;700&display=swap');
:root{--navy:#1a4480;--blue:#005ea2;--ink:#1b1b1b;--muted:#565c65;--line:#dfe1e2;--light:#f0f0f0;
      --ft:#216e1f;--ft-bg:#ecf3ec;--hq:#1a4480;--hq-bg:#e8f0f8;--warn:#7a591a;--warn-bg:#faf3d1;
      --bad:#b50909;--bad-bg:#f8e1de;--eval:#3d4551;}
html,body,[class*="st-"]:not([data-testid="stIconMaterial"]),.stMarkdown,button,input,textarea,select{font-family:'Public Sans',-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif}
.block-container{padding-top:3.2rem;max-width:1360px}
h1{font-size:1.75rem!important;font-weight:700!important;color:var(--ink);padding-top:.2rem!important}
h2{font-size:1.25rem!important}h3{font-size:1.1rem!important}
h2,h3,h4{font-weight:700!important;color:var(--ink)}
.stButton button,.stDownloadButton button,.stFormSubmitButton button{border-radius:4px}
[data-testid="stSidebar"]{border-right:1px solid var(--line)}
.gov-banner{background:var(--light);color:var(--muted);font-size:.78rem;padding:4px 12px;margin:0 0 0 0;border-bottom:1px solid var(--line)}
.gov-head{display:flex;justify-content:space-between;align-items:flex-end;background:var(--navy);color:#fff;padding:12px 16px 10px 16px;margin:0 0 14px 0}
.gov-head.eval{background:var(--eval)}
.gov-head .agency{font-size:.78rem;letter-spacing:.04em;text-transform:uppercase;opacity:.85}
.gov-head .app{font-size:1.2rem;font-weight:700}
.gov-head .sect{font-size:.8rem;font-weight:600;border:1px solid rgba(255,255,255,.6);padding:2px 10px;border-radius:2px}
.lead{color:var(--muted);margin:-6px 0 12px 0;font-size:.95rem}
.route{border-radius:2px;padding:12px 16px;margin:4px 0 10px 0;border-left:6px solid var(--line);background:var(--light)}
.route.ft{background:var(--ft-bg);border-left-color:var(--ft)}
.route.hq{background:var(--hq-bg);border-left-color:var(--hq)}
.route .big{font-size:1.15rem;font-weight:700}
.route.ft .big{color:var(--ft)} .route.hq .big{color:var(--hq)}
.route .small{color:var(--muted);font-size:.88rem;margin-top:4px}
.chip{display:inline-block;padding:1px 8px;border-radius:2px;font-size:.76rem;margin:0 4px 3px 0;border:1px solid var(--line);background:#fff}
.chip.ok{border-color:#a3c9a1;background:var(--ft-bg);color:var(--ft)}
.chip.no{border-color:#e8b4ad;background:var(--bad-bg);color:var(--bad)}
.chip.warn{border-color:#e5d08a;background:var(--warn-bg);color:var(--warn)}
.chip.hq{border-color:#a9c1de;background:var(--hq-bg);color:var(--hq)}
.crit{padding:6px 0;border-bottom:1px solid var(--line)}
.crit:last-child{border-bottom:none}
.quote{font-family:'Merriweather',Georgia,serif;font-size:.9rem;background:#fafafa;border-left:3px solid var(--line);padding:4px 8px;margin:4px 0}
.quote.ok{border-left-color:var(--ft)} .quote.claimant{border-left-color:#c2850c} .quote.bad{border-left-color:var(--bad)}
.doc{font-family:'Roboto Mono',ui-monospace,Menlo,Consolas,monospace;font-size:.8rem;white-space:pre-wrap;line-height:1.45;
     background:#fff;border:1px solid var(--line);border-radius:2px;padding:12px 14px;max-height:640px;overflow-y:auto}
.doc .pg{display:block;color:var(--muted);font-size:.72rem;border-top:1px dashed var(--line);margin:10px 0 4px 0;padding-top:4px}
mark.m-ok{background:#c7e3c5;padding:0 1px} mark.m-cl{background:#fbe3a6;padding:0 1px} mark.m-tp{background:#f4c4bd;padding:0 1px}
.kpi{border:1px solid var(--line);border-top:3px solid var(--navy);border-radius:2px;padding:10px 12px;background:#fff}
.kpi .v{font-size:1.35rem;font-weight:700} .kpi .l{color:var(--muted);font-size:.8rem}
.note{border-radius:2px;padding:8px 10px;margin:6px 0;font-size:.88rem;border-left:4px solid var(--line)}
.note.block{background:var(--bad-bg);border-left-color:var(--bad)}
.note.warn{background:var(--warn-bg);border-left-color:#c2850c}
.note.info{background:var(--light);border-left-color:var(--muted)}
.legend span{margin-right:12px;font-size:.78rem}
.demo-flag{background:#fff4e5;border:1px solid #e5a000;border-left:6px solid #e5a000;border-radius:2px;padding:8px 12px;margin:4px 0 12px 0;font-size:.9rem}
.demo-flag b{color:#7a4a00}
.live-cta{background:#e8f0f8;border:1px solid #a9c1de;border-left:6px solid var(--blue);border-radius:2px;padding:10px 14px;margin:6px 0}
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


SECTIONS = {"workspace": ("Claims workspace", ""), "evaluation": ("Evaluation module", "eval")}


def setup(title: str, section: str = "workspace", lead: str = ""):
    """Every page: the prototype banner, the agency header with the section label, the page title."""
    name, cls = SECTIONS[section]
    st.markdown(CSS, unsafe_allow_html=True)
    demo_seed.ensure()
    st.markdown('<div class="gov-banner"><b>Runnable evaluation prototype</b>, not an official government system. '
                'All claims shown are simulated. Decisions are kept in a local database that resets when the cloud '
                'app restarts; a production deployment needs a persistent agency database.</div>'
                f'<div class="gov-head {cls}"><div><div class="agency">Disability Determination Services &middot; '
                f'Initial adult claims</div><div class="app">Fast-Track Screening Desk</div></div>'
                f'<div class="sect">{name}</div></div>', unsafe_allow_html=True)
    st.title(title)
    if lead:
        st.markdown(f'<div class="lead">{html.escape(lead)}</div>', unsafe_allow_html=True)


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


DATA_SCOPES = {"all": "Demo + live records", "live": "Live records only", "demo": "Demo records only"}


def decision_data(key: str = "scope"):
    """Decisions and audits for the evaluation pages, with the demo label and a scope switch. Returns (D, A, scope)."""
    D_all = store.decisions()
    n_demo = sum(1 for d in D_all if d.get("demo"))
    n_live = len(D_all) - n_demo
    scope = "all"
    if n_demo:
        scope = st.radio("Records shown", list(DATA_SCOPES), format_func=DATA_SCOPES.get, horizontal=True, key=key,
                         index=list(DATA_SCOPES).index("demo") if n_live == 0 else 0)
        st.markdown(f'<div class="demo-flag"><b>DEMO DATA.</b> {n_demo} decision records are seeded demonstration '
                    "data, not study data: the AI proposals and reference answers come from the 200 synthetic claims, "
                    "but the examiner decisions, times and audits are simulated so this page has something to show. "
                    f"{n_live} live decision(s) signed on this server. Demo rows are marked <b>Demo</b> and can be "
                    "removed under Study settings. This page shows the calculation and monitoring; the classroom study "
                    "results are under Pilot study.</div>", unsafe_allow_html=True)
    keep = (lambda d: True) if scope == "all" else (lambda d: bool(d.get("demo")) == (scope == "demo"))
    D = [d for d in D_all if keep(d)]
    ids = {d["id"] for d in D}
    A = [a for a in store.audits() if a["decision_id"] in ids]
    return D, A, scope


def kpi(col, value, label):
    col.markdown(f'<div class="kpi"><div class="v">{html.escape(str(value))}</div><div class="l">{html.escape(label)}</div></div>',
                 unsafe_allow_html=True)


# ----------------------------------------------------------------------------- live reading

def live_unlocked() -> bool:
    """Live reading is available when a key is set and either no passcode is configured or it was entered."""
    if not engine.live_modes():
        return False
    return not engine.secret("LIVE_PASSCODE") or st.session_state.get("live_unlocked", False)


def passcode_widget(key: str) -> None:
    import hmac
    passcode = engine.secret("LIVE_PASSCODE")
    c1, c2 = st.columns([3, 1])
    code = c1.text_input("Passcode for live reading", type="password", key=f"pc_{key}",
                         label_visibility="collapsed", placeholder="Passcode for live reading")
    if c2.button("Unlock", key=f"unlock_{key}") and code:
        if hmac.compare_digest(code.encode(), passcode.encode()):
            st.session_state["live_unlocked"] = True
            st.rerun()
        else:
            st.error("Wrong passcode.")


def live_mode_for(case_id: str) -> str | None:
    """The live reader that knows this case's rule card: Claude for rule card v2, Gemini (the locked reader) for v1."""
    modes = engine.live_modes()
    if not modes:
        return None
    if engine.ruleset_for(built(case_id).case) == "v2":
        return "claude" if "claude" in modes else None
    return "gemini" if "gemini" in modes else "claude"


def run_mode_for(case_id: str) -> str:
    """Live for cases the examiner sent to the live reader (one paid read per case), else the sidebar mode."""
    if case_id in st.session_state.get("live_cases", set()) and live_unlocked():
        return live_mode_for(case_id) or mode()
    m = mode()
    if m != "replay" and engine.ruleset_for(built(case_id).case) == "v2" and m == "gemini":
        return live_mode_for(case_id) or "replay"
    return m


def request_live(case_id: str) -> None:
    st.session_state.setdefault("live_cases", set()).add(case_id)
