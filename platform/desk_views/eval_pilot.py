import json
import math
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from desk import library, ui

ui.setup("Pilot study", section="evaluation",
         lead="Pre-launch randomized study: Human + AI vs. Human only, 3 of 6 realistic claim folders per person.")
f = Path(library.__file__).with_name("data") / "pilot_summary.json"
if not f.exists():
    st.info("The pilot summary is not in this build.")
else:
    P = json.loads(f.read_text(encoding="utf-8"))
    n = P["n"]
    acc = P["accuracy_by_arm_bootstrap95"]
    c1, c2, c3, c4 = st.columns(4)
    ui.kpi(c1, f"{n['ai']['participants'] + n['noai']['participants']} people", f"{n['ai']['responses'] + n['noai']['responses']} answers")
    ui.kpi(c2, f"{acc['ai']['share']:.0%}", f"accurate with AI (95% CI {acc['ai']['ci'][0]:.0%}-{acc['ai']['ci'][1]:.0%})")
    ui.kpi(c3, f"{acc['noai']['share']:.0%}", f"accurate without AI (95% CI {acc['noai']['ci'][0]:.0%}-{acc['noai']['ci'][1]:.0%})")
    e_ = P["effect_accuracy_lpm_case_fe_cluster"]
    raw = (acc["ai"]["share"] - acc["noai"]["share"]) * 100
    ui.kpi(c4, f"{e_['b'] * 100:+.0f} pp", f"case-adjusted effect on accuracy (95% CI {e_['lo'] * 100:+.0f} to {e_['hi'] * 100:+.0f}, p = {e_['p']:.3f}); raw difference {raw:+.0f} pp")
    chart = pd.DataFrame([{"Arm": "Human + AI", "Accuracy": acc["ai"]["share"], "lo": acc["ai"]["ci"][0], "hi": acc["ai"]["ci"][1]},
                          {"Arm": "Human only", "Accuracy": acc["noai"]["share"], "lo": acc["noai"]["ci"][0], "hi": acc["noai"]["ci"][1]}])
    base = alt.Chart(chart).encode(y=alt.Y("Arm:N", title=None))
    st.altair_chart((base.mark_bar(color="#1a4480", size=22).encode(x=alt.X("Accuracy:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")))
                     + base.mark_rule(color="#1f2937", strokeWidth=2).encode(x="lo:Q", x2="hi:Q")).properties(height=alt.Step(44)),
                    width="stretch")
    t_ = P["effect_log_time_case_fe_cluster"]
    rows = [
        {"Outcome": "Accuracy (share correct)", "Human + AI": f"{acc['ai']['share']:.0%}", "Human only": f"{acc['noai']['share']:.0%}",
         "Effect (CI, level noted)": f"{e_['b'] * 100:+.1f} pp (95% CI {e_['lo'] * 100:+.1f} to {e_['hi'] * 100:+.1f}); raw difference {raw:+.1f} pp"},
        {"Outcome": "Time per case", "Human + AI": "", "Human only": "",
         "Effect (CI, level noted)": f"{(math.exp(t_['b']) - 1) * 100:+.0f}% (95% CI {(math.exp(t_['lo']) - 1) * 100:+.0f}% to {(math.exp(t_['hi']) - 1) * 100:+.0f}%)"},
        {"Outcome": "Missed fast track (should be yes, said no)", "Human + AI": f"{P['missed_fast_track']['ai']:.0%}",
         "Human only": f"{P['missed_fast_track']['noai']:.0%}",
         "Effect (CI, level noted)": f"{P['missed_fast_track']['effect']['b'] * 100:+.0f} pp (95% CI {P['missed_fast_track']['effect']['lo'] * 100:+.0f} to {P['missed_fast_track']['effect']['hi'] * 100:+.0f})"},
        {"Outcome": "Wrong fast track (should be no, said yes)", "Human + AI": f"{P['wrong_fast_track']['ai']:.0%}",
         "Human only": f"{P['wrong_fast_track']['noai']:.0%}",
         "Effect (CI, level noted)": f"{P['wrong_fast_track']['effect_90ci']['b'] * 100:+.0f} pp (90% CI {P['wrong_fast_track']['effect_90ci']['lo'] * 100:+.0f} to {P['wrong_fast_track']['effect_90ci']['hi'] * 100:+.0f}); not worse by more than {P['wrong_fast_track']['noninferiority_margin_pp']} pp: {'met' if P['wrong_fast_track']['noninferiority_met'] else 'not met'}. 90% CI because this is a pre-registered one-sided non-inferiority test at the 5% level"},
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

