# 高级运行生命周期迁移对照矩阵

> 审计日期：2026-12-11　｜　对照基准：当前工作树 HEAD `2d529fc`；历史报告多使用 `3f93f4e`/2026-12-08 基线，本轮以当前源码为准。
>
> 本轮只读审计与离线测试；未修改生产运行逻辑、用户配置、正式版、协议或远端。仓库中已有的其他未提交改动属于先前任务，本轮未触碰。

## 一、等级定义与证据口径

| 等级 | 含义 |
| :--- | :--- |
| L0 | 未迁移：无配置字段、无 UI、无离线模型，产品路径明确不消费 |
| L1 | 配置兼容：旧字段可保留/导出，但运行入口阻断或忽略 |
| L2 | 界面兼容：UI 展示旧值并明确标注“未接入”，旧值不丢失但不可新增生效 |
| L3 | 离线模型及差分测试：纯函数/合成状态模型覆盖原版语义，零产品调用 |
| L4 | 已接入产品路径：产品运行代码真实引用，经合成事件、假输入器或 Qt offscreen 测试验证 |

**证据口径**：L4 只表示“已接入实验产品路径”，不表示游戏实机验收。Format 10 桌面端不能读取 `UnitCastingInfo`/`UnitChannelInfo`/`SpellQueueWindow`/`GetNetStats`/动作栏宏正文等原版游戏内 API；任何依赖读条进度预测、停止宏自动发键、受限战斗信息的等价迁移都不成立。

## 二、逐项对照（11 个指定维度）

> 表中“真实运行证据”列统一指本轮可核实的源码/离线证据；没有实机施法或真实 SendInput 证据的项目均明确写“无”。

| 编号 / 功能 | 1. 原版实现及准确源码位置 | 2. Next 对应实现 | 3. 当前迁移等级 | 4. 产品调用关系 | 5. 已有测试 | 6. 真实运行证据 | 7. 缺失原因 | 8. 可复用代码 | 9. 建议实施方式 | 10. 技术与规则边界 | 11. 验收标准 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| RT-01 普通读条尾部预派发 | `Dispatch.lua:438-475` 读 `SpellQueueWindow`+`GetNetStats`；`:589-705` `CastQueueWindow`/`TryCastQueue` 在尾部窗口预留下一跳并复用 `Request`；`:706-733` 成功后交换身份 | `offline_queue.py:5-38 cast_queue_candidate`；`offline_lifecycle.py:24-32 timing_window`、`:664-705 reserve_queue/promote_queue` | L3 | 全仓库仅离线/测试引用，`offline_queue.py` 零产品 import | `test_original_queue_differential.py`、`test_offline_lifecycle.py` | 原版 Lua 函数与纯函数合成状态差分；无实机 | 桌面端无读条进度、客户端队列窗口与网络补偿的公开等价数据 | `offline_queue.py`、`offline_lifecycle.py` 中的窗口/身份/usage/内部 CD 校验 | 维持 L3；如未来有游戏内派生公开布尔量，再走只读消费 | 不得估算读条剩余时间；不得把成功回执后推进冒充尾部预派发；不得扩大自动输入 | 产物继续声明“产品不支持”；测试保持原版差分一致；产品侧不得新增 `cast_queue_candidate` 调用 |
| RT-02 固定列表读条接续 | `Dispatch.lua:642-671` 按 `repeatCount` 算 nextIndex；`:673-705` 排队；`Sequence.lua:475-489` 成功后推进 | 产品 `list_loop.py:871-912 succeeded()` 是精确成功后步进；尾部窗口只在 `offline_queue.py:5-38` | L3（尾部）+ L4（成功后） | `Workbench.tick_sequence` 调用 `ListLoopRun.succeeded` | `test_list_loop.py`、`test_original_queue_differential.py` | 合成回执驱动步进；无尾部窗口产品证据 | 同 RT-01；成功驱动与预排队触发时序不同 | `ListLoopRun` 的重复数/usage/组推进；`offline_queue` 尾部模型 | 保留双层模型，文档中固定写“成功后推进” | 禁止把 L4 成功推进标签写成“读条接续已迁移” | 成功前一帧不得步进；精确失败后保留步骤；差分测试保持通过 |
| RT-03 APL 下一候选只读准备 | `Dispatch.lua:477-545 PrepareHandoff`、`:622-641` 复用快照；`APL/Engine.lua:166-182 QueueTargetIdentity/PrepareQueueCandidate` | `offline_queue.py:40-55 select_apl_preparation`（EXISTING/CACHED/NEW） | L3 | 零产品调用 | `test_original_queue_differential.py` | 合成快照分支差分；无真实 APL 尾部采样 | 桌面端不能在读条期间安全取得相同新鲜度/目标身份快照 | `select_apl_preparation` 三分支；`priority_preview.py` 只读求值 | 维持 L3；产品继续通过 `priority_preview.py` 做当前候选解释 | 候选准备不得发布 token、不得请求输入；旧快照过期必须回 UNKNOWN | 产品侧不出现 `select_apl_preparation` 调用；过期/目标变化分支返回 None |
| RT-04 技能组组内读条接续 | `Dispatch.lua:500-525,579-585`；`SkillGroups.lua:236-247 KeepAllowed` 在接续时复核维持条件 | `offline_queue.py:5-38` 含 `group_keep_allowed`；产品 `list_loop.py:735-763` 为每次重评的 maintain | L3（接续）+ L4（维持） | `Workbench` 调用 `ListLoopRun.prepare/_inspect_current` | `test_list_loop.py`、`test_original_queue_differential.py` | 合成帧下 maintain TRUE/FALSE/UNKNOWN 分支；无尾部窗口证据 | 同 RT-01；`KeepAllowed` 的短期快照缓存未完全等价 | `ListLoopRun._inspect_current`、离线 `group_keep_allowed` 校验 | 维持分层表述；不新增尾部自动派发 | maintain 未知时保留组，不按成功推进；FALSE 按 exit 处理 | 维持未知不清组；明确 FALSE 结束组；差异写入文档 |
| RT-05 技能组跨轮接续 | `Dispatch.lua:689-691` 轮尾设 `nextRound`；`Sequence.lua:352-363 PromoteQueuedRound` 成功后推进轮次 | `offline_queue.py:74-82,201-220` 镜像预排队；产品 `list_loop.py:815-829 _advance_group_step` 成功后 `round+=1` | L3（预排队）+ L4（成功后） | `Workbench` 成功后调用 `ListLoopRun.succeeded → _advance_group_step` | `test_list_loop.py`、`test_original_queue_differential.py` | 合成事件下的跨轮推进与队列预存轮换；无实机 | 预派发依赖读条尾部；产品侧只能等精确回执 | `ListLoopRun` 轮次/额度保留；`promote_queued_round` 离线函数 | 维持 L3/L4 混合标签；状态所有权表明确两种轮次推进入口 | 不得把“轮尾成功后推进”写成“队列跨轮已迁移” | 轮尾成功后保留额度并回到首步；未成功不得提前进下一轮 |
| RT-06 引导尾部接续 | `Dispatch.lua:556-588 ChannelTailAllowed` 校验 `UnitChannelInfo` 起止、无 cast、战斗中、下一跳合法；`:477-545` 预热 | `offline_queue.py:57-72 channel_tail_allowed` | L3 | 零产品调用 | `test_original_queue_differential.py` | 合成 `channel_start/end/receipt_start` 差分；无产品/实机证据 | 桌面端无引导进度公开帧 | `channel_tail_allowed` 纯函数 | 维持 L3；可提供只读“能力未接入”提示 | 不得反推引导终点；不得因此自动发键 | 所有不匹配身份/时间的合成状态返回 False |
| RT-07 当前施法身份沿用 | `SkillGroups.lua:88-127 ObserveStart`、`:129-184 AdoptCurrentCast`、`:221` 入组时调用 | `cast_history.py:141-191` 从公开事件建立 `active_cast`；`list_loop.py:423-580 _enter_group/_observe_adopted_cast` | L4 | `Workbench.tick_priority:2784-2786` 调用 `observe_edges`；`:2997-3083` 处理 adopted success/failure | `test_list_loop.py`、`test_cast_history.py`、`test_original_sequence_differential.py` | 合成 castGUID + 假输入器；无实机 | 无关键缺口；仅实机事件连续性未证明 | `CastHistory`、`ListLoopRun.adopted_cast` | 保留；增加真实事件字段契约测试 | 只读复用已发生事件，不重复发键；目标/会话/身份变化必须失效 | 沿用成功不重复输入；沿用失败不推进；会话变化需人工确认 |
| RT-08 确认成功 | `Sequence.lua:428-489 Handle(SUCCEEDED)` 校验 generation/index/serial/policy stamp/usage 后 `receiptSerial+1` 并推进 | `receipt_matcher.py:101-150` 匹配同 castGUID 终态；`workbench.py:2814-2902` 结清并推进 | L4 | `Workbench.tick_priority/tick_sequence` 直接调用 | `test_receipt_matcher.py`、`test_qt_workspace.py`、`test_original_sequence_differential.py` | 精确事件 + 假输入器 + 持久账本；无真实游戏验证 | 无 | `ReceiptMatcher`、`PendingJournal.resolve`、`CastHistory.mark_strategy_success` | 保留；继续复用现有匹配器 | 只有同 castGUID/技能/会话/序列连续时可确认；UNKNOWN 不得转成功 | 晚到、重复、跨技能终态均不推进；成功后才结算额度 |
| RT-09 确认失败与延迟重试 | `Dispatch.lua:1255-1299` 精确失败 → `Runtime:Suspend`+`DeferRetry`；`Runtime.lua:264-291` 区分 REEVALUATE/RETRY，`:781-782` 心跳放行 | `dispatch_outcome.py:20-36` 分类接口结果；`receipt_matcher.py:126-136,142-149` 标记失败；`workbench.py:2890-2902,3188-3196` 150ms 后重评 | L4（行为近似） | `Workbench` 直接消费失败回执并设置 `priority_retry_at` | `test_receipt_matcher.py`、`test_dispatch_failure_boundaries.py`、`test_qt_workspace.py` | 合成失败回执 + 延迟重评；无实机 | Next 没有原版 `retryClass` 显式字段，但 APL 从首项重评、列表保留当前步骤的行为已覆盖主要语义 | `receipt_matcher` 失败状态、Workbench 重试延迟、ListLoopRun 保留步骤 | 在文档/契约测试中写清“行为等价而非字段等价” | 失败不增加成功次数；组失败保留当前步骤；不把接口异常扩成系统失败 | 失败后至少 150ms 不重发；APL 从首项、列表从当前步 |
| RT-10 确认未发送 / 接口原生调用前拒绝 | `Dispatch.lua:920-977 Request` 在门禁失败时不生成 pending；`tek/src/engine.py:438-458 mapping_blocked` 回滚额度 | `dispatch_outcome.py:3-17,20-36` 区分 `NOT_CALLED`、`INTERFACE_REJECTED_BEFORE_NATIVE_CALL`；`workbench.py:598-608,2215-2235` 安全结清 | L4 | `Workbench` + `maintenance_journal` 直接调用 | `test_dispatch_failure_boundaries.py`、`test_maintenance_journal.py`、`test_input_protection.py` | 假输入器明确未调用/拒绝；无真实 SendInput | 无 | `PendingJournal.resolve_not_called/resolve_rejected_before_native` | 保留；禁止把接口拒绝计系统失败 | 仅在调用栈确认未调用时结清；持久记录无法安全结清时保持锁 | 未发送不推进步骤；不消耗失败预算；记录可审计 |
| RT-11 已起手终态未知 / 输入接口结果未知 / 人工归因不确定 | `Runtime.lua:55-64,157-177` 退休旧身份；`Dispatch.lua:1093-1325` 用公开身份 retirement 防重复；`Sequence.lua:228-248` 跨 generation retirement | `receipt_matcher.py:19-33,41-150` AMBIGUOUS/UNSTARTED_TERMINAL；`workbench.py:2178-2254,2360-2389` 未知独立保留；`maintenance_journal.py:157-267,377-386` | L4 | Workbench 全链路调用；`CastHistory`/`IssueCollector` 只读副本 | `test_receipt_matcher.py`、`test_maintenance_journal.py`、`test_issue_collector.py`、`test_qt_workspace.py` | 合成晚到事件/人工代次变化/持久锁；无实机 | 无关键缺口；真实 750ms 无起手证明条件严格依赖帧新鲜度与事件序号 | `ReceiptMatcher.diagnostic_fields`、`PendingJournal.defer_unconfirmed` | 保留“不转成功/不自动清锁”；继续用严格 `_no_start_retry_block` | 不把 UNKNOWN 转成功或失败；接口已接受但游戏结果未知只保留核查记录 | AMBIGUOUS/UNKNOWN 不推进；核查只标注不补成功；旧记录不过期删除 |
| RT-12 物理输入保护与人工按键接管 | `tek/src/physical_input.py:142-385` `PhysicalInputPause` 状态机；`:664-791` `WindowsPhysicalInputMonitor`；`tek/src/engine.py:92-130,207-247,313-345` 双次门禁 + manualEpoch；`safety_gate.py:120-278` | `input_protection.py:1-14` 直接 import 原版 `PhysicalInputPause`、`WindowsPhysicalInputMonitor`、`SemiAutoTrigger`、`WindowsForegroundDetector`、`WindowsSendInputDispatcher`；`:68-175` start/observe_frame/preflight/recheck | L4 | `Workbench.arm_*` 启动，`tick_*` 读取 guard.epoch 并 preflight/recheck | `test_input_protection.py`、`test_dispatch_failure_boundaries.py`、`test_qt_workspace.py` | 假输入器 + 合成监控状态；无真实按键注入验收 | 无 | 原版 TEK 组件直接复用，无重写 | 保持复用，不另造保护锁 | 不放宽现有 manual epoch/freshness/replay guard；不绕过前台/窗口身份 | 人工按下时阻断自动输入；恢复必须满足新鲜帧；异常锁仅用户核查后解除 |
| RT-13 游戏内人工施法接管（`takeover` / `ObserveTakeover`） | `Runtime.lua:42` 兼容 `takeover=pause/continue`；`:468-472` 非当前技能 `UNIT_SPELLCAST_SENT` 记录并在 pause 时 Stop；`Sequence.lua:382` 每个事件调用 | 未发现 `takeover` 配置字段、UI 或产品分支；`receipt_matcher.py:89-96` 只把其他技能记为 `foreign_cast_observed` 诊断，`workbench.py:2264-2265` 用它阻止“无起手”重评 | L0（无配置/无生命周期） | 无产品接管分支；仅有只读诊断 | 未见接管专项测试 | 诊断字段在回执测试中可见；不是接管证据 | 原版字段未被 Next 方案模式保留；Format10 事件环可用于只读诊断但不暂停意图 | 待确认后再决定是否以“只读提示 + 用户手动停止”实现；本轮不改配置模型 | 不扩大自动停止；不能把其他技能事件等同于用户主动接管；不可绕过物理输入保护 | 文档明确声明未保留/未接入；若未来实现，必须新增兼容测试且不得自动发停止键 |
| RT-14 独立停止宏身份与生命周期 | `ActionSources.lua:59-67` 校验宏名 `Stop`、正文 `/stopcasting`；`Dispatch.lua:1328-1412` 扫 8 个动作栏并核验实际绑定；`:1381-1392` 发键前重复核验；`Transport.lua:21-80` 发布 stop 序列 | 未发现 `stopMacroSlot`/宏身份/`GetActionInfo` 等价处理；`offline_queue.py:125-192` 用合成 `stop_macro_configured/macro_unique/binding_valid` 建模 | L0（停止宏本身）+ L2/L3（行为字段/离线） | 产品不调用停止宏；行为字段被能力表阻断 | `test_original_queue_differential.py` 覆盖离线模型 | 合成模型差分；无产品/实机 | 桌面端动作栏 API 与宏正文不可公开等价；发停止键属扩大外部输入 | `PreemptionSimulation` 可作知识存档 | 维持不接入；仅提供只读提示和用户主动游戏内操作 | 不自动向动作栏发 `/stopcasting`；不读取受限内存；用户已有字段不得静默删除 | 产品代码无停止宏发键路径；UI/文档明确“未接入” |
| RT-15 抢占候选与 .5s/.15s 窗口 | `Dispatch.lua:1443-1483 PreemptCandidate`、`:1506-1569 PreemptTick` 候选确认、尾部保护、停止宏唯一性、4096 序列上限 | `condition_capabilities.py:140-142` 仅 False 支持；`workbench.py:868-871,1251-1293` UI 标未接入并阻断新增；`offline_queue.py:84-192` 完整离线镜像 | L2 + L3 | 无产品抢占执行；预览返回 UNKNOWN | `test_condition_capability_registry.py`、`test_priority_preview.py`、`test_original_queue_differential.py` | 合成候选/时序差分；无实机 | 同 RT-14；且需实时读条身份 | `PreemptionSimulation`、`preempt_candidate`、`waiting_preempt_receipt` | 保留旧值、禁止新值、只读诊断；不实现外部自动中断 | 不擅自关闭用户已有抢占配置；不得扩大自动输入；旧值必须继续显示并阻断运行候选 | 旧 `preempt=true` 导入后保留但预览 UNKNOWN；产品无停止宏发键调用 |
| RT-16 抢占后 followup | `Dispatch.lua:1010-1023 WaitingPreemptReceipt`（0.75s）；`:1484-1505 PreemptFollowupCandidate`；`:1093-1120` 事件确认/失败处理 | `offline_queue.py:158-199 observe_channel_end/observe_cast_failure/followup_candidate/waiting_preempt_receipt` | L3 | 零产品调用 | `test_original_queue_differential.py` | 合成 followup 窗口差分；无产品证据 | 依赖 RT-14/15 前置，产品路径不存在 | 离线 followup 模型 | 维持 L3；不得因 offline 模型存在放开 UI | 不自动重发停止后的候选；不把其他技能终态据为己有 | 产品无 followup 发键；离线窗口边界与差分一致 |
| RT-17 紧急策略与 after=exit | `APL/Custom.lua:606-621 CleanBehavior` 校验字段；`Maintenance.lua:109-117,134-147` emergency 优先、成功后 `after=exit` 标记退出组；`CustomAPLEditor.lua:394-396` 有 UI | `condition_capabilities.py:142-143` 仅 `emergency=false`、`after=resume`；`workbench.py:870-871,1281-1283` 标未接入；`priority_preview.py:148-153` 阻断 | L2 | 无产品紧急分支；旧值只读保留 | `test_condition_capability_registry.py`、`test_priority_preview.py`、`test_original_strategy_differential.py` | 合成策略差分；无紧急运行证据 | 原版紧急依赖抢占/中止载体，Next 不允许该载体 | `set_behavior` 的旧值保留、`is_mode_value_supported` 门禁 | 维持阻断；可用合法 continuous 高优先级规则近似但不得称等价 | 不扩大自动输入；旧配置不能静默清空 | 旧值可保存/导出但不可形成候选；UI 明确未接入 |
| RT-18 after=resume | `APL/Custom.lua:612,617,621` 默认 resume；`Maintenance.lua:72-86` 恢复原序列 | `condition_capabilities.py:143` 支持 resume；产品没有紧急/抢占触发源 | L4（字段能力，无触发源） | `Workbench` 正常恢复路径消费 resume 语义 | `test_condition_capability_registry.py` | 字段能力测试；无紧急触发后恢复的实机证据 | 载体缺失，不是 resume 本身缺失 | 能力表、暂停恢复路径 | 保持；文档必须加“无实际紧急触发场景” | 不得把字段支持写成紧急生命周期已迁移 | resume 值可用；紧急触发源不存在时不会产生恢复动作 |

## 三、状态所有权结论

| 状态域 | 原版权威 | Next 权威 | 只读/诊断副本 | 结论 |
| :--- | :--- | :--- | :--- | :--- |
| 运行意图 | `Runtime.intent/state` | `Workbench.priority_active` + 暂停快照 | HUD 状态、状态栏文案 | 单一权威在 Workbench 编排层；dispatch_readiness 只判断 |
| 回执状态 | `Engine.receiptSerial/associations/seen` + `Dispatch.initiation/castQueue` | `ReceiptMatcher.state/cast_token` + `PendingJournal.active` | `IssueCollector`、审计日志 | 产品权威拆分清晰；未确认记录不能被日志替代 |
| 列表/技能组 | `Engine.index/groupRun` + `SkillGroups` | `ListLoopRun.index/group_run/phase` | `priority_group_step_index` 等编排索引 | Workbench 持索引，ListLoopRun 持状态；不得两处同时推进 |
| 人工操作 | `PhysicalInputPause` + `Runtime.ObserveTakeover` | `InputProtection.guard`；游戏内接管未接入 | `manual_epoch`、`foreign_cast_observed` | 物理与游戏内接管必须分开声明 |
| 失败原因 | `Dispatch.Event` 事件分类 + `Runtime.Suspend` reason | `dispatch_outcome` + `ReceiptMatcher.failure_code` + Workbench status | IssueCollector 分类 | 已有分类够用，不建议新增状态机 |
| 历史证据 | `Engine.Log/trace` | `CastHistory`、`PendingJournal`、`IssueCollector` | Qt 状态栏/HUD | 历史副本不能反向成为运行权威 |
| 能力声明 | UI + 配置 | `condition_capabilities.py` + `advanced_notice` + `priority_preview` | 文档矩阵 | 统一能力表是唯一入口，调用点不得各自放宽 |
| 只读高级模型 | 无 | `offline_queue.py`、`offline_lifecycle.py` | 差分测试 | 零产品调用必须保持，避免伪装迁移 |

## 四、历史文档一致性核对

- `FEATURE_PARITY_MATRIX.md` 与 `ADVANCED_LIFECYCLE_AUDIT.md` 的核心等级与当前源码一致：F-09～F-18 多为 L2/L3，F-21 为 L4。
- `ADVANCED_LIFECYCLE_GAP_ANALYSIS.md` 对“公开 API 不可得/合规边界”的归因仍成立；其“已迁移 L4 都消费已发生公开事件”的总结准确。
- `FEATURE_PARITY_ROADMAP.md` 仍把读条尾部/抢占的产品化前提写为“新协议或实机验证”，与当前源码一致。
- `ORIGINAL_APL_PARITY_MATRIX.md` 对抢占/紧急/退出未迁移的描述准确；对技能组高级行为的措辞偏保守，但不是过度宣称。
- `TEFN_RUNTIME_LIFECYCLE_MATRIX_2026-12-08.md` 对暂停/停止/重置/目标边界的描述仍成立；未覆盖 `takeover` 字段缺失这一新发现。
- 未发现历史文档把 `offline_queue.py` 写成产品已接入；未发现静默删除高级字段。

## 五、本轮结论

1. 五类功能中没有可用的“再实现一遍原版算法”路径。真正达到 L4 的只有：成功/失败回执、物理输入保护、当前施法身份沿用、成功后跨轮/维持；这些都消费已发生公开事件或复用成熟的 TEK 组件。
2. `takeover` 配置与游戏内人工施法接管未保留，历史文档也未准确声明；这是本次审计新增缺口，应在后续阶段单独确认是否只做只读诊断。
3. 停止宏与抢占不应产品化；保留配置/UI/离线模型即可。
4. Workbench 不需要为统一架构新增大型服务；应把编排权明确留在 Workbench，复用现有纯逻辑模块并补契约测试。

## 六、本轮离线测试记录

从 `experiments/tef-next-mvp` 运行 21 个定向测试文件（原版队列/运行时/Sequence/策略/维护差分、离线生命周期、回执匹配、施法历史、列表与技能组、触发额度、优先级预览、能力注册表、持久账本、派发就绪/失败边界、输入保护、Qt offscreen、状态所有权、技能资格、问题收集）：

- 环境：`QT_QPA_PLATFORM=offscreen`；系统 Python 3.13；`PYTHONPATH` 含 `tek_next`、实验目录与仓库根。
- 结果：**1543 passed / 0 failed / 43.04s**。
- 证据边界：这些测试使用合成状态、原版 Lua 差分、假输入器和 offscreen Qt；不代表实机施法、真实 SendInput 或游戏端回执验收。
