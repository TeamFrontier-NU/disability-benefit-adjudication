"""Human spot check of the expanded case set: completeness, label agreement, inter-rater agreement, human vs AI.

    python study/spot-check/analyze_spotcheck.py                     # uses reference.csv, writes results.md
    python study/spot-check/analyze_spotcheck.py --rebuild-reference # re-reads index.csv and the desk recordings

Inputs (all in this folder unless noted)
- <Reviewer>/decisions.csv: case_id, fast_track_yes_no, confidence_1_5, minutes, note (6 reviewers x 10 cases).
- reference.csv: per spot-check case, the intended label (05-expanded-cases/index.csv, expected_route), the
  generator-side blind label (index.csv, blind_agrees) and the desk's recorded AI route (platform/results/desk_cache,
  Claude Sonnet 5.5 reader with rule card v2, replayed through the desk engine; fast_track = yes, anything else = no).
  --rebuild-reference regenerates it; that needs the shared folder with the expanded cases.

Intervals are Wilson 95% intervals. Kappa is Cohen's kappa (two raters) on yes/no.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
REVIEWERS = ["Xinhui_Zong", "Yanqi_Wu", "Yihang_Ye", "Yiling_Long", "Yixuan_Wen", "Zhiying_Cui"]
COLS = ["case_id", "fast_track_yes_no", "confidence_1_5", "minutes", "note"]
EXPANDED = Path("/mnt/project-files/05-expanded-cases")


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def pct(k: int, n: int) -> str:
    if not n:
        return "n/a"
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.1f}% (95% CI {100 * lo:.0f}-{100 * hi:.0f}%)"


def kappa(pairs) -> str:
    pairs = list(pairs)
    n = len(pairs)
    if not n:
        return "n/a"
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return f"{(po - pe) / (1 - pe):.2f}" if pe < 1 else "n/a"


def rebuild_reference() -> None:
    sys.path.insert(0, str(REPO / "platform"))
    from desk import engine, library  # noqa: E402

    index = {r["case_id"]: r for r in csv.DictReader(open(EXPANDED / "index.csv", encoding="utf-8"))}
    ids = sorted({r["case_id"].strip() for who in REVIEWERS
                  for r in csv.DictReader(open(HERE / who / "decisions.csv", encoding="utf-8-sig"))})
    es = {e.case_id: e for e in library.entries()}
    rows = []
    for cid in ids:
        ix = index[cid]
        intended = ix["expected_route"] == "fast track"
        blind = intended if ix["blind_agrees"] == "True" else (not intended)
        r = engine.run(library.load(es.get(cid) or es[cid.lower()]), "replay")
        rows.append({"case_id": cid, "condition": ix["condition_key"], "scenario": ix["scenario"],
                     "difficulty": ix["difficulty"], "intended": "yes" if intended else "no",
                     "blind_label": "yes" if blind else "no", "desk_ai_route": r.route,
                     "desk_ai": "yes" if r.route == "fast_track" else "no", "desk_reader_ok": r.reader_ok})
    with open(HERE / "reference.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"reference.csv: {len(rows)} cases")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild-reference", action="store_true")
    a = ap.parse_args()
    if a.rebuild_reference:
        rebuild_reference()
    ref = {r["case_id"]: r for r in csv.DictReader(open(HERE / "reference.csv", encoding="utf-8"))}

    # 1. Completeness and form
    problems, reviews = [], []
    for who in REVIEWERS:
        f = HERE / who / "decisions.csv"
        rd = csv.DictReader(open(f, encoding="utf-8-sig", newline=""))
        if [c.strip() for c in rd.fieldnames or []] != COLS:
            problems.append(f"{who}: header is {rd.fieldnames}")
        rows = list(rd)
        if len(rows) != 10:
            problems.append(f"{who}: {len(rows)} rows, expected 10")
        for r in rows:
            cid, v = r["case_id"].strip(), r["fast_track_yes_no"].strip().lower()
            conf, mins = r["confidence_1_5"].strip(), r["minutes"].strip()
            if cid not in ref:
                problems.append(f"{who} {cid}: not a spot-check case")
            if v not in ("yes", "no"):
                problems.append(f"{who} {cid}: decision '{v}'")
            if conf not in {"1", "2", "3", "4", "5"}:
                problems.append(f"{who} {cid}: confidence '{conf}'")
            reviews.append({"who": who, "case": cid, "yes": v == "yes", "valid": v in ("yes", "no"),
                            "conf": int(conf) if conf.isdigit() else None,
                            "minutes": mins, "note": r["note"].strip()})
    by_case = defaultdict(list)
    for r in reviews:
        by_case[r["case"]].append(r)
    for cid, rs in by_case.items():
        if len(rs) != 2:
            problems.append(f"{cid}: {len(rs)} reviews, expected 2")
        if len({r['who'] for r in rs}) != len(rs):
            problems.append(f"{cid}: same reviewer twice")
    missing_cases = sorted(set(ref) - set(by_case))
    if missing_cases:
        problems.append(f"cases with no review: {missing_cases}")
    valid = [r for r in reviews if r["valid"] and r["case"] in ref]
    minutes_blank = sum(not r["minutes"] for r in reviews)
    pairs = {c: rs for c, rs in by_case.items() if len(rs) == 2}
    same_note = sum(rs[0]["note"] == rs[1]["note"] for rs in pairs.values())
    conf_counts = Counter(r["conf"] for r in reviews)

    truth = {c: ref[c]["intended"] == "yes" for c in ref}
    ai = {c: ref[c]["desk_ai"] == "yes" for c in ref}
    blind = {c: ref[c]["blind_label"] == "yes" for c in ref}
    n_yes = sum(truth.values())

    # 2. Agreement
    h_vs_label = [(truth[r["case"]], r["yes"]) for r in valid]
    h_ok = sum(a == b for a, b in h_vs_label)
    pos = [r for r in valid if truth[r["case"]]]
    neg = [r for r in valid if not truth[r["case"]]]
    missed = sum(not r["yes"] for r in pos)
    wrong = sum(r["yes"] for r in neg)
    two = [(rs[0]["yes"], rs[1]["yes"]) for rs in pairs.values() if rs[0]["valid"] and rs[1]["valid"]]
    agree2 = sum(a == b for a, b in two)
    consensus = {c: rs[0]["yes"] for c, rs in pairs.items() if rs[0]["yes"] == rs[1]["yes"]}
    cons_ok = sum(consensus[c] == truth[c] for c in consensus)
    h_vs_ai = [(ai[r["case"]], r["yes"]) for r in valid]
    hai_ok = sum(a == b for a, b in h_vs_ai)
    ai_ok = sum(ai[c] == truth[c] for c in ref)
    blind_ok = sum(blind[c] == truth[c] for c in ref)
    cons_ai = sum(consensus[c] == ai[c] for c in consensus)

    disagreements = []
    for c in sorted(ref):
        hv = [r["yes"] for r in by_case.get(c, [])]
        if any(v != truth[c] for v in hv) or ai[c] != truth[c] or len(set(hv)) > 1:
            disagreements.append(c)

    L = ["# Human spot check: results", "",
         "Blind human review of 30 of the 200 expanded cases (15 intended fast track, 15 intended regular review), "
         "each case read by two of six team reviewers with rule card v2 only. Generated by `analyze_spotcheck.py`.", "",
         "> **Reviewer independence is unconfirmed.** "
         f"The two reviewers of a case wrote identical notes in {same_note} of {len(pairs)} cases, and `minutes` is blank "
         f"in {minutes_blank} of {len(reviews)} rows. Until the team confirms that each reviewer decided alone, do not "
         "report the reviewer-vs-reviewer agreement (or the human figures) as independent reviews.", "",
         "## Headline", "",
         f"- **Humans vs intended label:** {pct(h_ok, len(h_vs_label))}, kappa {kappa(h_vs_label)}. "
         f"Missed fast tracks {missed}/{len(pos)} reviews, wrong fast tracks {wrong}/{len(neg)} reviews.",
         f"- **Between the two reviewers of a case:** {pct(agree2, len(two))}, kappa {kappa(two)} "
         "(independence unconfirmed; see the note above).",
         f"- **Humans vs the desk AI reading (PR 37):** {pct(hai_ok, len(h_vs_ai))} of reviews, "
         f"kappa {kappa(h_vs_ai)}; reviewer consensus vs AI {pct(cons_ai, len(consensus))} of cases.",
         f"- **Desk AI vs intended label on the same 30 cases:** {pct(ai_ok, len(ref))}.",
         f"- Generator-side blind label vs intended label on the same 30 cases: {pct(blind_ok, len(ref))}.", "",
         "## 1. Completeness and form", "",
         f"- Files: {len(REVIEWERS)} reviewers, {len(reviews)} rows; {len(by_case)} distinct cases; "
         f"{sum(len(rs) == 2 for rs in by_case.values())} cases with exactly two reviewers; "
         f"{len(valid)} valid yes/no decisions.",
         f"- Problems found: {'none' if not problems else '; '.join(problems)}.",
         f"- Confidence: " + ", ".join(f"{k}: {v}" for k, v in sorted(conf_counts.items(), key=lambda x: str(x[0]))) + ".",
         f"- `minutes` is blank in {minutes_blank} of {len(reviews)} rows, so there is no human timing from the spot check.",
         f"- The two reviewers of a case wrote the **same note word for word** in {same_note} of {len(pairs)} cases. "
         "That is very unlikely for two independent readers; the inter-rater figure below assumes independence and "
         "should be confirmed with the team before it is reported as such.", "",
         "## 2. Agreement", "",
         "| Comparison | Unit | Agreement (95% CI) | Kappa |", "|---|---|---|---|",
         f"| Human vs intended label | review | {pct(h_ok, len(h_vs_label))} | {kappa(h_vs_label)} |",
         f"| Reviewer consensus vs intended label | case | {pct(cons_ok, len(consensus))} | "
         f"{kappa([(truth[c], consensus[c]) for c in consensus])} |",
         f"| Reviewer A vs reviewer B (independence unconfirmed) | case | {pct(agree2, len(two))} | {kappa(two)} |",
         f"| Human vs desk AI | review | {pct(hai_ok, len(h_vs_ai))} | {kappa(h_vs_ai)} |",
         f"| Reviewer consensus vs desk AI | case | {pct(cons_ai, len(consensus))} | "
         f"{kappa([(ai[c], consensus[c]) for c in consensus])} |",
         f"| Desk AI vs intended label | case | {pct(ai_ok, len(ref))} | {kappa([(truth[c], ai[c]) for c in ref])} |",
         f"| Blind label vs intended label | case | {pct(blind_ok, len(ref))} | {kappa([(truth[c], blind[c]) for c in ref])} |",
         "",
         f"Human reviews by intended label: fast track {len(pos) - missed}/{len(pos)} correct, "
         f"regular review {len(neg) - wrong}/{len(neg)} correct. The sample has {n_yes} intended fast-track cases.", "",
         "## 3. Cases where anyone differs", ""]
    if disagreements:
        L += ["| Case | Condition | Scenario | Intended | Reviewers | Desk AI |", "|---|---|---|---|---|---|"]
        for c in disagreements:
            hv = ", ".join(f"{r['who'].split('_')[0]}: {'yes' if r['yes'] else 'no'}" for r in by_case.get(c, []))
            L.append(f"| {c} | {ref[c]['condition']} | {ref[c]['scenario']} | {ref[c]['intended']} | {hv} | "
                     f"{ref[c]['desk_ai']} ({ref[c]['desk_ai_route']}) |")
    else:
        L.append("None: every human decision and every desk AI route matches the intended label.")
    L += ["", "## 4. Per case", "", "| Case | Condition | Scenario | Intended | Human 1 | Human 2 | Desk AI |",
          "|---|---|---|---|---|---|---|"]
    for c in sorted(ref):
        rs = by_case.get(c, [])
        hv = [f"{r['who'].split('_')[0]} {'yes' if r['yes'] else 'no'} ({r['conf']})" for r in rs] + ["", ""]
        L.append(f"| {c} | {ref[c]['condition']} | {ref[c]['scenario']} | {ref[c]['intended']} | {hv[0]} | {hv[1]} | "
                 f"{ref[c]['desk_ai']} |")
    L += ["", "## Caveats", "",
          "- 30 synthetic cases, chosen half yes and half no; agreement here shows the labels are reproducible by "
          "people reading the rule card, not real-world accuracy. With n = 30 cases (60 reviews), a perfect score "
          "still has a lower 95% bound near 89% (cases) or 94% (reviews).",
          "- Reviewers are team members who know the rule card well, not trained DDS examiners.",
          "- Reviews of the same case are paired, so the 60 reviews are not 60 independent observations.",
          "- Reviewer independence is not confirmed (identical notes in every pair, no timing recorded). Report the "
          "inter-rater figure only after the team confirms each reviewer decided alone; otherwise describe the spot "
          "check as a team review of 30 cases, not as two independent readings.",
          "- Desk AI = the recorded Claude Sonnet 5.5 reading with rule card v2 (PR 37), routed by the desk engine.", ""]
    (HERE / "results.md").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
