# Format 10 四类条件信号接入说明（2026-12-25）

## 背景与目标

实验版已由 `format10_observer.py` 解码生命／资源观察、目标施法观察及可见敌人数区间，但 Qt 技能策略此前只消费其中一部分。本轮按统一条件能力注册表把这些信号接入校验、三态求值、优先级预览、固定列表／技能组与 Qt 编辑链，保持 `UNKNOWN` 不等于 `FALSE`、来源质量不改标及原有门禁。

## 接入内容

### 生命／资源／目标生命档位

- 新增条件：`health`（自身生命 5 档）、`resource`（当前资源 5 档）、`mana`（法力 5 档）、`targetHealth`（目标生命 10 档）。名称与分类见 `condition_capabilities.py` 的 `CONDITION_CAPABILITIES`、`EDITOR_GROUPS` 及 `editors.py`／`inspector.py`。
- 数据来源：状态构造器 `strategy_preview._band_records()` 只接受 `来源=NATIVE_VISUAL`、`质量=OBSERVATION_ONLY` 且区间合法的 `生命和资源观察` 页；来源或质量不符时保持未知。
- 模式限制：`source_modes={'NATIVE_VISUAL': ('priority','list')}`，对应状态字段 `allow_native_bands`。普通 `public` 只读预览和 `maintenance` 不消费该观察并返回明确未知原因；来源质量仍显示为 `NATIVE_VISUAL`／`OBSERVATION_ONLY`。
- 区间语义：`maintenance_preview._interval_in_range(low, high, minimum, maximum)` 保守三态——观察区间完全位于条件区间内为 TRUE、完全不相交为 FALSE、部分交叉或参数非法为 UNKNOWN。

### 目标施法／可打断／时长

- 新增条件：`targetCasting`、`targetInterruptible`、`targetCastDuration`、`targetCastRemaining`。
- 数据来源：`strategy_preview._cast_observation()`，要求 `施法观察` 页为 `来源=NATIVE_VISUAL`、`质量=OBSERVATION_ONLY`。
- 语义：`targetCasting` 目标状态为 `施法`／`引导` 时为真、`空闲` 为假、其他值未知；`targetInterruptible` 只接受明确布尔；总时长与剩余时间以秒为单位做保守区间三态比较，允许小数秒，校验上限 10 秒。
- 模式限制：同档位条件，仅 `priority`／`list` 消费，对应状态字段 `allow_native_casts`。

### `enemies` 区间计数

- 注册表状态由 `LIMITED` 调整为 `PUBLIC`，数据来源为公开可见敌人数页（精确计数或公开区间）。
- 状态同时保留 `enemy_count`（精确计数）与 `enemy_bounds`（`state='PUBLIC_BOUNDS'`、`lower`、`upper`）。
- 求值时优先读取公开区间并按保守三态比较；公开状态缺失、区间非法或交叉时返回 UNKNOWN 并给出原因，不再仅凭精确计数判断。

### 每目标触发 `trigger=target`

- `is_mode_value_supported()` 在 `priority`／`list` 下允许 `target`，`maintenance` 仍仅允许 `continuous`。
- 身份层：Format 10 只公开 `目标代次`（`PLAYER_TARGET_CHANGED` 计数）。实验版将其规范化为 `SELECTION:<n>`（`trigger_policy.selection_identity()`），作为原版「目标选择周期回退层」；不推断、不冒充目标实体 GUID，GUID 优先层在 Format 10 未提供公开身份前保持未接入。
- 额度状态：`TriggerPolicyState` 新增 `target_consumed` 字典与 `MAX_TARGETS=256` 上限，每选择一个周期单次消费；身份缺失或非法时返回阻断；总容量不足返回未知。
- 链路透传：`priority_preview.py`、`list_loop.py`、`cast_tail_controller.py` 与 Qt `workbench.py` 在候选、技能组、待确认回执消费点透传 `trigger_target`；选择代次变化后重新具备可用额度。
- 本次语义沿用同目录 [原版每目标双层身份与选择周期回退机制](原版每目标双层身份与选择周期回退机制_2026-12-24.md) 的判定与边界；这是运行语义对齐，不改变 Format 10 协议，也不代表实机派发验收。

## 档位连续多选与唯一档位边界（同日追加）

Qt 内联条件与条件弹窗新增「HP／MP 区间（连续多选）」控件，未选段为默认白色、选中段按主题主色高亮；点选一段或点两端选中间形成连续区间，点击已选端点缩回一段，点击唯一选中段清空。选择结果直接写回 `min`/`max`，手工输入也反向同步控件，旧配置不改写。映射规则见 `band_selection.py`（5 档前两段＝`0..39`，末段＝`80..100`；目标生命 10 档每段 10%）。

点击状态机审计修正：`QAbstractButton` 在发出 `clicked(checked)` 前已翻转选中状态，旧实现把点击后的集合当作点击前集合，导致无法选中、扩展与缩回；现由 `band_selection.next_selection()` 按点击前选择与 `checked` 计算连续区间，并在写回 `min`/`max` 时阻断 `textChanged` 回写（同时空 `min`/`max` 不再映射为全选），避免清空选择后被反向同步重新填满。

同时修正档位比较的边界语义：Format 10 阶梯曲线下每个百分比只落入唯一档位（第 i 档 `[i*100//count, (i+1)*100//count)`，末档含 100），`strategy_preview._band_records()` 增加 `count` 与 `upper_exclusive`，`maintenance_preview` 调用 `band_selection.band_in_range()` 按半开档位比较；例如实际值 40 只属于 `[40,59]`，不会同时落在 `[20,39]`。这消除了共端点带来的伪 UNKNOWN，`enemies`、`distance`、施法时长等闭区间条件保持原语义。

典型滞回配置（全部使用「使用」策略，按优先级顺序）：

1. 智慧圣印 `20356`：`mana 0..39` + `auraPresence(20356,false)`（选前两段）；
2. 愤怒圣印 `20421`：`mana 80..100` + `auraPresence(20421,false)`（选末段）；
3. 愤怒圣印 `20421`：`auraPresence(20421,false)` + `auraPresence(20356,false)`（无圣印兜底）。

40–79 为滞回区，保持当前圣印；全档位求值无 UNKNOWN 停等，仍需技能可用、冷却、目标与输入保护、精确回执门禁。

## 测试与验证边界

- 新增 `tests/test_format10_condition_signals.py`（6 项）、`tests/test_band_selection.py`（5 项，含点击迁移纯逻辑）与 `tests/test_band_range_picker_qt.py`（3 项真实 PySide6 交互）并通过；更新 `tests/test_condition_capability_registry.py`、`tests/test_priority_preview.py` 及 `tests/test_qt_workspace.py` 中过时的条件数量断言（12→20）。
- 本机项目 venv `build/tek-next-qt-venv`（PySide6 6.10.1、Python 3.14.5）在 `QT_QPA_PLATFORM=offscreen` 下运行实验目录全量测试：`2472 passed, 3 skipped, 1 failed`；唯一失败 `test_predispatch.py::test_cast_tail_handoff_preheats_then_fires_at_wake` 在 HEAD 基线同样失败（`2457 passed, 3 skipped, 1 failed`），属既有时序问题。
- 新增档位控件 `band_range_picker.py` 与两个条件编辑器的真实点击、未选白色／选中高亮、清空后不被 `min`/`max` 回写重选均已在离屏 Qt 下验证；`py_compile` 与基线契约检查通过。离屏 Qt 测试不证明真实桌面交互或实机派发。
- 未修改正式 TEF、正式 TEK、游戏端 Lua、构建产物或部署，不证明实机派发成功。

## 回退方式

本轮改动集中在 `tek_next` 的注册表、校验、状态构造、求值、触发额度、优先级／列表／尾部控制器、Qt 工作台与对应测试、文档。回退时按版本控制还原上述文件即可，无数据迁移、无持久化格式变化，旧配置字段保持原样。
