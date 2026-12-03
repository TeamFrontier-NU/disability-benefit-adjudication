"""Load the labeled DEMO records (desk/data/demo_seed.json) into the decision log.

Demo rows carry demo=1, show a DEMO label everywhere they appear, never mark a case as decided in the work queue,
and can be removed under Study settings. They are not study data: the AI proposals and reference answers are real
(recorded readings and answer key of the 200 synthetic claims); the examiner decisions, times and audits are
simulated. They are loaded automatically when the decision log has never had them (a fresh or reset cloud app).
"""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from . import audit, store

SEED = Path(__file__).with_name("data") / "demo_seed.json"


def load() -> int:
    rows = json.loads(SEED.read_text(encoding="utf-8"))["decisions"]
    s = store.DEFAULTS
    rng = random.Random(7)
    ids = []
    for r in rows:
        ids.append((store.add_decision(**r, demo=1), r))
    picked = [(i, r) for i, r in ids if r["decision"] == "fast_track"
              and audit.picked_for_audit(i, str(store.get_setting("salt")), float(store.get_setting("audit_share")))]
    # Leave the two most recent drawn fast tracks un-audited so the audit queue has work to show.
    for i, r in picked[:-2] if len(picked) > 2 else []:
        auditor = next(x for x in ["DEMO-EX-104", "DEMO-EX-103"] if x != r["examiner"])
        agree = bool(r["ref_fast_track"]) if rng.random() < 0.97 else not bool(r["ref_fast_track"])
        ts = (datetime.fromisoformat(r["ts"]) + timedelta(hours=rng.randint(4, 48))).isoformat(timespec="seconds")
        store.add_audit(i, auditor, agree, "Demo audit record", demo=1, ts=ts)
    return len(rows)


def ensure() -> None:
    """Load the demo rows once per decision log (a cloud restart resets the log, so they come back)."""
    try:
        if store.get_setting("demo_loaded"):
            return
        store.set_setting("demo_loaded", True)
        if store.count_demo() == 0 and SEED.exists():
            load()
    except Exception:
        pass   # demo rows are a convenience; never break a page over them
