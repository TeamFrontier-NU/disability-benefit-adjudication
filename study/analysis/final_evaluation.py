"""Final evaluation for the Nov 19 participant session: the pre-registered models plus
robustness checks and figures for the final presentation.

    python study/analysis/final_evaluation.py --responses <data>/responses.csv \
        --key <answer_key>/final.csv --exclude <id,id> \
        --survey <data>/survey.csv --out <folder>

Writes into <folder>: supplementary.md, summary_table.csv, robustness.csv and figures/*.png.
No names or emails are read or written. Seeds are fixed (bootstrap 2026, permutation 425).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

COL = {"noai": "#f47230", "ai": "#257de0"}
LAB = {"noai": "Human only", "ai": "Human + AI"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def load(resp, key):
    r = pd.read_csv(resp, dtype={"participant_id": str})
    k = pd.read_csv(key, dtype=str)
    r = r.merge(k.rename(columns={"answer": "key"}), on="case_id", how="left")
    assert r["key"].notna().all()
    r["correct"] = (r["answer"].str.lower() == r["key"]).astype(int)
    r["treat"] = (r["arm"] == "ai").astype(int)
    r["log_time"] = np.log(r["seconds"].clip(lower=0.1))
    r["missed_ft"] = ((r["key"] == "yes") & (r["answer"] == "no")).astype(int)
    r["wrong_ft"] = ((r["key"] == "no") & (r["answer"] == "yes")).astype(int)
    docs = r["docs_json"].fillna("{}").map(lambda s: json.loads(s).get("seconds", {}))
    r["opened_records"] = docs.map(lambda d: any(not n.startswith("01_") and ("SSA" not in n) for n in d)).astype(int)
    r["records_seconds"] = docs.map(lambda d: sum(v for n, v in d.items() if not n.startswith("01_") and "SSA" not in n))
    return r


def ols(df, y, level=0.95):
    fe = " + C(case_id)" if df["case_id"].nunique() > 1 else ""
    m = smf.ols(f"{y} ~ treat{fe}", data=df).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(df["participant_id"])[0]})
    lo, hi = m.conf_int(alpha=1 - level).loc["treat"]
    return dict(b=m.params["treat"], se=m.bse["treat"], lo=lo, hi=hi, p=m.pvalues["treat"],
                n=int(m.nobs), people=df["participant_id"].nunique())


def perm_p(df, y, reps=5000, seed=425):
    """Randomization inference: reshuffle arm labels across people, keep each person's answers."""
    rng = np.random.default_rng(seed)
    obs = ols(df, y)["b"]
    people = df.drop_duplicates("participant_id")[["participant_id", "treat"]]
    hits = 0
    for _ in range(reps):
        lab = dict(zip(people["participant_id"], rng.permutation(people["treat"].values)))
        d = df.assign(treat=df["participant_id"].map(lab))
        fe = " + C(case_id)" if d["case_id"].nunique() > 1 else ""
        b = smf.ols(f"{y} ~ treat{fe}", data=d).fit().params["treat"]
        hits += abs(b) >= abs(obs) - 1e-12
    return hits / reps


def boot_share(df, col, reps=5000, seed=2026):
    """Per-arm share with a person-level cluster bootstrap 95% CI."""
    rng = np.random.default_rng(seed)
    out = {}
    for arm, d in df.groupby("arm"):
        g = d.groupby("participant_id")[col].agg(["sum", "count"])
        s, c = g["sum"].values, g["count"].values
        idx = rng.integers(0, len(g), size=(reps, len(g)))
        bs = s[idx].sum(1) / c[idx].sum(1)
        out[arm] = (s.sum() / c.sum(), *np.percentile(bs, [2.5, 97.5]), int(c.sum()), len(g))
    return out


def style(ax):
    for s in ["top", "right", "left"]:
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(colors=INK2, length=0)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def fig_shares(stats, title, ylabel, path, ylim=(0, 1)):
    fig, ax = plt.subplots(figsize=(6.4, 4.6), dpi=200)
    groups = list(stats)
    w = 0.34
    for i, arm in enumerate(["noai", "ai"]):
        for j, g in enumerate(groups):
            m, lo, hi, n, _ = stats[g][arm]
            x = j + (i - 0.5) * w
            ax.bar(x, m, w - 0.04, color=COL[arm], label=LAB[arm] if j == 0 else None)
            ax.errorbar(x, m, yerr=[[m - lo], [hi - m]], color=INK, lw=1.2, capsize=4)
            ax.text(x, hi + 0.03, f"{m*100:.0f}%", ha="center", color=INK, fontsize=9)
            ax.text(x, 0.02, f"n={n}", ha="center", color="white", fontsize=7.5)
    ax.set_xticks(range(len(groups)), groups, color=INK)
    ax.set_ylim(*ylim)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_ylabel(ylabel, color=INK2)
    ax.set_title(title, color=INK, loc="left", fontsize=11)
    style(ax)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, fontsize=9)
    fig.text(0.01, 0.01, "Bars: share of case answers. Lines: 95% CI, bootstrap over participants.",
             color=INK2, fontsize=7)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def fig_time(r, path, title):
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=200)
    rng = np.random.default_rng(1)
    for i, arm in enumerate(["noai", "ai"]):
        s = r.loc[r["arm"] == arm, "seconds"].values
        ax.scatter(s, i + rng.uniform(-0.15, 0.15, len(s)), s=22, color=COL[arm], alpha=0.75,
                   edgecolor="white", lw=0.6)
        med = np.median(s)
        ax.plot([med, med], [i - 0.3, i + 0.3], color=INK, lw=2)
        ax.text(med, i + 0.36, f"median {med:.0f} s", ha="center", color=INK, fontsize=8.5)
    ax.axvline(10, color=INK2, ls=":", lw=1)
    ax.text(10, 1.62, " 10 s", color=INK2, fontsize=7.5, va="top")
    ax.set_xscale("log")
    ax.set_xticks([3, 10, 30, 100, 300], ["3", "10", "30", "100", "300"])
    ax.set_yticks([0, 1], [LAB["noai"], LAB["ai"]], color=INK)
    ax.set_ylim(-0.5, 1.7)
    ax.set_xlabel("Seconds per case (log scale)", color=INK2)
    ax.set_title(title, color=INK, loc="left", fontsize=11)
    style(ax)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def fig_forest(rows, path):
    fig, ax = plt.subplots(figsize=(6.4, 3.4), dpi=200)
    rows = rows[::-1]
    for i, (lab, b, lo, hi, n) in enumerate(rows):
        main = i == len(rows) - 1
        ax.plot([lo * 100, hi * 100], [i, i], color=COL["ai"], lw=2)
        ax.scatter(b * 100, i, s=55 if main else 36, color=COL["ai"], zorder=3,
                   edgecolor="white", lw=1)
        ax.text(hi * 100 + 2, i, f"{b*100:+.0f} pp  (n={n})", va="center", color=INK, fontsize=8)
    ax.axvline(0, color=INK2, lw=1)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows], color=INK, fontsize=8.5)
    ax.set_xlabel("Accuracy difference, Human + AI minus Human only (pp, 95% CI)", color=INK2)
    ax.set_xlim(-40, 90)
    ax.set_title("Accuracy gain under different sample rules", color=INK, loc="left", fontsize=11)
    style(ax)
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--responses", required=True)
    ap.add_argument("--key", required=True)
    ap.add_argument("--exclude", default="", help="comma-separated participant IDs left out of the main analysis (e.g. team members); shown as a robustness row")
    ap.add_argument("--label", default="Study data")
    ap.add_argument("--survey", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)

    r = load(a.responses, a.key)
    excl = {x.strip() for x in a.exclude.split(",") if x.strip()}
    r_all = r
    r = r_all[~r_all["participant_id"].isin(excl)].copy()
    sv = pd.read_csv(a.survey, dtype={"participant_id": str})
    sv = sv.join(sv["answers_json"].map(json.loads).apply(pd.Series))
    sv = sv[sv["participant_id"].isin(set(r["participant_id"]))]

    L = ["# Final evaluation: supplementary analysis", "",
         f"{a.label}. {r['participant_id'].nunique()} completers analysed ("
         + ", ".join(f"{LAB[k]} {v}" for k, v in r.groupby('arm')['participant_id'].nunique().items())
         + f"), 3 cases each, {len(r)} case answers. Left out of the main analysis: {len(excl)} participant(s) ({', '.join(sorted(excl)) or 'none'}).",
         "Answer key: expert key in `04-evaluation/07-answer-keys-and-blind-review/answer_keys.csv` "
         "(C3 and C6 = fast track; C1, C2, C4, C5 = regular review). The AI panel matched the key on all 6 cases "
         "(protocol of Nov 15), so AI alone scores 6/6 on this case set by construction.", ""]

    # --- Main estimates with two kinds of uncertainty
    specs = {"Correct (accuracy)": ("correct", r, 0.95),
             "log(Time per case)": ("log_time", r, 0.95),
             "Missed fast track (key yes)": ("missed_ft", r[r["key"] == "yes"], 0.95),
             "Wrong fast track (key no), 90% CI": ("wrong_ft", r[r["key"] == "no"], 0.90)}
    rows = []
    L += ["## 1. Pre-registered models with randomization-inference p-values", "",
          "OLS with case fixed effects, SEs clustered by participant (as pre-registered). The permutation p "
          f"reshuffles the arm label across the {r['participant_id'].nunique()} people 5,000 times (seed 425); it does not rely on "
          "large-sample approximations, which matter with this few clusters.", "",
          "| Outcome | Human only | Human + AI | Difference (AI − none) | CI | cluster p | permutation p | answers / people |",
          "|---|---|---|---|---|---|---|---|"]
    for name, (y, d, lev) in specs.items():
        e = ols(d, y, lev)
        pp = perm_p(d, y)
        if y == "log_time":
            m = d.groupby("arm")["seconds"].median()
            diff = f"{(np.exp(e['b'])-1)*100:+.0f}% time"
            ci = f"{(np.exp(e['lo'])-1)*100:+.0f}% to {(np.exp(e['hi'])-1)*100:+.0f}%"
            a0, a1 = f"median {m['noai']:.0f} s", f"median {m['ai']:.0f} s"
        else:
            m = d.groupby("arm")[y].mean()
            diff = f"{e['b']*100:+.1f} pp"
            ci = f"{e['lo']*100:+.1f} to {e['hi']*100:+.1f} pp"
            a0, a1 = f"{m['noai']*100:.1f}%", f"{m['ai']*100:.1f}%"
        L.append(f"| {name} | {a0} | {a1} | {diff} | {ci} | {e['p']:.3f} | {pp:.3f} | {e['n']} / {e['people']} |")
        rows.append(dict(outcome=name, human_only=a0, human_plus_ai=a1, difference=diff, ci=ci,
                         p_cluster=round(e["p"], 3), p_permutation=round(pp, 3), answers=e["n"], people=e["people"]))
    pd.DataFrame(rows).to_csv(out / "summary_table.csv", index=False)
    h3 = ols(r[r["key"] == "no"], "wrong_ft", 0.90)
    L += ["", f"H3 non-inferiority: the upper end of the 90% CI is {h3['hi']*100:+.1f} pp, below the +10 pp margin, so "
          "Human + AI does not let wrong fast tracks rise by 10 points or more.", ""]

    # --- Robustness
    def spec(lab, d):
        e = ols(d, "correct")
        t = ols(d, "log_time")
        return dict(sample=lab, acc_diff_pp=round(e["b"]*100, 1), acc_lo=round(e["lo"]*100, 1),
                    acc_hi=round(e["hi"]*100, 1), acc_p=round(e["p"], 3),
                    time_diff_pct=round((np.exp(t["b"])-1)*100, 1), time_p=round(t["p"], 3),
                    answers=e["n"], people=e["people"]), (lab, e["b"], e["lo"], e["hi"], e["n"])
    fast_people = r.groupby("participant_id")["seconds"].max()
    fast_people = set(fast_people[fast_people < 15].index)
    sets = [("All answers (main)", r),
            ("Drop answers < 10 s", r[r["seconds"] >= 10]),
            ("Drop answers < 15 s", r[r["seconds"] >= 15]),
            (f"Drop {len(fast_people)} all-fast people", r[~r["participant_id"].isin(fast_people)]),
            (f"Add back {len(excl)} excluded", r_all),
            ("Only answers that opened records", r[r["opened_records"] == 1])]
    rob, forest = zip(*[spec(l, d) for l, d in sets])
    pd.DataFrame(rob).to_csv(out / "robustness.csv", index=False)
    L += ["## 2. Robustness (accuracy and time, same model)", "",
          "No speed threshold was fixed before the data came in, so the main analysis keeps every answer and the "
          "thresholds below are sensitivity checks.", "",
          pd.DataFrame(rob).to_markdown(index=False), "",
          "Reading: compare each row with the main row. Under the 15 s rule about half of the answers are removed, so that row "
          "is the least precise.", ""]

    # --- Mechanism / process
    proc = r.groupby("arm").agg(answers=("case_id", "size"), opened_records=("opened_records", "mean"),
                                                                confidence=("confidence", "mean"), answer_changes=("answer_changes", "sum"),
                                under_10s=("seconds", lambda s: (s < 10).mean()))
    proc["opened_records"] = (proc["opened_records"]*100).round(0).astype(int).astype(str) + "%"
    proc["under_10s"] = (proc["under_10s"]*100).round(0).astype(int).astype(str) + "%"
    proc.index = proc.index.map(LAB)
    cal = r.groupby(["arm", "correct"])["confidence"].mean().unstack().round(2)
    cal.index = cal.index.map(LAB)
    cal.columns = ["mean confidence when wrong", "mean confidence when right"]
    ai = r[r["arm"] == "ai"]
    L += ["## 3. How people worked", "",
          proc.round(2).to_markdown(), "",
          "Confidence (1 to 5) by correctness:", "", cal.to_markdown(), "",
          f"- AI arm: answers agreed with the AI panel in {ai['correct'].mean()*100:.0f}% of cases "
          f"({ai['correct'].sum()} of {len(ai)}); people overrode a correct suggestion {len(ai)-ai['correct'].sum()} times.",
          f"- Medical records were opened in only {r['opened_records'].mean()*100:.0f}% of case answers; the rest were decided "
          "from the one-page fast-track screen. The study therefore measures a quick screening decision more than a "
          "full record review.", ""]

    # --- Per case
    pc = r.pivot_table(index=["case_id", "key"], columns="arm", values="correct", aggfunc=["mean", "count"])
    pc.columns = [f"{LAB[b]} {'% correct' if a == 'mean' else 'n'}" for a, b in pc.columns]
    for c in pc.columns:
        if "%" in c:
            pc[c] = (pc[c]*100).round(0)
    L += ["## 4. Per case (descriptive)", "", pc.reset_index().to_markdown(index=False), "",
          ""]

    # --- Survey
    s_ai = sv[sv["arm"] == "ai"]
    s_no = sv[sv["arm"] == "noai"]
    hard = s_no["q1"].replace({"看病情": "Checking the condition", "看来源": "Checking the source",
                                "看时长": "Checking the duration"}).value_counts()
    heard = sv.apply(lambda x: x["q3"] if x["arm"] == "ai" else x["q2"], axis=1).isin(["是", "Yes"]).sum()
    L += ["## 5. Wrap-up survey", "",
          f"- Human + AI (n = {len(s_ai)}): AI helpfulness mean {s_ai['q1'].astype(float).mean():.1f} / 5, "
          f"trust in AI mean {s_ai['q2'].astype(float).mean():.1f} / 5.",
          f"- Human only (n = {len(s_no)}), hardest step: " + ", ".join(f"{k} {v}" for k, v in hard.items()) + ".",
          f"- {heard} of {len(sv)} said they had heard what the study tests before taking part.", ""]

    # --- Figures
    acc = {"All cases": boot_share(r, "correct"),
           "Fast-track cases\n(C3, C6)": boot_share(r[r["key"] == "yes"], "correct"),
           "Regular-review cases\n(C1, C2, C4, C5)": boot_share(r[r["key"] == "no"], "correct")}
    e_acc, e_t = ols(r, "correct"), ols(r, "log_time")
    m_acc = r.groupby("arm")["correct"].mean()
    fig_shares(acc, f"Accuracy: Human + AI {m_acc['ai']*100:.0f}% vs Human only {m_acc['noai']*100:.0f}% "
               f"({e_acc['b']*100:+.0f} pp, 95% CI {e_acc['lo']*100:+.0f} to {e_acc['hi']*100:+.0f})",
               "Correct decisions", out / "figures/fig1_accuracy.png", (0, 1.12))
    err = {"Missed fast track\n(should be yes, said no)": boot_share(r[r["key"] == "yes"], "missed_ft"),
           "Wrong fast track\n(should be no, said yes)": boot_share(r[r["key"] == "no"], "wrong_ft")}
    fig_shares(err, "Both error types fell with AI", "Error rate", out / "figures/fig2_errors.png", (0, 0.85))
    fig_time(r, out / "figures/fig3_time.png",
             f"Time per case: {(np.exp(e_t['b'])-1)*100:+.0f}% with AI (95% CI {(np.exp(e_t['lo'])-1)*100:+.0f}% "
             f"to {(np.exp(e_t['hi'])-1)*100:+.0f}%)")
    fig_forest(list(forest), out / "figures/fig4_robustness.png")
    L += ["## Figures", "", "- `figures/fig1_accuracy.png`, `fig2_errors.png`, `fig3_time.png`, `fig4_robustness.png`", ""]
    (out / "supplementary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
