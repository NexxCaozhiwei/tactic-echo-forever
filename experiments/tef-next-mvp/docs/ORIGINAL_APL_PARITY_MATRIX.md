# 原版 Studio APL 语义对照矩阵

更新时间：2026-12-07

## 目的与结论

本文件以仓库内正式版 Lua 源码为行为依据，对照 `experiments/tef-next-mvp/tek_next` 的 Qt 工作台、策略预览和实验派发路径。它记录当前源码行为、差异和证据，不把历史审计结论直接当作现状，也不把离线测试等同于游戏内派发验收。

当前 Qt 实验版已经具备方案编辑、公开 Format 10 状态求值和连续尝试骨架，但**尚未与原版 Studio APL 的完整策略及生命周期等价**。宏、物品、技能组高级行为、目标策略、抢占、紧急退出、暂停恢复和真实游戏输入仍需按下表理解。

原版语义差分对照基点为 `f6bf57c718638fb48868633dd2baeda97f2f5fe0`。随后 `703896f75d80d65d1f0ef1e9508cf0114e9e7fcf` 加入本矩阵后又新增了原生视觉执行限制；本矩阵的来源规则已由2026-12-07纠偏更新，当前实现状态见[当前状态](CURRENT_STATUS.md)。本轮只修改实验版 Qt 工作台、策略／诊断模块、实验回归及中文文档；不修改正式版插件、正式 TEK、TEAP v3 或 Format 10 线协议。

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

测试依据：`tests/test_original_strategy_differential.py` 直接加载仓库中的原版 Lua 策略函数，与 Qt/Python 公开条件结果作合成状态差分；本轮该文件223项通过。另有 `test_original_sequence_differential.py`、`test_original_runtime_lifecycle.py`、`test_original_queue_differential.py`、`test_original_maintenance_differential.py`，直接执行原版 Lua 相关模块并对照离线模型；五组定向差分共346项通过。实验目录全量测试另验证 Qt 页面、输入保护、观察和配置等模块。本轮没有进行真实客户端输入验收。

## 配置字段归属

| 配置对象 | 原版字段/范围 | Qt Next 当前映射 | 当前结论 |
| --- | --- | --- | --- |
| 普通优先级条目 | 最多16行；精确 `spellID`、`enabled`、`targetMode`、基础可用/移动/冷却/距离/CDM/敌人数属性、`strategies`、可选 `group`、`behavior` | `plan_model` 保留旧字段、未知字段和精确身份；Qt 活动运行从已保存且启用并选用的方案复制快照 | 常用字段部分等价；未实现属性会保留配置并阻止该行执行，不会静默转成无条件 |
| 使用/跳过策略 | 每条最多8组，每组1–8条件；组内条件全部满足；所有使用组均须满足；任一跳过组满足即跳过；未知不当作假 | `maintenance_preview.evaluate_row` / `offline_priority.check`；差分测试调用原版 `CheckStrategies` | 覆盖的公开条件在合成输入下通过差分；这不覆盖每个客户端 API 的实机真实性 |
| 普通 APL 次数 | `repeatCount` 属于固定序列步骤，不是普通 APL 的通用重复次数 | `priority_preview` 只对显式 `usagePolicy=target/combat` 使用次数；普通 `always` 不按 `repeatCount` 限制 | 与原版字段归属一致；`target` 因无稳定目标身份保持未知 |
| 固定列表步骤 | `repeatCount` 1–99、`usagePolicy=always/target/combat`、`skipUnavailable`、精确 `matchIDs`、`targetMode`、策略及可选技能组 | Qt `ListLoopRun` 支持已迁移平铺步骤及对应字段；未迁移的组/目标语义明确阻断 | 部分迁移；不得把列表循环字段套用到普通 APL |
| 技能组 | 最多36个组内步骤、轮次、策略、起手沿用、维持/退出属性及父行身份 | Qt 优先级与列表均有组状态机；本轮修正父行触发额度仅在整组完成后消耗 | 基础路径已有合成覆盖；复杂暂停、目标/维持/退出组合尚未证明等价 |
| 人工内置 CD | 作为技能策略的独立就绪门；取多条策略中最大的内置秒数；成功事件由施法身份去重 | Qt `CastHistory` 接收公开成功事件，单次成功只记一次；策略检查与运行门禁共用 | 受已观察的公开事件和本地时钟限制；不等同于游戏 CD，也不提供未观测技能的推断 |
| 触发方式 | `continuous/edge/target/combat`；作用域 `entry/spell`；另有 `emergency`、`after=resume/exit`、`preempt`、`preemptChannel` | Qt Priority 执行路径接入 `continuous/edge/combat` 与 `entry/spell` 的受支持子集 | `target`、紧急/抢占、`after=exit` 等仍是明确缺口；读取/导入成功不代表可执行 |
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
| `enemies` | 精确可见敌人数与上下界比较 | 公开计数只有精确时可判断；区间不足以证明阈值即未知 | 受限映射 |
| `nearbyEnemies` | 指定半径的可见敌人数界限 | Format 10 半径计数；新建半径为5、10、20、25、30、35码 | 已映射；仅表示可见探针范围结果 |
| `cdmBuff`、`cdmCooldown` | 指定观察身份的 CDM 条件值 | TEFN 配置分页的精确观察身份；区分 `PUBLIC` 与 `NATIVE_VISUAL` | APL／列表允许完整验证的原生状态按使用、跳过条件求值并可参与候选选择；输入仍须通过独立运行门禁与保护 |
| `auraPresence` | 原版 Lua 主线没有同等 Format 10 来源 | TEFN 自身有益光环原生视觉观察 | APL／列表允许唯一启用、身份准确、新鲜稳定的自身有益光环；来源标记 `NATIVE_VISUAL / OBSERVATION_ONLY`；增益维护和普通公开预览不消费 |
| `internalCooldown` | 技能成功后，在配置时长内不满足；多个记录取最大秒数 | 本地精确施法历史 + 单调时钟；人工施放的成功事件也开始计时 | 已实现为独立人工限制，不会因人工施放缺少 TEK 发键而漏记；未知身份/时间不伪装为就绪 |
| `arcaneBlastStacks`、`comboPoints`、`cdmStacks` | Lua 有清理/求值分支，但源值须由对应探针提供 | 当前 Format 10 没有已接入的公开数值映射；旧配置保持 `UNKNOWN` | 不支持新建/执行；不会从原生界面颜色或未公开值反推数值 |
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
| 每目标触发 | 使用公开 GUID 或选择代次回退，容量有限 | Format 10 未提供稳定目标身份，Qt 明确返回 UNKNOWN | 未接入，不以目标代次猜 GUID |
| 技能作用域额度 | 按来源、职业、场景、技能和触发类型共享 | 当前执行键主要按技能 ID 共享 | 未完全等价；跨配置共享范围需要独立核对 |
| 技能组完成/重触发 | 完成后父组消耗，只有父策略明确为假才重开；组成功后才结算父策略额度 | 本轮修复：整组完成后才消耗父 edge/combat 额度；组内在途步骤仍持有当前等待 | 已有合成回归；复杂失败、目标变化和维护插入组合未证明全等价 |
| 暂停再开始 | 普通 `Runtime:Stop` 调用 `Engine:Pause`，保留策略记录；显式 `Engine:Start/Reset` 才清理相应使用状态 | Qt 的 `stop_priority()` 目前清理触发状态，下一次 `arm_priority_once()` 重新建立；没有独立 pause/resume 控件 | 明确差异：Qt 停止/重启会重新发放 edge/combat 额度；需要在确认 UI 操作含义后补成独立暂停/重置语义 |
| 保存/切换方案 | Studio 标明“保存停止旧派发”；编辑标签不切换运行方案；选方案重置相关运行状态 | Qt 启动需匹配已保存、启用且选用方案；运行时使用深拷贝；浏览和草稿变化不替换运行快照 | 本轮修复了活动配置被浏览选择/草稿改动误停；与原版保存后的重置细节仍有差异 |
| 增益维护所有权 | 维护列表先于战斗来源，维护成功后记录完成并恢复原来的序列/候选 | Qt 单次尝试诊断能独立预览；运行资格当前仅法师，自动恢复和原版状态所有权还不完全等价 | 部分迁移，需单独进行维护专测 |
| 目标模式 | 支持 auto/self/friendly/enemy/ground | 优先级/列表执行仅支持 auto；维护限定 auto/self | 其余目标方式明确阻断，不伪称已迁移 |
| 抢占/紧急退出 | `preempt`、`preemptChannel`、`emergency`、`after=exit` 可由原版协调器识别 | Qt 当前不执行这些配置；面板/运行诊断应将其显示为未接入 | 未迁移；不扩大真实输入链 |
| 回执 UNKNOWN | 保留请求身份，不能用不明失败推进 | 持久日志 `PENDING` 未确认时停止并保留；不允许用新尝试覆盖旧未知结果 | 本轮强化并有测试；只证明隔离与离线分类，不证明真实客户端回执 |

## 本轮 Qt 状态一致性及安全整改

- 活动运行配置校验改为比较运行快照与**已保存且启用、选用的方案**，不再要求当前浏览选择与运行方案一致，也不因无关草稿变更停止已保存运行快照。
- 实时职业/观察更新保留策略草稿控件，不用观察轮询重建正在编辑的条件。
- 纠偏前 `703896f` 将 Qt 实际执行中的普通 APL、列表和 `SingleAttempt` 的原生视觉来源硬性关闭；本轮已撤销该新增限制，并按能力注册表恢复与预览一致的 APL／列表求值。来源和质量仍保留，其他输入保护不变。
- 技能组父触发额度延迟到整组精确完成后结算；观察到组内沿用起手成功不会提前消耗父组额度。
- 对无起手超时后的安全重试增加完整约束：同一 AP 会话、帧新鲜、明确无活动施法、事件序号未变化、人工输入代次未变化、尝试日志仍为 `INPUT_CALLING`、活动已保存方案未变化，以及动作身份唯一。旧 UNKNOWN/AMBIGUOUS 结果保留日志并停止，禁止重发。
- 修复过期帧分支引用已删除局部变量的问题：现在等待新鲜 AP 帧，不会因此抛出未处理异常。

## 尚未等价或未验证项目

| 项目 | 当前原因 | 验收/后续条件 |
| --- | --- | --- |
| `target` 触发、每目标次数和目标作用域技能策略 | Format 10 当前没有稳定目标身份字段；目标代次不等于 GUID | 先扩展公开身份协议并做代次/选择回退差分；本轮不改 Format 10 |
| 抢占、引导抢占、紧急策略及 `after=exit` | Qt 没有完整移植原版抢占/紧急生命周期 | 先建立原版事件时序差分及 UI 明确提示；不增加自动输入 |
| 暂停与停止分离 | Qt 目前只有停止/重新启动路径，且会重建触发状态 | 新增明确的暂停/继续与重置语义后，按原版 `Pause/Resume/Start/Reset` 做差分 |
| 技能作用域触发身份 | Qt 当前键比原版身份维度更少 | 增加职业、场景和来源隔离测试；保证跨职业/方案不共享额度 |
| 宏、物品、饰品、武器动作派发 | 当前连续优先级候选只执行唯一技能动作；其他动作类型不应被改造成技能 | 需单独迁移正式输入器的动作类型及回执身份；原配置保留 |
| 目标模式与组的复杂生命周期 | 指定目标、组内暂停/恢复/循环和维护插入尚未完整迁移 | 逐项复用原版状态机差分，构建合成事件序列 |
| 手动内置 CD 与游戏实机事件覆盖 | Qt 依赖已观察到的 Format 10 施法事件；未收到事件时不能假定技能成功 | 记录手动施放、取消/打断、重复事件、成功事件身份与时钟边界；游戏内测试另行记录 |
| APL 真实派发 | 本轮只有离线测试、PyInstaller 冒烟和候选构建 | 仍需在正确游戏窗口前台、无人工按键冲突的条件下由用户实测并检查会话日志 |

## 当前验证记录

- 原版 Lua 策略差分：`test_original_strategy_differential.py` 223项通过；包含原版生命周期、固定列表、普通队列及增益维护的五组定向差分共346项通过，均在项目专用 Qt Python 环境执行。
- TEF Next 实验测试目录：纠偏后 `994 passed`；25条 Pillow `Image.getdata()` 弃用警告，不影响结果。来源策略回归覆盖原生 CDM 使用／跳过、光环候选、技能组父与步骤条件、`edge` 明确变假后重触发及无效状态阻断。
- Qt候选构建专项：`86 passed`；PyInstaller `onedir` 构建和 `--smoke-test` 通过。候选哈希和完整仓库级检查见[当前状态](CURRENT_STATUS.md)。
- `git diff --check` 通过。
- Qt 候选构建和 `--smoke-test` 结果及 SHA-256 记录于 [CURRENT_STATUS.md](CURRENT_STATUS.md)。
- Qt 界面中的重评提示已明确为“至少等待门槛 + 下一次工作台轮询”，不再把50毫秒门槛误报成50毫秒采样周期。
- 没有游戏内实机派发、施法成功或性能测试证据；以上全部明确为未验证。
