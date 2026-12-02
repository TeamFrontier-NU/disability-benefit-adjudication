import pandas as pd
import streamlit as st

from fasttrack.metrics import wilson
from desk import audit, ui

ui.setup("AI validation", section="evaluation",
         lead="The AI alone on every case with a reference answer (recorded reading). Unread cases count as human queue.")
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
if v.empty:
    st.info("No labeled cases in the library.")
else:
    read = v[v["read"]]
    c1, c2, c3 = st.columns(3)
    ui.kpi(c1, f"{len(read)}/{len(v)}", "labeled cases with a recorded AI reading")
    k = int(read["ok"].sum()); p, lo, hi = wilson(k, len(read)) if len(read) else (float("nan"),) * 3
    ui.kpi(c2, f"{k}/{len(read)}" if len(read) else "n/a", f"routes match the key (95% CI {lo:.0%}-{hi:.0%})" if len(read) else "routes match the key")
    ftp = read[read["ai_ft"]]
    ui.kpi(c3, f"{int(ftp['ref_ft'].sum())}/{len(ftp)}", "AI fast tracks that are correct (precision)")
    summ = []
    for gname, g in read.groupby("Group"):
        ft = g[g["ai_ft"]]; elig = g[g["ref_ft"]]
        summ.append({"Group": gname, "Cases read": len(g), "Routes match key": ci(int(g["ok"].sum()), len(g)),
                     "Fast-track precision": ci(int(ft["ref_ft"].sum()), len(ft)),
                     "Fast-track cases found (recall)": ci(int(elig["ai_ft"].sum()), len(elig))})
    st.dataframe(pd.DataFrame(summ), hide_index=True, width="stretch")
    with st.expander("Every case"):
        st.dataframe(v[["Case", "Group", "Reference", "AI"]], hide_index=True, width="stretch")
    st.caption("Calibration and stress cases were used to set up the tool, so they are not an independent test. "
               "The independent checks are the pre-registered 40-case test set (run once, reported separately) and "
               "the study and expanded cases once they are read.")

st.caption("Calibration and stress cases were used to set up the tool and are not an independent test.")
