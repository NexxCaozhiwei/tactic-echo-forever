# 原版 Studio APL 语义对照矩阵

更新时间：2026-12-25

## 2026-12-25 四类 Format 10 条件与每目标触发接入

实验版已将 Format 10 已解码的生命／资源／目标生命档位（`health`、`resource`、`mana`、`targetHealth`）、目标施法观察（`targetCasting`、`targetInterruptible`、`targetCastDuration`、`targetCastRemaining`）、`enemies` 区间计数和 `trigger=target` 接入统一注册表、求值器与 Qt 编辑链。前两类保持 `NATIVE_VISUAL`／`OBSERVATION_ONLY` 来源质量，仅在 `priority`／`list` 消费；`enemies` 与时长／档位区间采用保守三态比较。`trigger=target` 按原版「目标选择周期回退层」以公开 `目标代次` 规范化为 `SELECTION:<n>` 计数（每周期单次消费、身份未知阻断），仍不推断目标实体 GUID；原版 GUID 优先层在 Format 10 未提供精确身份前保持未接入。详细能力与限制见[策略条件能力注册表](CONDITION_CAPABILITY_REGISTRY.md)。

## 2026-12-08 策略历史与触发额度

已对照原版 `Custom.lua`、`SequenceUsage.lua` 与 `Sequence.lua`：连续策略不消费历史；边沿只在精确成功后消费、运行时明确 FALSE 才重新武装；每战斗额度遇到 UNKNOWN 不变；固定列表的重复数／使用额度与普通 APL 分离。人工内置 CD 的成功时间独立于 `succeeded`，`Start`／`Reset` 清空额度与精确成功，却保留内置 CD 时间。实验版现将来源、职业和方案纳入触发键，只有被 `ReceiptMatcher` 接受的运行成功更新 `succeeded`，并在完成列表后重新启动时清理额度。

Format 10 未提供可用于实机每目标额度的精确目标身份；界面和运行求值返回 UNKNOWN。行号仅在不可变运行方案范围内使用；配置变更先停止旧运行。详细对照、有限支持项和证据见[策略历史与触发额度等价记录](ORIGINAL_HISTORY_QUOTA_PARITY.md)。

## 目的与结论

本文件以仓库内正式版 Lua 源码为行为依据，对照 `experiments/tef-next-mvp/tek_next` 的 Qt 工作台、策略预览和实验派发路径。它记录当前源码行为、差异和证据，不把历史审计结论直接当作现状，也不把离线测试等同于游戏内派发验收。

当前 Qt 实验版已经具备方案编辑、公开 Format 10 状态求值和连续尝试骨架，但**尚未与原版 Studio APL 的完整策略及生命周期等价**。宏、物品、技能组高级行为、目标策略、抢占、紧急退出、暂停恢复和真实游戏输入仍需按下表理解。

原版语义差分对照基点为 `f6bf57c718638fb48868633dd2baeda97f2f5fe0`。随后 `703896f75d80d65d1f0ef1e9508cf0114e9e7fcf` 加入本矩阵后又新增了原生视觉执行限制；本矩阵的来源规则已由2026-12-07纠偏更新。2026-12-08 普通 APL 及技能组生命周期专项的当前结论见[当前状态](CURRENT_STATUS.md)，技能组完整对照见[原版技能组生命周期对照](ORIGINAL_SKILL_GROUP_PARITY.md)。本矩阵持续按实际源码和测试更新；本轮仅修改实验版技能组状态、Qt协调和离线差分，不修改正式版插件、正式 TEK、TEAP v3 或 Format 10 线协议。

2026-12-08 技能组生命周期补充：已对照原版 `SkillGroups.lua`、`APL/Custom.lua`、`Sequence.lua`、`Runtime.lua`，补充父组与组内历史、轮次、UNKNOWN/ FALSE、终止消费、取消、暂停恢复、目标变化及只读预览差异。详细源码依据和测试边界见[原版技能组生命周期对照](ORIGINAL_SKILL_GROUP_PARITY.md)。本补充只修改独立实验版状态模型、Qt协调及离线测试，不改正式运行逻辑。

## 对照依据与证据范围

正式版实际源码：

- `Tactic Echo Forever/StudioWorkbench.lua`、`CustomAPLEditor.lua`：工作台的编辑、启用、选用及保存交互。
- `Tactic Echo Forever/Profiles.lua`、`APL/Custom.lua`：配置清理、策略条件、优先级选择和策略额度。
- `Tactic Echo Forever/APL/Engine.lua`、`APL/State.lua`、`APL/Conditions.lua`、`APL/PublicConditions.lua`：状态采样、资格与策略求值。
- `Tactic Echo Forever/Runtime.lua`、`Dispatch.lua`：运行意图、暂停、门禁、请求、重试及回执协调。
- `Tactic Echo Forever/SkillGroups.lua`、`Maintenance.lua`、`Sequence.lua`、`SequenceUsage.lua`：技能组、增益维护、固定序列及次数额度。

Qt 侧重点：

- `tek_next/plan_model.py`、`offline_priority.py`、`offline_lifecycle.py`：配置规范化和原版差分模型。
- `tek_next/condition_capabilities.py`、`maintenance_preview.py`、`strategy_preview.py`、`priority_preview.py`：能力声明、条件与公开状态求值。
- `tek_next/trigger_policy.py`、`list_loop.py`、`cast_history.py`、`maintenance_dispatch.py`、`receipt_matcher.py`、`maintenance_journal.py`：触发额度、技能组/列表、计时、尝试及回执。
- `tek_next/qt_prototype/workbench.py`、`workspace.py`：草稿、保存方案、实时身份、界面和运行快照协调。

测试依据：`tests/test_original_strategy_differential.py` 直接加载本仓库原版 Lua 的 `Custom.lua`、条件及状态函数，与 Python 普通APL策略和候选模型作合成状态差分；该专项目标为1043项。技能组及生命周期证据见[原版技能组生命周期对照](ORIGINAL_SKILL_GROUP_PARITY.md)和当前状态页的实际测试结果。所有这些都是合成状态或假输入器测试，不代表真实客户端输入验收。

## 2026-12-08 普通 APL 源码语义与整改

本节直接以正式版 `Tactic Echo Forever/APL/Custom.lua`、`Conditions.lua`、`PublicConditions.lua`、`Engine.lua`、`State.lua` 为准。单条策略预览用于解释条件组；完整APL候选还要叠加行状态、技能默认资格和优先级顺序，二者不是同一种入口。

| 原版函数／职责 | 原版确定行为 | TEF Next 对照与整改 | 结论 |
| --- | --- | --- | --- |
| `Custom.CleanRows` | 最多16行；默认 `enabled=true`；类型错误、未知字段、非法策略或目标模式会将行标为无效；显式停用行不能候选。`requireReady` 可被清理保存，但不自动成为资格条件。 | `priority_preview` 默认启用缺省值、拒绝错误启用类型和无效行，并验证策略／行为结构；单行输入验证拒绝原版不接受的 `targetType=neutral`。 | 常见合法结构与启用行为对齐；共享配置中保留的固定列表字段按普通APL适配规则不参与求值，和原版原始 `CleanRows` 对含这些额外字段行的拒绝行为有意不同，见字段归属说明。 |
| `Custom.CleanStrategies` | 最多8组、每组1至8个条件；组和条件只接受白名单字段及合法参数；空条件组和未知条件无效；`rangedEnemies` 清理为 `nearbyEnemies`。 | `strategy_validation.clean_strategies/clean_condition` 使用统一条件能力表验证并保留未知数据边界；原版不接受的中立目标类型不再通过校验。 | 已支持条件结构以 Lua 清理器做合成对照；格式10未提供的条件仍是未知或不支持，不伪造值。 |
| `Custom.SampleStrategies`、`Custom.Sample`、`State:Sample` | 按当前行采样精确技能动作；相同身份复用读取；按实际条件才采集目标类型、CDM、距离、人数、已学、施法成功及控制探针；采样前后复核代次、回执序号、状态修订号。 | `strategy_preview.public_state` 从新鲜 Format 10 帧及已配置目录构造状态；未知、冲突和过期保持未知；按入口能力表控制 `PUBLIC` 与 `NATIVE_VISUAL`。桌面端没有原版逐法术 `C_Spell.GetSpellLossOfControlCooldownInfo(id)` 字段，当前普通APL使用格式10控制探针汇总值。 | 采样职责与未知处理部分等价；失控默认资格的数据粒度不同，不能宣称该字段来源完全等价。 |
| `Custom.StrategyCondition`、`CheckStrategies`、`Conditions:All` | 每组条件是 AND；所有有条件的 `use` 组必须都成立；任一完整为真的 `skip` 组立即否决。单组里出现假即可确定该组假，即使同组另有未知；使用组明确假优先于其他组未知。未知不会转成假。`internalCooldown` 从所有策略中取最大阈值并在组条件前复核。 | `maintenance_preview.condition/evaluate_row` 对三态执行相同组合；`test_original_strategy_differential.py` 对多 use 组、skip 组和四个真／假／未知输入做81种原版函数差分，并对策略结果和五项默认资格做729种组合差分。 | 已按合成状态通过原版三态语义差分；具体客户端字段是否能取得仍由数据来源状态决定。 |
| `Custom.Check` | 行无效、停用、维护占用、动作身份不支持或技能组无步骤先阻断；再检查策略、行为额度及默认技能资格。原版默认资格为已学、可用、资源足够、范围内、无失控阻断；明确不满足会压过未知。行的移动／旧冷却／距离／CDM／人数字段另行检查。普通预览不要求战斗；战斗是运行派发门禁。`requireReady` 被清理和传给 `Read` 的参数位存在，但 `Sample` 对普通行传 `false`，`Check` 的 `ActionTerms` 也传 `false`，所以不构成原版普通APL候选门槛。 | `offline_priority.check` 保留原版差分语义；实际 `priority_preview` 另加 TEFN 产品门禁：冷却明确活动时跳过，冷却未知时不产生该行候选。`maintenance_dispatch` 末次复核再次要求公开冷却明确就绪，且不依赖旧 `requireReady` 字段。 | 策略条件仍与原版求值分层；冷却门禁是用户明确要求的 TEFN 运行语义差异，不宣称与原版普通 APL 默认资格等价。 |
| `Custom.Evaluate` | 按配置顺序检查所有行并保留轨迹，选择第一个明确为真的候选。较高行假或未知都不阻止继续检查后续行；仅一项真才能成为候选。 | `priority_preview.preview_priority` 继续扫描并保留每行诊断，选择第一条通过策略和公开资格的候选；没有候选时整体可为 `UNKNOWN`，但存在后续候选时仍返回该候选。 | 顺序及未知回落已通过原版候选差分。 |
| `ConditionView`、`Audit`、`Explain` | `ConditionView` 展示采样值和三态原因；`Audit` 只查配置矛盾、预算等可静态证明问题；`Explain` 重新采样并逐行调用 `Check`，这些解释功能本身不授权输入。 | 单条 `preview_row` 只解释该行策略；完整 `preview_priority` 才包含启用／身份／默认技能资格／行序。UI单条“策略预览”不得将其显示为完整APL候选。 | 职责差异已记录；合成测试确认策略结果相同而未学技能仍不能进入完整候选。 |
| `Engine.Refresh`、`Evaluate`、`Ledger`、`Invalidate` 与 `State:Invalidate` | 普通 APL 每约50毫秒有效周期采样并重评；`Evaluate` 委托 `Custom.Evaluate`；`Ledger` 展示已有轨迹；状态失效递增修订并清静态缓存，采样中身份／修订变化则丢弃样本。候选与最终 `Allowed`／运行门禁分层。 | Python预览由Qt现有轮询及新鲜 Format 10帧驱动；运行引擎、请求和输入保护仍是独立层，单纯预览不生成输入。 | 职责边界对齐；Next轮询间隔不等于原版50毫秒采样，见生命周期表。 |

### 字段归属与边界

- 原版 `Profiles.lua`／固定序列步骤及 `Sequence.lua`／`SequenceUsage.lua` 使用 `repeatCount` 和 `usagePolicy` 管理列表步骤的精确成功次数与使用周期；`Custom.CleanRows` 的普通APL白名单不含这两个字段。实验版为兼容共享配置而可保留这类字段，但普通 `selection_mode='priority'` 不读取计数或限制；只有固定列表 `selection_mode='list'` 继续执行对应限制。现有优先级计数器仍可能被兼容路径更新，但不影响普通APL候选。
- 原版 `requireReady` 不是普通 `Custom.Check` 的默认技能可用条件。用户于2026-12-08明确要求 TEFN 实验的所有派发模式默认禁止公开冷却中技能，且冷却状态未知也阻断；因此这是有意的产品语义差异。旧 `requireReady` 字段为兼容旧配置保留，但不再控制该门禁。
- 公开技能身份和资格按精确 SpellID 匹配。默认 `known/usable/power_ok/in_range/loss_control_clear` 与策略条件采用 AND；不允许缺失字段冒充真。原版逐技能失控冷却信息与当前格式10汇总控制探针的来源粒度差异仍待单独解决；本轮未更改 AP 协议，也未从未知值构造逐技能结果。
- 原版 `targetType` 仅允许 `enemy/friendly/self/none`。尽管格式10可能观测到 `neutral`，该值不能通过原版普通APL条件清理器，实验版校验现已拒绝将它作为可保存条件。
- 同一普通APL配置字段仍可用于静态审计和已保存结构；`Audit` 警告／错误不等于当前候选，`Ledger` 和 `Explain` 是诊断，不是派发许可。候选之后的运行意图、门禁、前台、输入保护及精确回执按既有独立链路复核。

## 配置字段归属

| 配置对象 | 原版字段/范围 | Qt Next 当前映射 | 当前结论 |
| --- | --- | --- | --- |
| 普通优先级条目 | 最多16行；精确 `spellID`、`enabled`、`targetMode`、基础可用/移动/冷却/距离/CDM/敌人数属性、`strategies`、可选 `group`、`behavior` | `plan_model` 保留旧字段、未知字段和精确身份；Qt 活动运行从已保存且启用并选用的方案复制快照 | 常用字段部分等价；未实现属性会保留配置并阻止该行执行，不会静默转成无条件 |
| 使用/跳过策略 | 每条最多8组，每组1–8条件；组内条件全部满足；所有使用组均须满足；任一跳过组满足即跳过；未知不当作假 | `maintenance_preview.evaluate_row` / `offline_priority.check`；差分测试调用原版 `CheckStrategies` | 覆盖的公开条件在合成输入下通过差分；这不覆盖每个客户端 API 的实机真实性 |
| 普通 APL 次数 | `repeatCount`／`usagePolicy` 不属于 `Custom.CleanRows` 普通 APL 白名单；固定序列步骤由 `Profiles.lua`、`Sequence.lua` 与 `SequenceUsage.lua` 处理 | `priority_preview` 的 `priority` 入口忽略共享配置中残留的固定列表次数字段；`list` 入口仍验证并使用次数／使用轮次 | 普通 APL 不按列表字段限次；兼容共享数据时，清理行为与原版拒绝含未知字段的原始 APL 行存在已注明差异 |
| 固定列表步骤 | `repeatCount` 1–99、`usagePolicy=always/target/combat`、`skipUnavailable`、精确 `matchIDs`、`targetMode`、策略及可选技能组 | Qt `ListLoopRun` 支持已迁移平铺步骤及对应字段；未迁移的组/目标语义明确阻断 | 部分迁移；不得把列表循环字段套用到普通 APL |
| 技能组 | 最多36个组内步骤、轮次、策略、起手沿用、维持/退出属性及父行身份 | Qt 优先级与列表复用 `ListLoopRun`；父额度、组消费、子步骤历史与终态分开，取消恢复父行，暂停保留匹配组游标 | 多轮、父条件、未知、取消、暂停、目标变化和只读预览已有离线差分；缓存节奏、目标 GUID 与实机生命周期仍有限 |
| 人工内置 CD | 作为技能策略的独立就绪门；取多条策略中最大的内置秒数；成功事件由施法身份去重 | Qt `CastHistory` 接收公开成功事件，单次成功只记一次；策略检查与运行门禁共用 | 受已观察的公开事件和本地时钟限制；不等同于游戏 CD，也不提供未观测技能的推断 |
| 触发方式 | `continuous/edge/target/combat`；作用域 `entry/spell`；另有 `emergency`、`after=resume/exit`、`preempt`、`preemptChannel` | Qt Priority／列表执行路径接入 `continuous/edge/target/combat` 与 `entry/spell` 的受支持子集；`target` 以公开目标选择代次作为回退层计数 | 紧急/抢占、`after=exit` 等仍是明确缺口；读取/导入成功不代表可执行 |
| 方案状态 | 原版 Studio 分开显示编辑草稿、已启用方案、当前选用方案和运行状态；编辑标签切换不自动运行；保存会停止旧派发 | Qt 工作区以 `data` 草稿、`saved` 已保存数据、`selectedPlans`、`enabledPlans` 和运行快照分别表示；活动运行不再依赖当前浏览行或未保存草稿 | 本轮修复浏览/编辑与活动运行配置耦合；状态仍须在 Qt UI 和游戏端分别验收 |

## 条件类型与公开数据差分

| 条件 | 原版求值语义 | Qt Next 数据来源/行为 | 状态 |
| --- | --- | --- | --- |
| `usable` | 技能可用且资源足够 | Format 10 动作目录公开 `usable` 与 `power_ok` | 已映射；字段未知仍为未知 |
| `range` | 技能公开范围判定 | 动作目录 `in_range` | 已映射 |
| `cooldown` | 公开冷却活动布尔值 | 动作目录 `cooldown_ready` 的反向活动语义 | 已映射；只有明确选择该条件才要求冷却状态 |
| `learned` | 指定精确 ID 是否已学 | 动作目录已学状态 | 已映射；目录缺失或冲突不推断 |
| `succeeded` | 指定技能的精确成功记录 | Format 10 成功施法事件 / `CastHistory` | 已映射到已观察事件；观察范围外不宣称成功 |
| `moving`、`combat` | 自身移动/战斗公开值 | Format 10 环境页 | 已映射 |
| `lossOfControl` | 失控探针按控制类型匹配 | Format 10 已编码失控页；未知类型/不完整页为未知 | 有限映射 |
| `distance` | 目标距离区间按比较操作符求值 | Format 10 公开距离上下界；区间无法决定时为未知 | 已映射；不是精确码数 |
| `targetType` | 按公开目标类别比较 | Format 10 目标类型 | 已映射；与 `targetMode`（施放对象选择）不是同一概念 |
| `enemies` | 精确可见敌人数与上下界比较 | 公开可见敌人数页同时保留精确计数与公开区间；按保守三态比较（完全在内为真、完全在外为假、交叉为未知） | 实验版区间已接入；仍不推断全部敌人数 |
| `nearbyEnemies` | 指定半径的可见敌人数界限 | Format 10 半径计数；新建半径为5、10、20、25、30、35码 | 已映射；仅表示可见探针范围结果 |
| `cdmBuff`、`cdmCooldown` | 指定观察身份的 CDM 条件值 | TEFN 配置分页的精确观察身份；区分 `PUBLIC` 与 `NATIVE_VISUAL` | APL／列表允许完整验证的原生状态按使用、跳过条件求值并可参与候选选择；输入仍须通过独立运行门禁与保护 |
| `auraPresence` | 原版 Lua 主线没有同等 Format 10 来源 | TEFN 自身有益光环原生视觉观察 | APL／列表允许唯一启用、身份准确、新鲜稳定的自身有益光环；来源标记 `NATIVE_VISUAL / OBSERVATION_ONLY`；增益维护和普通公开预览不消费 |
| `internalCooldown` | 技能成功后，在配置时长内不满足；多个记录取最大秒数 | 本地精确施法历史 + 单调时钟；人工施放的成功事件也开始计时 | 已实现为独立人工限制，不会因人工施放缺少 TEK 发键而漏记；未知身份/时间不伪装为就绪 |
| `comboPoints` | 潜行者公开 `UnitPower(ComboPoints)`，0～10 整数含边界；派发前复查共享读取 | Format 10 连击点公开观察页 `p[1506..1512]`（`PUBLIC`） | 已接入潜行者全部模式；Secret、缺失、非整数、越界、非潜行者或离线裸注入保持 UNKNOWN；不从残留连击点推断目标有效 |
| `arcaneBlastStacks`、`cdmStacks` | Lua 有清理/求值分支，但源值须由对应探针提供 | 当前 Format 10 没有已接入的公开数值映射；旧配置保持 `UNKNOWN` | 不支持新建/执行；不会从原生界面颜色或未公开值反推数值 |
| `rangedEnemies` | 历史别名 | 清理时规范化为 `nearbyEnemies` | 仅兼容旧配置，不作为新条件 |

**模式边界：**来源许可由条件能力注册表按入口给出，数据有效性另行核验。单行预览、APL 候选、列表／技能组、`SingleAttempt` 发送前复核及 edge 条件重触发共享对应入口的来源与条件求值；不会只在预览时接受 `NATIVE_VISUAL`。条件满足仅产生候选，仍需技能资格、目标、运行意图、游戏门禁、前台、输入保护及精确回执流程，不直接等同于真实输入许可或游戏成功。

## 优先级选择、派发与失败重试

1. 原版 `APL.Custom:Evaluate` 按配置顺序逐项调用 `Check`，返回首个明确满足的候选；前序 UNKNOWN 保留在诊断中，但不会覆盖后续明确满足项。
2. 条目条件成立不等于能够派发。原版还要通过技能学习/可用性/资源/范围、目标、战斗来源、全局运行意图、TEK 输入门禁和精确回执。
3. 精确成功回执推进生命周期；下一次条件采样重新从第一优先级求值。`ConditionSampleInterval` 为0.05秒。
4. 明确失败不构成成功，不推进触发额度或序列进度；原版 `retryDelay` 默认0.15秒、上限0.5秒，之后重新求值。TEK 仍用自己的发送速率门禁；输入频率限制不是 APL 固定等待。
5. Qt 保持“精确成功后从高优先级重评、明确失败不推进且不跳过失败项”的策略语义，但实际时钟与原版不同：成功门槛为至少50毫秒、明确失败门槛为至少150毫秒，这两个门槛只设置下一次可重评的最早时刻；真正执行 `tick_priority()` 的是工作台 `QTimer` 轮询，默认200毫秒，可配置为100、200、300或500毫秒，并且仍须等到新鲜观察帧。因此 Qt 并非每50毫秒采样，不能据此宣称节奏等价。UNKNOWN/AMBIGUOUS 与明确失败分离，结果未知不重发。

Qt 最近的候选检查还要求唯一的精确 `kind=spell` 动作身份、有效按键和公开资格。宏与物品在配置/目录侧保留，不会因 APL 候选当前不支持宏或物品执行而静默转成技能或丢弃；实际兼容差异列在下方。

## 生命周期差异矩阵

| 场景 | 原版 Lua | Qt Next 当前行为 | 结论/原因 |
| --- | --- | --- | --- |
| 条件持续满足 | 每个有效采样周期重评；精确成功后再选 | 成功门槛至少50毫秒；由默认200毫秒（可选100/200/300/500毫秒）的工作台轮询实际调用，且须有新鲜观察帧 | 重评原则对齐；轮询节奏不等价于原版50毫秒采样 |
| 条件明确变假 | 仅 edge 条件明确为假时重新武装；资源/范围/冷却变化不重新武装 | edge 观察使用与优先级求值相同的来源能力；有效 `NATIVE_VISUAL` 明确为假可重新武装；UNKNOWN 不重新武装 | 规则对齐并有合成差分 |
| 每战斗触发 | 公开战斗边界形成 epoch；成功回执后本轮消耗 | `TriggerPolicyState` 按已知战斗转换和成功回执计数 | 离线主要路径对齐；AP 会话切换及真实战斗周期需实机验证 |
| 每目标触发 | 使用公开 GUID 或选择代次回退，容量有限 | 接入原版选择周期回退层：公开 `目标代次` 规范化为 `SELECTION:<n>`，每周期单次消费、256 容量上限、身份未知阻断；不推断目标 GUID | 回退层已接入并有合成测试；GUID 优先层因 Format 10 无公开身份仍未接入，实机待验证 |
| 技能作用域额度 | 按来源、职业、场景、技能和触发类型共享 | 当前执行键主要按技能 ID 共享 | 未完全等价；跨配置共享范围需要独立核对 |
| 技能组完成/重触发 | `Restore(..., finished=true)` 登记组消费；只有完整 `GROUP_FINISHED` 且组有成功并且策略身份戳未变时结算父策略额度；无行为组需父策略明确 FALSE 才重开 | 本轮修复：完整组至少一次精确成功才结算父 edge/combat 额度；无成功的跳过组、维持退出或目标中断只记录终态，不冒充父策略成功；无行为组的消费只在明确 FALSE 时清除 | 离线 Lua/Python 差分及 Qt 假输入器覆盖；未知不重置额度，实机仍待验证 |
| 暂停再开始 | `Runtime:Stop` 的手动暂停保留 `groupRun` 与策略记录，并清 `groupConsumed`；显式停止、重置、配置失效和异常退出会恢复未完成父行 | Qt 总派发开关暂停保留匹配的组游标与触发策略；显式停止或异常结束清掉组运行器；重启仅恢复匹配的暂停方案 | 新增离线 Qt 回归覆盖暂停至当前子步后继续；未确认回执仍受持久日志锁保护；不是实机验收 |
| 目标变化和异常退出 | `Refresh` 在目标上下文变化时以 finished 方式恢复父行；`GROUP_STOPPED` 等未完成退出恢复父行但不登记成功组或成功策略 | 公开目标代次变化中止组，清理旧目标消费；活动组终态按 finished 规则记录；`ListLoopRun.stop()` 记录取消并恢复父行，不推进父策略额度 | 有合成与原 Lua 函数差分；目标代次不等于 GUID，每目标语义仍不支持 |
| 保存/切换方案 | Studio 标明“保存停止旧派发”；编辑标签不切换运行方案；选方案重置相关运行状态 | Qt 启动需匹配已保存、启用且选用方案；运行时使用深拷贝；浏览和草稿变化不替换运行快照 | 本轮修复了活动配置被浏览选择/草稿改动误停；与原版保存后的重置细节仍有差异 |
| 增益维护所有权 | 维护列表先于战斗来源，维护成功后记录完成并恢复原来的序列/候选 | Qt 单次尝试诊断能独立预览；运行资格已对全部职业开放，支持法术／宏／物品条目与脱战补增益／使用物品；自动恢复与物品无公开施法回执时的状态所有权仍不完全等价 | 部分迁移，需单独进行维护专测 |
| 目标模式 | 支持 auto/self/friendly/enemy/ground | 优先级/列表执行仅支持 auto；维护限定 auto/self | 其余目标方式明确阻断，不伪称已迁移 |
| 抢占/紧急退出 | `preempt`、`preemptChannel`、`emergency`、`after=exit` 可由原版协调器识别 | Qt 当前不执行这些配置；面板/运行诊断应将其显示为未接入 | 未迁移；不扩大真实输入链 |
| 回执 UNKNOWN | 保留请求身份，不能用不明失败推进 | 持久日志记录该尝试后继续评估，未确认历史不隔离同一技能及包含它的技能组；未知不计成功、不推进步骤；普通技能组改为组从头重来且不结算父额度 | 本轮强化并有测试；只证明离线分类与继续语义，不证明真实客户端回执 |

## 历史施工：Qt 状态一致性及安全整改

- 活动运行配置校验改为比较运行快照与**已保存且启用、选用的方案**，不再要求当前浏览选择与运行方案一致，也不因无关草稿变更停止已保存运行快照。
- 实时职业/观察更新保留策略草稿控件，不用观察轮询重建正在编辑的条件。
- 纠偏前 `703896f` 将 Qt 实际执行中的普通 APL、列表和 `SingleAttempt` 的原生视觉来源硬性关闭；本轮已撤销该新增限制，并按能力注册表恢复与预览一致的 APL／列表求值。来源和质量仍保留，其他输入保护不变。
- 技能组父触发额度延迟到整组精确完成后结算；观察到组内沿用起手成功不会提前消耗父组额度。
- 对无起手超时后的安全重试增加完整约束：同一 AP 会话、帧新鲜、明确无活动施法、事件序号未变化、人工输入代次未变化、尝试日志仍为 `INPUT_CALLING`、活动已保存方案未变化，以及动作身份唯一。旧 UNKNOWN/AMBIGUOUS 结果保留日志并停止，禁止重发。
- 修复过期帧分支引用已删除局部变量的问题：现在等待新鲜 AP 帧，不会因此抛出未处理异常。

## 尚未等价或未验证项目

| 项目 | 当前原因 | 验收/后续条件 |
| --- | --- | --- |
| `target` 触发的 GUID 优先层与目标作用域技能策略 | Format 10 没有公开目标实体 GUID；实验版已按目标选择周期回退层计数 | 待公开身份协议补充后接入 GUID 优先层；本轮接入不改变 Format 10 协议 |
| 抢占、引导抢占、紧急策略及 `after=exit` | Qt 没有完整移植原版抢占/紧急生命周期 | 先建立原版事件时序差分及 UI 明确提示；不增加自动输入 |
| 暂停与停止分离 | Qt 总派发开关暂停保留匹配运行器；明确停止会丢弃活动运行器 | 本轮已通过 Qt 假输入器覆盖当前组内步骤的暂停／恢复；未确认回执仍阻断恢复，重置及方案变化收口为取消 |
| 技能作用域触发身份 | Qt 当前键比原版身份维度更少 | 增加职业、场景和来源隔离测试；保证跨职业/方案不共享额度 |
| 宏、物品、饰品、武器动作派发 | 当前连续优先级候选只执行唯一技能动作；其他动作类型不应被改造成技能 | 需单独迁移正式输入器的动作类型及回执身份；原配置保留 |
| 目标模式与组的复杂生命周期 | 指定目标方式、目标 GUID、组内维护插入及原版短期维持快照缓存尚未等价 | 目标代次变化、轮次、UNKNOWN／FALSE、暂停／取消已有离线测试；剩余项需具备对应公开身份和客户端事件后再逐项迁移 |
| 手动内置 CD 与游戏实机事件覆盖 | Qt 依赖已观察到的 Format 10 施法事件；未收到事件时不能假定技能成功 | 记录手动施放、取消/打断、重复事件、成功事件身份与时钟边界；游戏内测试另行记录 |
| APL 真实派发 | 本轮只有离线测试、PyInstaller 冒烟和候选构建 | 仍需在正确游戏窗口前台、无人工按键冲突的条件下由用户实测并检查会话日志 |

## 当前验证记录

- 2026-12-08 技能组生命周期专项：4个定向测试模块 `175 passed`；实验目录全量离线回归 `1839 passed, 2 skipped`，25条 Pillow 弃用警告；Python `compileall` 通过。实际用例和边界见[原版技能组生命周期对照](ORIGINAL_SKILL_GROUP_PARITY.md)。
- 2026-12-08 原版 `Custom.lua` 条件／候选差分：`test_original_strategy_differential.py` 为 `1043 passed`，包括729种策略三态与五项默认技能资格组合、81种多使用组／跳过组状态组合、配置启用清理、优先级回落，以及单条策略预览与完整APL资格区别。
- 普通 APL／列表保留定向回归：`py -m pytest tests/test_original_strategy_differential.py tests/test_priority_preview.py tests/test_strategy_preview.py tests/test_maintenance_dispatch.py tests/test_list_loop.py -q`，`1153 passed`。
- 上一阶段普通 APL 专项当时的全实验回归为 `1812 passed, 2 skipped`；本轮较新的最终结果以上述技能组专项记录为准。
- Qt候选构建专项：2026-12-07历史记录为 `86 passed`；PyInstaller `onedir` 构建及 `--smoke-test` 当日通过。这些不是本轮重新执行的构建结果。
- 本轮未构建、部署或启动程序；没有游戏内策略、实际输入、施法成功或性能测试证据。源码差分与离线测试不代表真实客户端数据来源或实际派发已经等价。
