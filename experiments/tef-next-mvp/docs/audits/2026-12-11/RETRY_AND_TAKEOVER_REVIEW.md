# 失败重试、运行恢复与人工接管复核

> 审计日期：2026-12-11　｜　范围：原版 `Runtime.DeferRetry/RetryReady/ObserveTakeover`、TEK 输入保护、Next 回执与持久记录链路。
>
> 结论先行：Next 已把“接口结果”和“游戏公开回执”分开，保留 UNKNOWN，不把未知转成功/失败，也没有自动清除真实未决记录。主要缺口是原版 `takeover` 配置未保留，以及同一套回执解释在 APL/列表两处重复编排。

## 一、十类结果语义逐项核对

| 结果类别 | 原版实现与位置 | Next 对应实现 | 等级 | 产品调用 | 已有测试 | 真实运行证据 | 缺失原因 | 可复用代码 | 建议实施方式 | 技术与规则边界 | 验收标准 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 确认成功 | `Sequence.lua:428-489` 精确 `SUCCEEDED` + association + policy stamp + usage context 后推进；`Runtime.lua:257-261` 完成/待命 | `receipt_matcher.py:142-149` 同 castGUID 成功；`workbench.py:2814-2865,3160-3182` 结清并推进 | L4 | 是 | `test_receipt_matcher.py`、`test_qt_workspace.py`、`test_original_runtime_lifecycle.py` | 合成事件+假输入器+offscreen；无实机 | 无 | `ReceiptMatcher`、`PendingJournal.resolve`、`ListLoopRun.succeeded` | 保持；把重复解释抽为纯 helper（不新增服务） | 成功必须由同 castGUID/技能/会话/序号连续确认；人工外技能不算成功 | 成功才推进额度/游标；重复成功不二次推进 |
| 确认失败 | `Dispatch.lua:1255-1295` 当前 association 精确失败 → `Runtime:Suspend/DeferRetry`；`Sequence.lua:415-423,436` 失败身份不用于成功 | `receipt_matcher.py:126-149` FAILED；`workbench.py:2890-2902,3188-3196` 150ms 后重评 | L4 近似 | 是 | `test_receipt_matcher.py`、`test_dispatch_failure_boundaries.py` | 合成失败回执 | 没有原版 `retryClass` 显式字段 | 失败状态 + 重试延迟 + 保留步骤 | 文档注明“行为近似、字段不等价” | 失败不消耗父额度；组内失败保留当前步 | 失败后延迟内不重发；APL 从首项、列表从当前步 |
| 确认未发送 | `Dispatch.lua:920-977 Request` 门禁失败不生成 pending；`tek/src/engine.py:438-458` `mapping_blocked` 回滚频率槽 | `dispatch_outcome.py:3-17,20-36`；`workbench.py:598-608,2215-2235`；`maintenance_journal.py:213-227` | L4 | 是 | `test_dispatch_failure_boundaries.py`、`test_maintenance_journal.py` | 当前调用栈 + 假输入器 | 无 | `PendingJournal.resolve_not_called` | 保持 | 只有当前栈证明未调用才能结清；记录写失败则保留锁 | 未发送不计成功、不计系统失败、不推进 |
| 确认未起手 | 原版用 `UNIT_SPELLCAST_SENT/START` 建立 initiation；无起手时不确认成功/失败（`Dispatch.lua:1233-1254`） | `workbench.py:2255-2359 _no_start_retry_block/retry_after_no_start_timeout`：750ms 空闲、事件序号不变、人工 epoch 不变、记录处于 INPUT_CALLING、方案未变、动作身份唯一、preflight 通过 | L4 | 是 | `test_dispatch_failure_boundaries.py`、`test_qt_workspace.py`、`test_attack_confirmation.py` | 合成帧 + 假输入器 | 条件严格但原版无等价超时概念，属 Next 产品决定 | `ReceiptMatcher.last_sequence/cast_token` + journal | 保持严格条件；不得放宽为“看起来没施法” | 不允许凭单次空闲帧确认未起手；外部技能事件、会话变化均阻断 | 任一条件不满足走 UNKNOWN 人工核查；满足才结清 NO_START_TIMEOUT |
| 已起手但终态未知 | `Dispatch.lua:1222-1232` 保留当前 initiation；`Sequence.lua:274-283 RecommendationLocked`；`Runtime.lua:419-430 Intervene(recover)` 人工放弃未知且不计成功 | `receipt_matcher.py:79-99` 连续事件/身份冲突判 AMBIGUOUS；`workbench.py:2360-2389,2244-2248` 等待或保留核查 | L4 | 是 | `test_receipt_matcher.py`、`test_maintenance_journal.py` | 合成晚到/冲突事件 | 无 | `ReceiptMatcher.diagnostic_fields`、`PendingJournal.defer_unconfirmed` | 保持；人工核查只标注不补成功 | 不自动清真实未决；不把晚到终态套到新请求 | AMBIGUOUS 不推进；核查后旧结果仍未知 |
| 输入接口调用结果未知 | `tek/src/engine.py:384-436` 异常/部分发送保留频率槽并计数系统失败；`:355-357` 停止序列一旦尝试即封存 | `dispatch_outcome.py:6-9,20-36` 四种接口未知；`input_protection.py:198-214` 分类并记录失败；`workbench.py:610-619,2236-2253` 独立 UNCONFIRMED | L4 | 是 | `test_input_protection.py`、`test_dispatch_failure_boundaries.py` | 假 dispatcher 异常/部分发送 | 无 | `classify_dispatch_result`、失败跟踪器 | 保持；UI 文案继续区分接口未知与游戏未知 | 接口接受不等于游戏成功；部分发送不得重发 | UNKNOWN 只进核查记录，不推进；异常达阈值锁定需人工恢复 |
| 人工操作导致归因不确定 | `physical_input.py:216-385 manualEpoch/replay guard`；`tek/src/engine.py:313-345` 双次检查；`Runtime.lua:468-472 ObserveTakeover` | `receipt_matcher.py:47-50` manual_clear 检查；`workbench.py:2790-2796,3142-3148` 用 guard.epoch 判定；`:2264-2265` foreign_cast 阻止无起手重评 | L4（物理）/ L0（游戏内 takeover） | 是（物理）；无（takeover） | `test_input_protection.py`、`test_receipt_matcher.py` | 合成 epoch 变化；无游戏内接管测试 | `takeover` 字段未保留，游戏内人工施法不会停止意图 | `manual_epoch`、`foreign_cast_observed` 只读诊断 | 先补文档声明；是否实现只读接管提示需用户确认 | 人工持有输入时禁止自动输入；其他技能事件不能自动归因本次 | epoch 变化 → AMBIGUOUS/核查；不自动停止、不自动恢复 |
| 持久化错误 | 原版没有桌面持久账本；`Engine.Log` 只是诊断，不控制运行 | `maintenance_journal.py:157-211,240-267` 原子替换/fsync；`workbench.py:598-619,2236-2253,2331-2339` 日志/记录写失败即保留锁或停止 | L4 | 是 | `test_maintenance_journal.py`、`test_issue_collector.py` | 临时目录文件测试 | 无 | `PendingJournal`、SessionLog | 保持“持久化失败优先于继续运行” | 不得因日志写成功宣称输入成功；损坏记录不得自动清空 | 写入失败保留原锁；损坏记录提示人工核查 |
| 运行意图变化 | `Runtime.lua:157-178 Stop`、`:292-305 Suspend`、`:319-336 SetIntent`；`Sequence.lua:228-273 Invalidate/Pause/Resume/Reset` | `workbench.py:2056-2114 pause/stop`；`list_loop.py:85-212`；`dispatch_readiness.py:33-79` | L4 | 是 | `test_original_runtime_lifecycle.py`、`test_qt_workspace.py` | 合成生命周期+offscreen | 原版 gateRound/world 语义部分不可得 | `ListLoopRun.pause/resume/reset`、暂停快照 | 保持；不要新增第二意图权威 | 暂停保留进度，停止按未决输入决定组状态；配置变化停止旧运行 | 暂停不清额度；停止不伪造重置；未决输入仍保留 |
| 观察暂时不可用 | 原版依赖 `S.Public/S.Resolve` 与 `APL.State` 三态；缺失保持 UNKNOWN（`Runtime.lua:669-676`） | `dispatch_readiness.py:82-99` 游戏门禁；`input_protection.py:76-98,127-139` 帧新鲜度；`receipt_matcher.py:47-54` 事件连续性 | L4 | 是 | `test_dispatch_readiness_differential.py`、`test_input_protection.py`、`test_receipt_matcher.py` | 合成帧过期/会话不匹配 | 无 | 现有三态判断 | 保持；观察恢复后重新采样，不补写历史 | 过期帧不得发键；事件环缺口判 AMBIGUOUS | 缺帧/旧帧/身份版本错误均阻断或 WAIT |

## 二、重试语义对照

### 原版

- `Runtime:DeferRetry`（`Runtime.lua:271-279`）只缓冲“同一步重试”：APL 用 `REEVALUATE`，固定列表用 `RETRY`；delay 来自 `db.dispatch.retryDelay`，上限 .5s。
- `Runtime:RetryReady`（`:280-291`）用 engine/generation/index/serial 四元组确认缓冲仍有效；时钟未知或倒退保持未知。
- `Timing:RetryDecision`（`:828-836`）把“有当前 initiation/pending、非 intent、standby/blocked”映射为 WAIT/REEVALUATE/READY，避免重试与在途回执竞争。
- `OnDispatchFault`（`:264-268`）只有 `CONTINUOUS_FAILURE_STOP` 进入挂起重试，其他原因升级为 Fault。
- 失败事件侧（`Dispatch.lua:1266-1295`）只有当前精确 association 的失败才退休身份；同 ID 无关联失败忽略。

### Next

- `dispatch_outcome.py` 把接口层结果分成 NOT_CALLED / INPUT_CALLING / ACCEPTED_GAME_PENDING / PARTIAL_UNKNOWN / EXCEPTION_UNKNOWN / REJECTED / REPORTED_FAILURE_UNKNOWN。
- `receipt_matcher.py` 把游戏层结果分成 PENDING / SUCCEEDED / FAILED / AMBIGUOUS / IDLE。
- `workbench.py` 在精确失败后设置 `priority_retry_at`（成功 50ms、失败 150ms），APL 从首项重评、列表保留当前步；未确认输入独立走 `defer_unconfirmed`，不自动重发。
- `PendingJournal` 的 `INPUT_CALLING → INPUT_UNKNOWN` 阶段在持久化层保留外部操作可能性；只有可证明未调用或精确回执/无起手超时才能结清。

**结论**：Next 没有原版 `RetryReady` 的四元组缓冲对象，但通过“精确回执 + request id + journal + retry_at + 当前配置匹配”实现了同等防重复语义。该差异应写入文档，不应通过新增状态机补字段。

## 三、人工接管：必须分开的两类状态

| 类型 | 原版 | Next | 当前结论 |
| :--- | :--- | :--- | :--- |
| 物理输入所有权 | `PhysicalInputPause.MANUAL_HELD/RELEASE_DELAY/WAIT_FRESHNESS/REPLAY_GUARD`；`WindowsPhysicalInputMonitor` 注入事件过滤；TEKEngine 发键前后两次 manual epoch 检查 | `input_protection.py:9,29-40` 直接复用原版组件；`:159-175 preflight/recheck`；Workbench 在封存时记录 `guard.epoch()` | L4，且属于直接复用，不应重写 |
| 游戏内人工施法 | `Runtime.ObserveTakeover` 记录非当前技能 `UNIT_SPELLCAST_SENT`，`takeover=="pause"` 停止；`Sequence.lua:382` 每事件调用 | 未发现 `takeover` 字段或对应产品分支；`ReceiptMatcher.foreign_cast_observed` 仅阻止无起手重评 | L0。历史文档未准确声明，需要补充 |

**边界**：不能把“观察到其他技能事件”直接等同于“用户主动接管”；不能因此自动发停止宏。若未来实现，优先形态是只读提示 + 用户手动暂停/停止，并保持物理输入保护不变。

## 四、重复状态、持久化、日志与 UI 业务逻辑检查

| 检查项 | 结论 | 证据 |
| :--- | :--- | :--- |
| 重复状态所有权 | 未发现第二套运行意图；Workbench 是编排权威，ListLoopRun/ReceiptMatcher/PendingJournal 各自持有明确子状态 | `workbench.py:75-92`、`list_loop.py:22-49`、`maintenance_journal.py:29-45` |
| 重复持久化 | 同一请求一个 request_id 贯穿 seal → before_input_call → outcome → receipt resolution；未发现并行双账本 | `workbench.py:2934-2962,2814-2823`、`maintenance_journal.py:157-248` |
| 重复日志 | 审计日志与 IssueCollector 是不同用途；问题库只做诊断副本，不改运行意图 | `workbench.py:598-652`、AGENTS.md 2026-12-09 条目 |
| UI 层业务逻辑 | `priority_preview.py`、`dispatch_readiness.py`、`condition_capabilities.py` 已抽出纯判断；Workbench 仍承担编排，但不再承担大部分资格/门禁计算 | `dispatch_readiness.py:1-5`、`priority_preview.py:148-153` |
| 不必要保护锁 | 未发现为正常游戏行为新增锁；未确认输入锁只覆盖可能已调用外部输入的情况 | `maintenance_journal.py:188-211`、AGENTS.md 2026-12-09/10 决定 |
| 历史未决自动清除 | 没有；核查只标注，不补成功，不自动启动 | `workbench.py:635-652`、`maintenance_journal.py:377-405` |

## 五、离线回放验证建议

本轮只运行既有离线/差分测试，未新增生产代码。建议后续将“十类结果”固化为参数化回放清单：

1. 成功：同 castGUID 成功终态 → 推进且不重复。
2. 失败：同 castGUID 失败终态 → 保留步骤、延迟重评。
3. 未发送：NOT_CALLED → 结清、不消耗失败预算。
4. 未起手：750ms + 全条件满足 → NO_START_TIMEOUT；任一条件不满足 → UNCONFIRMED。
5. 已起手终态未知：cast_token 存在但无终态 → AMBIGUOUS/等待。
6. 接口结果未知：PARTIAL/EXCEPTION → 独立记录，失败预算按规则。
7. 人工归因不确定：epoch 变化或 foreign cast → 不归因、不自动重评。
8. 持久化错误：日志或 journal 写失败 → 保留原锁。
9. 意图变化：暂停/停止/方案变化 → 不继续推进旧请求。
10. 观察不可用：旧帧/环缺口/版本不支持 → WAIT 或 AMBIGUOUS，不发键。

验收应逐类断言：成功计数、游标、journal 状态、审计事件、UI 文案、是否进入输入器。
