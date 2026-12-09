# 策略条件能力注册表

更新时间：2026-12-09

## 2026-12-09 新增菜单与默认资格分离

`EDITOR_GROUPS` 与 `creatable` 共同管理新增入口。注册表仍保留全部20种条件供旧配置校验和求值；停止新增不是停止支持。弹窗及内联编辑器使用相同分类，旧停用新建条件仅在编辑该旧项时出现兼容入口。

| 新增分类 | 条件 |
| --- | --- |
| 自身状态 | 移动、战斗、自身失控 |
| 目标与环境 | 目标类型、目标距离、范围内敌人数、可见敌人数 |
| 增益与光环 | CDM增益、光环存在 |
| 技能联动 | 指定CDM冷却状态、成功记录 |
| 高级条件 | 指定技能已学状态 |

共12种；原有模式及来源限制继续生效，例如增益维护仍不能新建原生视觉光环条件。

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
| `enemies` | `min`、`max` | 全职业 | Format 10 公开可见敌人数页 | `LIMITED` | 全部模式；只有精确人数能满足区间，模糊计数保持未知 |
| `nearbyEnemies` | `min`、`max`、`radius` | 全职业 | Format 10 公开半径计数页 | `LIMITED` | 支持 5、10、20、25、30、35 码。新建 UI 不提供 40 码；旧 40 码值保留，求值说明缺少公开观察页并返回未知 |
| `cdmCooldown` | `value`、提示框 `cdmSpellID`，或 `cdmCategory` 与 `cooldownID` | 全职业 | TEFN 配置观察分页；`PUBLIC` 适用于已登记入口，`NATIVE_VISUAL` 适用于优先级／列表 | `LIMITED` | 必须匹配 TEFN 中唯一启用的精确 CDM 项。原生颜色需完整分页、身份稳定和新鲜；来源质量不会改成 `PUBLIC`，有效结果可参与使用、跳过及候选派发求值 |
| `cdmBuff` | `value`、提示框 `cdmSpellID`，或 `cdmCategory` 与 `cooldownID` | 全职业 | TEFN 配置观察分页；`PUBLIC` 适用于已登记入口，`NATIVE_VISUAL` 适用于优先级／列表 | `LIMITED` | 与 `cdmCooldown` 相同；CDM 身份独立于该行派发技能。增益维护目前只消费它已有的公开来源 |
| `auraPresence` | `value`、观察 `spellID` | 全职业 | TEFN 自身有益光环 `NATIVE_VISUAL / OBSERVATION_ONLY` | `LIMITED` | 可新建任意有效正整数 SpellID；策略需对应 TEFN 中唯一、启用的同一光环身份，并且仅支持玩家 `HELPFUL` 存在观察。有效信号可参与优先级／列表的使用、跳过、技能组及条件重触发；普通公开预览和增益维护仍不消费。观察缺失、身份冲突、来源异常或数据过期均为 UNKNOWN |
| `internalCooldown` | `threshold` | 全职业 | TEK 本地精确尝试／成功历史 | `LIMITED` | 由技能属性单独设置，不在条件选择器中；不是游戏公开冷却 |
| `arcaneBlastStacks` | `min`、`max` | 法师 | 当前没有公开 AP 数值映射 | `UNSUPPORTED` | 不可新建；旧值保留并返回 UNKNOWN |
| `comboPoints` | `min`、`max` | 潜行者 | 当前没有公开 AP 数值映射 | `UNSUPPORTED` | 不可新建；旧值保留并返回 UNKNOWN |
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

`arcaneBlastStacks`、`comboPoints`、`cdmStacks` 仍属于校验可识别的旧配置类型，`clean_condition()` 不会删除它们。Qt 条件选项将它们放入“能力未接入或仅兼容旧配置”类别并禁用新建；旧条目编辑时保留种类、参数和身份。求值器即使收到同名人工填入状态，也按注册表明确返回 UNKNOWN，防止离线或临时字段伪装成公开 AP 映射。

原版运行时曾有奥冲层数与连击点相关查询；这不代表当前 Format 10 AP 暴露了同一字段。与原版差分时，这两类条件明确标注为有意的能力差异：原版合成运行时可返回布尔结果，而新版公开状态模型必须返回 UNKNOWN，直到实际公开字段映射和对应验证完成。

`nearbyEnemies.radius=40` 同样允许旧配置载入和重新保存，以免丢失用户设置；当前观察器没有 40 码页，因此求值器返回明确原因，不使用 35 码结果代替。

## 高级属性和运行范围

`is_mode_value_supported()` 是高级运行属性的共同能力判断。当前 UI 对已实现值保持可选；未实现旧值仍显示在控件中，可改回已实现值，并在属性面板说明阻断原因。

| 属性 | APL／列表 | 增益维护 | 当前未接入值 |
|---|---|---|---|
| 目标方式 | 仅 `auto` | `auto`、`self` | 其他定向目标 |
| 触发方式 | `continuous`、`edge`、`combat` | 仅 `continuous` | `target` |
| 使用额度范围 | `entry`、`spell` | 仅 `entry` | 其他值 |
| 抢占当前施法／引导 | 仅 `false` | 仅 `false` | `true` |
| 紧急规则 | 仅 `false` | 仅 `false` | `true` |
| 紧急后操作 | 仅 `resume` | 仅 `resume` | `exit` |

手动维护运行链当前仅接受法师。其他职业下已有增益配置继续保留并可浏览，但方案列表标为“仅法师可运行”，启停入口和 `SingleAttempt.arm()` 均会拒绝启动。此项不把单职业限制扩展成新的运行能力。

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
