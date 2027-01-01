# 外部用户五分钟指南：从空目录走完一条记忆的完整生命周期

本指南只用一个空目录和仓库自带工具，走通一条 `memory-row/v1` 的入库、查询、检查、四层解释、新版本替代和遗忘。所有命令在仓库根目录运行，示例数据放在临时目录 `$MEMO_DEMO`。

## 0. 准备一个空工作区与示例来源

```bash
export MEMO_DEMO="$(mktemp -d)"
export MEMO_TOOLS="$(pwd)/tools/bytes_check.py"
python - <<'PY'
import os
root = os.environ["MEMO_DEMO"]
os.makedirs(root, exist_ok=True)
policy_v1 = b"ACME refund policy v1: refunds within 30 days of purchase.\n"
policy_v2 = b"ACME refund policy v2: refunds within 14 days of purchase.\n"
open(os.path.join(root, "policy-v1.txt"), "wb").write(policy_v1)
open(os.path.join(root, "policy-v2.txt"), "wb").write(policy_v2)
open(os.path.join(root, "content-v1.txt"), "w", encoding="utf-8", newline="\n").write(policy_v1.decode("utf-8"))
open(os.path.join(root, "content-v2.txt"), "w", encoding="utf-8", newline="\n").write(policy_v2.decode("utf-8"))
print("v1 bytes:", len(policy_v1), "v2 bytes:", len(policy_v2))
PY
```

`--span-start 0 --span-end` 使用文件的完整字节长度，不裁掉换行；`source_sha256` 和 `byte_offsets` 都对应**原始字节**。

## 1. 入库第一条记忆

```bash
V1_LEN=$(wc -c < "$MEMO_DEMO/policy-v1.txt" | tr -d ' ')
python tools/mem_ingest.py --root "$MEMO_DEMO/court" \
  --id MEM-2026-0001 --scope customer:ACME/policy \
  --topic refund-policy --version 1 \
  --content-file "$MEMO_DEMO/content-v1.txt" \
  --source-file "$MEMO_DEMO/policy-v1.txt" \
  --span-start 0 --span-end "$V1_LEN" \
  --extractor model:demo@v1 \
  --prompt-sha256 0000000000000000000000000000000000000000000000000000000000000000 \
  --valid-until 2027-12-31T00:00:00Z \
  --check-command "python $MEMO_TOOLS --root ." \
  --actor agent:demo --now 2026-12-20T00:00:00Z
```

预期输出包含：

```text
INGESTED MEM-2026-0001 content_sha256=... superseded=0
```

## 2. 读回、检查与解释

```bash
python tools/mem_query.py --root "$MEMO_DEMO/court" \
  --id MEM-2026-0001 --scope customer:ACME/policy
python tools/mem_check.py --root "$MEMO_DEMO/court" --now 2026-12-20T00:01:00Z
python tools/mem_explain.py --root "$MEMO_DEMO/court" --row MEM-2026-0001
```

- `mem_query.py` 返回 v1 正文，因为该行是 `ACTIVE` 且 scope 匹配。
- `mem_check.py` 应输出 `ROW MEM-2026-0001 ACTIVE PASS`；行数少于 10 时输出 `RATE UNMEASURED`，不报百分比。
- `mem_explain.py` 应输出 `L0_RAW PASS`、`L1_EXTRACTION PASS`、`L2_ADOPTION PASS`、`L3_EXECUTION PASS`、`FIRST_DEVIATION=NONE`，且不打印正文。

## 3. 入库新版本：旧行自动失效

```bash
V2_LEN=$(wc -c < "$MEMO_DEMO/policy-v2.txt" | tr -d ' ')
python tools/mem_ingest.py --root "$MEMO_DEMO/court" \
  --id MEM-2026-0002 --scope customer:ACME/policy \
  --topic refund-policy --version 2 \
  --content-file "$MEMO_DEMO/content-v2.txt" \
  --source-file "$MEMO_DEMO/policy-v2.txt" \
  --span-start 0 --span-end "$V2_LEN" \
  --extractor model:demo@v1 \
  --prompt-sha256 0000000000000000000000000000000000000000000000000000000000000000 \
  --valid-until 2027-12-31T00:00:00Z \
  --check-command "python $MEMO_TOOLS --root ." \
  --actor agent:demo --evidence-actor auditor:alice --now 2026-12-20T00:02:00Z
```

预期 `superseded=1`。随后验证旧正文不再返回：

```bash
python tools/mem_query.py --root "$MEMO_DEMO/court" \
  --id MEM-2026-0001 --scope customer:ACME/policy
python tools/mem_query.py --root "$MEMO_DEMO/court" \
  --scope customer:ACME/policy --topic refund-policy
python tools/mem_query.py --root "$MEMO_DEMO/court" \
  --id MEM-2026-0002 --scope customer:OTHER/policy
```

预期：

- 按旧行 ID 查询返回 `INACTIVE ... (content withheld)`，不含 v1 正文；
- 按 topic 查询返回 v2 正文；
- 跨 scope 按 v2 ID 查询只返回 `not applicable: scope boundary; ...`，不含正文。

## 4. 检查链与四层复算

```bash
python tools/mem_check.py --root "$MEMO_DEMO/court" --now 2026-12-20T00:03:00Z
python tools/mem_explain.py --root "$MEMO_DEMO/court" --row MEM-2026-0001
python tools/mem_explain.py --root "$MEMO_DEMO/court" --row MEM-2026-0002
```

`MEM-2026-0001` 四层仍可解释其来源、内容哈希、采纳与检查收据；`mem_explain.py` 始终不打印原文。

## 5. 遗忘到永久墓碑

```bash
python tools/mem_forget.py --root "$MEMO_DEMO/court" --row MEM-2026-0002 \
  --reason expired --evidence audit:2026-12-20 \
  --approver user:approver --evidence-actor auditor:bob \
  --now 2026-12-20T00:04:00Z
python tools/mem_query.py --root "$MEMO_DEMO/court" \
  --id MEM-2026-0002 --scope customer:ACME/policy
python tools/mem_check.py --root "$MEMO_DEMO/court" --now 2026-12-20T00:05:00Z
```

预期：

- `mem_forget.py` 一次走完 `SUSPECT→DEGRADED→INVALIDATED→TOMBSTONE` 四步并输出删除凭证；
- 查询只返回 `TOMBSTONE ... (content deleted)`，不含正文；
- 检查链与 tombstone 证明仍然通过。

## 6. 运行仓库验收

```bash
python tests/poison_mem.py
python tools/guardedness_audit.py --root .
python tools/bytes_check.py --root "$MEMO_DEMO/court"
```

前两条针对仓库自身；第三条验证示例工作区的字节、源锚点、内容哈希和墓碑证明。全部通过即完成五分钟外部走查。
