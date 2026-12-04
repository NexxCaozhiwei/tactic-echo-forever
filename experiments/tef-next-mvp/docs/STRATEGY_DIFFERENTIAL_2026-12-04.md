# 原版策略条件离线对照

本次基于 `Tactic Echo Forever/APL/Custom.lua::StrategyCondition` 的实际 Lua 函数，以合成状态对照 `tek_next/maintenance_preview.py::condition`；测试不连接游戏和输入器。原始配置的清洗还依赖 `Custom.lua::CleanStrategies`、`Maintenance.lua`、`Profiles.lua` 和 `SkillGroups.lua`，不得将这些测试等同于完整运行语义一致。

| 条件 | 当前结果和证据 |
|---|---|
| `combat`、`moving`、`cooldown`、`cdmBuff`、`cdmCooldown` | `test_original_strategy_differential.py` 对真、假和未知的合成值直接调用原 Lua 与 Python 比较；身份冲突、实际 API 取值和配置清洗不在该对照范围。 |
| `usable` | 原版同时检查 `usable` 与 `power_ok`。此前 Python 只检查 `usable`，现补充原版三态组合；测试覆盖资源未知、资源不足及两者为真。实验派发路径尚未提供独立 `power_ok` 映射，相关策略将保守未知。 |
| `range`、`learned`、`succeeded`、`targetType`、`enemies`、`comboPoints` | 已增加合成数据模型，与原 Lua 对照公开布尔、目标类型和数量边界；实时观察尚未为这些条件完整接线，缺少数据时为未知。 |
| `distance` | 已增加精确值及开下界／闭上界的合成比较；六种操作符与原 `PublicConditions.DistanceCompare` 经由 `StrategyCondition` 对照。实时来源未接入时保持未知。 |
| `arcaneBlastStacks` | 合成层数与区间判断已和原 Lua 对照；未取得合格输入时保持未知。 |
| `nearbyEnemies`、`rangedEnemies`、`lossOfControl` | 合成公开上下界和控制探针已对照原 Lua 的 `Research.CountBoundsMatch`、`State.ControlMatch`；实时来源缺失时保持未知。 |
| `internalCooldown` | 合成状态按原版全局取最大阈值并优先检查；对照使用／跳过策略和真、假、未知。实验未接入可关联成功回执，不能推定真实计时。 |
| 旧 `cdmStacks` | 原版明确返回未知；实验也保持未知。不要将可编辑或可导入等同于可执行。 |
| 使用／跳过组合 | `test_strategy_combination_matches_original` 直接对照 `Custom.lua::CheckStrategies`，覆盖两个条件的真、假、未知及使用／跳过；仍需覆盖条件参数、空条件、多个策略及生命周期。 |

## 服务与实验模型

`strategy_validation`、`profile_validation` 和 `custom_validation` 是与原版条件、触发行为、自定义条目、方案、技能组清洗及旧字段升级规则对照的独立模型。历史配置可能含未知扩展字段，编辑器继续保留这些字段；不能把严格清洗直接用于覆盖导入内容。合成测试直接调用原版 `Custom.CleanStrategies`、`CleanBehavior`、`CleanRows`、`UpgradeStrategies`、`Profiles.Clean` 和 `SkillGroups.Clean` 对照常见、越界、缺失、待确认和嵌套参数。

`public_skill_state.py` 仅将当前精确观察槽中身份一致、原因码为公开的已学、可用、资源和范围布尔值提供给只读预览；重复身份、受限及未知不映射。该接线不改变派发资格。公开 `0/0` 和原版 `isActive` 的语义不直接等价，因此不从前者推导后者。

`offline_lifecycle.py` 是不接触输入的模型；固定序列的成功、失败后迟到成功、暂停后迟到成功、重复回执、重复次数、代次及完成，与原 `Sequence.lua` 在合成用例中直接对照。目标额度、目标变化导致的重复计数失效及已消耗条目跳过对照原 `SequenceUsage.lua`。保存、临时阻断、手动停止、首次世界进入、重试时钟未知与身份变化，以及起手中切换目标的基本处理对照原 `Runtime.lua`；技能组完成返回、保存返回、跨轮刷新和持续条件的未知／结束处理对照原 `SkillGroups.lua`。离线重试模型只计算资格，不调度或发送输入。这些用例没有覆盖完整身份匹配、全部技能组条件、全部重试及所有目标变化分支，不能视作完成原版生命周期迁移。

`offline_priority.py` 对照 `Custom.Evaluate` 的只读候选选择：高优先级条目未知时，原版仍可选择后面的已明确满足条目。当前实际 `SingleAttempt` 对未知高优先级条目更保守并阻断，不因离线对照而放宽输入门禁；因此两者的这个行为差异仍然存在。技能组接纳和边沿策略记录已覆盖部分合成用例，仍需覆盖更多分支。

离线运行模型进一步对照了策略触发额度、公开 GUID 关联、冷却历史、候选替换、自动攻击开启、重试判断及尾部窗口。`offline_queue.py` 仅在合成公开快照上判断固定序列及引导尾部；测试直接调用原 `Dispatch.CastQueueWindow` 和 `ChannelTailAllowed`，覆盖窗口内外、施法结束、战斗、引导阻断、重复次数、组内跨轮和已准备的 APL 队列基本边界。另对照 `PreemptOrigin`、`PreemptCast`、`PreemptCandidate`、`PreemptTick`、`PreemptPacket`、引导结束和后续回执等待的部分公开门禁，以及队列后续身份提升。精确成功才消耗实验策略额度；失败和身份不匹配不会消耗。模型不提出排队、停止或输入请求；APL 队列重新采样、更多技能组边界、完整抢占、复杂异常及跨模块回执链仍未完成。

`observation_presenter.py` 从 `studio.py::poll_observe` 提取配置及字段质量的纯格式化；`Observer`、状态仓库和配置模型保持原有职责。无效或过期帧不再向当前诊断及动作目录提供旧字段；有效帧中的技能、宏和物品目录不变。`SingleAttempt` 与 `PendingJournal` 是工作台实际调用的独立单次实验，`execution_gate.py` 和 `receipt_matcher.py` 是离线模型，未由工作台执行链调用；本轮不删除它们。

技能组已消耗状态增加与原 `SkillGroups.Admission` 的直接差分：只有非只读观察中策略明确为假才清除消耗；策略为真、未知或只读时保持消耗。目标身份、目标序号与心跳阶段的消耗状态变化也与原 `SkillGroups.Refresh` 直接对照。离线请求模型以会话和递增请求身份区分旧请求，不再无限累积请求对象；原版用于阻止重复精确回执的 GUID 身份墓碑及其容量上限仍在模型中保留。新增用例检查失败后替换、重载后的旧请求拒绝和新会话身份。

本轮回归中，实验项目测试 655 项通过；正式插件 Lua 模拟 393 项通过，正式桌面及仓库测试 262 项通过，正式桌面单元测试 249 项通过，插件目录单元测试 2 项通过；基线契约和 91 个正式及实验 Lua 文件的 5.1 语法检查通过。这些结果均为离线证据，不代表实机或真实派发通过。

按本轮约束，派发资格调用 `cdm_state(..., public_only=True)`，仅允许公开 CDM 状态进入实验输入判断；原生视觉仍可在观察及只读预览中展示，不重新标记为公开值。其他条件、历史方案、宏与物品的观察及编辑没有收紧。真实输入、完整策略和回执仍未验收。
