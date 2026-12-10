# TEF Next 实验项目专项审计

日期：2026-12-10

## 审计基线与范围

- 审计对象：`experiments/tef-next-mvp`，初始基线 `cb6fe8d`；审计后已快进合并至 `origin/main`（`1ef0332`），所有修复基于该版本。
- 审计发现的核心文件在远端 4 个提交中未改动，故原始结论对 `1ef0332` 同样适用。
- 范围：TEK Qt 平台策略设置链路（`qt_prototype/workbench.py`、`strategy_validation.py`、`condition_capabilities.py`、`strategy_preview.py`、`priority_preview.py`）、第十版 AP 信号链路（`format10_observer.py`、`format10_wire.py`、`format10_freshness.py`）。
- 方法：静态源码审计，交叉核对 `AGENTS.md` 契约与 `docs/CONDITION_CAPABILITY_REGISTRY.md`、`FORMAT10_OBSERVATION_CONTRACT_AUDIT_2026-12-07.md`。未运行游戏实机，结论为源码层面判断。

## 一、严重问题（运行契约违背）

### S1. NATIVE_VISUAL 冷却就绪被当作 PUBLIC 资格放行（已确认为有意策略，2026-12-10 结案）

- **结论更新（2026-12-10）**：用户确认这是实际运行后作出的产品策略调整，不是缺陷。已按此调整契约与代码：TEFN 实验统一为「只有明确冷却中才阻断」，NATIVE_VISUAL 冷却就绪与 UNKNOWN 冷却都放行，但来源、质量及 UNKNOWN 原值一律保留。详见根目录与本实验 `AGENTS.md` 的冷却门禁条款。原有「冷却 UNKNOWN 也不得派发」表述已作废。
- 位置：
  - `tek_next/format10_observer.py:167-170`
  - `tek_next/strategy_preview.py:54-62`
  - `tek_next/priority_preview.py:279,294-308`
- 现象：当动作的公开冷却字段 `cooldown_ready` 为 `None`（公开冷却未知）时，观察器用动作栏「冷却已就绪」原生视觉格（`NATIVE_VISUAL_OBSERVATION_ONLY`，见 `format10_observer.py:126-127`）覆盖 `public_state['cooldown_ready']`，仅另记 `qualification_sources['cooldown_ready']='NATIVE_VISUAL'`。`action_public_state()` 随后读取 `public_state` 直接换算 `cooldown_active = not ready`，完全不读取 `qualification_sources`。于是 `cooldown_active=False`（就绪）进入优先级候选：
  - `priority_preview.py:295-298` 的 `cooldown_active is not False` 阻断不触发；
  - `priority_preview.py:307` 的 `cooldown_active is True` 也只拦「冷却中」；
  - 结果是一个公开冷却未知的技能，仅凭视觉颜色被当成公开冷却就绪并放行。
- 契约冲突：`AGENTS.md` 明确「冷却状态 UNKNOWN 也不得派发」「NATIVE_VISUAL 不得伪装成 PUBLIC」；`qualification_policy.py:5` 的 `UNKNOWN_PASS_FIELDS` 也只含 `usable/power_ok/in_range`，不含冷却。此处绕过了该门禁。
- 影响：可能出现只对公开资格放行、但实际冷却未知的技能被推荐/派发，属于错误的正向放行。
- **实施结果**：未采用上述二选一建议；改为按用户确认的策略，在 `qualification_policy.py` 增加 `cooldown_qualification_passes()` 统一门禁（仅 `value is True` 阻断），供优先级预览、固定列表、增益单次尝试与只读诊断共用；UI 文案同步更新。相关回归 132 项通过。
- 备注：CDM/光环的 NATIVE_VISUAL 仍走能力表 `observation_source_allowed()` 及身份、稳定性、新鲜度复核，与本条冷却门禁调整无关。

## 二、逻辑错误

### L1. `clean_condition` 的技能身份未归一为整数

- 位置：`tek_next/strategy_validation.py:63-66`（对比同文件 `:51`）。
- 现象：`spellID` 用 `_number()` 校验（允许 `float`，只要求 `sid % 1 == 0`），随后 `out['spellID']=sid` 未做 `int()` 转换；而 `cdmSpellID` 在 `:51` 明确写了 `int(cdm_spell)`。经分享码或 TEF_DB 导入的 `123.0` 会以浮点保存，但下游有 9 处 `type(sid) is int` 严格判断（如 `strategy_preview.py:43`），会把该身份判为无效/未知。
- **修复（2026-12-10）**：已改为 `out['spellID']=int(sid)`；实测求值字典键 `10157` 与 `10157.0` 本就等价，但归一化可避免下游 9 处 `type(sid) is int` 判断与序列化路径的类型不一致。新增回归 `test_numeric_spell_id_is_normalized_to_int`。

### L2. `rangedEnemies` 条件先写后删 `spellID`

- 位置：`tek_next/strategy_validation.py:63-67`。
- 现象：`:63-66` 为 `rangedEnemies` 写入 `out['spellID']`，`:67` 又 `out.pop('spellID', None)` 并改名为 `nearbyEnemies`。实测发现更严重的问题：一个最终必被丢弃的 `spellID` 如果无效（如 `0`），会先触发「技能身份无效」错误，阻止本可保存的旧配置。
- **修复（2026-12-10）**：将 `rangedEnemies` 从需要身份校验的类型列表移除；新增回归 `test_ranged_enemies_ignores_spell_id_before_alias_normalization`。

### L3. AP 控制区的 `shortcut_state` 恒为 `UNCONFIGURED` 且无读取方（已调研，暂不改码）

- 位置：`tek_next/format10_observer.py:64`。
- 现象：`runtime_controls()` 固定返回 `'shortcut_state':'UNCONFIGURED'`，全链路无消费者（仅测试断言里出现）。属占位字段，不影响行为但会误导诊断阅读。
- **第九版遗留调研结论（2026-12-10 补充）**：
  - 第九版中 `UNCONFIGURED` 是「技能槽/检测器未配置」的字段质量标记（值 `2`），见 `tek_lab/state_store.py:59,71,75,80` 与 `TEF_State_Lab/Core.lua:55,366`；它描述某个观察字段未配置，不是快捷键状态。
  - 第十版控制区的游戏端写入（`format10_lab/RuntimeControls.lua:585-602`）只有许可、信号、模式、自动启动、意图、门禁、修订和半自动键编码（payload 66–74）。`intentKey`／`openKey`／`closeKey` 只出现在游戏端本地配置与 `describe()` 文本中，从未编码进 AP 帧。
  - 因此 `shortcut_state` 不是从第九版移植遗漏的字段，而是第十版解码器加入的占位符；补第九版语义无法让它变成有效信号。
- **修改意见（本轮不实施）**：
  1. 首选：从 `format10_observer.py:64` 的 `runtime_controls()` 返回值和测试断言中删除该字段，避免诊断误导；
  2. 若需保留：在游戏端 `RuntimeControls.write()` 增加控制区版本 3 的快捷键就绪编码，桌面端按版本分支解码，并同步线协议文档——属于协议变更，需单独授权与实机验证。
- 备注：`RuntimeControls.lua` 已把 `semiKeyReady` 编码进 payload[74]，半自动键的「已配置且可用」状态在桌面端真实可读；缺的只是三个控制快捷键。

## 三、重复取数 / 重复计算

### R1. 资格诊断每帧重复构造完整公开状态

- 位置：`tek_next/qt_prototype/workbench.py:1330,1339`。
- 现象：`update_qualification_diagnostic()` 中先调用 `public_state(fields,time.monotonic(),mode='priority') is None` 判空，再调用一次取 `state`；两次 `time.monotonic()` 不同。该函数会遍历动作目录、CDM 分页并构造大状态字典，在 `poll()` 每帧都被 `update_strategy_preview()` 触发，属明显的重复取数。
- **修复（2026-12-10）**：合并为一次 `public_state(fields, now, mode='priority')` 调用，判空与诊断共用同一 `now` 与状态对象。

### R2. 单帧内四次重建视觉字典

- 位置：`tek_next/format10_observer.py:114,193,222,258`。
- 现象：同一次 `read()` 中先后 `action_visual=dict(frame.visual)`、`visual=dict(frame.visual)` 共四次，每次都从 `tuple` 重建字典。
- **修复（2026-12-10）**：`read()` 开头构造一次 `visual=dict(frame.visual)`，动作目录、光环、CDM 与资源分支全部复用，不再重复建字典。

### R3. 配置观察分页完整性校验三处重复

- 位置：`workbench.py:1447-1452`、`strategy_preview.py:213-219`、`strategy_preview.py:245-249`。
- 现象：同一套「质量 VALID + 诊断 total/revision + 逐项 index 连续」校验被复制三份，任一处修改都可能造成 UI 可选项与预览结果不一致。
- **修复（2026-12-10）**：在 `strategy_preview.py` 新增 `configured_cdm_page(fields, require_index_set, require_total_range)`，三处调用点按各自附加约束复用该函数。

### R4. `latest_fields` 在 `poll()` 中两次赋值

- 位置：`workbench.py:3393` 与 `3428-3430`。
- 现象：先按 `OBSERVING` 赋原始 `fields`，中途 `cast_history.observe()` 用未装饰版本，末尾再赋 `_decorate_observation()` 后的版本。中间步骤与最终状态来源不一致。
- **修复（2026-12-10）**：在取得字段后先装饰并赋值一次，删除末尾的重复装饰与第二次赋值；施法历史、诊断与派发共用同一份字段。

## 四、应设置未设置（UI 与能力表矛盾）

### U1. 增益维护模式启用「紧急规则」开关，但能力表只允许 `false`

- 位置：`workbench.py:1232`，`update_field()` 的拒写逻辑 `:1256-1261`；能力表 `condition_capabilities.py:142`；文档 `docs/CONDITION_CAPABILITY_REGISTRY.md:105`。
- 现象：能力表与文档均规定「紧急规则」仅 `false`、当前未接入，但 `select_row()` 在增益维护模式执行 `self.emergency.setEnabled(True)`，让用户勾选；勾选后 `update_field()` 又以「未接入」拒绝并回滚。同类问题：`preempt`/`preemptChannel` 在 APL/列表被启用（`:1230-1231`）但能力表同样只允许 `false`。
- 影响：控件处于「可用但设置无效」的矛盾状态，属 UI 误导。
- **修复（2026-12-10）**：注意实验 `AGENTS.md` 规定「未实现旧值仍显示且可改回已实现值」，不能一律禁用。现按能力表判断：当前已是唯一允许值 `false` 时禁用交互（避免误勾后回滚）；当前仍为未实现旧值 `true` 时保持启用，允许用户改回 `false`。三个开关共用 `enabled_by_capability()`，未来能力放开 `true` 会自动恢复可用。新增回归 `test_advanced_switches_allow_legacy_true_and_lock_when_supported`。

### U2. 本地工作区落后远端 4 个提交

- 现象：本地 `main` 为 `cb6fe8d`，`origin/main` 为 `1ef0332`；远端已含「固定页脚」等实现，`strategy_actions` 已在远端落地。
- **修复（2026-12-10）**：已执行 `git merge --ff-only origin/main`，本地快进到 `1ef0332`，工作区未受影响。

## 五、本轮处理汇总（2026-12-10）

| 编号 | 结论 | 处理 |
|---|---|---|
| S1 | 用户确认是有意策略调整，非缺陷 | 契约（根 + 实验 AGENTS.md）改为「只有明确冷却中才阻断」，代码统一门禁函数，132 项相关回归通过 |
| L1 | 成立，但影响有限 | `spellID` 归一为 int，补回归 |
| L2 | 成立且比原判断更严重 | `rangedEnemies` 跳过无效 spellID 校验并归一别名，补回归 |
| L3 | 非第九版遗留 | 仅调研并写入修改意见，未改码 |
| R1–R4 | 成立 | 全部按建议修复，149 项相关回归通过 |
| U1 | 成立 | 按 AGENTS.md「旧值可改回」契约修复，105 项 Qt 回归通过 |
| U2 | 成立 | 快进合并到 `1ef0332` |

## 全量验证结果（2026-12-10）

- 实验全量回归：`2035 passed, 2 skipped, 25 warnings in 43.18s`（基线 2031 passed，本轮新增 4 项回归通过）。
- Python 语法：修改的 9 个模块全部通过 `py_compile`。
- Lua 5.1 语法：已由全量回归中的 `test_format10_lua_syntax.py` 覆盖并通过。
- 未构建候选、未做游戏实机验证。实机行为仍待游戏内验证。

## 验证边界

以上为源码与离线自动化结果；没有实际执行客户端、重载插件、捕获游戏窗口或验证输入路径，不得据此宣称实机验收通过。
