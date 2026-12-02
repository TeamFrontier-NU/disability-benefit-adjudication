"""Record the AI reading of the desk's case library once, so the desk can replay it with no key and no cost.

    cd platform
    export GOOGLE_API_KEY=...        # Gemini 3.7 Flash, the locked reader of the evaluation (about 1 cent a case)
    python scripts/record_desk_readings.py --reader gemini
    # or: export ANTHROPIC_API_KEY=...; python scripts/record_desk_readings.py --reader claude

By default it reads the study and training folders (C1-C6, T1, Q1, Q2) and any expanded cases, and skips cases
that already have a recording (use --force to read them again). The simulated test set is never read here.
Each reading is saved to results/desk_cache/<case>.json; commit that folder so the deployed desk can replay it.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from desk import engine, library  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reader", choices=["gemini", "claude"], required=True)
    ap.add_argument("--cases", default="", help="comma-separated case ids (default: study + expanded)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--max-usd", type=float, default=10.0, help="stop when the estimated spend passes this")
    a = ap.parse_args()
    es = library.entries()
    if a.cases:
        want = set(a.cases.split(","))
        es = [e for e in es if e.case_id in want]
    else:
        es = [e for e in es if e.source in {"study", "expanded"}]
    spent = 0.0
    for e in es:
        if (engine.DESK_CACHE / f"{e.case_id}.json").exists() and not a.force:
            print(f"{e.case_id}: already recorded, skipped")
            continue
        r = engine.run(library.load(e), a.reader)
        spent += r.cost_usd
        ref = (e.reference or {}).get("fast_track")
        match = "" if ref is None else ("  matches key" if (r.route == "fast_track") == bool(ref) else "  DIFFERS FROM KEY")
        if not r.reader_ok:
            print(f"{e.case_id}: READER FAILED: {r.run.read.missing_evidence[0] if r.run.read.missing_evidence else '?'}")
            continue
        status = r.route
        print(f"{e.case_id}: {status}  ({len(r.run.read.items)} findings, {r.run.seconds:.0f} s, ${r.cost_usd:.3f}){match}")
        if spent > a.max_usd:
            print(f"Stopped: estimated spend ${spent:.2f} passed --max-usd {a.max_usd}")
            break
    print(f"Estimated spend this run: ${spent:.2f}")


if __name__ == "__main__":
    main()
