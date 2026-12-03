import pandas as pd
import streamlit as st

from fasttrack.metrics import wilson
from desk import audit, ui

ui.setup("AI validation", section="evaluation",
         lead="The AI alone (recorded reading) against the reference answer. Headline: the 200 synthetic claims of the "
              "expanded-v2 set, the figure in the presentation. Unread cases count as human queue.")
ci = audit.ci_text
es = [e for e in ui.entries() if e.reference and "fast_track" in e.reference]
rows = []
for e in es:
    r = ui.get_run(e.case_id, "replay")
    rows.append({"Case": e.case_id, "Source": e.source, "Group": e.group,
                 "Reference": "Fast track" if e.reference["fast_track"] else "Regular review",
                 "AI": ("Fast track" if r.route == "fast_track" else "Regular review") if r.reader_ok else "Not read (human queue)",
                 "ok": (r.route == "fast_track") == bool(e.reference["fast_track"]),
                 "read": r.reader_ok, "ai_ft": r.route == "fast_track", "ref_ft": bool(e.reference["fast_track"])})
v = pd.DataFrame(rows)


def block(g: pd.DataFrame, show_cases: bool = True):
    n = len(g)
    k = int(g["ok"].sum())
    p, lo, hi = wilson(k, n) if n else (float("nan"),) * 3
    ft = g[g["ai_ft"]]
    elig = g[g["ref_ft"]]
    wrong_ft = int((g["ai_ft"] & ~g["ref_ft"]).sum())
    missed = int((~g["ai_ft"] & g["ref_ft"]).sum())
    c1, c2, c3, c4 = st.columns(4)
    ui.kpi(c1, f"{k}/{n}", f"routes match the key (95% CI {lo:.0%}-{hi:.0%})" if n else "routes match the key")
    ui.kpi(c2, f"{int(ft['ref_ft'].sum())}/{len(ft)}", "AI fast tracks that are correct (precision)")
    ui.kpi(c3, f"{int(elig['ai_ft'].sum())}/{len(elig)}", "eligible claims the AI fast-tracked (recall)")
    ui.kpi(c4, f"{wrong_ft} wrong · {missed} missed", "wrong fast tracks · missed fast tracks")
    st.caption(f"{int(g['read'].sum())} of {n} cases have a recorded AI reading.")
    if show_cases:
        miss = g[~g["ok"]]
        if len(miss):
            st.markdown("**Cases where the AI's route differs from the key:** "
                        + ", ".join(f"{r.Case} (key: {r.Reference}, AI: {r.AI})" for r in miss.itertuples()))


if v.empty:
    st.info("No labeled cases in the library.")
    st.stop()

main = v[v["Group"] == "expanded-v2"]
st.subheader("Headline: 200 synthetic claims (expanded-v2, rule card v2)")
if len(main):
    block(main)
    st.caption("Independent of the tool's setup: these claims were generated after the rule card was written and were "
               "not used to tune it. Reader: Claude, rule card v2, recorded readings.")
else:
    st.info("The expanded-v2 set is not in this build.")

st.subheader("Other case sets")
st.caption("Kept separate from the headline. Calibration and stress cases were used to set the tool up, and the "
           "demonstration and training claims are the participant-study materials, so none of them is an "
           "independent test. The pre-registered 40-case test set was run once and is reported separately.")
SETS = [("Study case", "Participant-study claim folders (C1-C6)"),
        ("Training case", "Training claims (T1, Q1, Q2)"),
        ("calibration", "Calibration cases (used to tune the tool)"),
        ("stress", "Stress cases (used to tune the tool)"),
        ("demo", "Demo cases (simulated library)")]
for grp, label in SETS:
    g = v[v["Group"] == grp]
    if len(g):
        with st.expander(f"{label}: {int(g['ok'].sum())}/{len(g)} routes match the key"):
            block(g)
            st.dataframe(g[["Case", "Reference", "AI"]], hide_index=True, width="stretch")
known = {"expanded-v2"} | {s for s, _ in SETS}
rest = v[~v["Group"].isin(known)]
if len(rest):
    with st.expander(f"Other labeled cases: {int(rest['ok'].sum())}/{len(rest)}"):
        st.dataframe(rest[["Case", "Group", "Reference", "AI"]], hide_index=True, width="stretch")
with st.expander("Every expanded-v2 case"):
    st.dataframe(main[["Case", "Reference", "AI"]], hide_index=True, width="stretch")
