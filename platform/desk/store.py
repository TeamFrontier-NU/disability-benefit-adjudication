"""The desk's own records: examiner decisions, second-examiner audits, and settings. One SQLite file.

Local default: platform/data/desk.db (ignored by git). Set DESK_DB to put it somewhere else.
This is a runnable evaluation prototype: on a free cloud host the file is reset when the app restarts.
A production deployment needs a persistent agency database behind the same functions.
Rows with demo=1 are seeded demonstration records (see desk/demo_seed.py), never study data.
Nothing here stores a document's text, only ids, choices and times.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DB = Path(os.environ.get("DESK_DB", Path(__file__).resolve().parents[1] / "data" / "desk.db"))
_lock = threading.Lock()

SCHEMA = """
create table if not exists decisions(
  id integer primary key autoincrement,
  case_id text not null, examiner text not null, arm text not null,      -- assisted | blind
  ai_route text not null, decision text not null,                        -- fast_track | regular_review
  reason text default '', seconds real, ai_mode text default '', ref_fast_track integer,  -- 1/0/null
  condition_group text default '', notice_lang text default 'en', ts text not null, demo integer default 0);
create table if not exists audits(
  id integer primary key autoincrement,
  decision_id integer not null, auditor text not null, agree integer not null, note text default '', ts text not null,
  demo integer default 0);
create table if not exists settings(key text primary key, value text not null);
"""

DEFAULTS = {"blind_share": 0.10, "audit_share": 0.20, "salt": "frontier-desk-2026", "draw_reference": False}


def _conn():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=10, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    for t in ("decisions", "audits"):   # databases made before the demo column existed
        if "demo" not in {r["name"] for r in c.execute(f"pragma table_info({t})")}:
            c.execute(f"alter table {t} add column demo integer default 0")
    return c


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_setting(key):
    with _lock, _conn() as c:
        r = c.execute("select value from settings where key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else DEFAULTS.get(key)


def set_setting(key, value):
    with _lock, _conn() as c:
        c.execute("insert into settings(key,value) values(?,?) on conflict(key) do update set value=excluded.value",
                  (key, json.dumps(value)))


def add_decision(**kw) -> int:
    kw.setdefault("ts", _now())
    cols = ",".join(kw)
    with _lock, _conn() as c:
        cur = c.execute(f"insert into decisions({cols}) values({','.join('?' * len(kw))})", tuple(kw.values()))
        return cur.lastrowid


def decisions(include_demo: bool = True) -> list[dict]:
    q = "select * from decisions" + ("" if include_demo else " where coalesce(demo,0)=0") + " order by id"
    with _lock, _conn() as c:
        return [dict(r) for r in c.execute(q)]


def last_decision(case_id: str) -> dict | None:
    """The latest real (non-demo) decision on a case. Demo rows never mark a case as decided."""
    with _lock, _conn() as c:
        r = c.execute("select * from decisions where case_id=? and coalesce(demo,0)=0 order by id desc limit 1",
                      (case_id,)).fetchone()
    return dict(r) if r else None


def add_audit(decision_id: int, auditor: str, agree: bool, note: str = "", demo: int = 0, ts: str | None = None) -> None:
    with _lock, _conn() as c:
        c.execute("insert into audits(decision_id,auditor,agree,note,ts,demo) values(?,?,?,?,?,?)",
                  (decision_id, auditor, int(agree), note, ts or _now(), demo))


def audits() -> list[dict]:
    with _lock, _conn() as c:
        return [dict(r) for r in c.execute("select * from audits order by id")]


def reset_all() -> None:
    with _lock, _conn() as c:
        c.execute("delete from decisions")
        c.execute("delete from audits")


def clear_demo() -> None:
    with _lock, _conn() as c:
        c.execute("delete from audits where coalesce(demo,0)=1")
        c.execute("delete from decisions where coalesce(demo,0)=1")


def count_demo() -> int:
    with _lock, _conn() as c:
        return c.execute("select count(*) from decisions where coalesce(demo,0)=1").fetchone()[0]


def export_csv(include_demo: bool = True) -> bytes:
    import csv
    import io
    rows = decisions(include_demo)
    aud = {a["decision_id"]: a for a in audits()}
    buf = io.StringIO()
    cols = ["id", "case_id", "examiner", "arm", "ai_route", "decision", "reason", "seconds", "ai_mode",
            "ref_fast_track", "condition_group", "notice_lang", "ts", "demo", "audit_agree", "auditor"]
    w = csv.DictWriter(buf, fieldnames=cols)
    w.writeheader()
    for r in rows:
        a = aud.get(r["id"], {})
        w.writerow({**{k: r.get(k) for k in cols if k in r}, "audit_agree": a.get("agree"), "auditor": a.get("auditor")})
    return buf.getvalue().encode("utf-8")
