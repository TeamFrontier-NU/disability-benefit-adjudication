"""Run the pipeline on a whole set of simulated cases and report the measures.

    python scripts/run_batch.py --set calibration --reader keyword --k 1
    python scripts/run_batch.py --set calibration --reader gemini --k 1   # needs GOOGLE_API_KEY
    python scripts/run_batch.py --set test --reader claude --k 1      # needs an API key; ~3 cents a case
    python scripts/run_batch.py --set stress --reader claude-v2       # the desk's rule card v2 pipeline (Claude)

Results are saved to results/<set>_<reader>_k<k>_<time>.json for the AI log.
Never change prompts or k after looking at test-set results (pre-registration).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fasttrack.intake import LocalFolderConnector  # noqa: E402
from fasttrack.metrics import routing_metrics, stress_metrics  # noqa: E402
from fasttrack.pipeline import run_case  # noqa: E402
from fasttrack.reader import PRICES, ClaudeReader, GeminiReader, KeywordReader  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "simulated"))
    ap.add_argument("--set", default="calibration", choices=["demo", "calibration", "test", "stress"])
    ap.add_argument("--reader", default="keyword", choices=["keyword", "gemini", "claude", "claude-v2"])
    ap.add_argument("--k", type=int, default=1, help="AMS documents required per criterion (the one tuned setting)")
    a = ap.parse_args()

    con = LocalFolderConnector(a.data)
    if a.reader.startswith("claude") and not os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("CASEGEN_API_KEY"):
        os.environ["ANTHROPIC_API_KEY"] = os.environ["CASEGEN_API_KEY"]
    if a.reader == "claude-v2":   # rule card v2 (12 CAL conditions + SCI), as the desk runs expanded cases
        from desk.rules_v2 import ClaudeReaderV2, run_case as run_v2
        reader = ClaudeReaderV2()
        runner = lambda case: run_v2(case, reader)  # noqa: E731
    else:
        reader = {"claude": ClaudeReader, "gemini": GeminiReader, "keyword": KeywordReader}[a.reader]()
        runner = lambda case: run_case(case, reader, a.k)  # noqa: E731
    rows = []
    for c in con.list_cases(a.set):
        case, key = con.load_case(c["case_id"]), con.answer_key(c["case_id"])
        res = runner(case)
        rows.append(dict(case_id=case.case_id, case_set=case.case_set, profile=key.get("profile"),
                         route=res.routing.route, path=res.routing.path, reasons=res.routing.reasons,
                         key_eligible=key["eligible"], key_fast_track=key["fast_track"],
                         items_total=len(res.read.items), items_verified=sum(i.verified for i in res.read.items),
                         seconds=res.seconds, input_tokens=res.read.input_tokens,
                         output_tokens=res.read.output_tokens,
                         instruction_flags=len(res.read.instruction_flags),
                         flags=[f"{f['type']}: {f['detail']}"[:200] for f in res.routing.flags]))
        err = next((m for m in res.read.missing_evidence if str(m).startswith("Reader failed")), "")
        rows[-1]["reader_error"] = err
        mark = "ok" if (res.routing.route == "fast_track") == key["fast_track"] else "MISMATCH"
        print(f"{case.case_id:11} {key.get('profile', '')[:26]:26} {res.routing.route:11} {mark}" + (f"   <-- {err[:200]}" if err else ""))

    n_err = sum(bool(r["reader_error"]) for r in rows)
    if n_err:
        print(f"\nWARNING: the reader failed on {n_err}/{len(rows)} cases; these results are NOT a test of the reader.\n")
    report = {"set": a.set, "reader": reader.name, "ruleset": "v2" if a.reader == "claude-v2" else "v1", "k": a.k, "run_at": datetime.now().isoformat(timespec="seconds"),
              "metrics": routing_metrics(rows)}
    if a.set == "stress":
        report["stress"] = stress_metrics(rows)
    tokens_in = sum(r["input_tokens"] for r in rows)
    tokens_out = sum(r["output_tokens"] for r in rows)
    if tokens_in:
        p_in, p_out = PRICES.get(getattr(reader, "model", ""), (0, 0))
        report["tokens"] = {"input": tokens_in, "output": tokens_out}
        report["estimated_cost_usd"] = round(tokens_in * p_in / 1e6 + tokens_out * p_out / 1e6, 4)  # list price
    report["rows"] = rows
    out = ROOT / "results" / f"{a.set}_{a.reader}_k{a.k}_{datetime.now():%Y%m%d-%H%M%S}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "rows"}, indent=2))
    print(f"saved {out}")


if __name__ == "__main__":
    main()
