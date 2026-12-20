# Memory Court — 状态机、证明与红线

## 状态机

```
ACTIVE ──新版本入库/人工遗忘/检查失败──► SUSPECT ──► DEGRADED ──► INVALIDATED ──► TOMBSTONE
```

- 状态只向前，不回滚；每次跃迁在行内 `history` 与 `data/transition-chain.jsonl` 各留一张收据。
- 同 `scope + topic` 更高 `version` 入库：旧行自动 `SUSPECT → INVALIDATED`，`history` 记录 `superseded-by:<新 row_id>`，`invalidation_reward` 记证据提供者。
- `mem_check.py` 逐行重算：内容哈希、源文件 sha256、字节偏移 span、`valid_until` 时间谓词、`check_command`；失败即 CI 门 exit 1；`--apply` 把 ACTIVE/SUSPECT 降为 DEGRADED 并记 `invalidation_reward`。
- `mem_forget.py --row X --reason ... --evidence ... --approver ...` 从当前状态沿链走完剩余步骤至 `TOMBSTONE`；每步一张收据。

## 删除凭证

`tombstone.deletion_proof_sha256 = sha256(canonical({
  row_id, content_sha256, deleted_at, approver, reason, evidence
}))`

- `TOMBSTONE` 行 `content = null`，只保留 `content_sha256` 与墓碑字段；任何人可对原始内容重算 `sha256(content)` 核对删的是哪条，也可按上式重算删除凭证。
- 本仓库不提供物理删除墓碑行的命令；墓碑凭证不可删。

## 四层反差链（`mem_explain.py`）

| 层 | 检查 | 偏差含义 |
|---|---|---|
| `L0_RAW` | 源文件存在、sha256 一致、`byte_offsets` 切片逐字等于 `verbatim_span` | 原始事实层被篡改或锚点错位 |
| `L1_EXTRACTION` | 当前内容哈希等于 `content_sha256`；提取器与 prompt 指纹存在 | 提取结论层漂移 |
| `L2_ADOPTION` | `adoption.content_sha256` 等于 `content_sha256`，actor/时间存在 | 模型采纳层串行/错配 |
| `L3_EXECUTION` | 检查链完整且该行最近一次 receipt 为 PASS；墓碑行验证 `tombstone_ok` | 落地执行层未跑/失败/链断 |

任何层 FAIL 或 UNRUN，输出 `FIRST_DEVIATION=<层>:<状态>`；工具**从不打印原文内容**。

## 收据链

- `data/check-chain.jsonl`：`seq / ts / row_id / env_digest / verdict / checks / prev_hash / entry_hash`。
- `data/transition-chain.jsonl`：`seq / ts / row_id / transition / actor / evidence_link / reward / prev_hash / entry_hash`（墓碑步另带 `deletion_proof_sha256`）。
- 每条 `entry_hash = sha256(canonical(record without entry_hash))`，`prev_hash` 串前条；`verify_chain` 重算整链。

## 三账分离与红线

1. **无记忆综合分**：validity（新鲜度）、scope/topic（相关度）、origin/extraction/adoption/check（真值）分栏；任何合流分数均禁止。
2. **TOMBSTONE 永久留痕**：删内容不删凭证；凭证本身不可删。
3. **有效期逐行谓词**：`valid_until` 与 `check_command` 均为行级字段；全局“全部刷新”按钮视为 F 级违规，本仓库不提供。
4. **<10 条事件一切比率 `UNMEASURED`**：`mem_check.py` 在总行数 <10 时输出 `RATE UNMEASURED`，不报百分比。
5. **证伪同价激励**：`invalidation_reward` 必填（初始 null，触发失效时写入证据提供者）；收据 `reward` 字段与行字段一致。

## Scope 语义

- `scope` 永不写 `null`；示例 `customer:ACME/policy`。
- `mem_query.py` 必须带 `--scope`；跨 scope 按 ID 查询返回 `not applicable: scope boundary` + 两侧 scope，不返回内容。
- 空库或 scope 内无记录返回精确字符串 `No evidence entries`，不输出 0%。

## 明确不做

RAG 接入、会话管理、企业 UI；产品集成层不在本册边界内。