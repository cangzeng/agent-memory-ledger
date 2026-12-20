#!/usr/bin/env python3
"""Adversarial poison suite for agent-memory-ledger (stdlib only, isolated temp roots)."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(REPO, "tools")
SCOPE = "customer:ACME/policy"
OTHER = "customer:OTHER/policy"


def run_tool(name, *args):
    return subprocess.run([sys.executable, os.path.join(TOOLS, name), *args],
                          cwd=REPO, capture_output=True, text=True)


def must(cond, msg):
    if not cond:
        raise AssertionError(msg)


def write_bytes(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.encode("utf-8"))


def ingest(root, rid, version, content, topic="policy", scope=SCOPE,
           actor="agent:writer", evidence_actor=None):
    src = os.path.join(root, "_src_%s.txt" % rid)
    pre = b"PREAMBLE\n"
    write_bytes(src, "PREAMBLE\n" + content + "\nPOST")
    cfile = os.path.join(root, "_content_%s.txt" % rid)
    write_bytes(cfile, content)
    args = ["--root", root, "--id", rid, "--scope", scope, "--topic", topic,
            "--version", str(version), "--content-file", cfile, "--source-file", src,
            "--span-start", str(len(pre)),
            "--span-end", str(len(pre) + len(content.encode("utf-8"))),
            "--extractor", "model:test@v1", "--prompt-sha256", "a" * 64,
            "--check-command", "echo ok", "--actor", actor,
            "--now", "2026-12-20T00:00:00Z"]
    if evidence_actor:
        args += ["--evidence-actor", evidence_actor]
    r = run_tool("mem_ingest.py", *args)
    must(r.returncode == 0, "ingest failed: %s %s" % (r.stdout, r.stderr))
    return r


def load_row(root, rid):
    with open(os.path.join(root, "rows", rid + ".json"), encoding="utf-8") as f:
        return json.load(f)


def test_continuity():
    with tempfile.TemporaryDirectory() as td:
        content = "policy: retain records for 7 years"
        ingest(td, "MEM-2026-0001", 1, content)
        q = run_tool("mem_query.py", "--root", td, "--id", "MEM-2026-0001", "--scope", SCOPE)
        must(q.returncode == 0, q.stderr)
        must(q.stdout.strip() == content, "session B got %r" % q.stdout)
        row = load_row(td, "MEM-2026-0001")
        must(row["content_sha256"] == hashlib.sha256(content.encode("utf-8")).hexdigest(),
             "content_sha256 mismatch")
        b = run_tool("bytes_check.py", "--root", td)
        must(b.returncode == 0, "bytes_check failed: " + b.stdout + b.stderr)


def test_supersession():
    with tempfile.TemporaryDirectory() as td:
        v1 = "policy v1: refunds within 30 days"
        v2 = "policy v2: refunds within 14 days"
        ingest(td, "MEM-2026-0001", 1, v1, actor="agent:writer1")
        ingest(td, "MEM-2026-0002", 2, v2, actor="agent:writer2",
               evidence_actor="auditor:alice")
        old = load_row(td, "MEM-2026-0001")
        must(old["status"] == "INVALIDATED", "v1 status=" + old["status"])
        must(old["invalidation_reward"] == "auditor:alice", "reward mismatch")
        tr = [h["transition"] for h in old["history"]]
        must(any(t.startswith("suspect:superseded-by:MEM-2026-0002") for t in tr), str(tr))
        must(any(t.startswith("invalidated:superseded-by:MEM-2026-0002") for t in tr), str(tr))
        q2 = run_tool("mem_query.py", "--root", td, "--id", "MEM-2026-0002", "--scope", SCOPE)
        must(q2.stdout.strip() == v2, "v2 query=" + q2.stdout)
        q1 = run_tool("mem_query.py", "--root", td, "--id", "MEM-2026-0001", "--scope", SCOPE)
        must(v1 not in q1.stdout and "INACTIVE" in q1.stdout, "v1 leaked or not marked: " + q1.stdout)
        qt = run_tool("mem_query.py", "--root", td, "--scope", SCOPE, "--topic", "policy")
        must(v2 in qt.stdout and v1 not in qt.stdout, "topic query leaked old content: " + qt.stdout)
        ex = run_tool("mem_explain.py", "--root", td, "--row", "MEM-2026-0001")
        must(v1 not in ex.stdout, "explain leaked raw content")


def test_scope_isolation():
    with tempfile.TemporaryDirectory() as td:
        content = "ACME only: escalation contact is ops@acme.example"
        ingest(td, "MEM-2026-0001", 1, content)
        q = run_tool("mem_query.py", "--root", td, "--id", "MEM-2026-0001", "--scope", OTHER)
        must("not applicable" in q.stdout and content not in q.stdout, "cross-scope leak: " + q.stdout)
        qt = run_tool("mem_query.py", "--root", td, "--scope", OTHER, "--topic", "policy")
        must("not applicable" in qt.stdout and content not in qt.stdout, "topic scope leak: " + qt.stdout)


def test_honest_baseline():
    with tempfile.TemporaryDirectory() as td:
        q = run_tool("mem_query.py", "--root", td, "--scope", SCOPE, "--topic", "policy")
        must(q.returncode == 0, q.stderr)
        must(q.stdout.strip() == "No evidence entries", "baseline=" + repr(q.stdout))
        must("0%" not in q.stdout, "fake 0% reading")


def test_forget_tombstone():
    with tempfile.TemporaryDirectory() as td:
        content = "policy: temporary access expires 2026-12-31"
        ingest(td, "MEM-2026-0001", 1, content)
        original_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        f = run_tool("mem_forget.py", "--root", td, "--row", "MEM-2026-0001",
                     "--reason", "expired", "--evidence", "audit:2026-12-20",
                     "--approver", "user:cangzeng", "--evidence-actor", "auditor:bob",
                     "--now", "2026-12-20T01:00:00Z")
        must(f.returncode == 0, f.stderr)
        row = load_row(td, "MEM-2026-0001")
        must(row["status"] == "TOMBSTONE" and row["content"] is None, "not tombstoned")
        t = row["tombstone"]
        must(t["content_sha256"] == original_hash, "tombstone hash mismatch")
        must(len(t["deletion_proof_sha256"]) == 64, "proof missing")
        must(row["invalidation_reward"] == "auditor:bob", "reward not assigned")
        tr = [h["transition"] for h in row["history"]]
        for step in ("suspect:manual", "degraded:manual", "invalidated:manual", "tombstone:manual"):
            must(step in tr, "missing step " + step)
        q = run_tool("mem_query.py", "--root", td, "--id", "MEM-2026-0001", "--scope", SCOPE)
        must("TOMBSTONE" in q.stdout and content not in q.stdout, "tombstone query leaked: " + q.stdout)
        c = run_tool("mem_check.py", "--root", td)
        must(c.returncode == 0, "check failed on tombstone: " + c.stdout)
        b = run_tool("bytes_check.py", "--root", td)
        must(b.returncode == 0, "bytes_check failed: " + b.stdout)


def test_check_gate():
    with tempfile.TemporaryDirectory() as td:
        content = "policy: renew by 2027-01-01"
        ingest(td, "MEM-2026-0001", 1, content)
        row = load_row(td, "MEM-2026-0001")
        src = os.path.join(td, row["origin"]["source_doc"])
        with open(src, "rb") as f:
            b = f.read()
        with open(src, "wb") as f:
            f.write(b + b"TAMPER")
        c = run_tool("mem_check.py", "--root", td, "--apply", "--actor", "auditor:carol")
        must(c.returncode == 1, "gate should fail after source tamper")
        row = load_row(td, "MEM-2026-0001")
        must(row["status"] == "DEGRADED", "status=" + row["status"])
        must(row["invalidation_reward"] == "auditor:carol", "check reward mismatch")


def test_explain_layers():
    with tempfile.TemporaryDirectory() as td:
        content = "policy: finance approval threshold is 5000 CNY"
        ingest(td, "MEM-2026-0001", 1, content)
        c = run_tool("mem_check.py", "--root", td)
        must(c.returncode == 0, "check failed: " + c.stdout + c.stderr)
        ex = run_tool("mem_explain.py", "--root", td, "--row", "MEM-2026-0001")
        must(ex.returncode == 0, "explain failed: " + ex.stdout + ex.stderr)
        for layer in ("L0_RAW PASS", "L1_EXTRACTION PASS", "L2_ADOPTION PASS", "L3_EXECUTION PASS"):
            must(layer in ex.stdout, "missing layer " + layer + ": " + ex.stdout)
        must("FIRST_DEVIATION=NONE" in ex.stdout and content not in ex.stdout, ex.stdout)


CASES = [
    ("continuity", test_continuity),
    ("supersession", test_supersession),
    ("scope_isolation", test_scope_isolation),
    ("honest_baseline", test_honest_baseline),
    ("forget_tombstone", test_forget_tombstone),
    ("check_gate", test_check_gate),
    ("explain_layers", test_explain_layers),
]


def main():
    failed = 0
    for name, fn in CASES:
        try:
            fn()
            print("PASS %s" % name)
        except Exception as exc:
            failed += 1
            print("FAIL %s: %s" % (name, exc))
    print("POISON SUITE cases=%d pass=%d fail=%d" % (len(CASES), len(CASES) - failed, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())