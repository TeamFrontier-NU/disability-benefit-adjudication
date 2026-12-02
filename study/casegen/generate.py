"""Generate cases with the Claude API, then blind-check their labels.

    export ANTHROPIC_API_KEY=...            # or `ant auth login`
    OUT=/mnt/project-files/05-expanded-cases
    python study/casegen/blueprint.py --out $OUT/blueprint.csv
    python study/casegen/generate.py pilot  --out $OUT --n 10      # direct calls, ~10 min
    python study/casegen/generate.py blind  --out $OUT              # blind decision on the pilot
    python study/casegen/generate.py run    --out $OUT              # rest of the set, Message Batches (50% price),
                                                                    # 50 cases per batch, stops before $38
    python study/casegen/generate.py collect --out $OUT             # resume waiting for a batch already sent
    python study/casegen/generate.py blind  --out $OUT --batch      # blind decision on all written cases
    python study/casegen/generate.py study  --out $OUT              # AI-only decision on study cases C1-C6
    python study/casegen/generate.py report --out $OUT              # index.csv
    python study/casegen/generate.py redo   --out $OUT              # regenerate cases whose checks failed

Raw replies are kept in $OUT/raw/<ID>.txt, so `process` can rebuild everything without new calls.
"""
from __future__ import annotations

import argparse
import os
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

# The $40 plan: Sonnet 5.5 writes the cases, Opus 5.5 (a different model) makes the blind decision.
GEN_MODEL, JUDGE_MODEL = "claude-sonnet-5-5", "claude-opus-5-5"
GEN_EFFORT, JUDGE_EFFORT = "medium", "high"
# $ per MTok, standard rates (cache_write is the 1-hour TTL rate, 2x input). Batches are half price.
PRICES = {"claude-sonnet-5-5": {"in": 2.0, "out": 10.0, "cache_read": 0.10, "cache_write": 4.0},
          "claude-opus-5-5": {"in": 4.0, "out": 20.0, "cache_read": 0.20, "cache_write": 8.0}}
GEN_MAX, BLIND_MAX = 64000, 16000
BUDGET = 38.0          # hard stop in USD, checked before every call or batch chunk
CHUNK = 50             # cases per batch
FIRST_GUESS = {"generate": 0.15, "blind": 0.06}  # $/case before anything has been measured (standard price)


def make_client() -> anthropic.Anthropic:
    """Key from ANTHROPIC_API_KEY or CASEGEN_API_KEY; always the public API, never a proxy set in ANTHROPIC_BASE_URL."""
    key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("CASEGEN_API_KEY")
    if not key:
        sys.exit("No API key: set ANTHROPIC_API_KEY or CASEGEN_API_KEY")
    return anthropic.Anthropic(api_key=key, base_url="https://api.anthropic.com")


def load_rows(out: Path) -> list[dict]:
    return list(csv.DictReader(open(out / "blueprint.csv", encoding="utf-8")))


def gen_params(row: dict, system: str) -> dict:
    return dict(model=GEN_MODEL, max_tokens=GEN_MAX, output_config={"effort": GEN_EFFORT},
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral", "ttl": "1h"}}],
                messages=[{"role": "user", "content": prompts.generation_user(
                    row, SCENARIOS[row["scenario"]]["text"], LISTED.get(row["condition_key"]))}])


def log_usage(out: Path, kind: str, cid: str, usage, batch: bool, model: str) -> None:
    price = PRICES[model]
    u = {k: getattr(usage, k, 0) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                 "cache_creation_input_tokens")}
    cost = (u["input_tokens"] * price["in"] + u["output_tokens"] * price["out"] + u["cache_read_input_tokens"]
            * price["cache_read"] + u["cache_creation_input_tokens"] * price["cache_write"]) / 1e6
    u.update(kind=kind, model=model, case_id=cid, batch=batch, usd=round(cost * (0.5 if batch else 1), 4), t=time.time())
    with open(out / "usage.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(u) + "\n")


def spent(out: Path) -> float:
    f = out / "usage.jsonl"
    return sum(json.loads(x)["usd"] for x in open(f)) if f.exists() else 0.0


def per_case(out: Path, kind: str, batch: bool) -> float:
    """Measured mean $/case for this kind (rescaled to batch or standard price), else a first guess."""
    f = out / "usage.jsonl"
    us = [json.loads(x) for x in open(f)] if f.exists() else []
    us = [u for u in us if u["kind"] == kind]
    std = [u["usd"] * (2 if u["batch"] else 1) for u in us]
    m = sum(std) / len(std) if std else FIRST_GUESS[kind]
    return m * 1.25 * (0.5 if batch else 1)  # 25% margin


def affordable(out: Path, kind: str, n: int, batch: bool) -> int:
    """How many of n cases fit under BUDGET; prints the reasoning."""
    left, each = BUDGET - spent(out), per_case(out, kind, batch)
    k = max(0, min(n, int(left // each)))
    print(f"budget: spent ${spent(out):.2f} of ${BUDGET:.2f}; ~${each:.3f}/case for {kind} -> {k} of {n} fit", flush=True)
    return k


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
    except (Exception, SystemExit) as e:  # noqa: BLE001  (form filler exits on unknown field keys)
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
    log_usage(out, "generate", row["case_id"], msg.usage, batch=False, model=GEN_MODEL)
    try:
        reply = text_of(msg)
    except pp.CaseError as e:
        return {"case_id": row["case_id"], "ok": False, "problems": [str(e)]}
    return handle(out, row, reply)


def run_direct(out: Path, rows: list[dict], workers: int = 4) -> None:
    rows = rows[:affordable(out, "generate", len(rows), batch=False)]
    client, system = make_client(), prompts.generation_system()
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
    client = make_client()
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
    client, rows = make_client(), {r["case_id"]: r for r in load_rows(out)}
    done_file = out / "batches_collected.txt"
    done = set(done_file.read_text().split()) if done_file.exists() else set()
    logged = set()  # results already logged by an earlier, interrupted collect: do not count or process twice
    if (out / "usage.jsonl").exists():
        logged = {(u["kind"], u["case_id"]) for u in map(json.loads, open(out / "usage.jsonl", encoding="utf-8")) if u.get("batch")}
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
            if (b["kind"], cid) in logged:
                continue
            log_usage(out, b["kind"], cid, msg.usage, batch=True, model=GEN_MODEL if b["kind"] == "generate" else JUDGE_MODEL)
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


def run_batches(out: Path, rows: list[dict], kind: str) -> None:
    """Submit CHUNK cases at a time, wait for each chunk, and stop when the next chunk would pass BUDGET."""
    for i in range(0, len(rows), CHUNK):
        chunk = rows[i:i + CHUNK]
        k = affordable(out, kind, len(chunk), batch=True)
        if k == 0:
            print(f"stopping: budget reached; {len(rows) - i} {kind} case(s) not sent")
            return
        submit(out, chunk[:k], kind)
        collect(out)
        if k < len(chunk):
            print(f"stopping: budget reached; {len(rows) - i - k} {kind} case(s) not sent")
            return


# ---------- blind label check ----------
def case_text(out: Path, cid: str) -> str:
    case = json.loads((out / "cases" / cid / "case.json").read_text(encoding="utf-8"))
    parts = []
    for f, i, t in pp.page_texts(out / "pdf" / cid, case):
        parts.append(f"=== {f}, page {i} ===\n{t.strip()}")
    return "\n\n".join(parts)


def blind_params(out: Path, row: dict) -> dict:
    return dict(model=JUDGE_MODEL, max_tokens=BLIND_MAX, output_config={"effort": JUDGE_EFFORT, "format": {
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
    rows = rows[:affordable(out, "blind", len(rows), batch=False)]
    client = make_client()

    def one(row):
        msg = client.messages.create(**blind_params(out, row))
        log_usage(out, "blind", row["case_id"], msg.usage, batch=False, model=JUDGE_MODEL)
        b = save_blind(out, row, text_of(msg))
        return row["case_id"], b["agrees"], b["confidence"]
    with cf.ThreadPoolExecutor(workers) as ex:
        for f in cf.as_completed([ex.submit(one, r) for r in rows]):
            try:
                cid, ok, conf = f.result()
                print(cid, "AGREES" if ok else "DISAGREES", f"(confidence {conf})", flush=True)
            except Exception as e:  # noqa: BLE001
                print("blind error:", type(e).__name__, e, flush=True)


def study_ai_only(out: Path) -> None:
    """AI-only arm on the participant-study cases C1-C6: same judge, same prompt, the study's own PDFs."""
    import tempfile
    mat, content = HERE.parent / "materials" / "cases", HERE.parent / "content" / "cases"
    keys = {r["case"]: r for r in csv.DictReader(open(HERE / "reference_answer_keys.csv", encoding="utf-8"))}
    client, res = make_client(), []
    if not affordable(out, "blind", 6, batch=False):
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "cases").mkdir(), (root / "pdf").mkdir()
        for cid in ["C1", "C2", "C3", "C4", "C5", "C6"]:
            (root / "cases" / cid).symlink_to(mat / cid)
            (root / "pdf" / cid).symlink_to(content / cid)
            msg = client.messages.create(**blind_params(root, {"case_id": cid}))
            log_usage(out, "blind", cid, msg.usage, batch=False, model=JUDGE_MODEL)
            b = json.loads(text_of(msg))
            b["case_id"], b["key"] = cid, keys[cid]["correct_answer"]
            b["agrees"] = b["fast_track"] == keys[cid]["correct_answer"].startswith("YES")
            res.append(b)
            print(cid, "AGREES" if b["agrees"] else "DISAGREES", flush=True)
    (out / "analysis").mkdir(exist_ok=True)
    (out / "analysis" / "study_cases_ai_only.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")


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
    global BUDGET
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["pilot", "run", "collect", "blind", "study", "report", "redo", "process"])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--ids", default="")
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--budget", type=float, default=BUDGET, help="hard stop in USD (default 38)")
    a = ap.parse_args()
    BUDGET = a.budget
    rows = load_rows(a.out)
    by_id = {r["case_id"]: r for r in rows}
    pick = [by_id[i] for i in a.ids.split(",")] if a.ids else None
    if a.cmd == "pilot":
        run_direct(a.out, pick or pilot_rows(rows, a.n))
    elif a.cmd == "run":
        # never resend a case that already has a reply, even when it is named in --ids
        todo = [r for r in (pick or rows) if not (a.out / "raw" / f"{r['case_id']}.txt").exists()]
        run_batches(a.out, todo, "generate")
    elif a.cmd == "study":
        study_ai_only(a.out)
    elif a.cmd == "collect":
        collect(a.out)
    elif a.cmd == "blind":
        todo = pick or [r for r in rows if (a.out / "cases" / r["case_id"] / "checks.json").exists()
                        and json.loads((a.out / "cases" / r["case_id"] / "checks.json").read_text())["ok"]
                        and not (a.out / "cases" / r["case_id"] / "blind_check.json").exists()]
        run_batches(a.out, todo, "blind") if a.batch else blind_direct(a.out, todo)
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
    if a.cmd in ("pilot", "run", "collect", "blind", "redo", "process"):
        report(a.out)


if __name__ == "__main__":
    main()
