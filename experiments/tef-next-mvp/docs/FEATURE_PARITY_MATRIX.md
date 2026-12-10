# TEF Next / TEK Next Qt 功能等价矩阵

> 审计基准 commit：`3f93f4e`（当前 HEAD）　｜　审计日期：2026-12-10　｜　性质：只读源码审计 + 离线差分验证
>
> 本轮未修改生产运行代码、未构建替换活动程序、未提交推送。所有结论以当前 HEAD 的真实源码为准，不直接采用历史报告结论。

## 0. 分级定义与判定口径

| 等级 | 含义 | 判定硬条件 |
| :--- | :--- | :--- |
| **L0** | 未迁移 | 无任何配置字段或 UI，或产品路径明确拒绝且无离线模型 |
| **L1** | 配置兼容 | 旧字段原样保留、可保存导出，但运行入口阻断或忽略 |
| **L2** | 界面兼容 | 有 UI 控件展示旧值，且明确标注"未接入" |
| **L3** | 离线模型及测试 | 有纯函数/合成状态模型与差分测试，但无产品调用 |
| **L4** | 已接入合规产品路径 | 产品运行代码真实引用，且经合成事件/假输入器验证 |
| **L5** | 实机验收 | 对应版本的游戏内实测证据 |

**关键口径**（严格遵守任务原则）：

1. 配置字段存在 ≠ 功能迁移；UI 控件存在 ≠ 功能可用；离线模型 ≠ 产品能力；测试通过 ≠ 实机等价。
2. 本仓库内**没有任何 L5 项**：所有历史与当前文档均明确声明"未做实机派发/施法验证"。最高等级为 L4，且其证据是离线/假输入器，不是游戏内。
3. 原版高级生命周期几乎全部依赖**游戏内 Lua 客户端 API**（`UnitCastingInfo`/`UnitChannelInfo`/`C_CVar.GetCVar("SpellQueueWindow")`/`GetNetStats`/`GetBindingKey`/动作栏 Stop 宏）。Next 是**游戏外桌面 Qt 程序**，通过 Format 10 只读观察 + SendInput 发键，没有这些 API。这是诸多功能只能停留在 L1/L2/L3 的根本原因，不是单纯未施工。

## 1. 功能等价矩阵（逐项，不合并）

字段：功能编号｜功能名称｜原版行为｜原版源码｜Next 源码｜配置兼容｜UI｜离线模型｜产品调用｜测试证据｜实机｜等级｜缺口原因｜建议。

### 1.1 基础运行与派发

| 编号 | 功能名称 | 原版行为 | 原版源码 | Next 源码 | 配置 | UI | 离线 | 产品 | 测试 | 实机 | 等级 | 缺口原因 | 建议 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| F-01 | APL 优先级选择 | 按配置顺序取首个明确满足的候选，前序假/未知不阻断后续 | `APL/Engine.lua:56,64-83`；`APL/Custom.lua` Evaluate | `priority_preview.py:67-170,393` | 是 | 是 | 是 | 是 | `test_original_strategy_differential.py`(1043) | 无 | **L4** | 轮询节奏非50ms（Qt 默认200ms） | 保留；实机后评估节奏 |
| F-02 | 固定列表循环 | 按 repeatCount/usagePolicy 推进，精确成功后步进 | `Sequence.lua:250-350,364-491`；`SequenceUsage.lua` | `list_loop.py:22-212,765-912` | 是 | 是 | 是 | 是 | `test_list_loop.py`(28) | 无 | **L4** | 无 | 保留；实机验证 |
| F-03 | 成功额度/可用性跳过 | skipUnavailable 明确跳过后继续；未知不跳过 | `Sequence.lua:313-327`；`SequenceUsage.lua:49-93` | `list_loop.py:789-796`；`offline_priority.py` | 是 | 是 | 是 | 是 | `test_list_loop.py`；`test_skill_eligibility.py` | 无 | **L4** | 无 | 保留 |
| F-04 | 暂停/继续/停止/重置 | 手动暂停保留组游标，显式停止/重置恢复父行并清计数 | `Runtime.lua:157-179,473-481`；`Sequence.lua:257-274` | `list_loop.py:85-212`；`workbench.py` toggle_dispatch | 是 | 是 | 是 | 是 | `test_original_runtime_lifecycle.py`(26)；Qt 假输入器 | 无 | **L4** | 未确认回执时暂停恢复仍需实机验证 | 保留 |
| F-05 | 方案切换/保存 | Studio 保存停止旧派发；编辑标签不自动运行 | `Runtime.lua:99-128`；`Studio.lua` | `workbench.py` 工作区 data/saved/selectedPlans | 是 | 是 | 部分 | 是 | `test_qt_workspace.py` | 无 | **L4** | 保存重置细节与 Studio 有差异 | 保留 |
| F-06 | 战斗/脱战生命周期 | 公开战斗边界形成 epoch；每战斗额度在边界变化后重算 | `Runtime.lua:193-234,310-318`；`SequenceUsage.lua:35-48` | `trigger_policy.py`；`offline_lifecycle.py:95-120` | 是 | 是 | 是 | 是 | `test_trigger_policy.py`；`test_original_strategy_differential.py` | 无 | **L4** | AP 会话切换/真实战斗周期待实机 | 保留 |
| F-07 | 运行意图/门禁/半自动 | RunIntent 与游戏门禁分离；semi 需真实前台输入 | `Runtime.lua:185-342`；`safety_gate.py` | `dispatch_readiness.py`（纯判断）；`workbench.py:220-260` | 是 | 是 | 是 | 是 | `test_dispatch_readiness_differential.py`；`test_qt_workspace.py` | 无 | **L4** | 游戏端意图为唯一权威（状态所有权约束） | 保留 |
| F-08 | 前台发键安全约束 | 非前台不读帧不发键 | `tek/src/runner.py:66-80`；`safety_gate.py` | `workbench.py` 前台复核 + 游戏门禁文案 | 是 | 是 | 部分 | 是 | `test_qt_workspace.py`；`test_wgc_matrix_capture.py` | 无 | **L4** | 多开/非前台本质受限 | 保留，不放宽 |

### 1.2 高级施法生命周期（审计重点）

| 编号 | 功能名称 | 原版行为 | 原版源码 | Next 源码 | 配置 | UI | 离线 | 产品 | 测试 | 实机 | 等级 | 缺口原因 | 建议 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| F-09 | 普通读条末尾预派发 | 读条尾部窗口内排队下一跳，成功后交换身份；依赖 UnitCastingInfo/SpellQueueWindow/GetNetStats | `Dispatch.lua:438-475,589-705`(CastQueueWindow/TryCastQueue)；`APL/Engine.lua:174-182` | `offline_queue.py:5-38`(cast_queue_candidate) **仅离线** | 否 | 否 | **是** | **否** | `test_original_queue_differential.py`(20) | 无 | **L3** | 需游戏内读条帧 API，桌面端无此公开数据 | 保留离线模型；产品明确不支持 |
| F-10 | 固定列表读条接续 | 队列窗口内按 repeatCount 步进下一跳，含身份/usage/内部CD校验 | `Dispatch.lua:642-671`；`Sequence.lua:706-733` | `offline_queue.py:5-38` 仅离线 | 部分 | 否 | 是 | **否**（产品为成功后推进） | `test_original_queue_differential.py` | 无 | **L3** | 同 F-09 | 保留离线；区分"成功后推进"与"尾部预派发" |
| F-11 | 自定义 APL 候选准备 | 读条时只读采样 APL 下一候选并缓存快照，不发布 token | `Dispatch.lua:504-518,622-641`；`APL/Engine.lua:174-182` | `offline_queue.py:40-55`(select_apl_preparation) 仅离线 | 部分 | 否 | 是 | **否** | `test_original_queue_differential.py` | 无 | **L3** | 同 F-09 | 保留离线模型 |
| F-12 | 技能组组内读条接续 | 组内下一跳在队列窗口内预留，受 KeepAllowed 约束 | `Dispatch.lua:462,500-525,579-585`；`SkillGroups.lua:236-247` | `offline_queue.py:5-38` + `channel_tail_allowed` 仅离线 | 部分 | 否 | 是 | **否** | `test_original_queue_differential.py` | 无 | **L3** | 同 F-09 | 保留离线 |
| F-13 | 技能组跨轮接续 | 队列预留在轮尾时 nextIndex 回到首步并 nextRound+1，成功后 PromoteQueuedRound | `Dispatch.lua:521,524,689-691,714`；`Sequence.lua:352-363` | `offline_queue.py:74-82,201-220`(promote_queued_round/attempt) 仅离线；产品侧 `list_loop.py:824-829,906-909` 为**成功后跨轮** | 是 | 是 | 是 | **部分**（仅成功后路径） | `test_original_queue_differential.py`；`test_list_loop.py` | 无 | **L3/L4 混合** | 尾部预排队未接入；成功驱动已接入 | 明确区分两种跨轮；保留离线 |
| F-14 | 引导尾部接续 | 引导尾窗口用 UnitChannelInfo 校验后接续，需无 cast 且在战斗中 | `Dispatch.lua:556-588`(ChannelTailAllowed)；`Dispatch.lua:477-545` | `offline_queue.py:57-72`(channel_tail_allowed) 仅离线 | 否 | 否 | 是 | **否** | `test_original_queue_differential.py` | 无 | **L3** | 需游戏内引导帧 API | 保留离线；产品明确不支持 |
| F-15 | 主动中止普通读条 | 通过动作栏 Stop 宏 /stopcasting + 绑定键，验证宏身份后发布停止请求 | `Dispatch.lua:1328-1412`(StopMacro*)；`ActionSources.lua` | 无产品实现；`offline_queue.py:125-192`(PreemptionSimulation) 仅离线 | 部分 | 是（勾选框标未接入） | 是 | **否** | `test_original_queue_differential.py` | 无 | **L2+L3** | 需动作栏 API + 停止宏；桌面发键等价路径涉封号风险 | 保留配置/离线；不实现外部停止注入 |
| F-16 | 主动中止引导 | 同上，origin.channel=true 分支 | `Dispatch.lua:1416-1442,1520-1528` | `PreemptionSimulation` 离线 | 部分 | 是（标未接入） | 是 | **否** | `test_original_queue_differential.py` | 无 | **L2+L3** | 同 F-15 | 同 F-15 |
| F-17 | 技能组入口抢占 | 中止当前施法后按 APL 重新选候选，含 .5s 确认窗、.15s 尾保护 | `Dispatch.lua:1443-1569`(PreemptCandidate/PreemptTick) | `offline_queue.py:107-123,125-157` 仅离线 | 部分 | 是（标未接入） | 是 | **否** | `test_original_queue_differential.py` | 无 | **L2+L3** | 同 F-15 + 需游戏内候选求值 | 保留离线；不扩大自动输入 |
| F-18 | 抢占后接续候选 | 中止后的 0.75s followup 重新确认并派发 | `Dispatch.lua:1484-1505,1010-1023` | `offline_queue.py:181-199`(followup_candidate/waiting_preempt_receipt) 仅离线 | 部分 | 否 | 是 | **否** | `test_original_queue_differential.py` | 无 | **L3** | 同 F-17 | 保留离线 |
| F-19 | 紧急策略 | behavior.emergency 触发最高优先级紧急规则 | `APL/Custom.lua:614,617,621`；`Custom.lua` Evaluate | `condition_capabilities.py:142`(emergency 仅 False 支持)；`_behavior_ready` 拒绝 | 是 | 是（标未接入） | 部分 | **否** | `test_original_strategy_differential.py` | 无 | **L2** | 未移植紧急生命周期；不扩大输入 | 保留配置；明确不支持 |
| F-20 | 抢占引导 preemptChannel | preempt=true 且 channel=true 时才允许截断引导 | `APL/Custom.lua:619-621`；`Dispatch.lua:1470` | `condition_capabilities.py:141`；UI 标未接入 | 是 | 是（标未接入） | 是（离线） | **否** | `test_original_queue_differential.py` | 无 | **L2+L3** | 同 F-15/F-17 | 保留配置/离线 |
| F-21 | 引导起手沿用 adoptCurrentCast | 已进入的引导起手计作技能组首步，不重复发键 | `SkillGroups.lua:129-184,221`；`APL/Custom.lua` group.adoptCurrentCast | `list_loop.py:401,488-514,519-580`(`_observe_adopted_cast`) | 是 | 是 | 是 | **是** | `test_list_loop.py`；`test_original_sequence_differential.py` | 无 | **L4** | 依赖施法事件精确身份，实机未验 | 保留；实机验证 |

### 1.3 高级策略字段与额度

| 编号 | 功能名称 | 原版行为 | 原版源码 | Next 源码 | 配置 | UI | 离线 | 产品 | 测试 | 实机 | 等级 | 缺口原因 | 建议 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| F-22 | trigger continuous | 持续推荐，不消费历史 | `APL/Custom.lua:610,617,663` | `trigger_policy.py`；`condition_capabilities.py:134` | 是 | 是 | 是 | 是 | `test_trigger_policy.py` | 无 | **L4** | 无 | 保留 |
| F-23 | trigger edge | 精确成功后消费，明确 FALSE 后重武装 | `APL/Custom.lua:668`；`SequenceUsage.lua` | `trigger_policy.py` | 是 | 是 | 是 | 是 | `test_trigger_policy.py` | 无 | **L4** | 无 | 保留 |
| F-24 | trigger combat | 战斗边界 epoch，每战斗一次 | `APL/Custom.lua:669-690` | `trigger_policy.py` | 是 | 是 | 是 | 是 | `test_trigger_policy.py` | 无 | **L4** | 真实战斗周期待实机 | 保留 |
| F-25 | trigger target（每目标） | 用公开 GUID 或选择代次回退，容量有限 | `APL/Custom.lua:616-617`；`SequenceUsage.lua:9-27` | `offline_lifecycle.py:119-120` 有离线；产品明确 UNKNOWN | 是 | 是（可选但不可用） | 是 | **否** | `test_offline_lifecycle.py` | 无 | **L1+L3** | Format 10 无稳定目标身份 | 明确不支持；保留配置 |
| F-26 | scope entry/spell | 额度按条目或按技能共享 | `APL/Custom.lua:611,639` | `trigger_policy.py`；`condition_capabilities.py:138` | 是 | 是 | 是 | 部分 | `test_original_strategy_differential.py` | 无 | **L4(部分)** | 技能作用域身份维度少于原版 | 补跨职业/方案隔离测试 |
| F-27 | after=resume | 紧急/抢占后继续原技能组 | `APL/Custom.lua:612,617` | `condition_capabilities.py:143` 支持 resume | 是 | 是 | 部分 | 是 | `test_original_strategy_differential.py` | 无 | **L4** | 仅随紧急/抢占缺失而无实际触发场景 | 保留 |
| F-28 | after=exit | 结束后退出技能组 | `APL/Custom.lua:617` | `condition_capabilities.py:143` 仅 resume；UI 标未接入 | 是 | 是（标未接入） | 部分 | **否** | — | 无 | **L2** | 同 F-19 | 保留配置；明确不支持 |
| F-29 | 技能组维持条件 maintain | 维持条件未知保留组，FALSE 结束并按 exit 处理 | `SkillGroups.lua:199-209,236-247` | `list_loop.py:400,831-869`；`priority_preview.py` | 是 | 是 | 是 | 是 | `test_list_loop.py`；`test_original_skill_groups`差分 | 无 | **L4** | 原版短期快照缓存未等价（每帧重算） | 保留；性能后续优化 |
| F-30 | 技能组退出 exit=next/stop | 组完成后继续后续或停止运行 | `SkillGroups.lua:204-207` | `list_loop.py:402,831-869`(exit_mode stop) | 是 | 是 | 是 | 是 | `test_list_loop.py` | 无 | **L4** | 无 | 保留 |
| F-31 | 父子策略与历史额度 | 父策略决定入组，组内精确成功后结算父 edge/combat 额度 | `SkillGroups.lua:40-57,248-255`；`Sequence.lua` | `list_loop.py:831-869,896-909`；`trigger_policy.py` | 是 | 是 | 是 | 是 | `test_list_loop.py`；`test_original_runtime_lifecycle.py` | 无 | **L4** | 无 | 保留 |
| F-32 | 技能作用域额度共享 | 按 source/class/scene/spell/trigger 共享 | `APL/Custom.lua:639` | `trigger_policy.py`；历史矩阵标注"维度更少" | 是 | 部分 | 是 | 部分 | `test_original_strategy_differential.py` | 无 | **L4(部分)** | 身份维度少于原版 | 补隔离测试 |

### 1.4 动作类型与基础兼容

| 编号 | 功能名称 | 原版行为 | 原版源码 | Next 源码 | 配置 | UI | 离线 | 产品 | 测试 | 实机 | 等级 | 缺口原因 | 建议 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| F-33 | 技能派发 | 唯一技能动作按精确 ID 发键并回执 | `ActionSources.lua:112`；`Transport.lua` | `workbench.py` + `maintenance_dispatch.py`/receipt | 是 | 是 | 是 | 是 | 全套 | 无 | **L4** | 实机未验 | 保留 |
| F-34 | 宏兼容 | 动作栏宏解析、身份核验后可执行 | `ActionSources.lua:46-99` | `workbench.py:832,1589` 目录展示保留；`workbench.py:1740` 物品提示 | 是 | 是（目录） | 部分 | **否** | — | 无 | **L1+L2** | 当前只执行唯一技能动作 | 保留配置；明确不支持执行 |
| F-35 | 物品/饰品动作 | 物品动作可执行 | `ActionSources.lua:33-34` | `workbench.py:1740` 明确"尚无确认的物品条目格式" | 是 | 是（目录） | 否 | **否** | — | 无 | **L1+L2** | 同 F-34 | 保留配置；明确不支持 |
| F-36 | 自动攻击/魔杖状态 | 5019/6603/75 专用交接状态机，成功后 handoff | `Dispatch.lua:599,654-658`；`Sequence.lua:329-350,483-487` | `list_loop.py:612-613` 明确"专用交接状态机尚未迁移" | 部分 | 否 | 部分 | **否** | `test_original_sequence_differential.py` | 无 | **L1+L3** | 专用状态机未迁移 | 保留离线；明确不支持 |
| F-37 | 技能等级兼容 | 按精确 spellID + CatalogByID 映射 | `Dispatch.lua:414-435`；`ActionSources.lua` | ActionCatalog / `condition_capabilities.py` | 是 | 是 | 是 | 是 | `test_public_skill_state.py` | 无 | **L4** | 无 | 保留 |

### 1.5 交互、诊断与平台（Next 部分为自有实现，非原版迁移）

| 编号 | 功能名称 | 原版行为 | 原版源码 | Next 源码 | 配置 | UI | 离线 | 产品 | 测试 | 实机 | 等级 | 缺口原因 | 建议 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| F-38 | HUD 状态/冷却/推荐 | HUD 圆点显示游戏端状态，技能冷却显示 | `HUD.lua`；`Runtime.lua:338-411` | `hud.py`/`hud_controller.py`；Format10 图标资源 | 是 | 是 | 部分 | 是 | `test_hud_interactions.py` | 无 | **L4** | HUD 交互为本地适配，与原版语义有意不同 | 保留 |
| F-39 | 人工介入/异常恢复 | Intervene/ObserveTakeover | `Runtime.lua:419-472` | `workbench.py` 核查解除锁 + `maintenance_journal.py` | 是 | 是 | 是 | 是 | `test_maintenance_journal.py` | 无 | **L4** | UNKNOWN 保护语义正确 | 保留 |
| F-40 | 配置诊断/运行日志 | Studio Audit/Explain；trace | `APL/Custom.lua:822-896`；`tek/src/trace.py` | IssueCollector + diagnostics_bundle + 审计文档 | 是 | 是 | 是 | 是 | 诊断相关测试全套 | 无 | **L4** | 无 | 保留 |
| F-41 | 版本追溯 | 原版构建版本/协议版本 | （原版构建体系） | `build_info.py`/`write_build_info.py`（构建期注入 sidecar） | 是 | 部分 | 是 | 是 | `test_build_info_remediation.py` | 无 | **L4** | game_build 字段仍 UNKNOWN | 保留；实机绑定游戏 Build |
| F-42 | 单实例约束 | 原版无明确单实例需求（Next 产品化新增） | — | `qt_instance_guard.py` + `qt_workbench.py` | 是 | — | 是 | 是 | `test_qt_single_instance.py` | 无 | **L4** | Next 新增机制 | 保留 |

## 2. 汇总统计

| 统计项 | 数量 | 说明 |
| :--- | ---: | :--- |
| 独立功能总数 | **42** | 逐项独立，未合并 |
| L5 实机验收 | **0** | 全仓库无任何实机派发/施法证据 |
| L4 已接入产品路径（含部分） | **20** | F-01~08、13(部分)、21~24、26(部分)、27、29~33、37~42 |
| L3 仅离线模型 | **9** | F-09~14、18(部分)、25(部分)、36（与 L1/L2 叠加） |
| L2/L1 仅配置或界面兼容 | **8** | F-15~20、28、34~36（与 L3 叠加项不重复计数） |
| L0 完全未迁移（无配置无模型） | **0** | 所有原版功能至少保留了配置或离线模型 |
| 因游戏 API/架构限制无法等价迁移 | **8** | F-09~20 中依赖 UnitCastingInfo/动作栏 Stop 宏/目标 GUID 的项 |

> 说明：部分功能跨多个等级（如 F-13 = L3 尾部预派发 + L4 成功后跨轮；F-15 = L2 配置 + L3 离线），统计按"最高实际能力"归类，不影响逐项明细。

## 3. 关键结论

1. **原版总功能 42 项**，Next 已接入合规产品路径 20 项（均**无实机验收**），仅离线模型 9 项，仅配置/界面兼容 8 项。
2. **高级施法生命周期 13 项（F-09~21）中，仅 F-21（引导起手沿用）达到 L4**，其余 12 项为 L1/L2/L3——这是本次审计最大的功能缺口。
3. `offline_queue.py` 的 8 个目标函数**全部是离线模型，零产品调用**（全仓库搜索仅测试与模块内自调用）。存在函数与测试 ≠ 功能迁移完成。
4. Next 对未迁移功能的处理**总体诚实**：UI 明确标注"（未接入）"，能力表 `condition_capabilities.py:126-145` 明确限制，预览返回 UNKNOWN 并阻断。**没有发现伪装成功或静默删除配置字段**。
5. 无法等价迁移的根本原因：原版高级生命周期依赖游戏内客户端 API，Next 是游戏外桌面端，遵守"不绕过游戏 API 限制、不接入受限数据到外部自动输入、不扩大自动输入能力"的合规边界。
