# AGENTS.md — agent-memory-ledger 操作约定

- 仓库身份：第四册 `agent-memory-ledger`（企业记忆有效性法庭），与数学/物理/证伪三册同级；不写入其他三册的数据或收据。
- 核心口径：记忆是待审判的主张，一行 = 一个 `memory-row/v1`；**不生成记忆综合分**，新鲜度/相关度/真值三栏独立。
- 写入前：先读 `docs/MEMORY-COURT.md` 与 `docs/SIGNOFF.md`；`mem_ingest.py` 必须提供冻结源文件与准确字节偏移，禁止伪造 `source_sha256` / `content_sha256`。
- 版本：同 `scope + topic` 新版本入库自动把旧行 `SUSPECT→INVALIDATED`；旧行任何查询路径只回状态/墓碑引用，不回原文。
- 校验：提交前必跑
  ```bash
  python tools/bytes_check.py --root .
  python tests/poison_mem.py
  python tools/guardedness_audit.py --root .
  python tools/guard_dupe.py --selftest
  ```
- 收据链：`data/check-chain.jsonl` 与 `data/transition-chain.jsonl` 追加写；不得手改历史行；`env_digest` 随检查收据入链。
- 遗忘：只走 `mem_forget.py` 四步；`TOMBSTONE` 行 `content` 为 null，墓碑凭证不可删、不可重建。
- 边界：不做 RAG 接入、会话管理、企业 UI；<10 条事件任何比率必须报 `UNMEASURED`。
- 三行签字已由用户于 2026-12-20 追签（`docs/SIGNOFF.md`，状态 `SIGNED`）；工具按已签规则运行。
- 远程：`ssh://git@ssh.github.com:443/cangzeng/agent-memory-ledger.git`；提交身份 `cangzeng <66991650+cangzeng@users.noreply.github.com>`。