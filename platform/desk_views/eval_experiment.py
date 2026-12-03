import pandas as pd
import streamlit as st

from desk import audit, ui

ui.setup("Blind vs. assisted review", section="evaluation",
         lead="Built-in randomized experiment on live work. Unit: one case decision. 95% confidence intervals.")

S = ui.settings()
D, _, scope = ui.decision_data("x_scope")
ci = audit.ci_text
if not D:
    st.info("No signed decisions yet." + (" Switch \"Records shown\" to include the demo records." if scope == "live" else ""))
    st.stop()
df = pd.DataFrame(D)
df["ex_ft"] = df["decision"] == "fast_track"
bl, asd = df[df["arm"] == "blind"], df[df["arm"] == "assisted"]
rows = []
for name, g in [("Assisted (AI visible)", asd), ("Blind (AI hidden)", bl)]:
    ref = g.dropna(subset=["ref_fast_track"])
    corr = int((ref["ex_ft"] == (ref["ref_fast_track"] == 1)).sum())
    rows.append({"Arm": name, "Decisions": len(g),
                 "Median seconds": f"{g['seconds'].median():.0f}" if len(g) else "n/a",
                 "Fast-track share": ci(int(g["ex_ft"].sum()), len(g)),
                 "Correct vs. reference key": ci(corr, len(ref)) if len(ref) else "no reference key"})
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
tr = audit.log_time_ratio(list(asd["seconds"]), list(bl["seconds"]))
if tr:
    st.markdown(f"Time per decision, assisted ÷ blind: **{tr[0]:.2f}×** (95% CI {tr[1]:.2f} to {tr[2]:.2f}).")
refa = asd.dropna(subset=["ref_fast_track"]); refb = bl.dropna(subset=["ref_fast_track"])
if len(refa) and len(refb):
    ka = int((refa["ex_ft"] == (refa["ref_fast_track"] == 1)).sum())
    kb = int((refb["ex_ft"] == (refb["ref_fast_track"] == 1)).sum())
    d, lo, hi = audit.newcombe(ka, len(refa), kb, len(refb))
    st.markdown(f"Accuracy, assisted minus blind: **{d:+.0%}** (95% CI {lo:+.0%} to {hi:+.0%}).")
if len(bl) < 30:
    st.caption(f"{len(bl)} blind decisions so far; at least 30 are needed for a usable estimate.")


st.caption(f"Assignment: hash of case ID and a secret salt, {S['blind_share']:.0%} blind. Change it under Study settings.")
