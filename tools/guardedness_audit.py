#!/usr/bin/env python3
"""guardedness_audit.py — verify machine-guardedness registry and run poison suite."""
import argparse
import json
import os
import subprocess
import sys


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", default=".")
    a = p.parse_args()
    root = a.root
    path = os.path.join(root, "data", "machine-guardedness.json")
    reg = json.load(open(path, encoding="utf-8"))
    props = reg.get("properties") or []
    errors = []
    for prop in props:
        for guard in prop.get("guards") or []:
            if "#" not in guard:
                errors.append("%s: bad guard %r" % (prop.get("id"), guard))
                continue
            rel, name = guard.split("#", 1)
            fp = os.path.join(root, rel)
            if not os.path.isfile(fp):
                errors.append("%s: missing guard file %s" % (prop.get("id"), rel))
                continue
            body = open(fp, encoding="utf-8").read()
            if ("def " + name) not in body:
                errors.append("%s: guard function %s missing in %s" % (prop.get("id"), name, rel))
    if len(props) < 3:
        errors.append("expected >=3 guarded properties, got %d" % len(props))
    suite = subprocess.run([sys.executable, os.path.join(root, "tests", "poison_mem.py")],
                           cwd=root, capture_output=True, text=True)
    print(suite.stdout.strip())
    if suite.returncode != 0:
        errors.append("poison suite failed")
    if errors:
        for e in errors:
            print("AUDIT-FAIL", e)
        return 1
    print("GUARDEDNESS AUDIT PASS properties=%d guards=%d" % (
        len(props), sum(len(p.get("guards") or []) for p in props)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())