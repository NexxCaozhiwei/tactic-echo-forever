# 策略历史与触发额度等价记录（2026-12-08）

## 审计范围

本记录对照正式 TEF 的 `APL/Custom.lua`、`SequenceUsage.lua`、`Sequence.lua`，以及实验版 `trigger_policy.py`、`cast_history.py`、`offline_lifecycle.py`、`priority_preview.py`、`list_loop.py` 和 Qt 工作台运行入口。原版是历史语义的依据；测试使用原版 Lua 实现与合成状态，不连接游戏输入。

本次修改只作用于 `experiments/tef-next-mvp`。没有修改 Format 10、AP 观察来源、正式 TEF、正式 TEK 或 TEAP v3，也没有增加真实输入路径。

## 记录种类及其身份范围

| 记录 | 原版范围与更新条件 | 实验版当前行为 | 等价结论 |
| --- | --- | --- | --- |
| 普通连续策略 | `Custom.lua::PolicyAllowed` 对 `continuous` 不消耗历史；APL 每次重新求值。 | `TriggerPolicyState` 对连续策略直接允许复核；普通 APL 忽略固定列表的 `repeatCount` 和 `usagePolicy`。 | 已等价。 |
| 条件重触发 | `PolicyRecord` 按条目身份或同来源、职业、场景、技能 ID 与触发类型共享；成功后消费；仅运行态明确 FALSE 可重新武装。 | Qt 运行键包含来源、职业、方案、APL 类型和行号；技能范围键包含相同命名空间、技能 ID 与触发类型。精确接受成功后消费；UNKNOWN 不消费也不重新武装。 | 常规运行已等价；实验版以不可变运行方案中的行位置表达行范围。保存配置变化会停止运行，新启动重建历史。 |
| 每战斗触发 | `LifecycleContext` 只用已知战斗状态推进周期；未知不会形成状态边。成功记录在该周期，周期完成后才允许下一轮。 | `TriggerPolicyState` 在首次已知战斗及已知战斗周期变化时推进额度；UNKNOWN 不改动周期；成功只由精确回执消费。 | 已等价。首次真实战斗状态缺失时保持 UNKNOWN。 |
| 每目标触发 | `UsageTargetIdentity` 使用当前公开目标 GUID；不可用时仅按公开目标切换序号建立回退身份。目标、施法代次变化会使额度上下文失效。 | Format 10 当前未向 Qt 提供可用于每目标额度的精确目标身份。APL／列表预览明确返回 UNKNOWN，不以目标代次、名称或目标存在状态替代身份。离线模型可接收合成 GUID／选择序号，但不代表实机支持。 | 有限支持；实机每目标额度待精确身份来源接入与验证。 |
| 条目独立额度 | `PolicyRecord` 以原版行对象身份隔离同一表内不同条目；`PolicyIdentities` 在编辑器审计视图中保留原条目身份。 | 每个运行方案有独立来源／职业／方案命名空间；条目范围键再包含行号。普通配置变更先停止旧运行，新的运行重建策略记录。 | 当前运行及方案切换边界已隔离；未实现跨编辑重排的持久行身份。 |
| 按技能共享额度 | 原版 `scope="spell"` 在同一来源、职业、场景及触发类型内按精确技能 ID 共享；不同范围不会串用。 | 技能范围键精确包含来源、职业、方案、技能 ID 和触发类型；同方案内相同行号无关，同技能可共享；不同来源／职业／方案互相隔离。 | 已等价。 |
| 固定列表重复次数 | `Sequence.lua::Handle` 只在关联当前列表步的精确成功后增加 `stepCasts`；达到配置的 `repeatCount` 后才记录使用额度并前进。失败、未知或过期回执不推进。 | `ListLoopRun` 与 `OfflineLifecycle` 只在匹配当前尝试的成功回执后计数；失败不推进；运行未知时保留行号和进度。 | 已等价，受当前列表身份及目标身份能力限制。 |
| 固定列表使用额度 | `SequenceUsage::UsageEligibility` 只对手动来源且配置非 `always` 的固定列表启用；`target` 按目标身份，`combat` 按已知战斗周期；仅完成重复次数后 `MarkUsage`。 | 固定列表入口才解释 `repeatCount`／`usagePolicy`；普通 APL 入口忽略这两个字段。每战斗计数只在明确战斗周期内使用，目标额度缺少精确目标身份时为 UNKNOWN。 | 每战斗及重复数已等价；每目标实机能力受限。 |
| 人工内置 CD | `UsesInternalCooldown` 扫描当前职业所有单体／多目标／第三场景配置、普通 APL 与增益维护。人工公开成功可更新时间，但不写入 `strategySuccess`；`ClearUsage` 不清 `strategySuccessTimes`。 | Qt 只监听保存配置中声明了 `internalCooldown` 的当前职业技能；缓存按已保存快照和职业建立，避免逐个 AP 帧重扫配置。公开成功事件更新时间；`begin_runtime()` 清理其他运行历史但保留内置 CD 时间。AP 会话或职业身份变化会清理该历史并等待重新建立可用窗口。 | 当前职业、当前 AP 会话内与原版分账语义一致；跨 AP 会话／职业清理是实验版的保守隔离边界。 |
| 精确技能成功历史（`succeeded`） | `MarkStrategySuccess` 只由序列接纳的精确成功调用；历史按当前引擎技能 ID 保存。`Start`／`Reset` 清空，暂停／恢复不清；容量饱和后未知。 | Qt 只在 `ReceiptMatcher` 接受终态且列表／APL运行态也接受该成功后调用 `mark_strategy_success()`。普通公开成功只更新符合配置的内置 CD，不冒充 APL 成功。新运行清空，暂停期间不清；容量饱和时未记录 ID 为 UNKNOWN。 | 已等价。未启动当前运行或运行职业未知时，预览保持 UNKNOWN；启动并确认空历史后才返回 FALSE。 |

## 三态与生命周期结论

| 输入／事件 | 历史处理 | 预览／候选结果 |
| --- | --- | --- |
| 策略条件持续为 TRUE | 连续策略继续求值；边沿或每战斗额度仅在精确成功后记账。 | 不能仅凭候选预览增加成功记录。 |
| 边沿策略明确为 FALSE | 仅运行中的观察器撤销该条目的边沿消费，供以后再次变真时触发。 | 只在真实运行上下文中可重新武装。 |
| 条件为 UNKNOWN | 保留原额度和战斗周期，不当成 FALSE。 | 当前条目不满足可派发条件；后续项仍按原 APL 顺序求值。 |
| 收到失败终态 | 仅当其与当前精确尝试对应时确认失败；固定列表不增加重复次数，APL 不记录策略成功。 | 不推进序列或策略成功历史。 |
| 收到精确、已接纳的成功 | 更新当前运行 `succeeded`；按对应语义记录触发、列表重复数／使用额度。 | 可供之后策略条件读取。 |
| 只有公开成功事件、没有被当前尝试接受 | 若当前保存配置使用该技能的内置 CD，只更新时间；不写 `succeeded`。 | 不视为 APL 已成功。 |
| 暂停／临时未知阻断 | 保留政策、额度、精确成功与人工内置 CD历史；废弃在途尝试身份。 | 恢复后重新检查新鲜状态。 |
| 显式新启动或重置 | 清除触发额度、列表额度和精确 `succeeded`；原版与实验版都保留内置 CD 时间记录。 | 从新运行起点重新求值。 |
| 保存并变更活动配置 | 原版由配置更新／运行代次使旧关联失效；实验版停止与旧快照绑定的运行。 | 不能把旧回执转记到新配置。 |

## 已发现并整改的差异

1. 旧 Qt 逻辑曾把任意公开施法成功当作 `succeeded`。这会把人工成功、非当前 APL 尝试的成功混入精确策略历史。现在 `CastHistory.observe()` 只管理内置 CD观察；`mark_strategy_success()` 仅由工作台精确回执接受路径调用。
2. 旧优先级策略键缺少来源、职业和方案范围，可能让同一行号或技能 ID 在另一个方案中命中既有额度。现运行路径把这些字段加入键，并在只读预览中使用相同键。
3. 离线新启动清理曾与原版 `ClearUsage` 分账不一致。现在新运行清空政策／固定列表／精确成功历史，保留人工内置 CD记录；完成列表后重新启动也会走新运行清理。
4. Qt 对每个观察帧扫描整份配置以查找内置 CD 技能，现改为按已保存配置快照与职业缓存，保存后快照替换即重新建表；无效旧条目不加入监听集合。
5. 输入前 `attempt_once` 的初次、刷新及末次策略复核曾未使用与 APL 选择相同的来源／职业／方案键，可能重新开放已消费的边沿条目。现在运行命名空间贯穿三次复核；专项假输入器用例确认已消费的首项被略过。

## 仍有限制／不得推断

- 实际 Format 10 链路没有可用于每目标历史额度的精确目标身份字段，因此每目标使用条件必须显示 UNKNOWN。离线模型中的模拟身份不构成实机能力。
- 行范围键使用当前不可变运行快照中的行号，不是原版 Lua 表对象的持久身份。活动配置变化会停止旧运行并重建状态；跨任意编辑重排仍不保持条目额度。
- Format 10 会话或公开职业身份变化时，实验版清理人工 CD观察窗口，防止旧会话／职业串用；职业字段从 UNKNOWN 恢复为已知时也重置历史，因为未知期间不能证明没有切角。在新鲜历史窗口建立前保持 UNKNOWN／未就绪。
- 当前职业字段只能区分职业，不能代替未提供的玩家唯一身份。测试不覆盖同职业角色在同一 AP 会话内切换的隔离能力。
- UI 策略预览是只读的；不证明技能已经成功使用，不证明输入保护通过，不证明游戏实机派发成功。

## 证据索引

- 原版触发：`Tactic Echo Forever/APL/Custom.lua::LifecycleContext`、`PolicyRecord`、`ObservePolicy`、`PolicyAllowed`、`PolicySucceeded`、`PolicyStamp`、`ReconcilePolicyProgress`、`InternalCooldownSeconds`。
- 原版列表及历史：`Tactic Echo Forever/SequenceUsage.lua::ClearUsage`、`UsageTargetIdentity`、`ObserveUsageCombat`、`UsageEligibility`、`MarkUsage`、`PrepareUsage`、`ObserveInternalCooldownSuccess`、`MarkStrategySuccess`、`InternalCooldownReady`、`StrategySucceeded`；`Tactic Echo Forever/Sequence.lua::Start`、`Pause`、`Resume`、`Reset`、`Handle`。
- 实验版关键入口：`experiments/tef-next-mvp/tek_next/trigger_policy.py`、`cast_history.py`、`offline_lifecycle.py`、`priority_preview.py`、`qt_prototype/workbench.py`。
- 差分与回归：`tests/test_original_strategy_differential.py`、`test_original_sequence_differential.py`、`test_original_runtime_lifecycle.py`、`test_offline_lifecycle.py`、`test_cast_history.py`、`test_priority_preview.py`、`test_trigger_policy.py`、`test_qt_workspace.py`、`test_list_loop.py`。

差分和完整离线测试的本轮实际计数见[当前状态](CURRENT_STATUS.md)。未执行游戏内测试、真实输入测试或性能测试。
