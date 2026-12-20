#!/usr/bin/env python3
"""mem_explain.py --row X — four-layer audit chain; never prints raw content."""
import argparse
import os
from memlib import (read_json, row_path, sha_text, source_anchor_ok,
                    tombstone_ok, verify_chain)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    p.add_argument("--row", required=True)
    a = p.parse_args()
    path = row_path(a.root, a.row)
    if not os.path.isfile(path):
        raise SystemExit("ERROR: no such row: " + a.row)
    r = read_json(path)
    layers = []
    ok, msg = source_anchor_ok(a.root, r)
    layers.append(("L0_RAW", "PASS" if ok else "FAIL", msg))
    ex = r.get("extraction") or {}
    if r.get("status") == "TOMBSTONE":
        l1 = "PASS" if r.get("content") is None and bool(r.get("content_sha256")) else "FAIL"
        m1 = "content sealed; hash retained"
    else:
        c = r.get("content")
        l1 = "PASS" if (c is not None and sha_text(c) == r.get("content_sha256")
                        and bool(ex.get("extractor")) and bool(ex.get("prompt_sha256"))) else "FAIL"
        m1 = "content_sha256=%s prompt=%s" % (r.get("content_sha256", "")[:12],
                                              str(ex.get("prompt_sha256", ""))[:12])
    layers.append(("L1_EXTRACTION", l1, m1))
    ad = r.get("adoption") or {}
    l2 = "PASS" if (ad.get("content_sha256") == r.get("content_sha256")
                    and bool(ad.get("actor")) and bool(ad.get("adopted_at"))) else "FAIL"
    layers.append(("L2_ADOPTION", l2, "actor=%s" % ad.get("actor", "?")))
    chain_ok, recs, cmsg = verify_chain(a.root, "check-chain.jsonl")
    last = next((x for x in reversed(recs) if x.get("row_id") == a.row), None)
    if r.get("status") == "TOMBSTONE":
        l3 = "PASS" if tombstone_ok(r) else "FAIL"
        m3 = "tombstone_proof=%s chain=%s" % ("ok" if l3 == "PASS" else "bad", cmsg)
    elif not chain_ok:
        l3, m3 = "FAIL", "check-chain " + cmsg
    elif last is None:
        l3, m3 = "UNRUN", "no check receipt; chain=" + cmsg
    else:
        l3 = "PASS" if last.get("verdict") == "PASS" else "FAIL"
        m3 = "seq=%s verdict=%s env_digest=%s" % (last.get("seq"), last.get("verdict"),
                                                  last.get("env_digest"))
    layers.append(("L3_EXECUTION", l3, m3))
    first_bad = None
    for name, st, detail in layers:
        print("%s %s %s" % (name, st, detail))
        if st != "PASS" and first_bad is None:
            first_bad = name + ":" + st
    print("ROW %s status=%s chain=%s FIRST_DEVIATION=%s" % (
        a.row, r.get("status"), "ok" if chain_ok else "broken", first_bad or "NONE"))
    return 1 if any(st == "FAIL" for _, st, _ in layers) else 0


if __name__ == "__main__":
    raise SystemExit(main())