#!/usr/bin/env python3
"""mem_check.py — per-row validity recomputation; CI gate with env_digest receipts."""
import argparse
import os
import subprocess
from datetime import datetime, timezone
from memlib import (append_chain, append_history, env_digest, load_rows, now_iso,
                    row_path, sha_text, source_anchor_ok, tombstone_ok, write_json)


def parse_ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def check_row(root, row, now_dt):
    d = {}
    if row.get("status") == "TOMBSTONE":
        d["content_sealed"] = row.get("content") is None and bool(row.get("content_sha256"))
        d["source"] = source_anchor_ok(root, row)[0]
        d["tombstone_proof"] = tombstone_ok(row)
        return all(d.values()), d
    c = row.get("content")
    d["content"] = c is not None and sha_text(c) == row.get("content_sha256")
    d["source"] = source_anchor_ok(root, row)[0]
    vu = (row.get("validity") or {}).get("valid_until")
    vt = parse_ts(vu)
    d["time"] = True if not vu else (vt is not None and now_dt <= vt)
    cmd = (row.get("validity") or {}).get("check_command") or ""
    if cmd.strip() in ("", "不涉及", "none"):
        d["command"] = True
    else:
        try:
            p = subprocess.run(cmd, shell=True, cwd=root, capture_output=True, timeout=60)
            d["command"] = p.returncode == 0
        except Exception:
            d["command"] = False
    return all(d.values()), d


def demote(root, row, ts, actor, reason):
    ev = "check:%s" % reason
    if row["status"] == "ACTIVE":
        row["status"] = "SUSPECT"
        append_history(row, ts, actor, "suspect:check-failed", ev)
        append_chain(root, "transition-chain.jsonl",
                     {"ts": ts, "row_id": row["row_id"], "transition": "SUSPECT",
                      "actor": actor, "evidence_link": ev, "reward": actor})
    if row["status"] in ("ACTIVE", "SUSPECT"):
        row["status"] = "DEGRADED"
        append_history(row, ts, actor, "degraded:check-failed", ev)
        append_chain(root, "transition-chain.jsonl",
                     {"ts": ts, "row_id": row["row_id"], "transition": "DEGRADED",
                      "actor": actor, "evidence_link": ev, "reward": actor})
    if not row.get("invalidation_reward"):
        row["invalidation_reward"] = actor
    write_json(row_path(root, row["row_id"]), row)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--now", default=None)
    p.add_argument("--actor", default="checker")
    p.add_argument("--apply", action="store_true")
    a = p.parse_args()
    ts = now_iso(a.now)
    now_dt = parse_ts(ts)
    ed = env_digest()
    rows = load_rows(a.root)
    passed = failed = 0
    for row in rows:
        ok, d = check_row(a.root, row, now_dt)
        verdict = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        else:
            failed += 1
            if a.apply and row.get("status") in ("ACTIVE", "SUSPECT"):
                demote(a.root, row, ts, a.actor, ",".join(k for k, v in d.items() if not v))
        append_chain(a.root, "check-chain.jsonl", {
            "ts": ts, "row_id": row["row_id"], "env_digest": ed,
            "verdict": verdict, "checks": d, "reward_actor": a.actor if not ok else None})
        print("ROW %s %s %s" % (row["row_id"], row.get("status"), verdict), d)
    print("CHECK rows=%d pass=%d fail=%d env_digest=%s" % (len(rows), passed, failed, ed))
    if len(rows) < 10:
        print("RATE UNMEASURED events=%d (<10)" % len(rows))
    else:
        print("CHECK_RATE=%.2f%%" % (100.0 * passed / len(rows)))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())