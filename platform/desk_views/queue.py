import pandas as pd
import streamlit as st

from desk import library, store, ui

ui.setup("Work queue", lead="Initial claims waiting for the first screen. Select a row to open the case.")

es = ui.entries()
sources = {"study": "Demonstration claims (SSA forms)", "simulated": "Earlier simulated claims",
           "expanded": "Synthetic claims (200)", "imported": "New claim folders"}
c1, c2 = st.columns([2, 2])
present = [s for s in sources if any(e.source == s for e in es)]
pick = c1.multiselect("Case set", present, default=[s for s in present if s in {"study", "imported"}] or present,
                      format_func=sources.get)
show = c2.radio("Show", ["Waiting for a decision", "Drawn for independent review", "All"], horizontal=True)
mode = ui.mode()

# ------------------------------------------------------------------ blind arm, stated plainly
S = ui.settings()
draw_ref = bool(store.get_setting("draw_reference"))
blind_ready = [e for e in es if e.source == "expanded" and ui.arm(e.case_id) == "blind"
               and store.last_decision(e.case_id) is None]
with st.container(border=True):
    b1, b2 = st.columns([3, 1])
    b1.markdown(
        f"**Independent (blind) review draw: {S['blind_share']:.0%} of claims.** A hash of the case ID picks them, so "
        "nobody chooses which. In a blind review the examiner decides first and sees the AI only after signing. "
        "New claim folders and the 200 synthetic claims are in the draw. "
        + ("The demonstration, training and earlier simulated claims are in the draw too (Study settings)."
           if draw_ref else
           "The demonstration, training and earlier simulated claims are **not** in the draw (they are always "
           "assisted); change this under Study settings."))
    if blind_ready:
        if b2.button("Open a blind-review case", type="primary", help="A synthetic claim the draw sent to blind review"):
            ft_first = sorted(blind_ready, key=lambda e: not (e.reference or {}).get("fast_track"))
            st.session_state["case_id"] = ft_first[0].case_id
            st.switch_page("desk_views/review.py")
        b2.caption(f"{len(blind_ready)} synthetic claims drawn blind and not yet signed.")

rows = []
decided = {d["case_id"]: d for d in store.decisions(include_demo=False)}
# newest uploaded folders first, then the built-in sets in their usual order
ordered = sorted([e for e in es if e.imported_at], key=lambda e: e.imported_at, reverse=True) + \
    [e for e in es if not e.imported_at]
for e in ordered:
    arm = ui.arm(e.case_id)
    if show.startswith("Drawn"):
        if arm != "blind":
            continue
    elif e.source not in pick:
        continue
    if show.startswith("Waiting") and e.case_id in decided:
        continue
    try:
        r = ui.get_run(e.case_id, "replay")
        ai = ("Fast track" if r.route == "fast_track" else "Regular review") if r.reader_ok else "Not read yet"
    except Exception:
        ai = "Not read yet"
    try:
        b = ui.built(e.case_id)
        c = b.case
        filed = c.filing_date if library.filing_known(b) else "not on the forms"
        ctype = c.claim_type.upper()
    except Exception:
        filed, ctype = "", ""
    added = (e.imported_at[:16].replace("T", " ") + " UTC") if e.imported_at else "built-in test set"
    rows.append({"Case": e.case_id, "Claimant (mock name)": e.title, "Claim": ctype, "Filed with SSA": filed,
                 "Added to the desk": added,
                 "Review type": "Independent (blind)" if arm == "blind" else "Assisted",
                 "AI proposal": "Hidden until signed" if arm == "blind" and e.case_id not in decided else ai,
                 "Decision": {"fast_track": "Fast track", "regular_review": "Regular review"}.get(
                     decided.get(e.case_id, {}).get("decision"), "")})
if not rows:
    st.info("No cases waiting.")
    st.stop()
df = pd.DataFrame(rows)
st.caption(f"{len(df)} cases. All claimants are fictional. \"Filed with SSA\" is the protective filing date on the "
           "application; \"Added to the desk\" is when the folder was uploaded here.")
ev = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                  column_config={"AI proposal": st.column_config.TextColumn(width="medium")})
sel = ev.selection.rows if ev and ev.selection else []
if sel:
    cid = df.iloc[sel[0]]["Case"]
    st.session_state["case_id"] = cid
    st.switch_page("desk_views/review.py")
