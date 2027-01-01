# TEF Next 状态所有权单一事实源（R8 / ARCH-02）

> 实施时间：2026-12-10　｜　依据：[REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) 第三阶段 R8；[REPORT.md](REPORT.md) 第 5 节所有权对照表。
> 性质：文档化 + 契约测试固化，**无运行影响**。任何新增/修改状态必须先更新本表，再改代码。回退即撤销本文档与契约测试。

## 1. 为什么需要单一事实源

Next 同时存在游戏端控制区、Python 进程内状态、磁盘账本三层。差分审计 ARCH-02 发现"观察／意图／回执／持久化"所有权分散——这不是缺陷（架构必需），但必须有唯一权威归属，否则重构时容易复制出互相矛盾的状态副本。原版对应 `Runtime.intent` 单一权威。

**核心规则**：每个状态域只有一个写入权威；其余层是只读投影或诊断副本，不得反向成为权威。

## 2. 八状态域所有权表（单一事实源）

| # | 状态 | 唯一写入权威（create/modify） | 只读消费方 | 失效/重建条件 | 禁止 |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 1 | APL 策略 / 方案 | `workspace`（`plan_model`、`strategy_preview` 的配置源） | `plan_model` 树、`_refresh_library`、策略预览 | 配置代次变化、保存/撤销 | 用 HUD 快照反推配置 |
| 2 | 观察状态 | `Format10Observer` + `FrameFreshness`（帧级真值） | `workbench._poll_once`、`ObservationHud`、`observation_presenter` | 会话／序号／超时 | 从来源标签推导真假；用 UI 状态覆盖观察真值 |
| 3 | 施法事件身份 | `CastHistory` + `ReceiptMatcher` | `workbench` 派发/重试链 | 会话切换／环缺口／代次变化 | 用日志文本重建身份去结清 |
| 4 | 运行意图 | **游戏端控制区（唯一权威）** + 本地派发开关仅表达本机意愿 | `dispatch_readiness`、`_dispatch_game_gate`、HUD | 手动停止／配置编辑／reload | 从本地副本宣称游戏意图为真 |
| 5 | 请求与回执身份 | `request_id` + `castGUID` + `event_baseline`（由 `ReceiptMatcher`/`dispatch_records` 生成） | `PendingJournal`、`IssueCollector` 诊断副本 | 精确终态／AMBIGUOUS | 用终态日志单独确认成功 |
| 6 | 持久化状态 | `PendingJournal`（权威在途，磁盘） | `sync_dispatch_toggle`、`exists()` 门控 | 有界轮转／归档（不删除） | 用问题库/日志替代权威账本判断在途 |
| 7 | HUD 推荐 | `hud_recommendation`（只读独立快照） | `ObservationHud` | 方案封存副本变化 | 让 HUD 快照反向修改配置或意图 |
| 8 | 问题收集 | `IssueCollector`（诊断副本） | 问题按钮、诊断包导出 | 归档／滚动 | 让问题计数参与派发门禁或资格 |
| 9 | 回执批次解释 | `ReceiptMatcher.observe()` 是唯一写入权威；`interpret_observation()` 为只读解释 | `Workbench.tick_priority/tick_sequence`、生命周期诊断面板 | AMBIGUOUS／精确终态／新一轮请求 | 让解释函数改写 matcher、账本、运行意图或把其他技能事件当作接管 |
| 10 | 输入保护诊断 | `InputProtection.diagnostics()` 为只读快照来源 | 生命周期诊断面板、派发就绪提示 | 监控停止／人工输入变化／异常锁定 | 用诊断文案替代 preflight/recheck 门禁，或据此自动暂停运行意图 |
| 11 | 可驱散观察（自身／目标二态） | 游戏端 `Format10Dispel` 唯一写入原生视觉格；`Format10Observer` 为帧级只读解码权威 | `maintenance_preview`、`strategy_preview`、`workbench` 只读消费 | 目标切换／死亡／失去目标、会话与代次变化、职业身份变化、颜色不稳定或过期（>0.5 秒）、脱战重配失败 | Lua 读取 Secret 值推断真假、把 `NATIVE_VISUAL` 改标 `PUBLIC`、把目标格放进增益维护入口、用目标代次充当每目标额度或把未知当作无驱散 |
| 12 | 发键节流时间戳（本机输入节奏参数） | `Workbench` 的 `after_input_call` 回调唯一写入 `_last_input_call_at`（仅输入接口调用结果落地时） | `attempt_once` 单次入口只读判定 | 进程重启；软件设置变更即时生效 | 把它当作公开施法或 GCD 真值、写回观察帧或账本、用于停止宏或其他非施放输入路径 |

## 3. 契约测试（`tests/test_state_ownership_contract.py`）

固化七条可判定规则：
1. **门控只读账本**：派发就绪判定只调用 `journal.exists()`，不得写入/清除账本；诊断副本问题数不参与派发就绪。
2. **运行意图单一权威**：游戏门禁判定只读取 `latest_fields['游戏派发控制']`，不改写任何本地意图字段；本地派发开关与游戏意图分离表达。
3. **只读快照不回写**：`hud_recommendation` 与 `IssueCollector.snapshot()` 为只读，消费方不产生权威状态变更。
4. **回执解释只读**：`interpret_observation()` 只读取回执批次和 matcher 快照；`Workbench` 仍是编排权威，解释结果不得反向改写 matcher 或账本。
5. **诊断不成为门禁**：生命周期诊断面板只读消费 `InputProtection.diagnostics()` 与 `foreign_cast_observed`；其他技能事件只标注“非本次输入归因”，不得自动暂停运行意图或扩大自动输入。
6. **可驱散观察单一权威**：游戏端 `Format10Dispel` 写入原生视觉格，桌面 `Format10Observer` 为帧级只读解码权威；不得把 `NATIVE_VISUAL` 伪装为 `PUBLIC`，不得把目标格放进增益维护入口或用目标代次充当每目标额度。
7. **发键节流时间戳不成为观察真值**：`_last_input_call_at` 仅由 `Workbench` 的输入结果回调写入，作为 `attempt_once` 的本机输入节奏参数；不得写回观察帧、账本或运行意图，也不得用于停止宏等其他输入路径。

## 4. 新增/修改状态的流程（写入约束）

1. 先在**本表**登记：写入权威、只读消费方、失效条件、禁止项。
2. 再在 `tests/test_state_ownership_contract.py` 增加对应契约断言。
3. 最后改代码；若某状态需要第二个写入方，必须在表中显式说明为何不构成双权威。

AGENTS.md 收录本约束指针（`## 状态所有权`），文档可独立回退，不影响运行。
