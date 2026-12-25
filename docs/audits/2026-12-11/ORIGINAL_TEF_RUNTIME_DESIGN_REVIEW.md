# 原版 TEF/TEK 运行设计复核

> 审计日期：2026-12-11　｜　源码基准：当前工作树 `Tactic Echo Forever/`、`tek/src/`
>
> 本文件只评价原版设计，不提出在 Next 复刻游戏内算法的方案。准确行号以本轮读取的源码为准。

## 一、总体设计判断

原版把“运行意图、引擎游标、传输请求、公开事件回执、技能组上下文、使用额度、配置清理”分给不同对象，核心模式是：

1. **Runtime 是唯一意图所有者**：`Runtime.lua:2` 持有 `intent/state/requestSerial/cycle`；`Stop/Suspend/Reconcile` 决定何时允许 Engine 继续。
2. **Engine 是序列状态所有者**：`Sequence.lua:219-227` 构造 `generation/index/stepCasts/receiptSerial/associations/seen`；`Invalidate` 在 `:228-248` 退休旧身份并提升 generation。
3. **Dispatch 是请求与抢占协调者**：`Dispatch.lua:920-977 Request` 生成唯一 pending；`:1093-1325 Event` 只对精确公开身份归因；`:1328-1589` 处理停止宏与抢占。
4. **SkillGroups 是组状态机**：`SkillGroups.lua:58-87 Begin`、`:88-128 ObserveStart`、`:129-184 AdoptCurrentCast`、`:185-247 Refresh/KeepAllowed`。
5. **TEK 桌面运行器用双次门禁保护人工所有权**：`tek/src/engine.py:245-247` 初次 manual gate，`:313-345` 发键前再次检查 hook/epoch/guard。

这套设计的关键不是“功能多”，而是**每次外部动作和每次状态推进都有明确身份与代次**。Next 能迁移的正是身份消费与权责划分，不能迁移的是游戏内私有时序数据。

## 二、模块职责边界

| 模块 | 权威状态 | 关键入口 | 失效机制 | 对 Next 的启示 |
| :--- | :--- | :--- | :--- | :--- |
| `Runtime.lua` | `intent/state/reason/retryWait/targetChangePending/gateRound/hudShot` | `:157-178 Stop`、`:264-291 OnDispatchFault/DeferRetry/RetryReady`、`:292-305 Suspend`、`:468-472 ObserveTakeover`、`:605-826 Reconcile` | 配置变化、保存、编辑、目标/世界/战斗变化、引擎异常都经 Runtime 收口 | 不要把 HUD 或日志当作运行意图权威；暂停和停止必须语义分离 |
| `Sequence.lua` | `generation/index/receiptSerial/associations/seen/usageProgress` | `:228-248 Invalidate`、`:274-293 RecommendationLocked/ReplaceRecommendation`、`:313-327 SkipUnavailable`、`:352-363 PromoteQueuedRound`、`:364-491 Handle` | generation + serial + policyStamp + usageContext 四重校验；失败/成功 tombstone 有界 | 精确成功后才推进；未知/重复/旧代次不得推进 |
| `SequenceUsage.lua` | `usage/targets/combatUsed/epoch` | `:4-27 ClearUsage/target identity`、`:49-93 UsageEligibility/MarkUsage`、`:93-134 PrepareUsage` | 目标代次、战斗 epoch、generation/serial 上下文变化即撤销 | 目标代次不是 GUID，只能做范围隔离 |
| `Dispatch.lua` | `pending/initiation/castQueue/handoff/channelReceipt/preemption/preemptReceipt` | `:438-475 TimingWindow`、`:477-545 PrepareHandoff`、`:589-705 CastQueueWindow/TryCastQueue`、`:920-977 Request`、`:1010-1023 WaitingPreemptReceipt`、`:1093-1325 Event`、`:1328-1589 Stop/Preempt` | 所有队列/抢占都绑定 generation/index/serial/guid/target；4096/256 容量上限 | 预派发强依赖游戏内 API；身份校验逻辑值得保留在离线模型 |
| `SkillGroups.lua` | `groupRun/groupConsumed/groupKeepSnapshot/groupObservedCast` | `:58-87 Begin`、`:129-184 AdoptCurrentCast`、`:185-235 Refresh`、`:236-247 KeepAllowed` | 目标变化、维持条件 FALSE/未知、generation/serial 变化都恢复组 | “读取已发生公开起手并沿用”可在桌面端等价实现 |
| `APL/Custom.lua` | `behavior/policyRecords/policyContext/policyProgress` | `:606-621 CleanBehavior`、`:627-635 LifecycleContext`、`:648-715 Observe/PolicyAllowed/PolicySucceeded` | edge/combat/target 触发按策略记录消费；诊断读只读快照不重新授权 | 行为字段要作为配置保留，能力支持由独立能力表决定 |
| `APL/Engine.lua` | `aplSnapshot/aplPreviewSnapshot/aplCandidate` | `:166-182 QueueTargetIdentity/PrepareQueueCandidate`、`:211-261 Allowed` | generation/receiptSerial/revision/sample age 五重过期检查 | 只读候选准备不能授予输入资格 |
| `Transport.lua` | `sequence/stopSerial/blocks` | `:21-80 Encode/Paint` | stop 序列尝试后封存；paint 前复核 | 停止宏是一次性身份序列，不是普通技能宏 |
| `ActionSources.lua` | 动作栏目录 | `:59-67 StopMacro`、`:105-115 Action`、`:117-145 BarSpellCatalog` | 宏名、正文、槽位、标签、技能引用均需公开可验 | 桌面端没有等价公开数据，不能凭按键名假定宏身份 |
| `tek/src/physical_input.py` | `PhysicalInputPause` 五阶段状态机 + monitor 生命周期 | `:142-385`、`:664-791` | held inputs、release delay、freshness frames、replay guard、manualEpoch | Next 已直接复用，这是最成功的原版组件迁移 |
| `tek/src/engine.py` | 桌面帧处理结果 | `:92-112 hook gate`、`:114-130 manual gate`、`:185-205 dispatch result`、`:207-486 process_frame` | 发键前后双次检查；异常/部分发送不重发；配置错误不扩成系统失败 | 保留“人工优先、失败不误升级、停止只尝试一次”的判定 |

## 三、五类高级生命周期的原版语义

### 1. 预派发与接续

- 正常读条：`Dispatch.lua:589-672` 只在当前 `initiation` 存在、读条字段公开、无引导、剩余时间落在 `TimingWindow` 内、下一跳合法时开窗；`:673-705` 才生成 `castQueue` 并走 `Request(true, q)`。
- 窗口由 `Dispatch.lua:438-475` 计算：客户端 `SpellQueueWindow`、配置 lead、可选网络补偿、上限 .5s。
- APL 候选准备是只读采样：`Dispatch.lua:477-518` 和 `APL/Engine.lua:174-182`，不发布 token、不推进计数。
- 技能组内/跨轮接续分别受 `SkillGroups.KeepAllowed`（`:236-247`）和 `Sequence.PromoteQueuedRound`（`:352-363`）约束。
- 引导尾部 `Dispatch.lua:561-588` 额外要求 `UnitChannelInfo` 的 `startMS` 与回执一致、`UnitCastingInfo` 无数据、下一跳合法。
- 当前施法沿用 `SkillGroups.lua:129-184` 是“读已发生事件”，与上述预测型能力不同。

**设计复核**：原版把“候选准备”和“输入请求”严格分离，预派发请求仍走统一 `Request` 门禁，成功后由 `SequenceSucceeded` 交换身份。这是一套自洽的游戏内方案，但依赖桌面端不可得的公开数据。

### 2. 失败重试与恢复

- Runtime 只把 `CONTINUOUS_FAILURE_STOP` 解释为“挂起并延迟重试”（`Runtime.lua:264-268`）；其他原因升级为 Fault/Stop。
- `DeferRetry`（`:271-279`）按 APL/固定列表选择 `REEVALUATE`/`RETRY`，缓冲只延后同一步，不计成功、不推进序列。
- `RetryReady`（`:280-291`）用 engine/generation/index/serial 四元组确认缓冲仍属于当前尝试；时钟未知或倒退保持未知。
- `Dispatch.lua:1266-1295` 只对当前 association 的精确失败退休身份并调用 `runtime:DeferRetry()`；同 ID 的无关联失败被忽略。
- `Sequence.lua:415-423` 对 FAILED/INTERRUPTED 只标 `a.failed=true`，成功路径 `:436` 明确跳过失败身份。
- TEK 桌面运行器把接口结果分类为 `success/system_failure/mapping_blocked`（`tek/src/engine.py:185-205`）：dry-run 是模拟成功，未知键映射是配置阻断，不消耗失败预算。

### 3. 人工接管

- 物理输入：`PhysicalInputPause` 不把人工输入当异常；持有输入时进入 `MANUAL_HELD`，松键后经过 `RELEASE_DELAY → WAIT_FRESHNESS → REPLAY_GUARD → DISPATCHABLE`（`physical_input.py:150-154,216-385`）。注入事件被忽略并计数。
- 游戏内施法：`Runtime.lua:468-472` 发现非当前步骤的 `UNIT_SPELLCAST_SENT` 后记录 `MANUAL_OTHER_SPELL_OBSERVED`，`takeover=="pause"` 才停止意图。
- 两者不可混同：前者保护系统输入所有权，后者是游戏内事件语义。Next 只成功复用了前者。

### 4. 停止宏与抢占

- `ActionSources.lua:59-67` 只接受宏名 `Stop`、正文恰为 `/stopcasting` 的宏；`Dispatch.lua:1328-1412` 扫 8 个动作栏并同时核对槽位、按钮声明、公开宏名、实际绑定。
- `PreemptOrigin/PreemptCast`（`:1416-1442`）区分普通读条与引导，并记录 `startMS/remaining`。
- `PreemptCandidate`（`:1443-1483`）要求 custom APL、edge 行为、目标身份、策略/绑定实时复核；候选至少确认约一帧。
- `PreemptTick`（`:1506-1569`）保留最后 150ms 给原施法，队列存在时等待，停止宏必须唯一，序列上限 4096。
- `PreemptPacket`（`:1570-1589`）在真正发布前再次核验候选、宏身份、绑定和运行时门禁，授权后才返回 token。
- followup 用 `WaitingPreemptReceipt`（`:1010-1023`）0.75s 窗口和 `PreemptFollowupCandidate`（`:1484-1505`）重新确认。

**设计复核**：停止宏是普通技能宏之外的特殊身份域，原版已经把“唯一、命名、正文、绑定、实时复核、一次性序列”全部纳入。桌面端没有等价公开接口，且自动发停止键会扩大输入能力，不能迁移。

### 5. `behavior` 高级属性

`APL/Custom.lua:606-621` 保留并校验 `trigger/scope/emergency/after/preempt/preemptChannel`。但校验通过不等于运行支持：

- `emergency` 只被增益维护读取（`Maintenance.lua:109-147`）；`after=exit` 依赖成功后退出组。
- `preempt` 由 Dispatch 消费（`Dispatch.lua:1443-1589`）。
- `after=resume` 是默认值，本身不产生触发源。
- 诊断和只读求值不得重新授权行为（`Custom.lua:605` 注释、`:649-661` `ObservePolicy` 对 `readOnly` 直接返回）。

## 四、11 个维度逐项核对（原版侧）

| 功能 | 原版实现/位置 | Next 对应 | 等级 | 产品调用 | 已有测试 | 真实证据 | 缺失原因 | 可复用 | 建议 | 边界 | 验收 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 读条预派发 | Dispatch:438-475,589-705 | offline_queue:5-38 | L3 | 无 | 原版差分 | 合成 Lua/纯函数一致 | 桌面无读条 API | 窗口函数/身份校验 | 保留离线 | 不估算、不发键 | 差分通过且产品无调用 |
| 组内/跨轮接续 | Dispatch:500-525,689-691；Sequence:352-363 | list_loop:815-829；offline_queue:74-82 | L3/L4 | 有成功后路径 | 列表/队列差分 | 合成回执 | 预排队不可得 | 轮次/额度状态 | 分层表述 | 不混淆时序 | 成功后才跨轮 |
| APL候选准备 | Dispatch:477-545；Engine:166-182 | offline_queue:40-55 | L3 | 无 | 队列差分 | 合成快照 | 目标/新鲜度不可等价 | 三分支缓存 | 保持只读 | 候选不授权 | 产品无调用 |
| 引导尾部 | Dispatch:556-588 | offline_queue:57-72 | L3 | 无 | 队列差分 | 合成字段 | 无引导进度 | 纯函数 | 不接入 | 不反推终点 | 错误身份 False |
| 当前施法沿用 | SkillGroups:88-184 | cast_history + list_loop:488-580 | L4 | 有 | 列表/历史差分 | 合成 castGUID | 无 | 公开事件身份模型 | 保留 | 不重复发键 | 会话变化失效 |
| 失败重试 | Runtime:264-291；Dispatch:1255-1299；Engine.py:185-205 | dispatch_outcome + Workbench retry_at | L4 近似 | 有 | 失败边界/回执 | 合成失败 | 无 retryClass 字段 | 失败分类/延迟 | 文档注明近似 | 不误升级接口失败 | 失败不推进 |
| 物理输入接管 | physical_input.py:142-385；engine.py:245-345 | input_protection.py 直接复用 | L4 | 有 | 输入保护测试 | 假监控/假输入 | 无 | 原版组件 | 保持复用 | 不放宽保护 | 人工持有即阻断 |
| 游戏内 takeover | Runtime:42,468-472 | 无 | L0 | 无 | 无 | 无 | 字段未保留、无等价生命周期 | 无 | 待确认只读诊断 | 不自动停止 | 文档明确未接入 |
| 停止宏 | ActionSources:59-67；Dispatch:1328-1412 | 无产品；offline_queue:125-192 | L0+L2/L3 | 无 | 队列差分 | 合成模型 | API/合规 | PreemptionSimulation | 不实现 | 不发停止键 | 产品无停止发键 |
| 抢占/followup | Dispatch:1443-1589,1010-1023 | behavior 字段/能力表/离线模型 | L2+L3 | 无 | 能力表/预览/差分 | 合成时序 | 依赖停止宏+实时数据 | 离线模型 | 保留旧值 | 不扩大输入 | 预览阻断 |
| 紧急/after | Custom:606-621；Maintenance:109-147 | condition_capabilities:142-143 | L2 | 无 | 策略差分 | 合成字段 | 载体缺失 | 旧值兼容 | 保持阻断 | 不伪装等价 | 不可形成候选 |

## 五、复核结论

- 原版最值得复用的是**身份化回执、代次失效、人工所有权双次检查**，不是预派发算法本身。
- 原版 `behavior` 字段的“配置合法”与“运行可执行”分离是正确的；Next 的能力表延续了这一思想。
- `takeover` 是原版配置兼容面的遗漏，不能与物理输入保护混为一谈。
- 所有原版差分都基于合成状态，不能作为实机验收。
