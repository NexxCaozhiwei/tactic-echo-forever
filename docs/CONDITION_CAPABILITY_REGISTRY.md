# 策略条件能力注册表

更新时间：2026-12-25

> 当前口径：自身生命、当前资源、法力已由 5 档（20%）统一改为 10 档（10%），与目标生命一致；本文下方历史条目中涉及「5 档」的描述保留当时记录语义，以本条与[当前状态](CURRENT_STATUS.md)为准。格位不变（1771／1772／1773／1791 各 1 格），来源与质量仍为 `NATIVE_VISUAL`／`OBSERVATION_ONLY`，旧配置 `min`/`max` 无需迁移。

## 2026-12-25 潜行者连击点接入 AP

依据原版 1.1.11／1.1.12 技术文档，在独立实验 Format 10 协议中新增连击点公开观察页，并把 `comboPoints` 从 `UNSUPPORTED` 升级为 `PUBLIC`：

- 游戏端 `format10_lab/Format10ComboPoints.lua` 仅对公开职业身份为潜行者的角色读取 `Enum.PowerType.ComboPoints` 与 `UnitPower("player", id)`，以 `issecretvalue` 严格判定公开性；整数 0～10 为有效值，`UnitPowerMax` 单独记录为公开最大值，Secret、缺失、非整数、越界或非潜行者均为 UNKNOWN。编码写入零基公开区 `p[1506..1512]`（标记 242、版本 1、有效标志、当前值、最大值、原因码、职业码），已挂入 `TEF_Format10_Probe.toc` 与 `Probe.lua` 主循环；该区间与视觉掩码不重叠。
- 桌面端 `format10_observer.py` 解析并校验标记、版本、值域、职业码及有效标志与原因码一致性，冲突时整帧返回 INVALID，产出 `连击点观察`（来源 `PUBLIC`，质量 `PUBLIC`／`UNKNOWN`）。`strategy_preview.public_state()` 转为带 `source`／`quality`／`class_token` 的 `combo_point_observation` 记录。
- `condition_capabilities.py` 将 `comboPoints` 改为 `PUBLIC`、仅潜行者、全部模式可新建；`maintenance_preview.py` 只消费带公开来源质量的观察记录，按 0～10 整数含边界比较，真值原因保留 `连击点来源 PUBLIC`。离线调用者注入裸 `combo_points` 数值或伪装来源／质量仍返回 UNKNOWN，不从残留连击点推断目标有效；当前资源 5 档对潜行者仍表示能量百分比，不是连击点。
- Qt 条件弹窗与内联编辑器按职业启用／禁用该选项，旧版编辑器沿用已有 `min`/`max` 入口；新增 `tests/test_combo_points_signal.py` 与 `tests/test_combo_points_qt.py`。

## 2026-12-25 目标分类／生物类型／是否玩家／死亡状态接入

将 Format 10 公开环境页 1 已解码的 `target_details` 四项字段分别接入策略条件，均为 `PUBLIC` 来源、全职业、全部模式可新建；原有三态语义与运行门禁不变。

| 条件 | 字段与参数 | 中文选项／语义 |
|---|---|---|
| `targetClassification` | `classification` | 普通、稀有、精英、稀有精英、首领、弱小、低威胁 |
| `targetCreatureType` | `creatureType` | 野兽、龙类、恶魔、元素生物、巨人、亡灵、人型生物、小动物、机械、未指定、图腾、非战斗宠物、气体云雾、可畏之物 |
| `targetIsPlayer` | `value` | 是＝玩家，否＝非玩家（NPC） |
| `targetDead` | `value` | 是＝已死亡，否＝存活 |

枚举值与中文标签集中在 `condition_capabilities.py` 的 `values` 字段，供校验、Qt 条件弹窗、Qt 内联编辑器与旧版编辑器共用。环境页 1 缺失、过期、为 4095 未知值，或目标变化导致页失效时，四项条件均保持 UNKNOWN；编码 0 的生物类型未定义，不会伪装成「未指定」。布尔条件不由目标类型、分类或名称推断玩家身份与死亡状态。

改动覆盖 `condition_capabilities.py`、`strategy_validation.py`、`maintenance_preview.py`、`plan_model.py`、`qt_prototype/condition_dialog.py`、`qt_prototype/inline_condition.py`、`qt_prototype/workbench.py`、`editors.py`、`inspector.py`；新增 `tests/test_target_details_conditions.py` 与 `tests/test_target_details_qt.py`。

## 2026-12-25 四类 Format 10 信号接入

本轮把实验项目已解码的 Format 10 观察信号接入统一条件注册表、求值器及 Qt 编辑链，新增 8 种条件并升级 1 种旧条件；原有门禁、三态求值（TRUE／FALSE／UNKNOWN）与模式来源限制保持不变。

- **生命／资源／目标生命档位**：新增 `health`、`resource`、`mana`、`targetHealth`，读取 `format10_observer.py` 已解码的 `生命和资源观察` 页（自身生命／当前资源／法力各 5 档、目标生命 10 档，`NATIVE_VISUAL`／`OBSERVATION_ONLY`）。界面分别显示为中文名称；仅在 `priority`／`list` 消费该观察，普通 `public` 只读预览与 `maintenance` 不消费并返回未知原因。区间比较采用保守三态：观察区间完全落在条件区间内为 TRUE、完全在外为 FALSE、交叉为 UNKNOWN；来源质量保持 `NATIVE_VISUAL`／`OBSERVATION_ONLY`，不改标为 `PUBLIC`。
- **目标施法／可打断／时长**：新增 `targetCasting`、`targetInterruptible`、`targetCastDuration`、`targetCastRemaining`，读取 `施法观察` 页（`NATIVE_VISUAL`／`OBSERVATION_ONLY`）。`targetCasting` 在目标状态为 `施法`／`引导` 时为真、`空闲` 为假、其他值为未知；`targetInterruptible` 只接受明确布尔；总时长与剩余时长均按秒的保守区间三态比较，允许小数秒（上限 10 秒）。同样仅在 `priority`／`list` 消费。
- **每目标触发 `trigger=target`**：`is_mode_value_supported()` 在 `priority`／`list` 下允许 `target`，`maintenance` 仍仅 `continuous`。Format 10 只有公开 `目标代次`（`PLAYER_TARGET_CHANGED` 公开计数），没有精确目标实体 GUID；本实验取其作为原版「目标选择周期」回退层，规范化为 `SELECTION:<n>`，不推断也不冒充目标 GUID。`TriggerPolicyState` 新增 `target_consumed`（每目标身份单次消费、256 容量上限、身份未知保持阻断），优先级预览、固定列表／技能组、施法尾部控制器与 Qt 工作台待确认消费点均透传 `trigger_target`；选择代次变化即进入新的可用周期，同一代次精确成功后不再重复。
- **`enemies` 区间计数**：改为 `PUBLIC`，同时保留精确 `enemy_count` 与公开区间 `enemy_bounds`。条件区间完全包含观察区间为 TRUE、完全不相交为 FALSE、交叉为 UNKNOWN；公开状态缺失或区间非法仍返回未知，不再仅凭精确计数比较。

### 档位区间连续多选与唯一档位边界

- 生命／资源／法力（5 档）、目标生命（10 档）与连击点（6 档，0～5 单值档位）在 Qt 内联和弹窗条件编辑器中新增「HP／MP 区间（连续多选）」／「连击点区间（0～5 连续多选）」控件：未选段为默认白色，选中段按主题主色高亮；点选一段或点两端选中间形成连续区间，点击已选端点缩回一段，点击唯一选中段清空。选择结果写回既有 `min`/`max` 字段（5 档前两段＝`0..39`，末段＝`80..100`；10 档每段 10%；连击点第 i 档＝`min=max=i`），手工输入 `min`/`max` 仍可双向同步，旧配置不改写。连击点旧配置超出 0～5 时不擅自高亮或改写阈值。
- 点击状态机审计修正：`QAbstractButton` 在发出 `clicked(checked)` 前已翻转选中状态，旧实现把点击后的集合当成点击前集合，导致无法选中、扩展或缩回区间；现由 `band_selection.next_selection()` 按点击前选择与 `checked` 计算连续区间，并在写回 `min`/`max` 时阻断 `textChanged` 回写，避免清空选择后被反向同步重新全选。点击迁移由 `tests/test_band_selection.py` 覆盖，真实 PySide6 点击、高亮与 `min`/`max` 回写由 `tests/test_band_range_picker_qt.py` 在 `QT_QPA_PLATFORM=offscreen` 下验证通过（项目 venv `build/tek-next-qt-venv`，PySide6 6.10.1）。
- Format 10 阶梯曲线把每个百分比归入且有且仅归入一个档位：第 i 档为 `[i*100//count, (i+1)*100//count)`，末档含 100。状态记录 `bands` 为此增加 `count` 与 `upper_exclusive`，求值器 `band_selection.band_in_range()` 按该语义做保守三态比较；例如实际值 40 只属于 `[40,59]`，不再因闭区间共享端点产生伪 UNKNOWN。`enemies`、`nearbyEnemies`、`distance`、施法时长等闭区间条件仍沿用原比较。
- 由此可用「使用」策略实现滞回：低蓝 `mana 0..39` + `auraPresence(20356,false)` 切智慧圣印，回蓝 `mana 80..100` + `auraPresence(20421,false)` 切愤怒圣印，另加无圣印兜底行 `auraPresence(20421,false)` + `auraPresence(20356,false)`；40–79 为滞回区，全程无 UNKNOWN 停等。

## 2026-12-09 新增菜单与默认资格分离

`EDITOR_GROUPS` 与 `creatable` 共同管理新增入口。当时注册表保留全部20种条件供旧配置校验和求值（2026-12-25 先新增 8 种档位／施法条件、再新增 4 种目标详情条件后共 32 种）；停止新增不是停止支持。弹窗及内联编辑器使用相同分类，旧停用新建条件仅在编辑该旧项时出现兼容入口。

| 新增分类 | 条件 |
| --- | --- |
| 自身状态 | 移动、战斗、自身失控 |
| 目标与环境 | 目标类型、目标距离、范围内敌人数、可见敌人数 |
| 增益与光环 | CDM增益、光环存在 |
| 技能联动 | 指定CDM冷却状态、成功记录 |
| 高级条件 | 指定技能已学状态 |

共12种；原有模式及来源限制继续生效，例如增益维护仍不能新建原生视觉光环条件。2026-12-25 起在同一菜单追加生命／资源／目标生命档位四类（自身状态三类、目标与环境一类）、目标施法／可打断／时长四类（目标与环境）以及目标分类／生物类型／是否玩家／死亡状态四类（目标与环境），共计新增 24 种。

- `usable`、`range`、`cooldown` 不出现在新增菜单，旧条件仍编辑、保存和参与原有 AND／组逻辑。范围旧条件读取原始 `in_range`，与默认 `range_eligibility` 不等价。
- `learned` 新增或从其他种类切换时必须指定其他正整数 SpellID。旧省略 ID／本技能条件无损保留；改成新的自身 ID 会被拒绝。
- `cdmCooldown` 改名为指定CDM冷却状态，独立观察身份不变，不强制绑定派发技能，不自动删除看似与本技能重复的项。
- `internalCooldown` 继续由技能属性管理；三个未接入数值条件不在正常菜单显示；`rangedEnemies` 保持原有兼容路径。
- 默认资格面板只读显示已学、被动、冷却、可用、资源、单位范围适用性和逐技能失控。数据过期时显示未知，不从缓存冒充有效状态；显式目标方式和原始范围分别解释。
- 旧冷却条件给出重复／可能冲突提示，必须结合使用／跳过及整个条件组检查；旧可用性及范围条件不自动清理。没有实现自动修复或批量删除。
- 普通 APL 父条目隐藏 `repeatCount` 与 `skipUnavailable`，列表及 APL 组内步骤继续显示；字段保存结构不改。`requireReady`、`activity` 当前没有独立编辑入口，历史数据仍保留。

## 原版依据与本轮边界

原版 `APL/Conditions.lua::ActionTerms` 提供通用资格；`APL/State.lua::ReadAction` 解释目标适用性；`APL/Custom.lua::Check` 与 `StrategyCondition/CheckStrategies` 分别管理资格和用户策略。`CustomAPLEditor.lua` 单独提交人工内置 CD，`StudioWorkbench.lua` 分别提交序列次数和策略数值。本轮只迁移这些职责的编辑呈现，不修改解释器、AP协议、实际派发或输入保护。

当前实际实验源码对逐技能 `loss_control_clear` UNKNOWN 不作默认否决；全局 `lossOfControl` 用户条件仍采用三态。文档据此修正，不新增资格规则。可用性、资源及范围未知不否决，冷却未知阻断等产品契约保持现状。

## 目的与数据结构

策略条件的名称、参数、职业限制、数据来源、实现状态和适用入口统一声明在 [`condition_capabilities.py`](../tek_next/condition_capabilities.py)。配置校验、Qt 条件编辑、策略求值及模式属性提示均读取此注册表；不再各自维护一套可选条件清单。

状态含义：

- `PUBLIC`：实现读取公开状态，未知、过期或字段缺失仍为 UNKNOWN。
- `LIMITED`：只在列出的来源、身份或入口条件成立时可用。
- `UNSUPPORTED`：当前没有可用数据映射；旧配置保留，求值为 UNKNOWN，不允许新建。
- `LEGACY`：仅用于旧配置兼容，保存清理时按登记的兼容路径规范化。
- `CLASS_UNKNOWN`、`NOT_APPLICABLE`、`UNAVAILABLE_IN_MODE`：注册表已知，但当前职业身份或运行入口不满足条件；编辑器会阻止新建，旧配置仍保留并按未知处理。

模式名称：`public` 为普通公开状态只读预览；`priority` 为 APL 优先级；`list` 为固定列表／技能组；`maintenance` 为增益维护。

## 条件能力表

| 条件 | 参数 | 职业限制 | 数据来源 | 状态 | 适用模式与限制 |
|---|---|---|---|---|---|
| `usable` | `value` | 全职业 | Format 10 动作目录 `usable` 与 `power_ok` | `PUBLIC` | 全部模式；两项均明确为真才满足 |
| `range` | `value` | 全职业 | Format 10 动作目录 `in_range` | `PUBLIC` | 全部模式；必须是该行技能的公开资格 |
| `cooldown` | `value` | 全职业 | Format 10 动作目录 `cooldown_ready` | `PUBLIC` | 全部模式；读取该行技能公开冷却 |
| `learned` | `value`、`spellID` | 全职业 | Format 10 动作目录 `learned` | `PUBLIC` | 全部模式；身份按精确 SpellID |
| `succeeded` | `value`、`spellID` | 全职业 | Format 10 公开施法事件及 TEK `CastHistory` | `PUBLIC` | 全部模式；没有精确成功事件时为未知 |
| `moving` | `value` | 全职业 | Format 10 公开环境页 | `PUBLIC` | 全部模式 |
| `combat` | `value` | 全职业 | Format 10 公开环境页 | `PUBLIC` | 全部模式 |
| `lossOfControl` | `value`、`control` | 全职业 | Format 10 公开失控页中已编码的类型 | `LIMITED` | 全部模式；未完整编码的类型不会当作不存在 |
| `distance` | `min`、`max` 或 `op`、`threshold` | 全职业 | Format 10 公开距离区间 | `PUBLIC` | 全部模式；区间不能确定比较结果时为未知 |
| `targetType` | `target` | 全职业 | Format 10 公开目标类型 | `PUBLIC` | 全部模式 |
| `targetClassification` | `classification` | 全职业 | Format 10 公开环境页 1：目标分类 | `PUBLIC` | 全部模式；枚举为普通／稀有／精英／稀有精英／首领／弱小／低威胁，页失效为未知 |
| `targetCreatureType` | `creatureType` | 全职业 | Format 10 公开环境页 1：生物类型 | `PUBLIC` | 全部模式；14 种已编码类型，未定义编码或页失效为未知 |
| `targetIsPlayer` | `value` | 全职业 | Format 10 公开环境页 1：玩家／NPC 身份 | `PUBLIC` | 全部模式；仅读取公开身份，不由目标类型推断 |
| `targetDead` | `value` | 全职业 | Format 10 公开环境页 1：存活／死亡状态 | `PUBLIC` | 全部模式；仅读取公开状态，不由目标类型推断 |
| `enemies` | `min`、`max` | 全职业 | Format 10 公开可见敌人数页（精确计数或公开区间） | `PUBLIC` | 全部模式；保守三态：观察区间完全在条件区间内为真、完全在外为假、交叉为未知；公开状态缺失或区间非法为未知 |
| `nearbyEnemies` | `min`、`max`、`radius` | 全职业 | Format 10 公开半径计数页 | `LIMITED` | 支持 5、10、20、25、30、35 码。新建 UI 不提供 40 码；旧 40 码值保留，求值说明缺少公开观察页并返回未知 |
| `health` | `min`、`max` | 全职业 | Format 10 `生命和资源观察` 自身生命 10 档（`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 仅 `priority`／`list` 消费；普通公开预览与增益维护不消费并返回未知；区间按保守三态比较，来源质量不改标 |
| `resource` | `min`、`max` | 全职业 | Format 10 `生命和资源观察` 当前资源 10 档（`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 同 `health`；仅 `priority`／`list` 消费 |
| `mana` | `min`、`max` | 全职业 | Format 10 `生命和资源观察` 法力 10 档（`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 同 `health`；仅 `priority`／`list` 消费 |
| `targetHealth` | `min`、`max` | 全职业 | Format 10 `生命和资源观察` 目标生命 10 档（`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 同 `health`；仅 `priority`／`list` 消费 |
| `targetCasting` | `value` | 全职业 | Format 10 `施法观察` 目标状态（`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 仅 `priority`／`list` 消费；目标状态为施法或引导为真、空闲为假、其他为未知 |
| `targetInterruptible` | `value` | 全职业 | Format 10 `施法观察` 目标可打断（`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 仅 `priority`／`list` 消费；只接受明确布尔值 |
| `targetCastDuration` | `min`、`max` | 全职业 | Format 10 `施法观察` 目标总时长（秒，`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 仅 `priority`／`list` 消费；0–10 秒，允许小数，保守区间三态 |
| `targetCastRemaining` | `min`、`max` | 全职业 | Format 10 `施法观察` 目标剩余时间（秒，`NATIVE_VISUAL`／`OBSERVATION_ONLY`） | `LIMITED` | 仅 `priority`／`list` 消费；0–10 秒，允许小数，保守区间三态 |
| `cdmCooldown` | `value`、提示框 `cdmSpellID`，或 `cdmCategory` 与 `cooldownID` | 全职业 | TEFN 配置观察分页；`PUBLIC` 适用于已登记入口，`NATIVE_VISUAL` 适用于优先级／列表 | `LIMITED` | 必须匹配 TEFN 中唯一启用的精确 CDM 项。原生颜色需完整分页、身份稳定和新鲜；来源质量不会改成 `PUBLIC`，有效结果可参与使用、跳过及候选派发求值 |
| `cdmBuff` | `value`、提示框 `cdmSpellID`，或 `cdmCategory` 与 `cooldownID` | 全职业 | TEFN 配置观察分页；`PUBLIC` 适用于已登记入口，`NATIVE_VISUAL` 适用于优先级／列表 | `LIMITED` | 与 `cdmCooldown` 相同；CDM 身份独立于该行派发技能。增益维护目前只消费它已有的公开来源 |
| `auraPresence` | `value`、观察 `spellID` | 全职业 | TEFN 自身有益光环 `NATIVE_VISUAL / OBSERVATION_ONLY` | `LIMITED` | 可新建任意有效正整数 SpellID；策略需对应 TEFN 中唯一、启用的同一光环身份，并且仅支持玩家 `HELPFUL` 存在观察。有效信号可参与优先级／列表的使用、跳过、技能组及条件重触发；普通公开预览和增益维护仍不消费。观察缺失、身份冲突、来源异常或数据过期均为 UNKNOWN |
| `internalCooldown` | `threshold` | 全职业 | TEK 本地精确尝试／成功历史 | `LIMITED` | 由技能属性单独设置，不在条件选择器中；不是游戏公开冷却 |
| `arcaneBlastStacks` | `min`、`max` | 法师 | 当前没有公开 AP 数值映射 | `UNSUPPORTED` | 不可新建；旧值保留并返回 UNKNOWN |
| `comboPoints` | `min`、`max` | 潜行者 | Format 10 `连击点观察`：`UnitPower(ComboPoints)`，`PUBLIC` | `PUBLIC` | 全部模式可新建；界面 0～5 六个单值档位连续多选，求值按 0～10 整数含边界并兼容旧配置；Secret、缺失、非整数、越界或职业身份未知保持 UNKNOWN |
| `cdmStacks` | `min`、`max`、`spellID` | 全职业 | 当前没有 CDM 层数解码 | `UNSUPPORTED` | 不可新建；旧值保留并返回 UNKNOWN |
| `rangedEnemies` | 旧式 `min`、`max`、`radius` | 全职业 | 旧版兼容字段 | `LEGACY` | 仅清理时规范化为 `nearbyEnemies`，不作为新建选项 |

## CDM 与 TEFN 配置依赖

Qt 仅从 AP 携带的完整、当前代次 TEFN 配置观察页生成可选择的 CDM 项，不再把观察状态页中的孤立状态当成配置目录。输入提示框 SpellID 后，Qt 仅在当前启用观察项中唯一匹配时自动写入分类和冷却 ID；没有唯一匹配时仍允许保存草稿，但界面标明条件尚无依赖，预览保持 UNKNOWN。

`enabled` 必须由配置页明确为真；字段缺失、类型异常或值为假都不会被选择器默认为启用。完全相同的配置槽不会被选择器去重隐藏；重复分类／冷却 ID 仍阻止条件唯一关联。

运行求值会核验配置页完整性、身份和启用状态：

- 缺页、页不完整或代次无效：UNKNOWN。
- 没有对应的已启用 TEFN 配置项：UNKNOWN。
- 重复分类／冷却 ID，或提示框 SpellID 与 AP 身份不一致：UNKNOWN。
- `NATIVE_VISUAL` 按统一来源能力表仅进入 priority/list 的策略状态；不得变更为 `PUBLIC`。来源允许不等于信号有效，身份、质量、稳定性及新鲜度仍须通过独立校验。

CDM 条件与派发动作身份分开。配置“增益图标不存在”应选 `cdmBuff` 并将状态设为否／非活动；不能用派发技能 SpellID 代替观察身份。

## 不支持条件及旧配置

`arcaneBlastStacks`、`cdmStacks` 仍属于校验可识别的旧配置类型，`clean_condition()` 不会删除它们。Qt 条件选项禁用其新建；旧条目编辑时保留种类、参数和身份。求值器即使收到同名人工填入状态，也按注册表明确返回 UNKNOWN，防止离线或临时字段伪装成公开 AP 映射。`comboPoints` 已按原版技术文档接入公开 AP 观察页，不再是未接入条件；但求值仅认带 `PUBLIC` 来源与质量的观察记录，裸注入同名数值仍保持 UNKNOWN。

原版运行时曾有奥冲层数与连击点相关查询；奥冲层数至今没有当前 Format 10 公开数值映射，与原版差分时明确标注为有意的能力差异：原版合成运行时可返回布尔结果，而新版公开状态模型必须返回 UNKNOWN，直到实际公开字段映射和对应验证完成。连击点已按原版 1.1.11／1.1.12 的公开 `UnitPower(ComboPoints)` 规则补齐。

`nearbyEnemies.radius=40` 同样允许旧配置载入和重新保存，以免丢失用户设置；当前观察器没有 40 码页，因此求值器返回明确原因，不使用 35 码结果代替。

## 高级属性和运行范围

`is_mode_value_supported()` 是高级运行属性的共同能力判断。当前 UI 对已实现值保持可选；未实现旧值仍显示在控件中，可改回已实现值，并在属性面板说明阻断原因。

| 属性 | APL／列表 | 增益维护 | 当前未接入值 |
|---|---|---|---|
| 目标方式 | 仅 `auto` | `auto`、`self` | 其他定向目标 |
| 触发方式 | `continuous`、`edge`、`target`、`combat` | 仅 `continuous` | 其他值（`target` 仅按公开目标选择代次计数，不推断目标 GUID） |
| 使用额度范围 | `entry`、`spell` | 仅 `entry` | 其他值 |
| 抢占当前施法／引导 | 仅 `false` | 仅 `false` | `true` |
| 紧急规则 | 仅 `false` | 仅 `false` | `true` |
| 紧急后操作 | 仅 `resume` | 仅 `resume` | `exit` |

增益维护运行链对全部 13 个职业开放，职业令牌必须属于统一职业表且与实时职业一致。条目支持法术、宏（`kind` 缺省、`spell` 或 `macro`）与物品（`kind: "item"`）；物品只复核公开可用性／资源／冷却，不要求已学／被动属性，且仅可在“增益与紧急”方案中添加。增益维护在非战斗状态（`战斗=0`）补增益／使用物品时，不依赖游戏端自动模式 `intent` 与 `gate` 状态，仍要求控制区 `quality=VALID`、派发许可与 AP 信号开启、非停止模式、合法模式与半自动触发键，以及魔兽前台、输入保护、动作身份、按键唯一性与频率等既有门禁；普通优先级与列表循环的脱战门禁不变。物品没有公开施法回执，接口接受后按“游戏结果未知”独立留证并约 750 毫秒后按实时状态重新评估，不推定为成功。工作台另提供默认关闭的“增益优先于APL”开关（`app-settings.json` 的 `maintenance_priority_over_apl`）：启用后运行优先级 APL 或列表循环时，仅在 APL／列表空闲且当前增益维护有明确可派发候选时，先插入一次增益尝试；较高优先级增益状态未知、无候选或无需维护时继续 APL／列表。已发出的 APL／列表输入先按现有回执或未知留证结清，不中途打断；增益尝试成功、失败或留证结清后回到 APL／列表，增益的 750 毫秒重评等待不阻塞 APL／列表。增益硬锁定会强制停止整条组合运行。未接入的高级目标、触发、抢占与紧急属性继续在面板中说明并阻断，历史配置保留。

## 预览入口一致性

| 入口 | 状态构造 | 来源许可 |
|---|---|---|
| Qt 单行条件预览 | `strategy_preview.preview_row()` | 根据选中的方案入口从能力注册表解析模式；普通 `public` 不读原生视觉 |
| APL 优先级 | `priority_preview.preview_priority()` | `priority`，按能力表消费通过完整身份、质量、稳定性及新鲜度复核的 CDM／光环 `NATIVE_VISUAL` |
| 固定列表与技能组 | `ListLoopRun._state()` | `list`，按同一能力表消费有效原生视觉来源；不依赖实例布尔开关 |
| 增益只读诊断 | `maintenance_diagnostics.trace_maintenance()` | `maintenance`，公开 Format 10 状态加工作台 `CastHistory`；CDM 只消费公开值，不读取原生视觉光环或 CDM |
| 受保护尝试复核 | `SingleAttempt.choose()` | 按 `maintenance`、`priority` 或 `list` 构造状态；APL／列表读取同模式策略可用来源，之后仍执行身份、资格、门禁、回执及输入保护检查 |

同一完整公开状态下，上述策略条件分支都调用 `maintenance_preview.evaluate_row()`。差分用例位于 [`test_condition_capability_registry.py`](../tests/test_condition_capability_registry.py)，覆盖单行、优先级、列表和增益诊断的共同条件结果，以及视觉来源仅按对应模式启用的差异。

## 实现与验证位置

- 注册表：[`condition_capabilities.py`](../tek_next/condition_capabilities.py)
- 保存兼容及字段校验：[`strategy_validation.py`](../tek_next/strategy_validation.py)
- 公开状态和单行预览：[`strategy_preview.py`](../tek_next/strategy_preview.py)
- 统一求值与 UNKNOWN 原因：[`maintenance_preview.py`](../tek_next/maintenance_preview.py)
- Qt 条件对话框与内联编辑：[`condition_dialog.py`](../tek_next/qt_prototype/condition_dialog.py)、[`inline_condition.py`](../tek_next/qt_prototype/inline_condition.py)
- 模式入口及增益职业显示：[`workbench.py`](../tek_next/qt_prototype/workbench.py)、[`maintenance_dispatch.py`](../tek_next/maintenance_dispatch.py)

当前文档描述源码行为；离线通过、桌面构建及实机状态按各自证据分别记录。原生视觉来源契约见[原生视觉信号使用契约](NATIVE_VISUAL_POLICY.md)。

## 本轮验证结果（2026-12-09）

- 完整实验回归 `1916 passed, 1 skipped, 27 warnings`；末次 Qt 构建回归 `103 passed`。新增测试覆盖两种菜单一致、旧基础条件仍可编辑并保留、指定其他技能 ID 的两种编辑入口校验、冗余／冲突提示不修改原数据。既有原版 Lua 差分和旧配置回归包含在完整集合中。
- 基线契约检查通过，166 个跟踪 Lua 文件通过 Lua 5.1 语法检查；267 个跟踪 Markdown 文件完成英文长行扫描，4 项命中均为既有代码表达式或引用链接，无新增英文自然语言段落。
- 未修改策略求值器，不推断新的实机能力。目录缺失、目标关系未知或观察过期仍显示对应未知；没有进行真实游戏策略或输入验收。

## 2026-12-25 四类信号接入验证结果

- 新增测试 [`test_format10_condition_signals.py`](../tests/test_format10_condition_signals.py) 6 项与 [`test_band_selection.py`](../tests/test_band_selection.py) 4 项通过：覆盖施法时长小数秒与非法范围校验、`trigger=target` 仅 `priority`／`list` 支持、生命／资源档位区间三态与 `PUBLIC` 模式隔离、目标施法状态／可打断／时长区间语义、`enemies` 保守区间比较、`TriggerPolicyState` 每目标身份单次消费与身份未知阻断、`ListLoopRun` 按选择代次消费与切代次重新可用。
- 更新 `test_condition_capability_registry.py`（`enemies` 状态改为 `PUBLIC`，新 8 种条件在 `priority`／`list` 可创建、`public`／`maintenance` 不可创建）与 `test_priority_preview.py`（每目标触发按公开选择周期使用，缺少选择代次保持 UNKNOWN）。
- 项目本地 venv（`build/tek-next-qt-venv`，PySide6 6.10.1）下以 `QT_QPA_PLATFORM=offscreen` 运行实验目录全量测试：`2472 passed, 3 skipped, 1 failed`，唯一失败 `test_predispatch.py::test_cast_tail_handoff_preheats_then_fires_at_wake` 在 HEAD 基线同样失败（`2457 passed, 3 skipped, 1 failed`），属既有时序问题，与本轮改动无关；新增 `tests/test_band_range_picker_qt.py` 3 项 Qt 交互测试全部通过，`py_compile` 与基线契约检查通过。未改动 Lua、构建产物、部署文件或实机输入链。
- 文档更新：本文件、[技术路线汇总](TECHNICAL_ROUTES.md)、[当前状态](CURRENT_STATUS.md)、[原版 APL 对照矩阵](ORIGINAL_APL_PARITY_MATRIX.md)、[APL 兼容与 CDM 身份审阅](APL_COMPATIBILITY_AND_CDM_IDENTITY_REVIEW.md)，专题说明见 [Format 10 条件信号接入说明](FORMAT10_CONDITION_SIGNALS_2026-12-25.md)。

## 2026-12-25 目标详情条件验证结果

- 新增 [`test_target_details_conditions.py`](../tests/test_target_details_conditions.py) 5 项与 [`test_target_details_qt.py`](../tests/test_target_details_qt.py) 2 项：覆盖注册表模式与枚举、校验边界、环境页 1 解码与三态求值、缺页／4095／未定义生物类型保持未知、策略组合求值，以及 Qt 条件弹窗与内联编辑器的显隐、选值与提交。
- 项目本地 venv 下 `QT_QPA_PLATFORM=offscreen` 全量回归 `2479 passed, 3 skipped, 1 failed`；唯一失败仍为 HEAD 基线既有的 `test_cast_tail_handoff_preheats_then_fires_at_wake`。`py_compile` 与基线契约检查通过。
- 同日追加连击点接入验证：新增 `tests/test_combo_points_signal.py`（5 项，覆盖公开值三态、未知原因码、字段冲突拒绝、离线注入防伪造、校验与 Lua 布局一致性）与 `tests/test_combo_points_qt.py`（2 项真实 PySide6 交互，覆盖潜行者可编辑与法师禁用）；项目本地 venv 全量回归 `2487 passed, 3 skipped, 1 failed`，唯一失败仍为 HEAD 基线既有的 `test_cast_tail_handoff_preheats_then_fires_at_wake`。当前资源 5 档对潜行者表示能量百分比，不是连击点。
