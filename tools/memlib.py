"""Shared helpers for agent-memory-ledger. Stdlib only, deterministic JSON bytes."""
import hashlib
import json
import os
import platform
import sys
from datetime import datetime, timezone

ZERO = "0" * 64


def now_iso(fixed=None):
    if fixed:
        return fixed
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_text(s):
    return sha_bytes(s.encode("utf-8"))


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


def load_rows(root):
    d = os.path.join(root, "rows")
    if not os.path.isdir(d):
        return []
    return [read_json(os.path.join(d, n)) for n in sorted(os.listdir(d)) if n.endswith(".json")]


def row_path(root, rid):
    return os.path.join(root, "rows", rid + ".json")


def append_history(row, ts, actor, transition, evidence_link):
    row.setdefault("history", []).append({
        "ts": ts, "actor": actor, "transition": transition, "evidence_link": evidence_link,
    })


def append_chain(root, name, record):
    path = os.path.join(root, "data", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    prev, seq = ZERO, 1
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            lines = [ln for ln in f if ln.strip()]
        if lines:
            last = json.loads(lines[-1])
            prev, seq = last["entry_hash"], last["seq"] + 1
    rec = dict(record)
    rec["seq"], rec["prev_hash"] = seq, prev
    rec["entry_hash"] = sha_bytes(canonical(rec))
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    return rec


def verify_chain(root, name):
    path = os.path.join(root, "data", name)
    if not os.path.isfile(path):
        return True, [], "missing"
    prev, out = ZERO, []
    with open(path, encoding="utf-8") as f:
        for i, ln in enumerate(f, 1):
            if not ln.strip():
                continue
            rec = json.loads(ln)
            got = rec.pop("entry_hash", None)
            if rec.get("prev_hash") != prev or sha_bytes(canonical(rec)) != got:
                return False, out, "broken at seq %s" % rec.get("seq")
            prev = got
            out.append(json.loads(ln))
    return True, out, "ok"


def env_digest():
    raw = "%s|%s|%s" % (sys.version.split()[0], platform.system(), platform.machine())
    return sha_text(raw)[:16]


def source_anchor_ok(root, row):
    o = row.get("origin") or {}
    rel = o.get("source_doc") or ""
    p = os.path.join(root, rel)
    if not rel or not os.path.isfile(p):
        return False, "source_doc missing"
    b = open(p, "rb").read()
    if sha_bytes(b) != o.get("source_sha256"):
        return False, "source_sha256 mismatch"
    offs = o.get("byte_offsets") or []
    if len(offs) != 2 or not all(isinstance(x, int) for x in offs):
        return False, "bad byte_offsets"
    a, c = offs
    if not (0 <= a <= c <= len(b)):
        return False, "byte_offsets out of range"
    try:
        span = b[a:c].decode("utf-8")
    except UnicodeDecodeError:
        return False, "span is not utf-8"
    if span != o.get("verbatim_span"):
        return False, "verbatim_span != source bytes at offsets"
    return True, "ok"


def tombstone_proof(row):
    t = row.get("tombstone") or {}
    payload = {
        "row_id": row.get("row_id"),
        "content_sha256": t.get("content_sha256"),
        "deleted_at": t.get("deleted_at"),
        "approver": t.get("approver"),
        "reason": t.get("reason"),
        "evidence": t.get("evidence"),
    }
    return sha_bytes(canonical(payload))


def tombstone_ok(row):
    t = row.get("tombstone") or {}
    return bool(t) and row.get("content") is None and t.get("deletion_proof_sha256") == tombstone_proof(row)