# TEF Next 存储职责单一事实源（R4）

> 实施时间：2026-12-10　｜　依据：[REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) 第二阶段 R4。
> 性质：仅整理**已有**存储职责的边界与保留期，不改任何字段语义、不改门禁、不结清历史。验证 8/9 在差分审计阶段已通过，本文把它们固化为可执行契约（`tests/test_storage_ownership_contract.py`）。

## 1. 三层职责（权威边界不可混淆）

| 层 | 实现 | 权威范围 | 明确不是 |
| :--- | :--- | :--- | :--- |
| 权威在途账本 | `tek_next/maintenance_journal.py` `PendingJournal` | 唯一决定"是否存在未核查输入"：`exists()` / `state()` 是派发门禁的事实源；`seal/mark_input_calling/mark_input_outcome/defer_unconfirmed/resolve/clear` 是状态迁移的唯一入口 | 不是问题计数源；归档记录不解锁、不占在途槽；`UNCONFIRMED ≠ SUCCEEDED` |
| 诊断问题库 | `tek_next/issue_collector.py` `IssueCollector` | 诊断副本：`counts()` 给出"问题数"，`snapshot()` 给出分类与证据引用；只写 `issues.json` + `.archive.jsonl` | 不是运行控制状态；`scope` 明确"不修改或结清待处理输入记录"；`INFO`/已归档不计入问题数 |
| 运行审计日志 | `SessionLog`（`diagnostics.py`）、`IssueLog`、各 `*-audit/*.jsonl` | 只追加事实：日志引用 `log_refs` 指向它；按字节上限轮转 | 不证明提交成功；不参与门禁；损坏时由上述两层以 UNREADABLE / storage_error 暴露，不放行 |

## 2. 字段与保留期（现状，不改语义）

### PendingJournal（权威在途）
- 在线：`maintenance-pending-v1.json`，`version=2`，`active` + `history`。
- 在线未确认上限 `MAX_LIVE_REVIEWS=64`，普通终态 `MAX_HISTORY=512`。
- 超出的未确认记录**完整追加** `.reviews.jsonl` 归档（`_bounded_history`/`_spill_reviews`）；归档写失败则把记录留在在线账本，宁可多写不丢事实。
- `unconfirmed()` 合并在线 + 归档并按 `request_id` 去重；`capacity()` 暴露三层计数。
- 读缓存按 `CACHE_MAX_AGE=1.0` 秒失效，避免外部写入被长期漏看。

### IssueCollector（诊断）
- 在线 `issues.json`：`MAX_ISSUES=1000` 类、事件身份 `MAX_SEEN=50000`。
- 满则 `_roll_out_one()` 把最旧（优先用户已归档）一条完整转存 `.archive.jsonl` 让位；归档写失败则**拒绝新记录**，绝不静默丢弃。
- `counts()` 排除 `archived` 与 `severity=='INFO'`；`occurrence_count` 是发生数、`log_record_count` 是日志引用数，二者不是"故障数"。
- `resolved` 仅对四类回执相关分类在人工结清后为 True；`mark_resolved` 需协调层通知，日志本身不证明成功。

### 审计日志
- 只追加，按 `max_bytes` 轮转；`IssueLog.write()` 写失败时反向 ingest 一条 `audit_persistence_error`，且**不改真实输入记录**。

## 3. 三条验收契约（测试固化）

1. **问题数 ≠ 故障数**：`GAME_FAILURE`/`CONFIRMED_NOT_SENT`/等待类为 `INFO` 或被 `classify_event` 判 None，不进 `counts()`；只有非 INFO 且未归档的条目计数。
2. **历史未知仍未知**：`defer_unconfirmed` 写入 `UNCONFIRMED`（`REVIEW_RECORDED`），`exists()` 为 False（不占在途槽）但 `unconfirmed()` 仍返回；`acknowledge_unconfirmed` 后为 `REVIEWED_UNKNOWN`，绝不写 `SUCCEEDED`。
3. **归档不解锁**：已滚入 `.reviews.jsonl` 的未确认记录不参与 `state()/exists()`；`unconfirmed()` 仍完整返回，供诊断展示，不参与任何资格判断。

补充回放（对应审计验证 8/9）：
- 容量：1005 条不同原因 → 在线 1000、`rolled_out=5`、仍继续收数。
- 持久化损坏：问题库不可读 → `storage_error` 提示且原文件保留；账本不可读 → `state()=='UNREADABLE'`、`exists()==True`（保守阻断）。

## 4. 双写兼容与回退

- 在线库与独立归档**同时保留**；归档写失败保留在线记录，不做删除。
- 本阶段未新增字段、未改 `version`、未改任何状态机；回退即忽略本契约文档与契约测试，运行行为不变。
- 任何改动若触及"归档解锁 / UNKNOWN 记成功 / INFO 计数 / 删历史"，必须先回到用户取得授权。
