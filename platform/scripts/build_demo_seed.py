"""Write desk/data/demo_seed.json: clearly labeled DEMO records for the desk's evaluation pages.

    python scripts/build_demo_seed.py

These are NOT study data. The AI proposal and the reference answer are real (recorded reading and answer key of the
200 synthetic expanded-v2 claims); the examiner decisions, times, languages and audits are simulated with a fixed
random seed so the Quality review, Blind vs. assisted and audit views have something to show in a demonstration.
"""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PLATFORM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLATFORM))

from desk import audit, engine, library, store  # noqa: E402

rng = random.Random(425)
S = store.DEFAULTS
ex = ["DEMO-EX-101", "DEMO-EX-102", "DEMO-EX-103", "DEMO-EX-104"]
start = datetime(2026, 11, 16, 14, 0, tzinfo=timezone.utc)
rows = []
for e in sorted((e for e in library.entries() if e.source == "expanded"), key=lambda e: e.case_id):
    b = library.load(e)
    r = engine.run(b, "replay")
    ai_ft = r.route == "fast_track"
    ref_ft = bool(e.reference["fast_track"])
    arm = audit.arm_for(e.case_id, S["salt"], S["blind_share"])
    if arm == "assisted":
        # follows the AI, sometimes sends an AI fast track to regular review, sometimes catches a missed one
        ex_ft = (rng.random() > 0.03) if ai_ft else (ref_ft and rng.random() < 0.5)
        secs = rng.lognormvariate(5.35, 0.45)     # median about 210 s
    else:
        ex_ft = ref_ft if rng.random() < 0.85 else (not ref_ft)
        secs = rng.lognormvariate(5.70, 0.45)     # median about 300 s
    lang = rng.choices(["en", "es", "zh"], [0.7, 0.2, 0.1])[0]
    ts = start + timedelta(minutes=rng.randint(0, 15 * 24 * 60))
    rows.append(dict(case_id=e.case_id, examiner=rng.choice(ex), arm=arm,
                     ai_route="fast_track" if ai_ft else "human_queue",
                     decision="fast_track" if ex_ft else "regular_review",
                     reason="" if ex_ft == ai_ft else "Demo record: examiner differed from the AI",
                     seconds=round(secs, 1), ai_mode="replay", ref_fast_track=int(ref_ft),
                     condition_group=library.condition_group(b.case, e.reference, r.run.read.items),
                     notice_lang=lang, ts=ts.isoformat(timespec="seconds")))
rows.sort(key=lambda x: x["ts"])
out = PLATFORM / "desk" / "data" / "demo_seed.json"
out.write_text(json.dumps({"note": __doc__.strip(), "decisions": rows}, indent=1), encoding="utf-8")
print(f"{len(rows)} demo decisions, {sum(r['arm'] == 'blind' for r in rows)} blind -> {out}")
