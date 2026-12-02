"""Analysis of the expanded case set (no API calls).

    python study/casegen/analyze.py spotcheck --out $OUT     # human blind review packets (30 cases x 2 reviewers)
    python study/casegen/analyze.py report    --out $OUT     # $OUT/analysis/report.md + tables

What it reports
1. Label validation: intended label (generator) vs blind label (a different model that never saw it):
   agreement, Cohen's kappa, by scenario / condition / difficulty; human spot check vs intended label
   and between the two human reviewers, once decisions are filled in.
2. AI-only arm: the blind decision scored against the intended label: accuracy, missed fast tracks
   (should be yes, said no), wrong fast tracks (should be no, said yes), Wilson 95% intervals.
3. Baseline: the existing automated screen (CAL match or QDD selected = fast track) scored the same way.
4. The study cases C1-C6 with the same AI-only judge, for the table next to the participant results.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import shutil
from collections import defaultdict
from pathlib import Path

REVIEWERS = ["Xinhui_Zong", "Yanqi_Wu", "Yihang_Ye", "Yiling_Long", "Yixuan_Wen", "Zhiying_Cui"]


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    z, p = 1.96, k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0, c - h), min(1, c + h))


def kappa(pairs: list[tuple[bool, bool]]) -> float:
    n = len(pairs)
    if not n:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def pct(k, n):
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.1f}% [{100 * lo:.0f}-{100 * hi:.0f}]" if n else "n/a"


def load(out: Path) -> list[dict]:
    rows = []
    for d in sorted((out / "cases").iterdir()):
        try:
            ch = json.loads((d / "checks.json").read_text())
            key = json.loads((d / "answer_key.json").read_text())
            case = json.loads((d / "case.json").read_text())
        except FileNotFoundError:
            continue
        if not ch.get("ok"):
            continue
        b = json.loads((d / "blind_check.json").read_text()) if (d / "blind_check.json").exists() else None
        scr = case["screen"]
        rows.append({"id": d.name, "truth": key["fast_track"], "scenario": key["scenario"],
                     "condition": key["condition_key"], "difficulty": key["difficulty"],
                     "blind": None if b is None else b["fast_track"], "conf": None if b is None else b["confidence"],
                     "screen": scr["cal"].upper().startswith("MATCH") or scr["qdd"].lower().startswith("selected")})
    return rows


def score(rows, pred_key) -> dict:
    r = [x for x in rows if x[pred_key] is not None]
    pos, neg = [x for x in r if x["truth"]], [x for x in r if not x["truth"]]
    return {"n": len(r), "correct": sum(x[pred_key] == x["truth"] for x in r),
            "missed": sum(not x[pred_key] for x in pos), "pos": len(pos),
            "wrong_ft": sum(x[pred_key] for x in neg), "neg": len(neg)}


def table(rows, by: str) -> list[str]:
    g = defaultdict(list)
    for x in rows:
        g[x[by]].append(x)
    out = [f"| {by} | n | blind agrees with intended | screen correct |", "|---|---|---|---|"]
    for k in sorted(g):
        b, s = score(g[k], "blind"), score(g[k], "screen")
        out.append(f"| {k} | {len(g[k])} | {pct(b['correct'], b['n'])} | {pct(s['correct'], s['n'])} |")
    return out


def report(out: Path) -> None:
    rows = load(out)
    a = out / "analysis"
    a.mkdir(exist_ok=True)
    blinded = [x for x in rows if x["blind"] is not None]
    b, s = score(rows, "blind"), score(rows, "screen")
    L = ["# Expanded case set: analysis", "",
         f"Cases passing the machine checks: {len(rows)}; with a blind decision: {len(blinded)}.", "",
         "## 1. Label validation (intended label vs blind label from a different model)",
         f"- Agreement: {pct(b['correct'], b['n'])}; Cohen's kappa {kappa([(x['truth'], x['blind']) for x in blinded]):.2f}.",
         "- Disagreements are 'needs review' and stay out of the validated set until a person resolves them.", ""]
    L += table(blinded, "scenario") + [""] + table(blinded, "condition") + [""] + table(blinded, "difficulty") + [""]
    hs = human_spotcheck(out, rows)
    L += ["## Human spot check", *hs, "",
          "## 2. AI-only arm (blind decision scored against the intended label)",
          f"- Accuracy: {pct(b['correct'], b['n'])}",
          f"- Missed fast tracks (should be yes, said no): {pct(b['missed'], b['pos'])}",
          f"- Wrong fast tracks (should be no, said yes): {pct(b['wrong_ft'], b['neg'])}", "",
          "## 3. Baseline: existing CAL/QDD screen as the decision",
          f"- Accuracy: {pct(s['correct'], s['n'])}",
          f"- Missed fast tracks: {pct(s['missed'], s['pos'])}",
          f"- Wrong fast tracks: {pct(s['wrong_ft'], s['neg'])}", ""]
    st = out / "analysis" / "study_cases_ai_only.json"
    if st.exists():
        res = json.loads(st.read_text())
        L += ["## 4. Study cases C1-C6, AI-only (same judge)", "| Case | Key | AI-only | Agrees |", "|---|---|---|---|"]
        L += [f"| {r['case_id']} | {r['key']} | {'YES' if r['fast_track'] else 'NO'} | {r['agrees']} |" for r in res]
        L += ["", "Put this row next to the participant study's human-only and human-plus-AI results on C1-C6."]
    L += ["", "## Caveats", "- Synthetic cases; the intended label comes from the case blueprint and the blind label from "
          "another model, so agreement shows the cases are decidable under rule card v2, not real-world accuracy.",
          "- Intervals are Wilson 95% intervals; cases within a scenario are not independent draws from real claims."]
    (a / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    with open(a / "cases.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]) if rows else ["id"])
        w.writeheader()
        w.writerows(rows)
    print("\n".join(L))


def spotcheck(out: Path, n: int = 30, seed: int = 7) -> None:
    """Stratified sample (half fast track, half not), each case to two reviewers; PDFs only, no keys."""
    rows = load(out)
    rng = random.Random(seed)
    yes = [x for x in rows if x["truth"]]
    no = [x for x in rows if not x["truth"]]
    pick = rng.sample(yes, min(n // 2, len(yes))) + rng.sample(no, min(n - n // 2, len(no)))
    rng.shuffle(pick)
    root = out / "spot-check"
    assign = defaultdict(list)
    for i, x in enumerate(pick):
        r1 = REVIEWERS[i % len(REVIEWERS)]
        r2 = REVIEWERS[(i + 1 + (i // len(REVIEWERS)) % (len(REVIEWERS) - 1)) % len(REVIEWERS)]
        if r2 == r1:
            r2 = REVIEWERS[(i + 2) % len(REVIEWERS)]
        assign[r1].append(x["id"])
        assign[r2].append(x["id"])
    for who, ids in assign.items():
        d = root / who
        for cid in ids:
            dst = d / "cases" / cid
            dst.mkdir(parents=True, exist_ok=True)
            for f in (out / "pdf" / cid).glob("*.pdf"):
                shutil.copy(f, dst / f.name)
        with open(d / "decisions.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["case_id", "fast_track_yes_no", "confidence_1_5", "minutes", "note"])
            for cid in ids:
                w.writerow([cid, "", "", "", ""])
    (root / "README.md").write_text(
        "# Human spot check (blind)\n\nEach folder holds the case files for one reviewer. Read each case with "
        "`rule_card_v2.md` only (do not open `cases/`, `answer_key` or `index.csv`), and fill `decisions.csv`: "
        "yes = fast-track review, no = regular review. Each case is reviewed by two people.\n", encoding="utf-8")
    print(f"{len(pick)} cases, {sum(map(len, assign.values()))} reviews -> {root}")


def human_spotcheck(out: Path, rows) -> list[str]:
    truth = {x["id"]: x["truth"] for x in rows}
    votes = defaultdict(list)
    for f in (out / "spot-check").glob("*/decisions.csv"):
        for r in csv.DictReader(open(f)):
            v = r["fast_track_yes_no"].strip().lower()
            if v in ("yes", "no") and r["case_id"] in truth:
                votes[r["case_id"]].append(v == "yes")
    allv = [(truth[c], v) for c, vs in votes.items() for v in vs]
    if not allv:
        return ["- Not filled in yet (`analyze.py spotcheck` makes the packets)."]
    two = [vs for vs in votes.values() if len(vs) == 2]
    return [f"- Human decisions vs intended label: {pct(sum(a == b for a, b in allv), len(allv))}; "
            f"kappa {kappa(allv):.2f}",
            f"- Between the two reviewers of a case: {pct(sum(a == b for a, b in two), len(two))}; "
            f"kappa {kappa([tuple(v) for v in two]):.2f}"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["report", "spotcheck"])
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    report(a.out) if a.cmd == "report" else spotcheck(a.out)


if __name__ == "__main__":
    main()
