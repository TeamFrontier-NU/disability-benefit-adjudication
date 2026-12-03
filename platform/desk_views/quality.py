import pandas as pd
import streamlit as st

from desk import audit, store, ui

ui.setup("Quality review", lead="Signed decisions, second-examiner audits of fast tracks, and fairness checks.")

S = ui.settings()
D, A_list, scope = ui.decision_data("q_scope")
A = {a["decision_id"]: a for a in A_list}
ci = audit.ci_text

if not D:
    st.info("No signed decisions yet." + (" Switch \"Records shown\" to include the demo records." if scope == "live" else ""))
    st.stop()
df = pd.DataFrame(D)
df["ai_ft"] = df["ai_route"] == "fast_track"
df["ex_ft"] = df["decision"] == "fast_track"
df["agree"] = df["ai_ft"] == df["ex_ft"]
k1, k2, k3, k4 = st.columns(4)
ui.kpi(k1, len(df), "signed decisions")
ui.kpi(k2, f"{df['ex_ft'].mean():.0%}", "fast-tracked in this sample (synthetic case mix, not comparable with SSA's overall rate)")
ui.kpi(k3, f"{(df['ai_ft'] & df['ex_ft']).sum()}/{df['ai_ft'].sum()}", "AI fast-track proposals confirmed")
ui.kpi(k4, int((~df["ai_ft"] & df["ex_ft"]).sum()), "fast tracks the AI did not propose")

st.subheader("Second-examiner audit")
ft = df[df["ex_ft"]]
picked = [r for r in ft.to_dict("records") if audit.picked_for_audit(r["id"], S["salt"], S["audit_share"])]
done = [r for r in picked if r["id"] in A]
agree = sum(A[r["id"]]["agree"] for r in done)
st.markdown(f"{len(picked)} of {len(ft)} fast tracks drawn ({S['audit_share']:.0%}), {len(done)} audited. "
            f"Reviewer agreement, second examiner with first: **{ci(agree, len(done))}**. "
            "Agreement is not accuracy; accuracy against the reference key is reported under AI validation. "
            "Target for the share of audited fast tracks that are eligible: 95% or more.")
todo = [r for r in picked if r["id"] not in A]
if todo:
    with st.container(border=True):
        for r in todo:
            c1, c0, c2, c3 = st.columns([4, 1.4, 1, 1])
            c1.markdown(f"**{r['case_id']}**{' · DEMO record' if r.get('demo') else ''} · signed by {r['examiner']} · fast track  \n"
                        f"<small>Basis: {r['reason'] or '(none written)'}</small>", unsafe_allow_html=True)
            if c0.button("Open case", key=f"open{r['id']}", help="Read the claim folder and the evidence before you agree or disagree"):
                st.session_state["case_id"] = r["case_id"]
                st.switch_page("desk_views/review.py")
            for col, label, ok in [(c2, "Agree", True), (c3, "Disagree", False)]:
                if col.button(label, key=f"{label}{r['id']}"):
                    if not ui.examiner() or ui.examiner() == r["examiner"]:
                        st.error("A second examiner must audit. Sign in with a different ID.")
                    else:
                        store.add_audit(r["id"], ui.examiner(), ok, demo=int(bool(r.get("demo"))))
                        st.rerun()
else:
    st.caption("Audit queue is empty.")

st.subheader("Fairness check: fast-track share by group")
eq = []
for col, lab in [("condition_group", "Condition group"), ("notice_lang", "Claimant language")]:
    for gname, g in df.groupby(col):
        eq.append({"Split": lab, "Group": {"en": "English", "es": "Spanish", "zh": "Chinese"}.get(gname, gname),
                   "Decisions": len(g), "Fast-track share": ci(int(g["ex_ft"].sum()), len(g)),
                   "AI and examiner agree": ci(int(g["agree"].sum()), len(g))})
st.dataframe(pd.DataFrame(eq), hide_index=True, width="stretch")
st.caption("Mental disorders are never fast-tracked by design. A gap between languages for the same conditions is a flag.")

st.subheader("Decision log")
df["demo"] = df["demo"].fillna(0).astype(int).map({1: "Demo", 0: "Live"})
log = df[["demo", "ts", "case_id", "examiner", "decision", "ai_route", "arm", "seconds", "reason"]].rename(columns={
    "demo": "Record",
    "ts": "Signed (UTC)", "case_id": "Case", "examiner": "Examiner", "decision": "Decision", "ai_route": "AI proposal",
    "arm": "Review type", "seconds": "Seconds", "reason": "Basis"})
WORD = {"fast_track": "Fast track", "regular_review": "Regular review", "human_queue": "Regular review",
        "not_read": "Not read", "blind": "Independent", "assisted": "Assisted"}
for c in ["Decision", "AI proposal", "Review type"]:
    log[c] = log[c].map(lambda x: WORD.get(x, x))
log["Signed (UTC)"] = log["Signed (UTC)"].str[:16].str.replace("T", " ")
st.dataframe(log.sort_values("Signed (UTC)", ascending=False), hide_index=True, width="stretch")
st.download_button("Download decision log (CSV, includes a demo column)", store.export_csv(), file_name="desk_decisions.csv",
                   mime="text/csv")
st.caption("This prototype keeps the log in a local database that resets when the cloud app restarts. "
           "Production needs a persistent agency database; download the log to keep it.")
