# 问题分类与处理原则矩阵

> 目标：把“当前活动问题／历史警告／历史未确认／累计事件／已归档／真实保护锁”六个概念分开，避免用问题数量代表系统异常数量。
> 分类模型依任务提示：NORMAL / WAITING / INFO / WARNING / ERROR / HISTORICAL / REVIEW_REQUIRED。

---

## 1. 七类分类模型与当前映射

| 分类 | 含义 | Next 现状（`issue_collector.py`） | 应显示位置 | 处理原则 |
| :--- | :--- | :--- | :--- | :--- |
| NORMAL | 正常运行 | `classify_event` 返回 None（:40） | 不显示 | 不入库 |
| WAITING | 正常等待（失焦/reload/无新帧） | **现被记为 OBSERVATION WARNING**（:38 + workbench:3440） | 只显示“当前状态” | 不写历史问题库（OBS-02 整改） |
| INFO | 普通游戏事件 | GAME_FAILURE/CONFIRMED_NO_START/CONFIRMED_NOT_SENT/START_BLOCKED（:28-35） | 累计计数，不进问题按钮 | 照实记录，不修 |
| WARNING | 需关注非故障 | RECEIPT_UNKNOWN、CONFIGURATION（:22,27） | 当前问题 + 历史 | 可归档，不自动结清 |
| ERROR | 已确认软件/系统错误 | INPUT_SYSTEM/PERSISTENCE/INTERNAL/LIFECYCLE（:22-33） | 当前问题 + 历史 | 需处理，真实故障 |
| HISTORICAL | 历史审计记录 | resolved / archive.jsonl / .reviews.jsonl | 历史页，不计当前 | 保留未知，不改判 |
| REVIEW_REQUIRED | 当前需人工核查 | UNCONFIRMED（`maintenance_journal.py:377`）、exists() | 当前保护状态 | 仅人工核查，不自动结清 |

---

## 2. 六个计数口径分离（任务要求重点）

| 概念 | 当前来源 | 是否混入界面问题数 | 建议 |
| :--- | :--- | :--- | :--- |
| 当前活动问题数 | `IssueCollector.counts()`（:219）=非 INFO 未归档 | 是 | 保留，但排除 WAITING 类 |
| 历史警告数 | 全量 issues 中 WARNING 且 resolved/archived | 否 | 单列“历史警告” |
| 历史未确认数 | `PendingJournal.unconfirmed()`（:364）= live + archived | 否 | 单列“待核查输入” |
| 累计事件次数 | `occurrence_count` / `log_record_count`（:171） | 部分（提醒：GAME_FAILURE 2163） | tooltip 说明“按请求去重” |
| 已归档数 | `rolled_out` + archive 文件行数 | 否 | 单列“已归档” |
| 当前是否存在真实保护锁 | `maintenance_journal.exists()`（:128）、`protection.error_locked` | 否（问题数≠锁） | 独立徽标显示 |

**关键结论**：截图“问题 49（121 次）”是“非 INFO 未归档问题类别数 + 按请求去重次数”，不包含 GAME_FAILURE 等 INFO，也不等于“系统有 49 个故障”。诊断包全量 74 条 / 2564 次含 INFO，是不同口径，非数据矛盾。

---

## 3. 诊断包 74 条问题的分类判定

| 类别 | 级别 | 条数 | 次数 | 归入模型 | 判定 | 是否入“当前问题” |
| :--- | :--- | ---: | ---: | :--- | :--- | :--- |
| RECEIPT_UNKNOWN | WARNING | 26 | 98 | REVIEW_REQUIRED / HISTORICAL | 保护正常、需人工核查，不自动结清 | 是（保留） |
| OBSERVATION | WARNING | 24 | 24 | WAITING（误分） | reload/失焦暂时失效；应归 WAITING 并归一 reason | **否（OBS-01 整改后）** |
| GAME_FAILURE | INFO | 11 | 2163 | INFO | 公开失败照实记录 | 否（已过滤） |
| CONFIRMED_NOT_SENT | INFO | 6 | 25 | INFO | 未发送，照实 | 否 |
| CONFIRMED_NO_START | INFO | 5 | 250 | INFO | 无起手重评，照实 | 否 |
| START_BLOCKED | INFO | 2 | 4 | INFO | 保护，照实 | 否 |

---

## 4. 处理原则（与用户既定决定一致）

1. **未确认回执不重新隔离技能**：`unconfirmed_spell_ids()` 仅被 workbench:667 诊断展示调用，不进任何资格门禁；验证见 EVIDENCE 验证 7。
2. **历史未知不计成功/不消耗额度**：`defer_unconfirmed` 只写 UNCONFIRMED，`resolve` 才写 SUCCEEDED/FAILED 且需精确回执。
3. **不自动结清 76 条**：`acknowledge_unconfirmed` 仅在用户显式核查后把状态改为 REVIEWED_UNKNOWN，且结果仍未知。
4. **不因归档解除真实保护**：`IssueCollector` 归档只动诊断副本，不动 `maintenance_journal.active` 与 `protection.error_locked`。
5. **观察恢复后结束“当前活动”但保留历史**：应把 INVALID/STALE 从 counts 中按 WAITING 过滤，历史事实留在日志与 archive。
6. **不用 INFO 计数驱动 UI**：GAME_FAILURE 等仍进 issues.json 供审计，但不影响“问题按钮”与门禁。
7. **不为降数量放宽保护**：任何“减少 RECEIPT_UNKNOWN”的尝试都必须先取得用户确认，且不得修改 `ReceiptMatcher` 的身份/时间窗判据。

---

## 5. 建议的分类标签扩展（整改项）

在 `IssueCollector.classify_event()` 增加：
- `observation_wait`（DISCONNECTED / 窗口不可见 / 首次 WAITING）→ 不入问题库，只发状态。
- `observation_transient`（短 STALE / 单帧 INVALID）→ 状态 + 低频计数，不产生独立问题条目。
- `observation_persistent`（连续 N 秒或跨会话 INVALID）→ WARNING，reason 归一（剥离 `{age:.3f}` 秒数）。
- `observation_fault`（解码器异常 / 采集后端失效且有堆栈）→ ERROR。

对应字段：每条 issue 增加 `lifecycle: active|historical|review_required` 与 `state_class: NORMAL|WAITING|INFO|WARNING|ERROR`，供界面分栏统计。具体整改见 [REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) 第一阶段。
