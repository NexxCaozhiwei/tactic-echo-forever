# 原版 STUDIO 策略 / TEK 预派发 与 QT 平台派发策略对照审计与方案设计

> 日期：2026-12-12　｜　性质：**只读源码梳理 + 差异审计 + 方案设计**，未改任何生产代码、未构建、未提交。
>
> 审计对象：
> - 原版 STUDIO（游戏内 Lua）：`Tactic Echo Forever/APL/Engine.lua`、`Dispatch.lua`、`Runtime.lua`、`Sequence.lua`、`SkillGroups.lua`
> - 原版 TEK（游戏外 Python）：`tek/src/engine.py`、`runner.py`
> - 当前 QT 平台：`experiments/tef-next-mvp/tek_next/`（`workbench.py`、`cast_tail_controller.py`、`maintenance_dispatch.py`、`priority_preview.py`、`offline_queue.py`）
>
> 边界：不改正式版 TEF/TEK/WTF/APL；本轮只产出本文档。

---

## 〇、先厘清一个口径：什么叫"TEK 预派发"

这是本次审计最重要的前提，之前多次混淆：

| 直觉说法 | 代码事实 |
| :--- | :--- |
| "原版 TEK 有预派发" | **原版 Python TEK（`tek/src/`）没有任何预派发**。它是纯执行器：每帧收一个 BindingToken，安全门通过后立即 SendInput，无候选预测、无读条窗口。 |
| "TEK 预派发策略" | 实际在**游戏内 Lua 的 `Dispatch.lua`** 里，UI 开关挂在 TEK 设置页（`UI.lua:493-510`）。所以它是"STUDIO 插件里、由 TEK 页配置的那套队列策略"。 |
| "STUDIO 策略" | 主要指 `APL/Engine.lua` 的 `Evaluate()`——逐行独立求值、无状态、**没有"技能成功回执"概念**；固定列表/技能组才靠回执状态机推进。 |

**结论**：原版只有一套派发体系（Lua），分层为"决策层（APL/列表/技能组）+ 时机层（Dispatch 队列窗口）"。QT 平台是把这套体系重新落到游戏外桌面端，两边不是两个 TEK，而是同一能力的不同实现。

---

## 一、原版 STUDIO 策略梳理（决策层：发什么）

### 1.1 APL——纯状态快照推荐，无回执概念

- `APL/Engine.lua:56 Evaluate(state,config,class)`：按模板列表顺序 walk，逐行 `RuleAllowed()`，第一个返回 `true` 的规则出候选； budget 96、深度 4 封顶。
- `APL/Engine.lua:40 RuleAllowed`：AOE 规则要求 `scene=multi` 且可见敌人数≥3；条件用 `Conditions:All()`；动作资格用公开已学/可用/资源/范围，自身冷却仅显式声明时查。**任何条件 UNKNOWN 返回 nil，不猜测**。
- `APL/Engine.lua:111 Refresh()`：状态采样；三重防陈旧 `generation / receiptSerial / revision`（`:126-128,157-160`）。`RecommendationLocked()` 时（`:114-125`）只做只读预览快照，不改推荐、不推进任何状态。
- `APL/Engine.lua:139`：`PreemptFollowupCandidate()` 可覆盖普通候选（`PREEMPT_FOLLOWUP_OVERRIDE`）——抢占接续在决策层生效。
- **没有"技能成功"这个概念**：APL 只看当前状态快照，发键后不跟踪该技能成没成，下一次 Refresh 重新求值。

### 1.2 固定列表 / 技能组——回执状态机

- `Sequence.lua:364 Engine:Handle(generation,event,unit,guid,spell)`：靠 `UNIT_SPELLCAST_SUCCEEDED` + guid/generation/index/receiptSerial 精确匹配才推进游标。
- `Sequence.lua:352 PromoteQueuedRound()`：队列预排的跨轮，成功后才推进轮次。
- `SkillGroups.lua:236 KeepAllowed()`：组内接续/维持条件在推进前复核。
- `SkillGroups.lua:129 AdoptCurrentCast()`：把已观察到的引导起手计作组内首步，不重复发键（这是唯一"读取已发生事件复用身份"的高级能力，QT 侧已迁移到 `list_loop.py`）。

### 1.3 队列候选准备的硬限制（关键，后面差异会用到）

`APL/Engine.lua:174 PrepareQueueCandidate()`：

```lua
if e.maintenanceActive or e.groupRun or e.db.apl.template~="custom" then return end
...
local row=candidate and self.Custom:Rows(e)[candidate.customIndex]
if not row or row.group or (row.behavior and row.behavior.trigger~="continuous") then return end
```

**原版只允许"自定义 APL + 非技能组 + continuous 行"做读条尾部候选**。一次性/边沿技能、技能组步骤在原版是被明确排除的。

---

## 二、原版 STUDIO 时机层梳理（TEK 页队列窗口：何时提前发）

入口全在 `Dispatch.lua`，核心是"**一个预约、单一输入路径、成功后换身份**"。

### 2.1 窗口计算 `TimingWindow()`（:444-475）

- 读客户端 `C_CVar.GetCVar("SpellQueueWindow")`（`:438-443`），0~1000ms 合法。
- 三套独立参数：`castQueueLead`（普通）/ `groupQueueLead`（技能组）/ `channelTailLead`（引导）。
- 默认 lead = **0.2s**（`Runtime.lua:47` `castQueueLead=lead and ... or .2`），上限 0.5s。
- 模式 `client`：lead 直接取客户端窗口、封顶 0.5s、不叠补偿；模式 `custom`：lead + 有界网络补偿（`GetNetStats` 世界延迟一半，默认上限 0.15s），最终仍 `math.min(client, .5, lead+extra)`。
- 实际窗口 = `min(客户端队列窗口, 0.5s, 自定义 lead + 补偿)`。

### 2.2 预热与唤醒

- `PrepareHandoff()`（:477-533）：心跳内**只读**采样下一候选，不发布 Token、不改推荐、不推进计数；要求已有 current initiation 或 channel receipt；构造 `handoff{originGUID, finish, wakeAt=finish-lead, apl=prepared}`。
- `HandoffWakeDue()`（:535-545）：逐帧只比公开时钟与 `wakeAt`，到点才 `woken=true`。不逐帧扫描候选或法术书。

### 2.3 队列窗口核心门禁 `CastQueueWindow()`（:589-672）

按顺序逐条拒绝（每一条都是明确的阻断原因，不是"暂停"）：

1. 开关：`groupQueue` / `castQueue` + continuous + HasCurrentInitiation + 非维护 + running + 未 completed + 战斗中。
2. 当前读条字段：`UnitCastingInfo` 的 name/startMS/endMS/castID，castID 必须等于 initiation.spellID；必须无 channel。
3. 时钟与窗口：`remaining=endMS/1000-now`，要求 `0 < remaining <= lead`。
4. 技能组：`targetSerial` 匹配 + `KeepAllowed()`。
5. APL 候选：快照 generation/receiptSerial/revision/sampledAt 全部新鲜，目标身份 `QueueTargetIdentity()`（target GUID + usageTargetSerial）一致。
6. 下一跳：`nextStep` 不能是 group/unverified；内部 CD、奥冲层数冲突拒绝（:650-658）。
7. 类型：`QueueStepAllowed()`（:406-436）要求已学、有名字、类型属 filler/cast/instant/channel 或公开确认的单位目标主动技能。
8. 行为：当前步与下一步都要求 `trigger==continuous`（:661-662）。
9. 额度：`UsageEligibility(nextIndex)==true`。
10. 二次复核 generation/index/serial/initiation 没变。

### 2.4 发键与身份交换

- `TryCastQueue()`（:673-705）：`castQueue` 是**有界前瞻预约（one bounded look-ahead reservation），从不是第二个 intent 或输入路径**。经 `ManualPolicy` / `ContinuousEvidence` 复核后走同一 `Request()` 发键，绑定与 usageContext 挂在 q 上。
- `SequenceSucceeded(guid)`（:706-733）：**精确成功才交换身份**——校验 guid==originGUID、generation、index==nextIndex、receiptSerial==+1、未 completed；APL 来源把候选写回 `e.steps`；把 `self.initiation` 换成新 spellID/guid，`castQueue=nil`。
- 引导尾部 `ChannelTailAllowed()`（:561-588）：独立路径，额外校验 startMS 精确相等、无 cast、roundTail，默认关闭、建议 20~50ms、不叠网络补偿。
- 未起手释放 `YieldCast()`（:734-743）/ `CONTINUOUS_UNINITIATED_WAIT_RELEASED`：撤回但没有真实起手的等待会释放，不锁死。

---

## 三、原版 TEK（Python）梳理

`tek/src/engine.py:207 process_frame()`：

- 每帧一个 BindingToken → 安全门（`safety_gate.evaluate`）→ 半自动触发票 → 速率槽 → 二次 hook/前台/manualEpoch 防双发 → `input_dispatcher.dispatch(input_plan)`。
- **无候选预测、无读条窗口、无回执状态机**。它只保证"插件说发哪个键，就安全地把键发出去"，并且用 manualEpoch 二次检查堵住解析期间的真实按键竞态。
- 派发策略 100% 由游戏内 Lua 决定；Python 侧是最后一公里执行器。

---

## 四、当前 QT 平台派发策略梳理

### 4.1 决策层

- `priority_preview.py:67 preview_priority()`：逐行独立评估配置行；技能组行走 `ListLoopRun` 状态副本；返回 candidate + 报告。UNKNOWN 行跳过而非阻塞。
- 运行模式 `auto/semi/manual/stop`；`_drive_auto_mode()` 驱动连续派发。**今天 `e3d4060` 引入的 `hud_gate_standby` + `auto_paused` 会让 HUD 单发/关门后连续派发停住，只有战斗状态切换才重置**——这是"看起来不接续"的高概率来源。

### 4.2 时机层（尾部预派发）

- `cast_tail_controller.py:62 tick()`：尾窗判定。lead 默认今天改成 **0.3s**（原 0.2），软件设置 0.1~0.5/步进 0.1；同一原施法最多采纳一次（`queued_guid`）；serial 上限 4096；候选按 spellID/behavior/remaining 校验。今天放开了 edge/combat trigger。
  - 数据来自 Format10 生命周期页 PUBLIC 快照：`public_cast_identity()` 读 spellID/startMS/endMS/kind。
  - **读条身份必须匹配 `priority_owned_cast`**（`_owned_cast_identity()`）：spellID + castToken + session 三者全等，即"本次软件自己发出且公开确认起手"。手动读的条一律不认。
- `workbench.py:3387 _tail_candidate()`：技能组用深拷贝模拟当前步成功后取下一项（不改真实游标）；普通行走 APL candidate；今天新增 `_self_chain_candidate()`——APL 无候选时用当前读条技能自己（寒冰箭接寒冰箭）。
- `workbench.py:3437 _issue_predispatch()`：**独立建一个 SingleAttempt + ReceiptMatcher + PendingJournal**，独立发键、独立跟踪回执。这与原版"单一输入路径 + 预约"是根本架构差异。
- `workbench.py:3633 _promote_predispatch()`：前序终态结清后，靠 `transfer_in()` 把预派发账本转为主在途账本；目标/控制代次或配置行变化则标 orphan 继续独立跟踪。今天补了 `pending_trigger` 携带，避免一次性技能额度丢失。
- `workbench.py:3697 _consume_tail_intent()`：发不出去时建立 intent，0.75s 内复核身份后强制派发作为回退。
- 主循环门禁：PENDING 且 `not hud_single_shot`（今天 `81256b0` 加的）才进 `_prepare_cast_tail`；有抢占 pending/followup 时不进尾部（`workbench.py:3732`）。

---

## 五、差异清单（逐条，按风险排序）

| # | 维度 | 原版 STUDIO/Lua | 当前 QT | 风险 / 说明 |
| :-- | :-- | :-- | :-- | :-- |
| D1 | **输入路径架构** | 单一 `Request()`；`castQueue` 只是预约，成功后换 identity，**永不产生第二个 intent** | 预派发是**独立的第二 SingleAttempt + 独立回执账本**，成功后靠 `transfer_in` 转移 | 最高。双 attempt 是双发/回执错配的结构性来源；原版从设计上避免 |
| D2 | **读条身份来源** | 游戏内 `UnitCastingInfo/UnitChannelInfo` 的 castID + startMS/endMS + 客户端 CVar + GetNetStats | Format10 生命周期页 PUBLIC 快照 spellID/startMS/endMS/castToken/session，来自同一批公开 API | **低（已修正）**。QT **能拿到精确读条起止毫秒**（见 §5.5 实证），`CastTailController` 已在用 `endMS/1000-now` 判尾窗；缺的只是客户端 `SpellQueueWindow` CVar 与网络延迟，不影响尾窗判定本身 |
| D3 | **提前量模型** | 三套独立参数（普通/组/引导），CVar 派生 + 延迟补偿，上限 0.5s，默认 0.2 | 单一固定 lead（今天改 0.3），0.1~0.5 步进 0.1；尾窗起点由精确 `endMS` 锚定 | 中低。lead 是可配置的离散值、非估算；因有精确 endMS，不需要靠阈值格反推。缺的是三套分离与网络补偿，可用 §6 方案 E 补 |
| D4 | **候选范围** | 明确排除 group 行、非 continuous 行（Engine.lua:174-180） | 支持技能组副本模拟；今天放开 edge/combat；新增自接续回退 | 中高。QT 比原版**更宽**，组预派发有步骤计数丢失风险（本次只放了一次性，组仍走原路径） |
| D5 | **候选二次复核** | `TryCastQueue` 内 `ContinuousEvidence` + APL `Allowed(readOnly)` + `QueueTargetIdentity` | `attempt_once` 内复核 + `cast_expected`（kind/spell/start/end）携带 | 低。两边都有二次复核，粒度不同 |
| D6 | **成功推进/额度** | `SequenceSucceeded` 精确校验 guid/generation/index/serial+1，成功后换 identity | `_promote_predispatch` 靠账本转移 + `pending_trigger` 携带额度 | 中。QT 转移失败会标 orphan（继续跟踪但不接管），策略可能"发键了但没接续" |
| D7 | **引导尾部** | 独立 `ChannelTailAllowed`，校验 startMS 精确相等，默认关闭、20~50ms、不叠补偿 | 与读条共用 `CastTailController`（kind=channel），无独立截断语义 | 低中。QT 未区分引导的"可能截断最后一跳"语义 |
| D8 | **失败回退** | `YieldCast` 释放未起手等待；不锁死 | `priority_tail_intent` 0.75s 强制派发 + predispatch orphan 独立跟踪 | 中。QT 的强制派发是原版没有的补偿机制 |
| D9 | **抢占耦合** | 抢占接续在决策层覆盖候选，队列与抢占共用 initiation | 抢占与尾部是两套独立状态，主循环里互斥（有抢占就不进尾部） | 中。互斥避免了同时发，但也让抢占期间完全没有尾部预派发 |
| D10 | **自动模式待机** | 原版 continuous 是持续武装，没有被 HUD 单发锁死 | `e3d4060` 引入 `hud_gate_standby`+`auto_paused`，HUD 单发/关门后停住，仅战斗切换重置 | **高**。这是本次审计发现的"之前能接续、现在不行"的最可能直接原因 |
| D11 | **停止宏** | 原版可扫描动作栏发 `/stopcasting` 宏键（`Dispatch.lua:1328-1412`） | 不做（合规红线，UI 标未接入；今天只放开了配置解析层） | 低。刻意不迁移，符合项目约束 |
| D12 | **手动读条** | 原版以游戏内 initiation 为准，不区分谁按的 | 必须 `priority_owned_cast` 三等，手动读条一律不认 | 中。这是防双发的最后闸门，用户已决定暂不放宽 |

---

## 六、学习原版后的方案设计

设计一个方案前必须先厘清"拿得到什么"：

- **读条起止时间拿得到，而且精确。** Format10 生命周期页（标记 239）直接携带 `startMS`/`endMS`（零基 `p[1488:1496]`，来自游戏内公开 API），实机日志见 `spellID:11419, startMS:21331534, endMS:21341338`。`CastTailController.tick()` 已在用 `endMS/1000 - now` 判尾窗。`remaining` 是连续浮点（实测 0.287~0.298），不是粗粒度。
- **拿不到的只是客户端队列窗口（SpellQueueWindow CVar）与 GetNetStats 网络延迟。** 这二者原版用来做"提前量再补偿"，QT 无法感知，只能靠软件设置里的固定 lead（0.1~0.5s）。
- 所以结论应修正为：**窗口的"锚点"（读条终点）QT 完全具备，可精确利用；缺的只是原版那层"客户端队列窗口 + 网络补偿"的加成**。原版有效窗口 = `min(client窗口, .5, lead+补偿)`，QT 直接等于 `lead`，因此 QT 的窗口反而更保守、更可控。

因此用户的判断成立：**AP 已经提供可精确利用的读条时间，不需要"再实现一遍游戏内算法"，只需要把已有的精确起止时间用足**。以下方案按此修正。

### 方案 A：修复自动模式待机锁死（**最高优先，零算法风险**）

- 目标：消除 D10。
- 做法：让 `hud_gate_standby` / `auto_paused` 在 HUD 单发完成后有明确、可预期的恢复条件（例如按帧重新评估 continuous intent，而不是只在战斗切换时重置）；或回到 `e3d4060` 之前的行为。
- 收益：这是"看起来不接续"的直接原因，改完②自接续和所有预派发才真正发挥。
- 风险：低，不动回执链。

### 方案 B：把预热/唤醒的"两阶段"语义搬到 QT（对齐原版 2.2）

- 目标：补齐 QT 目前"每帧在 PENDING 里现算候选"的即时性，减少尾窗内计算失败。
- 做法：仿 `PrepareHandoff()`，在 PENDING 建立时就把下一候选（含 APL 快照、目标身份、origin token、wakeAt）只读预热并缓存；仿 `HandoffWakeDue()`，只在公开时钟进入 `finish-lead` 时才发键，其余帧只读比时钟。
- 收益：候选准备与发键解耦；尾窗内不再依赖 APL 实时求值成功，减少 `priority_cast_tail_ready` 回退次数。
- 风险：中。缓存快照需要完整的新鲜度复核（generation/serial/revision/target），否则会发陈旧候选。

### 方案 C：收紧候选范围到原版口径（降低 D4 风险）

- 目标：避免技能组预派发导致的步骤计数丢失（今天审计已确认的隐患）。
- 做法：`_tail_candidate()` 里技能组行恢复"只在原路径成功后推进"，不做副本模拟预排；一次性技能保留（额度链已补齐）；自接续保留（这是用户核心诉求，原版没有但属于客户端合法排队）。
- 收益：把 QT 的候选范围收敛到"普通 continuous + 自接续 + 一次性"，与回执状态机能力匹配。
- 风险：低，缩小功能面。

### 方案 D：保持双 attempt，但补原版的身份交换校验（缓解 D1）

- 目标：不重构架构的前提下，把" promotion 成功"的校验对齐原版 `SequenceSucceeded` 的严格度。
- 做法：`_promote_predispatch()` 增加 origin token == 当前公开读条 token、receiptSerial 连续性、候选行 identity 二次核对；任一不满足就维持 orphan 独立跟踪，绝不强行接管主账本。今天的 `pending_trigger` 携带已属此类。
- 收益：降低双发和错配概率；不改输入路径架构。
- 风险：中低，纯校验增强。

### 方案 E：把 AP 的精确读条时间用足（本次用户质疑的正解）

**背景纠正**：此前审计把"拿不到客户端队列窗口 CVar / GetNetStats"错误地扩大成"拿不到读条时间"。实证否定了后者：

- `format10_observer.py:194-228`：生命周期页标记 239，`p[1488:1492]=startMS`、`p[1492:1496]=endMS`，来自游戏内公开 API，质量 PUBLIC。
- 实机日志 `tef-lab-20261212-164606-351a49b2`：`"当前施法":{"kind":"cast","spellID":11419,"startMS":21331534,"endMS":21341338,"quality":"PUBLIC"}`——**精确到毫秒的读条起止**。
- priority-audit 里 `remaining` 是连续浮点（0.2878 / 0.2901 / 0.2980…），说明尾窗判断本来就是连续时间轴，不是粗粒度。
- `CastTailController.tick()`（`cast_tail_controller.py:98-101`）已经在用 `remaining = end_ms/1000 - now`，`0 < remaining <= lead` 才发键。

**所以用户说的"明显的时间分段"完全可以利用，而且已经在利用**——只是目前只用了"最后一个 0.3s 窗口"这一段，前面的分段（读条进度、中点、分段里程碑）没有语义化使用。可以借鉴原版做两件事：

1. **两阶段：预热 → 唤醒**（原版 `PrepareHandoff`/`HandoffWakeDue` 的核心）：读条一建立就用 startMS/endMS 算出 wakeAt=endMS-lead，把候选/APL 快照/目标身份只读预热缓存；之后每帧只比 `now >= wakeAt`，不再实时重算候选。这正是方案 B，而精确 endMS 让 wakeAt 可精确计算，不依赖任何估算。
2. **分段驱动的状态机**：把一次读条切成 `建立 → 预热 → 尾窗(wakeAt) → 发键 → 终态/超时` 五段，每段用 AP 事件序号+精确时间锚定。这样"发没发、该不该发"由时间轴和回执共同决定，而不是靠单一 remaining 阈值 + 检查异常。

- 目标：消除"候选在尾窗内现算失败 → 退回 `priority_cast_tail_ready` 强制派发"的抖动，让预派发的时机只受 AP 时间轴驱动。
- 收益：**无需任何新信号**，纯利用现有 startMS/endMS + 事件序号；与原版语义对齐度最高（原版也是"预热+到点唤醒"）。
- 风险：中。缓存快照的新鲜度复核（generation/serial/revision/target）必须完整，否则会发陈旧候选；读条被打断/改速时 wakeAt 要失效重算（AP 会有新的 startMS/endMS）。
- 注意区分：Format 9 的"30 个 0.2 秒阈值格"（`CAST_SIGNAL_PIPELINE.md`，标注不参与派发）是另一套实验信号，精度低、不校验、不可用于派发；本方案用的是 Format 10 生命周期页的**精确毫秒起止**，二者不可混为一谈。

### 不建议（至少本阶段不做）

- **照搬原版单一输入路径**（把 predispatch 改成 castQueue 预约）：会动到回执链和今天刚修好的双 attempt 状态机，风险最高，且 QT 没有游戏内 initiation 做交换基准，无法等价实现。
- **放宽手动读条**（D12）：用户已决定暂不做；双发风险无法在实机验证。
- **实现真正的停止宏抢占**（D11）：合规红线，明确不做。
- **用 Format 9 的 0.2 秒阈值格做派发**：精度低、无校验、官方标注不参与派发；精确毫秒起止已足够，不应退而求其次。

### 推荐路线

`A → E(=B 的精确版) → C → D`：
1. 先做 A，解决"看起来停了"的直接原因；
2. 做 E，用 AP 精确 startMS/endMS 实现"预热→到点唤醒"，把候选准备与发键解耦（这是本次质疑的核心，也吸收了原 B）；
3. 做 C 收紧候选、规避组步骤风险；
4. 最后做 D 加固身份交换。

**全部为设计建议，本轮未施工、未构建。** 任何一步需用户确认后再动代码。

### 施工记录（2026-12-12 22:5x，用户确认后执行）

用户确认按 `A → E → C → D` 全部施工，已完成：

| 方案 | 落点 | 改动 |
| :--- | :--- | :--- |
| A | `workbench.py:_drive_auto_mode` | 去掉 standby 的无条件 return；同场战斗保持待机，脱战（combat 变化）清除 standby/auto_paused/single_shot，下一场战斗可重新自动开门 |
| E | `workbench.py:_sync_cast_tail_handoff` + `_prepare_cast_tail` | 读条建立即只读冻结候选与 `wake_at=endMS/1000-lead`；中间帧复用冻结候选不再重算；只在 `now>=wake_at` 发键；身份/起手/代次/目标变化即失效重算；审计事件 `cast_tail_handoff_prepared` |
| C | `workbench.py:_prepare_cast_tail` 门禁 | 显式加 `priority_group_run is not None` 拒绝，技能组步骤只由成功后推进；保留一次性（trigger_policy 复核额度）与自接续 |
| D | `workbench.py:_promote_predispatch` | 加 origin token 隔离校验：`receipt.cast_token == origin_token` 时拒绝接管、标 orphan，防止用原施法成功冒充预派发起手 |

- 新增 6 个测试：A 1（`test_hud_standby_cleared_on_next_combat_after_single_shot`）、E 2（`test_cast_tail_handoff_preheats_then_fires_at_wake`、`test_cast_tail_handoff_invalidated_on_cast_identity_change`）、C 1（`test_prepare_cast_tail_rejects_group_run`）、D 1（`test_promote_rejects_receipt_locked_to_origin_token`），另修正 1 处 promotion 测试构造（`origin_token`）。
- 验证：`test_predispatch.py` 12 passed、`test_dispatch_mode_migration.py`+相关 24 passed；**实验版全套 2281 passed / 27 warnings，无失败、无 flaky**。
- 边界：只改 `experiments/tef-next-mvp`，未碰正式版 TEF/TEK/WTF/APL；**未构建、未提交**（等用户单独指示）。

---

## 七、附：当前工作区状态（审计时点）

- 今天已完成的改动（①②+一次性技能放行，7 个文件）**尚未提交、尚未构建**；全套测试 2274 passed（3 个新测试），另有 PySide6 UI 测试全量跑时 flaky、单独跑通过，与本次审计无关。
- 本机 `app-settings.json` 的 `predispatch_lead` 已是 0.3，提前量实际已生效。
- 本次审计**只新增本文档**，未触碰任何生产代码、未构建、未提交。
