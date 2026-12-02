import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from fasttrack.metrics import wilson
from desk import audit, library, store, ui

ui.setup("Oversight and audit")
st.caption("For the agency's quality and policy staff: how the tool performs on live work, measured by the "
           "product itself, with 95% confidence intervals. Small numbers give wide intervals; they are shown as they are.")

tab_live, tab_val, tab_pilot, tab_set = st.tabs(
    ["Live monitoring", "Validation on labeled cases", "Pilot study", "Settings and data"])

S = ui.settings()
D = store.decisions()
A = {a["decision_id"]: a for a in store.audits()}


def ci_cell(k, n):
    return audit.ci_text(k, n)


# ================================================================== live monitoring
with tab_live:
    if not D:
        st.info("No signed decisions yet. Every decision signed on the Review page appears here at once.")
    else:
        df = pd.DataFrame(D)
        df["ai_ft"] = df["ai_route"] == "fast_track"
        df["ex_ft"] = df["decision"] == "fast_track"
        df["agree"] = df["ai_ft"] == df["ex_ft"]
        n = len(df)
        k1, k2, k3, k4 = st.columns(4)
        ui.kpi(k1, n, "signed decisions")
        ui.kpi(k2, f"{df['ex_ft'].mean():.0%}", "fast-tracked by examiners (today's QDD/CAL: about 8%)")
        ui.kpi(k3, f"{(df['ai_ft'] & df['ex_ft']).sum()}/{df['ai_ft'].sum()}", "AI fast-track proposals confirmed")
        ui.kpi(k4, int((~df["ai_ft"] & df["ex_ft"]).sum()), "fast tracks the AI did not propose")

        st.markdown("#### Built-in experiment: blind vs. assisted review")
        st.caption(f"Each case is assigned by a random draw ({S['blind_share']:.0%} blind). Same examiners, same "
                   "kind of work; the only difference is whether the AI reading was visible. Unit of analysis: one case decision.")
        bl, asd = df[df["arm"] == "blind"], df[df["arm"] == "assisted"]
        rows = []
        for name, g in [("Assisted (AI visible)", asd), ("Blind (AI hidden)", bl)]:
            ref = g.dropna(subset=["ref_fast_track"])
            corr = int((ref["ex_ft"] == (ref["ref_fast_track"] == 1)).sum())
            rows.append({"Arm": name, "Decisions": len(g),
                         "Median seconds": f"{g['seconds'].median():.0f}" if len(g) else "n/a",
                         "Fast-track share": ci_cell(int(g["ex_ft"].sum()), len(g)),
                         "Correct vs. reference key": ci_cell(corr, len(ref)) if len(ref) else "no reference key"})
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
            st.caption(f"{len(bl)} blind decisions so far. At a 10% blind share, about 300 decisions give 30 blind ones.")

        st.markdown("#### Second-examiner audit of fast tracks")
        ft = df[df["ex_ft"]]
        picked = [r for r in ft.to_dict("records") if audit.picked_for_audit(r["id"], S["salt"], S["audit_share"])]
        done = [r for r in picked if r["id"] in A]
        agree = sum(A[r["id"]]["agree"] for r in done)
        st.markdown(f"{len(picked)} of {len(ft)} fast-track decisions were drawn for audit "
                    f"({S['audit_share']:.0%}); {len(done)} audited. Precision (the auditor agrees the claim belongs "
                    f"on the fast track): **{ci_cell(agree, len(done))}**. Target: at least 95%.")
        todo = [r for r in picked if r["id"] not in A]
        if todo:
            with st.expander(f"Audit queue ({len(todo)})", expanded=True):
                for r in todo:
                    c1, c2, c3 = st.columns([3, 1, 1])
                    c1.markdown(f"**{r['case_id']}**, signed by {r['examiner']}: fast track. Basis: {r['reason'] or '(none written)'}")
                    if c2.button("Agree", key=f"ag{r['id']}"):
                        if not ui.examiner() or ui.examiner() == r["examiner"]:
                            st.error("A second examiner must audit: set a different name in the sidebar.")
                        else:
                            store.add_audit(r["id"], ui.examiner(), True); st.rerun()
                    if c3.button("Disagree", key=f"dg{r['id']}"):
                        if not ui.examiner() or ui.examiner() == r["examiner"]:
                            st.error("A second examiner must audit: set a different name in the sidebar.")
                        else:
                            store.add_audit(r["id"], ui.examiner(), False); st.rerun()

        st.markdown("#### Equity: fast-track share by group")
        eq = []
        for col, lab in [("condition_group", "Condition group"), ("notice_lang", "Claimant language")]:
            for gname, g in df.groupby(col):
                eq.append({"Split": lab, "Group": {"en": "English", "es": "Spanish", "zh": "Chinese"}.get(gname, gname),
                           "Decisions": len(g), "Fast-track share": ci_cell(int(g["ex_ft"].sum()), len(g)),
                           "AI and examiner agree": ci_cell(int(g["agree"].sum()), len(g))})
        st.dataframe(pd.DataFrame(eq), hide_index=True, width="stretch")
        st.caption("Mental disorders are never fast-tracked by design (an examiner must judge the B criteria), so a "
                   "lower share there is expected; a gap between languages for the same conditions is not.")

# ================================================================== validation
with tab_val:
    st.caption("The AI alone, run on every case in the library that has a reference answer, with the recorded "
               "reading. This is the 'AI only' arm of our three-way comparison. A case without a recorded reading "
               "counts as sent to the human queue, which is what the desk would do.")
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
            summ.append({"Group": gname, "Cases read": len(g), "Routes match key": ci_cell(int(g["ok"].sum()), len(g)),
                         "Fast-track precision": ci_cell(int(ft["ref_ft"].sum()), len(ft)),
                         "Fast-track cases found (recall)": ci_cell(int(elig["ai_ft"].sum()), len(elig))})
        st.dataframe(pd.DataFrame(summ), hide_index=True, width="stretch")
        with st.expander("Every case"):
            st.dataframe(v[["Case", "Group", "Reference", "AI"]], hide_index=True, width="stretch")
        st.caption("Calibration and stress cases were used to set up the tool, so they are not an independent test. "
                   "The independent checks are the pre-registered 40-case test set (run once, reported separately) and "
                   "the study and expanded cases once they are read.")

# ================================================================== pilot
with tab_pilot:
    f = Path(library.__file__).with_name("data") / "pilot_summary.json"
    if not f.exists():
        st.info("The pilot summary is not in this build.")
    else:
        P = json.loads(f.read_text(encoding="utf-8"))
        st.markdown("The same comparison as the built-in experiment, run before launch with outside participants: "
                    "each person passed a short training, was randomly assigned (1:1) to **Human + AI** or "
                    "**Human only**, and decided 3 of 6 realistic claim folders (fast track yes/no). Outcome: the "
                    "decision matches the expert key. Unit of analysis: one answer; standard errors clustered by person; "
                    "case fixed effects.")
        n = P["n"]
        acc = P["accuracy_by_arm_bootstrap95"]
        c1, c2, c3, c4 = st.columns(4)
        ui.kpi(c1, f"{n['ai']['participants'] + n['noai']['participants']} people", f"{n['ai']['responses'] + n['noai']['responses']} answers")
        ui.kpi(c2, f"{acc['ai']['share']:.0%}", f"accurate with AI (95% CI {acc['ai']['ci'][0]:.0%}-{acc['ai']['ci'][1]:.0%})")
        ui.kpi(c3, f"{acc['noai']['share']:.0%}", f"accurate without AI (95% CI {acc['noai']['ci'][0]:.0%}-{acc['noai']['ci'][1]:.0%})")
        e_ = P["effect_accuracy_lpm_case_fe_cluster"]
        ui.kpi(c4, f"{e_['b'] * 100:+.0f} pp", f"effect on accuracy (95% CI {e_['lo'] * 100:+.0f} to {e_['hi'] * 100:+.0f}, p = {e_['p']:.3f})")
        chart = pd.DataFrame([{"Arm": "Human + AI", "Accuracy": acc["ai"]["share"], "lo": acc["ai"]["ci"][0], "hi": acc["ai"]["ci"][1]},
                              {"Arm": "Human only", "Accuracy": acc["noai"]["share"], "lo": acc["noai"]["ci"][0], "hi": acc["noai"]["ci"][1]}])
        base = alt.Chart(chart).encode(y=alt.Y("Arm:N", title=None))
        st.altair_chart((base.mark_bar(color="#0f766e", size=22).encode(x=alt.X("Accuracy:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")))
                         + base.mark_rule(color="#1f2937", strokeWidth=2).encode(x="lo:Q", x2="hi:Q")).properties(height=alt.Step(44)),
                        width="stretch")
        t_ = P["effect_log_time_case_fe_cluster"]
        import math
        rows = [
            {"Outcome": "Accuracy (share correct)", "Human + AI": f"{acc['ai']['share']:.0%}", "Human only": f"{acc['noai']['share']:.0%}",
             "Effect (95% CI)": f"{e_['b'] * 100:+.1f} pp ({e_['lo'] * 100:+.1f} to {e_['hi'] * 100:+.1f})"},
            {"Outcome": "Time per case", "Human + AI": "", "Human only": "",
             "Effect (95% CI)": f"{(math.exp(t_['b']) - 1) * 100:+.0f}% ({(math.exp(t_['lo']) - 1) * 100:+.0f}% to {(math.exp(t_['hi']) - 1) * 100:+.0f}%)"},
            {"Outcome": "Missed fast track (should be yes, said no)", "Human + AI": f"{P['missed_fast_track']['ai']:.0%}",
             "Human only": f"{P['missed_fast_track']['noai']:.0%}",
             "Effect (95% CI)": f"{P['missed_fast_track']['effect']['b'] * 100:+.0f} pp ({P['missed_fast_track']['effect']['lo'] * 100:+.0f} to {P['missed_fast_track']['effect']['hi'] * 100:+.0f})"},
            {"Outcome": "Wrong fast track (should be no, said yes)", "Human + AI": f"{P['wrong_fast_track']['ai']:.0%}",
             "Human only": f"{P['wrong_fast_track']['noai']:.0%}",
             "Effect (95% CI)": f"{P['wrong_fast_track']['effect_90ci']['b'] * 100:+.0f} pp (90% CI {P['wrong_fast_track']['effect_90ci']['lo'] * 100:+.0f} to {P['wrong_fast_track']['effect_90ci']['hi'] * 100:+.0f}); not worse by more than {P['wrong_fast_track']['noninferiority_margin_pp']} pp: {'met' if P['wrong_fast_track']['noninferiority_met'] else 'not met'}"},
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        rb = Path(library.__file__).with_name("data") / "pilot_robustness.csv"
        if rb.exists():
            st.markdown("**Robustness.** The accuracy gain holds when answers under 10 seconds are dropped and when the "
                        "excluded team members are added back. It is no longer clear when answers under 15 seconds or "
                        "the four all-fast participants are dropped, or when only answers that opened the records are "
                        "kept: the sample gets small and the interval wide.")
            r = pd.read_csv(rb)
            r = r.rename(columns={"sample": "Sample", "acc_diff_pp": "Accuracy effect (pp)", "acc_lo": "CI low",
                                  "acc_hi": "CI high", "acc_p": "p", "time_diff_pct": "Time effect (%)",
                                  "answers": "Answers", "people": "People"}).drop(columns=["time_p"])
            st.dataframe(r, hide_index=True, width="stretch")
        npeople = n["ai"]["participants"] + n["noai"]["participants"]
        nans = n["ai"]["responses"] + n["noai"]["responses"]
        st.markdown(f"**Limits.** {npeople} people, {nans} answers: a feasibility pilot, not a precise estimate. Participants were "
                    "students, not DDS examiners. The six cases are simulated and the AI panel matched the key on all "
                    "six, so this measures the value of a correct AI aid, not over-reliance on a wrong one; the blind "
                    "arm built into the desk is how that is measured on real work.")
        st.caption(P.get("source", ""))

# ================================================================== settings
with tab_set:
    st.markdown("**Random draws.** Changing a share changes who is drawn from now on; past decisions keep the arm "
                "they had. The draw is a hash of the case id and a secret salt, so nobody can choose which cases are blind.")
    c1, c2 = st.columns(2)
    bs = c1.slider("Blind review share", 0.0, 0.5, S["blind_share"], 0.05)
    au = c2.slider("Second-examiner audit share of fast tracks", 0.0, 1.0, S["audit_share"], 0.05)
    ref = st.checkbox("Include the reference cases (study, training and simulated library) in the blind draw",
                      value=bool(store.get_setting("draw_reference")),
                      help="Off by default: those cases are used for training and validation, so they are always "
                           "shown with the AI. New claim folders and the expanded case set are always in the draw. "
                           "Turn it on, or raise the blind share, to see a blind review during a demonstration.")
    if st.button("Save settings"):
        store.set_setting("blind_share", bs); store.set_setting("audit_share", au)
        store.set_setting("draw_reference", ref); st.success("Saved.")
    st.download_button("Download all decisions (CSV)", store.export_csv(), file_name="desk_decisions.csv", mime="text/csv")
    with st.expander("Clear the decision log (demo only)"):
        st.caption("Deletes every decision and audit on this server. A real deployment would not offer this.")
        if st.checkbox("I understand") and st.button("Clear"):
            store.reset_all(); st.rerun()
