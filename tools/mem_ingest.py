#!/usr/bin/env python3
"""mem_ingest.py — write one memory-row/v1 with frozen source bytes and supersession."""
import argparse
import os
import sys
from memlib import (append_chain, append_history, load_rows, now_iso, read_json,
                    row_path, sha_bytes, sha_text, write_json)

RULES = ("superseded", "expired", "manual", "falsified")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--id", required=True)
    p.add_argument("--scope", required=True)
    p.add_argument("--topic", required=True)
    p.add_argument("--version", type=int, default=1)
    p.add_argument("--content-file", required=True)
    p.add_argument("--source-file", required=True)
    p.add_argument("--span-start", type=int, default=0)
    p.add_argument("--span-end", type=int, default=None)
    p.add_argument("--extractor", default="model:unknown@0")
    p.add_argument("--prompt-sha256", default=sha_text("no-prompt"))
    p.add_argument("--valid-until", default="")
    p.add_argument("--invalidation-rule", choices=RULES, default="superseded")
    p.add_argument("--check-command", default="python tools/bytes_check.py --root .")
    p.add_argument("--actor", default="registrar")
    p.add_argument("--evidence-actor", default=None)
    p.add_argument("--now", default=None)
    a = p.parse_args()

    root, rid = a.root, a.id
    if not a.scope.strip() or not a.topic.strip():
        sys.exit("ERROR: scope and topic must be non-empty")
    dst = row_path(root, rid)
    if os.path.exists(dst):
        sys.exit("ERROR: row already exists: " + rid)
    sb = open(a.source_file, "rb").read()
    end = len(sb) if a.span_end is None else a.span_end
    if not (0 <= a.span_start <= end <= len(sb)):
        sys.exit("ERROR: byte offsets out of range")
    try:
        span = sb[a.span_start:end].decode("utf-8")
    except UnicodeDecodeError:
        sys.exit("ERROR: source span is not utf-8")
    content = open(a.content_file, encoding="utf-8").read()
    if content == "":
        sys.exit("ERROR: content is empty")
    cs = sha_text(content)
    ts = now_iso(a.now)
    old = [r for r in load_rows(root)
           if r.get("scope") == a.scope and r.get("topic") == a.topic]
    for r in old:
        if r.get("status") != "TOMBSTONE" and int(r.get("version", 0)) >= a.version:
            sys.exit("ERROR: stale version %s against %s (%s)" % (a.version, r["row_id"], r.get("version")))
    rel = "sources/%s/%s" % (rid, os.path.basename(a.source_file) or "source.bin")
    absrc = os.path.join(root, rel)
    os.makedirs(os.path.dirname(absrc), exist_ok=True)
    open(absrc, "wb").write(sb)
    row = {
        "schema": "memory-row/v1", "row_id": rid, "topic": a.topic, "version": a.version,
        "content": content, "content_sha256": cs, "scope": a.scope,
        "origin": {"source_doc": rel, "verbatim_span": span,
                   "byte_offsets": [a.span_start, end], "retrieved_at": ts,
                   "source_sha256": sha_bytes(sb)},
        "extraction": {"extractor": a.extractor, "prompt_sha256": a.prompt_sha256, "extracted_at": ts},
        "adoption": {"actor": a.actor, "adopted_at": ts, "content_sha256": cs},
        "validity": {"born_at": ts, "valid_until": a.valid_until or None,
                     "invalidation_rule": a.invalidation_rule, "check_command": a.check_command},
        "status": "ACTIVE", "invalidation_reward": None, "history": [], "tombstone": None,
    }
    append_history(row, ts, a.actor, "ingested", "%s@sha256:%s" % (rel, sha_bytes(sb)))
    write_json(dst, row)

    reward_actor = a.evidence_actor or a.actor
    superseded = 0
    for r in old:
        if r.get("status") not in ("ACTIVE", "SUSPECT", "DEGRADED") or int(r.get("version", 0)) >= a.version:
            continue
        ev = "row://%s/version:%s" % (rid, a.version)
        if r["status"] not in ("INVALIDATED", "TOMBSTONE"):
            if r["status"] != "SUSPECT":
                r["status"] = "SUSPECT"
                append_history(r, ts, reward_actor, "suspect:superseded-by:%s" % rid, ev)
                append_chain(root, "transition-chain.jsonl", {
                    "ts": ts, "row_id": r["row_id"], "transition": "SUSPECT",
                    "actor": reward_actor, "evidence_link": ev, "reward": reward_actor})
                write_json(row_path(root, r["row_id"]), r)
            r["status"] = "INVALIDATED"
            append_history(r, ts, reward_actor, "invalidated:superseded-by:%s" % rid, ev)
            append_chain(root, "transition-chain.jsonl", {
                "ts": ts, "row_id": r["row_id"], "transition": "INVALIDATED",
                "actor": reward_actor, "evidence_link": ev, "reward": reward_actor})
            r["invalidation_reward"] = reward_actor
            write_json(row_path(root, r["row_id"]), r)
            superseded += 1
    print("INGESTED %s content_sha256=%s superseded=%d" % (rid, cs, superseded))


if __name__ == "__main__":
    main()