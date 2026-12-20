#!/usr/bin/env python3
"""mem_query.py — read path: scope-gated content; inactive/tombstone rows return refs only."""
import argparse
from memlib import load_rows


def emit(row):
    if row.get("status") == "ACTIVE" and row.get("content") is not None:
        print(row["content"])
        return
    if row.get("status") == "TOMBSTONE":
        t = row.get("tombstone") or {}
        print("TOMBSTONE %s content_sha256=%s deletion_proof_sha256=%s (content deleted)" % (
            row["row_id"], t.get("content_sha256"), t.get("deletion_proof_sha256")))
        return
    print("INACTIVE %s status=%s content_sha256=%s reward=%s (content withheld)" % (
        row["row_id"], row.get("status"), row.get("content_sha256"),
        row.get("invalidation_reward")))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--id", default=None)
    p.add_argument("--scope", required=True)
    p.add_argument("--topic", default=None)
    a = p.parse_args()
    rows = load_rows(a.root)
    if not rows:
        print("No evidence entries")
        return 0
    if a.id:
        row = next((r for r in rows if r.get("row_id") == a.id), None)
        if row is None:
            print("No evidence entries")
            return 0
        if row.get("scope") != a.scope:
            print("not applicable: scope boundary; row_scope=%s query_scope=%s" % (
                row.get("scope"), a.scope))
            return 0
        emit(row)
        return 0
    in_scope = [r for r in rows if r.get("scope") == a.scope
                and (a.topic is None or r.get("topic") == a.topic)]
    active = [r for r in in_scope if r.get("status") == "ACTIVE" and r.get("content") is not None]
    if active:
        emit(max(active, key=lambda r: int(r.get("version", 0))))
        return 0
    if in_scope:
        emit(max(in_scope, key=lambda r: int(r.get("version", 0))))
        return 0
    outside = sorted({r.get("scope") for r in rows
                      if a.topic is not None and r.get("topic") == a.topic and r.get("scope") != a.scope})
    if outside:
        print("not applicable: scope boundary; topic exists only outside query scope (%s)" % (
            ", ".join(str(x) for x in outside)))
    else:
        print("No evidence entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())