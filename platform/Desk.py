"""Frontier Fast-Track Desk: the final product.

    streamlit run Desk.py

An examiner desk for the first screen of initial adult SSI/SSDI disability claims. The AI reads the medical
records in the claim folder and fills a fixed checklist with quotes; code checks every quote, who wrote each
record and how it arrived, and applies SSA's own rules. Claims that clearly qualify are proposed for the fast
track; everything else goes to regular review. An examiner signs every decision. The tool never denies.

Two sections:
  Claims workspace   what the agency uses: work queue, case review, new claim folder, claimant notices, quality review
  Evaluation module  how the tool is tested: blind vs. assisted experiment, AI validation, pilot study, study settings
The concept and illustrations are in the presentation slides, not in the product.
"""
from __future__ import annotations

import hmac

import streamlit as st

from desk import engine

st.set_page_config(page_title="Fast-Track Screening Desk", page_icon=":material/account_balance:", layout="wide")

pages = {
    "Claims workspace": [
        st.Page("desk_views/queue.py", title="Work queue", icon=":material/inbox:", default=True),
        st.Page("desk_views/review.py", title="Case review", icon=":material/fact_check:"),
        st.Page("desk_views/intake.py", title="New claim folder", icon=":material/create_new_folder:"),
        st.Page("desk_views/notice.py", title="Claimant notices", icon=":material/mail:"),
        st.Page("desk_views/quality.py", title="Quality review", icon=":material/verified:"),
    ],
    "Evaluation module": [
        st.Page("desk_views/eval_experiment.py", title="Blind vs. assisted", icon=":material/science:"),
        st.Page("desk_views/eval_validation.py", title="AI validation", icon=":material/rule:"),
        st.Page("desk_views/eval_pilot.py", title="Pilot study", icon=":material/groups:"),
        st.Page("desk_views/eval_settings.py", title="Study settings", icon=":material/tune:"),
    ],
}
nav = st.navigation(pages)

with st.sidebar:
    st.text_input("Signed in as", key="examiner", placeholder="Examiner ID, e.g. EX-104",
                  help="Recorded with every decision you sign.")
    with st.expander("AI reader"):
        live = engine.live_modes()
        labels = {"replay": "Recorded reading (offline)", "claude": "Live: Claude", "gemini": "Live: Gemini"}
        unlocked = st.session_state.get("live_unlocked", False)
        passcode = engine.secret("LIVE_PASSCODE")
        if live and passcode and not unlocked:
            options = ["replay"]
            code = st.text_input("Passcode for live reading", type="password", key="pc")
            if st.button("Unlock") and code:
                if hmac.compare_digest(code.encode(), passcode.encode()):
                    st.session_state["live_unlocked"] = True
                    st.rerun()
                else:
                    st.error("Wrong passcode.")
        else:
            options = ["replay"] + live
        cur = st.session_state.get("reader_mode", "replay")
        st.session_state["reader_mode"] = st.radio(
            "Mode", options, index=options.index(cur) if cur in options else 0, format_func=labels.get,
            help="Recorded readings replay the model's earlier output through the same checks. "
                 "Live reading costs about 2 to 6 cents a case.")
        if not live:
            st.caption("No API key on this server.")
        log = st.session_state.get("live_log", [])
        if log:
            st.caption(f"Live reads: {len(log)}, about ${sum(x['cost'] for x in log):.2f}")

nav.run()
