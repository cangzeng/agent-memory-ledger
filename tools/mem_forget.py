#!/usr/bin/env python3
"""mem_forget.py --row X --reason ... --evidence ... — four-step retirement to TOMBSTONE."""
import argparse
import os
from memlib import (append_chain, append_history, now_iso, read_json, row_path,
                    tombstone_proof, write_json)

ORDER = ["ACTIVE", "SUSPECT", "DEGRADED", "INVALIDATED", "TOMBSTONE"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--row", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--evidence", required=True)
    p.add_argument("--approver", default="registrar")
    p.add_argument("--actor", default=None)
    p.add_argument("--evidence-actor", default=None)
    p.add_argument("--now", default=None)
    a = p.parse_args()
    path = row_path(a.root, a.row)
    if not os.path.isfile(path):
        raise SystemExit("ERROR: no such row: " + a.row)
    r = read_json(path)
    if r.get("status") == "TOMBSTONE":
        print("ALREADY_TOMBSTONE %s proof=%s" % (
            a.row, (r.get("tombstone") or {}).get("deletion_proof_sha256")))
        return 0
    if r.get("status") not in ORDER:
        raise SystemExit("ERROR: unknown status: " + str(r.get("status")))
    ts = now_iso(a.now)
    actor = a.actor or a.approver
    reward = a.evidence_actor or actor
    if r.get("content") is not None:
        cs = r.get("content_sha256")
    else:
        cs = (r.get("tombstone") or {}).get("content_sha256") or r.get("content_sha256")
    targets = ORDER[ORDER.index(r["status"]) + 1:]
    for target in targets:
        if target == "TOMBSTONE":
            t = {"deleted_at": ts, "approver": a.approver, "content_sha256": cs,
                 "reason": a.reason, "evidence": a.evidence}
            r["tombstone"] = t
            t["deletion_proof_sha256"] = tombstone_proof(r)
            r["content"] = None
            r["status"] = "TOMBSTONE"
            if not r.get("invalidation_reward"):
                r["invalidation_reward"] = reward
            append_history(r, ts, actor, "tombstone:manual", a.evidence)
            append_chain(a.root, "transition-chain.jsonl", {
                "ts": ts, "row_id": a.row, "transition": "TOMBSTONE", "actor": actor,
                "evidence_link": a.evidence, "reward": reward,
                "deletion_proof_sha256": t["deletion_proof_sha256"]})
        else:
            r["status"] = target
            if not r.get("invalidation_reward"):
                r["invalidation_reward"] = reward
            append_history(r, ts, actor, target.lower() + ":manual", a.evidence)
            append_chain(a.root, "transition-chain.jsonl", {
                "ts": ts, "row_id": a.row, "transition": target, "actor": actor,
                "evidence_link": a.evidence, "reward": reward})
        write_json(path, r)
    print("FORGOTTEN %s status=TOMBSTONE content_sha256=%s proof=%s reward=%s" % (
        a.row, cs, r["tombstone"]["deletion_proof_sha256"], r.get("invalidation_reward")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())