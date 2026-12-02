import pandas as pd
import streamlit as st

from desk import store, ui

ui.setup("Work queue", lead="Initial claims waiting for the first screen. Select a row to open the case.")

es = ui.entries()
sources = {"study": "Demonstration claims (SSA forms)", "simulated": "Earlier simulated claims",
           "expanded": "Synthetic claims (200)", "imported": "New claim folders"}
c1, c2, c3 = st.columns([2, 2, 1])
present = [s for s in sources if any(e.source == s for e in es)]
pick = c1.multiselect("Case set", present, default=[s for s in present if s in {"study", "imported"}] or present,
                      format_func=sources.get)
show = c2.radio("Show", ["Waiting for a decision", "All"], horizontal=True)
mode = ui.mode()

rows = []
decided = {}
for d in store.decisions():
    decided[d["case_id"]] = d
for e in es:
    if e.source not in pick:
        continue
    if show.startswith("Waiting") and e.case_id in decided:
        continue
    arm = ui.arm(e.case_id)
    try:
        r = ui.get_run(e.case_id, "replay")
        ai = ("Fast track" if r.route == "fast_track" else "Regular review") if r.reader_ok else "Not read yet"
    except Exception:
        ai = "Not read yet"
    try:
        c = ui.built(e.case_id).case
        filed, ctype = c.filing_date, c.claim_type.upper()
    except Exception:
        filed, ctype = "", ""
    rows.append({"Case": e.case_id, "Claimant": e.title, "Claim": ctype, "Filed": filed,
                 "AI proposal": "Hidden (independent review)" if arm == "blind" and e.case_id not in decided else ai,
                 "Decision": {"fast_track": "Fast track", "regular_review": "Regular review"}.get(
                     decided.get(e.case_id, {}).get("decision"), "")})
if not rows:
    st.info("No cases waiting.")
    st.stop()
df = pd.DataFrame(rows)
st.caption(f"{len(df)} cases")
ev = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                  column_config={"AI proposal": st.column_config.TextColumn(width="medium")})
sel = ev.selection.rows if ev and ev.selection else []
if sel:
    cid = df.iloc[sel[0]]["Case"]
    st.session_state["case_id"] = cid
    st.switch_page("desk_views/review.py")
