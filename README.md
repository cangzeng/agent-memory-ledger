# agent-memory-ledger

第四册：**企业记忆有效性法庭**（与 `agent-math-ledger`、`agent-physics-ledger`、`falsification-ledger` 同级）。

核心命题：**记忆不是被检索的对象，而是被审判的主张。** 每条记忆是一行 `memory-row/v1`，带冻结来源字节、提取指纹、模型采纳层、逐行有效期、追加式历史与永久墓碑。三账分离：新鲜度（validity）、相关度（scope/topic）、真值（origin/extraction/adoption/check）各占独立字段，**永不合成一个“记忆综合分”**。

外人五分钟入口：[docs/OUTSIDER-GUIDE.md](https://github.com/cangzeng/agent-math-ledger/blob/main/docs/OUTSIDER-GUIDE.md)

## 判词效力声明

- 本册一切有效记忆条与判词，以本仓 `memory-row/v1` 行记录、[`docs/MEMORY-COURT.md`](docs/MEMORY-COURT.md) 定义的 `check-chain` / `transition-chain` 哈希链及 `mem_check.py` 重算结果为唯一效力来源。
- 任何未按三标准（`G-MEM-01/02/03`）入链、未附源字节 sha256 与逐层重算收据的外部“记忆判词”（无论出自何平台、何种名义）在本册记录内零效力，不构成有效记忆条、不构成 `invalidation_reward`，也不改变任何行状态。
- 核验方法：运行 `python tools/mem_check.py --root .`、`python tools/bytes_check.py --root .`，并用 `python tools/mem_explain.py --root . --row <row_id>` 逐层复算；外部平台判词不替代本册法庭。

## 三条标准 ↔ 机器判据

| 标准 | 判据 | 受守卫属性 |
|---|---|---|
| **记得准** | 内容 sha256 持久；源文档字节 + 偏移 + 逐字 span 可重算；`mem_check.py` 逐行重跑 `check_command` 并写 `env_digest` 收据链 | `G-MEM-01`（`continuity` + `check_gate`） |
| **忘得掉** | 同 scope+topic 新版本入库 → 旧行自动 `SUSPECT→INVALIDATED` 并记 `invalidation_reward`；`mem_forget.py` 四步到 `TOMBSTONE`，只留可重算删除凭证 | `G-MEM-02`（`supersession` + `forget_tombstone`） |
| **说得清** | `mem_explain.py --row X` 逐层重算 L0 原始事实 → L1 提取结论 → L2 采纳 → L3 执行/检查链，定位 `FIRST_DEVIATION`；跨 scope 查询只回 `not applicable` | `G-MEM-03`（`scope_isolation` + `explain_layers`） |

## 文件

- `schema/memory-row-v1.schema.json` — 行 schema（`memory-row/v1`）
- `tools/mem_ingest.py` — 入库：冻结源字节、内容哈希、提取指纹、版本指针检测（≤150 行）
- `tools/mem_check.py` — 逐行有效性重算 + CI 门，收据写 `data/check-chain.jsonl`（≤150 行）
- `tools/mem_explain.py` — 四层反差链审计，不打印原文（≤150 行）
- `tools/mem_forget.py` — 四步退役到 `TOMBSTONE`，产出可验证删除凭证（≤150 行）
- `tools/mem_query.py` — 读路径：scope 门控；非 ACTIVE 行只回状态/墓碑引用，不回内容
- `tools/bytes_check.py` — 字节级核验（UTF-8/LF、源锚点、内容哈希、墓碑证明）
- `tools/guardedness_audit.py` — 守卫登记审计 + 跑毒化套件
- `tools/guard_dupe.py` — 写前去重预检（文件/评论通道，`--selftest`）
- `tests/poison_mem.py` — 对抗毒化套件（7 例）
- `data/machine-guardedness.json` — 三条标准各一条受守卫属性
- `docs/SIGNOFF.md` — 三行待追签规则
- `docs/MEMORY-COURT.md` — 状态机、证明定义与红线

## 快速开始

```bash
python tools/mem_ingest.py --root . --id MEM-2026-0001 --scope customer:ACME/policy \
  --topic refund-policy --version 1 --content-file /tmp/content.txt --source-file /tmp/src.txt \
  --span-start 0 --span-end 42 --extractor model:x@v1 --prompt-sha256 <64hex> \
  --valid-until 2027-01-01T00:00:00Z --check-command "python tools/bytes_check.py --root ." \
  --actor agent:writer

python tools/mem_query.py --root . --id MEM-2026-0001 --scope customer:ACME/policy
python tools/mem_check.py --root .              # CI 门：失败 exit 1；--apply 可降级并记 reward
python tools/mem_explain.py --root . --row MEM-2026-0001
python tools/mem_forget.py --root . --row MEM-2026-0001 --reason expired \
  --evidence audit:2026-12-20 --approver user --evidence-actor auditor
```

## 验收命令

```bash
python tests/poison_mem.py
python tools/guardedness_audit.py --root .
python tools/bytes_check.py --root .
python tools/guard_dupe.py --selftest
```

毒化套件覆盖：① 答完就忘（跨进程按 ID+scope 读回哈希一致）；② 新旧打架（v1 自动 INVALIDATED、任何查询路径不吐 v1 原文、只返 v2）；③ 语境错配（跨 scope 返回 `not applicable`）；④ 空库诚实基线（`No evidence entries`，禁 0% 假读数）；⑤ 四步遗忘 + 墓碑凭证；⑥ 源篡改触发 CI 门；⑦ 四层 explain 全绿。

## 红线

1. **无记忆综合分**：新鲜度 / 相关度 / 真值三栏独立，永不合流。
2. **TOMBSTONE 永久留痕**：`mem_forget.py` 不提供删除命令；墓碑凭证（`content_sha256` + `deleted_at` + `approver` + `deletion_proof_sha256`）不可删。
3. **有效期逐行谓词**：`valid_until` + `check_command` 逐行定义；禁止“全部刷新”按钮（视为 F 级违规）。
4. **<10 条事件一切比率 `UNMEASURED`**：`mem_check.py` 在事件数 <10 时拒绝报率。
5. **证伪同价激励写死**：`invalidation_reward` 记录提供证据杀掉过期记忆的 actor，收据署名归其所有。

## 明确不做

RAG 接入、会话管理、企业 UI。本册是审计主干/法庭记录；产品集成层由产品化方接。

## 状态

- 执行端已建仓、四工具、毒化套件、守卫登记、字节核验全部通过。
- 三行签字（状态机规则、`invalidation_reward` 归属、TOMBSTONE 不可删）见 `docs/SIGNOFF.md`，用户已于 2026-12-20 追签，状态 `SIGNED`。