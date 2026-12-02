"""Frontier Fast-Track Desk: the final product.

    streamlit run Desk.py

An examiner desk for the first screen of initial adult SSI/SSDI disability claims. The AI reads the medical
records in the claim folder and fills a fixed checklist with quotes; code checks every quote, who wrote each
record and how it arrived, and applies SSA's own rules. Claims that clearly qualify are proposed for the fast
track; everything else goes to regular review. An examiner signs every decision. The tool never denies.

Pages: Case queue, Review a case, Add a claim folder, Claimant notice, Oversight and audit, How it works.
"""
from __future__ import annotations

import hmac

import streamlit as st

from desk import engine

st.set_page_config(page_title="Frontier Fast-Track Desk", page_icon="⚖️", layout="wide")

with st.sidebar:
    st.markdown("### Frontier Fast-Track Desk")
    st.caption("First screen for initial adult SSI/SSDI claims. Every case in this build is simulated.")
    st.text_input("Examiner name or ID", key="examiner", placeholder="e.g. EX-104",
                  help="Recorded with every decision you sign.")

    live = engine.live_modes()
    labels = {"replay": "Recorded AI reading (no key, works offline)",
              "claude": "Live: Claude", "gemini": "Live: Gemini"}
    unlocked = st.session_state.get("live_unlocked", False)
    passcode = engine.secret("LIVE_PASSCODE")
    if live and passcode and not unlocked:
        options = ["replay"]
        with st.expander("Unlock live AI reading"):
            code = st.text_input("Passcode", type="password", key="pc")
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
        "AI reader", options, index=options.index(cur) if cur in options else 0, format_func=labels.get,
        help="Recorded readings replay what the model returned earlier, through the same checks and rules. "
             "Live reading calls the model now and costs about 2 to 6 cents a case.")
    if not live:
        st.caption("Live reading is off: no API key is set on this server.")
    log = st.session_state.get("live_log", [])
    if log:
        st.caption(f"Live reads this session: {len(log)}, about ${sum(x['cost'] for x in log):.2f}")

pages = {
    "Examiner": [
        st.Page("desk_views/queue.py", title="Case queue", icon="📥", default=True),
        st.Page("desk_views/review.py", title="Review a case", icon="🔎"),
        st.Page("desk_views/intake.py", title="Add a claim folder", icon="➕"),
    ],
    "Claimant": [st.Page("desk_views/notice.py", title="Claimant notice", icon="✉️")],
    "Agency": [
        st.Page("desk_views/oversight.py", title="Oversight and audit", icon="📊"),
        st.Page("desk_views/about.py", title="How it works", icon="ℹ️"),
    ],
}
st.navigation(pages).run()
