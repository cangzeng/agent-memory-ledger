# 三行签字（待用户追签）

执行端按常驻授权先以以下默认规则运行；用户回签后把 `status` 改为 `SIGNED` 并填日期即可，不改工具行为。

1. **状态机规则**：`ACTIVE → SUSPECT → DEGRADED → INVALIDATED → TOMBSTONE` 只进不退；同 scope+topic 高版本入库自动把旧行 `SUSPECT→INVALIDATED` 并写收据。
2. **`invalidation_reward` 归属**：提供证据使某行失效或进入降级/遗忘链路的 actor 获得署名；入库新版本时归 `--evidence-actor`（缺省为入库 actor），检查失败时归 `mem_check --actor`，人工遗忘时归 `--evidence-actor`（缺省为 `--actor`/批准人）。
3. **TOMBSTONE 不可删**：`mem_forget.py` 将 `content` 置空并生成 `deletion_proof_sha256`，之后任何工具不得删除该行或墓碑字段；墓碑凭证永久留痕、可重算。

- 当前状态：`PENDING_USER_COUNTERSIGN`
- 执行端留痕：`agent-memory-ledger` 初建，默认规则已写入 `docs/MEMORY-COURT.md` 与四工具。
- 用户追签：`________________`（日期：`____-__-__`）