#!/usr/bin/env python3
"""bytes_check.py — byte-level verifier for text files, source anchors, and tombstones."""
import argparse
import os
import sys
from memlib import (load_rows, sha_text, source_anchor_ok, tombstone_ok)

TEXT_EXT = (".py", ".md", ".json", ".jsonl", ".txt", ".gitattributes", ".gitignore")
SKIP_DIRS = {".git", "__pycache__"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    a = p.parse_args()
    root = a.root
    errors, nfiles = [], 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            if not (fn.endswith(TEXT_EXT) or fn in (".gitattributes", ".gitignore")):
                continue
            path = os.path.join(dirpath, fn)
            b = open(path, "rb").read()
            nfiles += 1
            if b"\r" in b:
                errors.append("%s: CR byte found" % os.path.relpath(path, root))
            try:
                b.decode("utf-8")
            except UnicodeDecodeError:
                errors.append("%s: not utf-8" % os.path.relpath(path, root))
    rows = load_rows(root)
    for r in rows:
        rid = r.get("row_id", "?")
        if r.get("schema") != "memory-row/v1":
            errors.append("%s: bad schema" % rid)
        ok, msg = source_anchor_ok(root, r)
        if not ok:
            errors.append("%s: %s" % (rid, msg))
        if r.get("status") == "TOMBSTONE":
            if not tombstone_ok(r):
                errors.append("%s: bad tombstone proof or content not sealed" % rid)
        else:
            c = r.get("content")
            if c is None or sha_text(c) != r.get("content_sha256"):
                errors.append("%s: content_sha256 mismatch" % rid)
    if errors:
        for e in errors:
            print("BYTE-FAIL", e)
        print("BYTES FAIL files=%d rows=%d errors=%d" % (nfiles, len(rows), len(errors)))
        return 1
    print("BYTES OK files=%d rows=%d" % (nfiles, len(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())