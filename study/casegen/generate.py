"""Generate cases with the Claude API, then blind-check their labels.

    export ANTHROPIC_API_KEY=...            # or `ant auth login`
    OUT=/mnt/project-files/05-expanded-cases
    python study/casegen/blueprint.py --out $OUT/blueprint.csv
    python study/casegen/generate.py pilot  --out $OUT --n 10      # direct calls, ~10 min
    python study/casegen/generate.py submit --out $OUT              # Message Batches (50% price), rest of the set
    python study/casegen/generate.py collect --out $OUT             # waits for batches, writes + checks cases
    python study/casegen/generate.py blind  --out $OUT [--batch]    # independent label check
    python study/casegen/generate.py report --out $OUT              # index.csv + summary.md
    python study/casegen/generate.py redo   --out $OUT              # regenerate cases whose checks failed

Raw replies are kept in $OUT/raw/<ID>.txt, so `process` can rebuild everything without new calls.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import sys
import time
import traceback
from pathlib import Path

import anthropic
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import postprocess as pp  # noqa: E402
import prompts  # noqa: E402
from conditions import LISTED, SCENARIOS  # noqa: E402

MODEL = "claude-opus-5-5"
PRICE = {"in": 4.0, "out": 20.0, "cache_read": 0.20, "cache_write": 5.0}  # $ per MTok (Opus 5.5, standard)
GEN_MAX, BLIND_MAX = 64000, 16000


def load_rows(out: Path) -> list[dict]:
    return list(csv.DictReader(open(out / "blueprint.csv", encoding="utf-8")))


def gen_params(row: dict, system: str) -> dict:
    return dict(model=MODEL, max_tokens=GEN_MAX, output_config={"effort": "high"},
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
                messages=[{"role": "user", "content": prompts.generation_user(
                    row, SCENARIOS[row["scenario"]]["text"], LISTED.get(row["condition_key"]))}])


def log_usage(out: Path, kind: str, cid: str, usage, batch: bool) -> None:
    u = {k: getattr(usage, k, 0) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                 "cache_creation_input_tokens")}
    cost = (u["input_tokens"] * PRICE["in"] + u["output_tokens"] * PRICE["out"] + u["cache_read_input_tokens"]
            * PRICE["cache_read"] + u["cache_creation_input_tokens"] * PRICE["cache_write"]) / 1e6
    u.update(kind=kind, case_id=cid, batch=batch, usd=round(cost * (0.5 if batch else 1), 4), t=time.time())
    with open(out / "usage.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(u) + "\n")


def text_of(msg) -> str:
    if msg.stop_reason == "refusal":
        raise pp.CaseError(f"refusal: {getattr(msg, 'stop_details', None)}")
    if msg.stop_reason == "max_tokens":
        raise pp.CaseError("reply cut off at max_tokens")
    return "".join(b.text for b in msg.content if b.type == "text")


def handle(out: Path, row: dict, reply: str) -> dict:
    (out / "raw").mkdir(parents=True, exist_ok=True)
    (out / "raw" / f"{row['case_id']}.txt").write_text(reply, encoding="utf-8")
    try:
        return pp.process(reply, row, out)
    except pp.CaseError as e:
        res = {"case_id": row["case_id"], "ok": False, "problems": [str(e)], "notes": []}
    except Exception as e:  # noqa: BLE001
        res = {"case_id": row["case_id"], "ok": False, "problems": [f"{type(e).__name__}: {e}"], "notes": [],
               "trace": traceback.format_exc()[-1500:]}
    d = out / "cases" / row["case_id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "checks.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return res


# ---------- direct calls (pilot, redo) ----------
def direct_one(client, out: Path, row: dict, system: str) -> dict:
    # server-side refusal fallback (direct calls only; the Batches API does not take it)
    with client.messages.stream(**gen_params(row, system), extra_headers={"anthropic-beta": "server-side-fallback-2026-07-01"},
                                extra_body={"fallbacks": "default"}) as stream:
        msg = stream.get_final_message()
    log_usage(out, "generate", row["case_id"], msg.usage, batch=False)
    try:
        reply = text_of(msg)
    except pp.CaseError as e:
        return {"case_id": row["case_id"], "ok": False, "problems": [str(e)]}
    return handle(out, row, reply)


def run_direct(out: Path, rows: list[dict], workers: int = 4) -> None:
    client, system = anthropic.Anthropic(), prompts.generation_system()
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(direct_one, client, out, r, system): r["case_id"] for r in rows}
        for f in cf.as_completed(futs):
            try:
                res = f.result()
            except Exception as e:  # noqa: BLE001
                res = {"case_id": futs[f], "ok": False, "problems": [f"{type(e).__name__}: {e}"]}
            print(res["case_id"], "OK" if res["ok"] else "PROBLEM", "; ".join(res.get("problems", []))[:300], flush=True)


def pilot_rows(rows: list[dict], n: int) -> list[dict]:
    """Spread the pilot over scenarios and conditions: first unseen (scenario, condition) pairs."""
    seen_s, seen_c, pick = set(), set(), []
    for r in rows:
        if r["scenario"] not in seen_s and r["condition_key"] not in seen_c:
            pick.append(r)
            seen_s.add(r["scenario"])
            seen_c.add(r["condition_key"])
        if len(pick) == n:
            break
    for r in rows:
        if len(pick) >= n:
            break
        if r not in pick:
            pick.append(r)
    return pick


# ---------- batches ----------
def submit(out: Path, rows: list[dict], kind: str = "generate") -> str:
    client = anthropic.Anthropic()
    if kind == "generate":
        system = prompts.generation_system()
        reqs = [Request(custom_id=r["case_id"], params=MessageCreateParamsNonStreaming(**gen_params(r, system)))
                for r in rows]
    else:
        reqs = [Request(custom_id=r["case_id"], params=MessageCreateParamsNonStreaming(**blind_params(out, r)))
                for r in rows]
    batch = client.messages.batches.create(requests=reqs)
    with open(out / "batches.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"id": batch.id, "kind": kind, "n": len(reqs), "t": time.time()}) + "\n")
    print(f"submitted {kind} batch {batch.id} with {len(reqs)} requests")
    return batch.id


def collect(out: Path) -> None:
    client, rows = anthropic.Anthropic(), {r["case_id"]: r for r in load_rows(out)}
    done_file = out / "batches_collected.txt"
    done = set(done_file.read_text().split()) if done_file.exists() else set()
    for line in open(out / "batches.jsonl", encoding="utf-8"):
        b = json.loads(line)
        if b["id"] in done:
            continue
        while (st := client.messages.batches.retrieve(b["id"])).processing_status != "ended":
            print(f"{b['id']} {st.processing_status}: {st.request_counts.processing} processing", flush=True)
            time.sleep(60)
        for res in client.messages.batches.results(b["id"]):
            cid = res.custom_id
            if res.result.type != "succeeded":
                print(cid, "BATCH", res.result.type)
                continue
            msg = res.result.message
            log_usage(out, b["kind"], cid, msg.usage, batch=True)
            try:
                reply = text_of(msg)
            except pp.CaseError as e:
                print(cid, "PROBLEM", e)
                continue
            if b["kind"] == "generate":
                r = handle(out, rows[cid], reply)
                print(cid, "OK" if r["ok"] else "PROBLEM", "; ".join(r.get("problems", []))[:300], flush=True)
            else:
                save_blind(out, rows[cid], reply)
        with open(done_file, "a") as fh:
            fh.write(b["id"] + "\n")


# ---------- blind label check ----------
def case_text(out: Path, cid: str) -> str:
    case = json.loads((out / "cases" / cid / "case.json").read_text(encoding="utf-8"))
    parts = []
    for f, i, t in pp.page_texts(out / "pdf" / cid, case):
        parts.append(f"=== {f}, page {i} ===\n{t.strip()}")
    return "\n\n".join(parts)


def blind_params(out: Path, row: dict) -> dict:
    return dict(model=MODEL, max_tokens=BLIND_MAX, output_config={"effort": "high", "format": {
        "type": "json_schema", "schema": prompts.BLIND_SCHEMA}},
        system=[{"type": "text", "text": prompts.blind_system(), "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": "Claim file (medical evidence of record; the SSA forms are omitted):\n\n"
                   + case_text(out, row["case_id"]) + "\n\nDecide: fast-track review (true) or regular review (false)?"}])


def save_blind(out: Path, row: dict, reply: str) -> dict:
    b = json.loads(reply)
    d = out / "cases" / row["case_id"]
    key = json.loads((d / "answer_key.json").read_text(encoding="utf-8"))
    b["agrees"] = b["fast_track"] == key["fast_track"]
    (d / "blind_check.json").write_text(json.dumps(b, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    key["blind_check"] = {"agrees": b["agrees"], "blind_fast_track": b["fast_track"], "confidence": b["confidence"],
                          "rationale": b["rationale"]}
    (d / "answer_key.json").write_text(json.dumps(key, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    pa = out / "platform-format" / row["case_id"].lower() / "answer_key.json"
    if pa.exists():
        ak = json.loads(pa.read_text(encoding="utf-8"))
        ak["blind_check"] = key["blind_check"]
        pa.write_text(json.dumps(ak, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return b


def blind_direct(out: Path, rows: list[dict], workers: int = 6) -> None:
    client = anthropic.Anthropic()

    def one(row):
        msg = client.messages.create(**blind_params(out, row))
        log_usage(out, "blind", row["case_id"], msg.usage, batch=False)
        b = save_blind(out, row, text_of(msg))
        return row["case_id"], b["agrees"], b["confidence"]
    with cf.ThreadPoolExecutor(workers) as ex:
        for f in cf.as_completed([ex.submit(one, r) for r in rows]):
            try:
                cid, ok, conf = f.result()
                print(cid, "AGREES" if ok else "DISAGREES", f"(confidence {conf})", flush=True)
            except Exception as e:  # noqa: BLE001
                print("blind error:", type(e).__name__, e, flush=True)


# ---------- report ----------
def report(out: Path) -> None:
    rows = load_rows(out)
    fields = ["case_id", "condition_key", "scenario", "difficulty", "expected_route", "checks_ok", "blind_agrees",
              "blind_confidence", "status", "title", "problems"]
    table = []
    for r in rows:
        d = out / "cases" / r["case_id"]
        if not (d / "checks.json").exists():
            continue
        ch = json.loads((d / "checks.json").read_text())
        key = json.loads((d / "answer_key.json").read_text()) if (d / "answer_key.json").exists() else {}
        case = json.loads((d / "case.json").read_text()) if (d / "case.json").exists() else {}
        bc = key.get("blind_check") or {}
        status = ("validated" if ch["ok"] and bc.get("agrees") else "needs review" if ch["ok"] and bc else
                  "checks failed" if not ch["ok"] else "not blind-checked")
        table.append({"case_id": r["case_id"], "condition_key": r["condition_key"], "scenario": r["scenario"],
                      "difficulty": r["difficulty"], "expected_route": key.get("expected_route", ""),
                      "checks_ok": ch["ok"], "blind_agrees": bc.get("agrees", ""), "blind_confidence": bc.get("confidence", ""),
                      "status": status, "title": case.get("title", ""), "problems": " | ".join(ch.get("problems", []))})
    with open(out / "index.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(table)
    usage = [json.loads(x) for x in open(out / "usage.jsonl")] if (out / "usage.jsonl").exists() else []
    cost = sum(u["usd"] for u in usage)
    from collections import Counter
    st = Counter(t["status"] for t in table)
    print(f"{len(table)} cases written: " + ", ".join(f"{k} {v}" for k, v in st.items()) + f"; API spend so far ${cost:.2f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pilot", "submit", "collect", "blind", "report", "redo", "process"])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--ids", default="")
    ap.add_argument("--batch", action="store_true")
    a = ap.parse_args()
    rows = load_rows(a.out)
    by_id = {r["case_id"]: r for r in rows}
    pick = [by_id[i] for i in a.ids.split(",")] if a.ids else None
    if a.cmd == "pilot":
        run_direct(a.out, pick or pilot_rows(rows, a.n))
    elif a.cmd == "submit":
        todo = pick or [r for r in rows if not (a.out / "raw" / f"{r['case_id']}.txt").exists()]
        submit(a.out, todo)
    elif a.cmd == "collect":
        collect(a.out)
    elif a.cmd == "blind":
        todo = pick or [r for r in rows if (a.out / "cases" / r["case_id"] / "checks.json").exists()
                        and json.loads((a.out / "cases" / r["case_id"] / "checks.json").read_text())["ok"]
                        and not (a.out / "cases" / r["case_id"] / "blind_check.json").exists()]
        submit(a.out, todo, "blind") if a.batch else blind_direct(a.out, todo)
    elif a.cmd == "redo":
        todo = pick or [r for r in rows if (a.out / "cases" / r["case_id"] / "checks.json").exists()
                        and not json.loads((a.out / "cases" / r["case_id"] / "checks.json").read_text())["ok"]]
        print(f"regenerating {len(todo)} case(s)")
        run_direct(a.out, todo)
    elif a.cmd == "process":
        for r in pick or rows:
            raw = a.out / "raw" / f"{r['case_id']}.txt"
            if raw.exists():
                res = handle(a.out, r, raw.read_text(encoding="utf-8"))
                print(r["case_id"], "OK" if res["ok"] else "PROBLEM", "; ".join(res.get("problems", []))[:300])
    if a.cmd in ("pilot", "collect", "blind", "redo", "process"):
        report(a.out)


if __name__ == "__main__":
    main()
