# 高级行为属性与原版生命周期统一语义审查

- 审查日期：2026-12-10
- 审查对象：原版 `Tactic Echo Forever/{Runtime,Dispatch,Sequence,SkillGroups}.lua`、`APL/Custom.lua`、`APL/PublicConditions.lua`；Next `tek_next/{offline_queue,offline_lifecycle,priority_preview,list_loop,condition_capabilities,maintenance_dispatch}.py` 与 `qt_prototype/workbench.py`
- 性质：只读源码审查 + 离线差分验证；未改用户 APL、未改正式版、未增加自动输入路径、未放开保护门禁
- 配套：`APL_COMPATIBILITY_AND_CDM_IDENTITY_REVIEW.md`、`FEATURE_PARITY_MATRIX.md`、`ADVANCED_LIFECYCLE_AUDIT.md`

## 一、六类概念必须分开

| 类别 | 定义 | 原版落点 | Next 落点 | 误混后果 |
| :--- | :--- | :--- | :--- | :--- |
| 1. 基础技能资格 | 技能已学、可用、资源、冷却、动作栏身份、目标关系 | `Runtime.lua` / `SkillGroups.lua` / `APL/PublicConditions.lua` | `qualification_policy.py`、`action_public_state` | 把高级属性未接入误报成"技能不可用" |
| 2. 策略条件 | 用户显式配置的战术条件（光环、CDM、距离等） | `APL/Custom.lua:CheckStrategies` | `maintenance_preview.condition()` | 把观察 UNKNOWN 误判为条件不满足 |
| 3. 高级行为属性 | 用户字段：`preempt`、`preemptChannel`、`emergency`、`after`、`adoptCurrentCast` 等 | `APL/Custom.lua:607-621`、`SkillGroups.lua:25-30` | `condition_capabilities.py:134-143`、`plan_model.py`、`strategy_validation.py` | 把配置保留误当作功能已迁移 |
| 4. 生命周期状态 | 读条／引导／队列窗口／回执身份／抢占等待等运行态 | `Dispatch.lua:561-705,1328-1569`、`Runtime.lua` | `offline_lifecycle.py`、`offline_queue.py` | 把离线模型误当作实时状态机 |
| 5. 配置兼容性 | 旧字段能读、能显示、能保存、不被静默删除 | `PlanShare.lua:121-133` | `tef_share.py`、`profile_validation.py`、`workbench.py` | 编辑用户配置造成不可逆丢失 |
| 6. 实际产品支持能力 | 只读预览、候选求值、实际派发／控制三层必须分别标注 | 原版在插件内统一 | Next 分层明显 | 把"离线模型存在"写成"产品已接入" |

**关键结论**：Next 没有把高级行为属性降格为普通技能资格；未迁移项一律保守判 UNKNOWN 并在 UI 标注"未接入"。风险主要在**文档措辞**：离线模型、只读候选路径、实际派发三层容易被合并成"已迁移"。

## 二、12 项高级生命周期功能独立支持矩阵

图例：**离线**＝`offline_*.py` 合成模型；**只读**＝预览／候选解释；**派发**＝真实输入或控制请求；**配置**＝旧值保留。

| 功能 | 类别 | 原版源码 | Next 实现与调用 | 离线 | 只读 | 派发 | 配置 | 判定 |
| :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| 普通读条预派发 | 属性+生命周期 | `Dispatch.lua:589-705,673`；`APL/Engine.lua:174-182` | `offline_queue.py:5-38` **零产品调用** | ✅ | ❌ | ❌ | 不适用 | L3，明确不支持 |
| 固定列表读条接续 | 生命周期 | `Dispatch.lua:642-671`；`Sequence.lua:706-733` | 同上；产品仅成功后推进 | ✅ | 部分 | ❌（无预排队） | 不适用 | L3/L4 混合 |
| APL 候选准备 | 生命周期 | `Dispatch.lua:504-518,622-641` | `offline_queue.py:40-55` **零产品调用** | ✅ | ❌ | ❌ | 不适用 | L3 |
| 技能组组内接续 | 属性+生命周期 | `Dispatch.lua:462,500-525,579-585`；`SkillGroups.lua:236-247` | `offline_queue.py:5-38` + `channel_tail_allowed` | ✅ | 部分 | ❌（无尾部预排队） | 不适用 | L3 |
| 技能组跨轮接续 | 生命周期 | `Dispatch.lua:521,524,689-691,714`；`Sequence.lua:352-363` | `offline_queue.py:74-82,201-220`；产品 `list_loop.py:824-829,906-909` 成功后跨轮 | ✅ | ✅ | 部分（成功驱动） | ✅ | L3/L4 混合 |
| 引导尾部接续 | 生命周期 | `Dispatch.lua:556-588` | `offline_queue.py:57-72` **零产品调用** | ✅ | ❌ | ❌ | 不适用 | L3 |
| `adoptCurrentCast` | 高级行为属性 | `SkillGroups.lua:25-30,129-184,221` | `list_loop.py:488-514,519-580,752` 消费公开施法事件 | 部分 | ✅ | 未实验证 | ✅ | L4 只读路径 |
| `preempt` | 高级行为属性 | `APL/Custom.lua:618-621`；`Dispatch.lua:1416-1569` | `offline_queue.py:84-123,125-192`；产品 `priority_preview.py:148-153` 阻断 | ✅ | 阻断 UNKNOWN | ❌ | ✅ 旧值保留 | L2+L3 |
| `preemptChannel` | 高级行为属性 | `APL/Custom.lua:619-621`；`Dispatch.lua:1470` | `condition_capabilities.py:141`；能力表 False | ✅ | 阻断 | ❌ | ✅ | L2+L3 |
| `emergency` | 高级行为属性 | `APL/Custom.lua:614,617`；`Maintenance.lua:111,135-136` | `offline_lifecycle.py:724`；产品 `maintenance_dispatch.py:276` 阻断 | ✅ | 阻断 | ❌ | ✅ | L2 |
| `after=resume` | 配置兼容性 | `APL/Custom.lua:612,617` | `condition_capabilities.py:143` 允许 | 部分 | ✅ | 无触发源 | ✅ | L4（空转） |
| `after=exit` | 高级行为属性 | `Maintenance.lua:111-116` | `offline_lifecycle.py:724` 设 `emergency_exit_group`；产品阻断 | ✅ | 阻断 | ❌ | ✅ | L2 |

### 2.1 离线模型存在但零产品调用

`offline_queue.py` 的 8 个目标函数 `cast_queue_candidate`、`select_apl_preparation`、`channel_tail_allowed`、`promote_queued_round`、`preempt_origin`、`preempt_cast_matches`、`preempt_candidate`、`waiting_preempt_receipt` 均只被离线测试调用。它们与原版语义的差分已通过，但**不得列入"产品已迁移"**。对应文档 `ADVANCED_LIFECYCLE_GAP_ANALYSIS.md:91` 已有明确风险提示，本轮复核一致。

### 2.2 文档误标修正

`APL_COMPATIBILITY_AND_CDM_IDENTITY_REVIEW.md` 原表把 `adoptCurrentCast` 写为"离线建模、未接入运行链"。源码核查显示 `list_loop.py:488-514` 在技能组入口读取 `runtime_state['current_cast']`，`list_loop.py:519-580` 用 `施法事件观察` 的精确身份跟踪结果，`list_loop.py:752` 在实际候选循环调用；workbench 在 `workbench.py:2992,3223` 等处把运行时状态传入。因此它是**已接入只读候选路径、实机未验**，不是"未接入运行链"。本轮已修正该表述；FEATURE_PARITY_MATRIX 的 F-21 标注（离线/产品均为是、实机无）与源码一致。

## 三、原版语义与 Next 差异的本质

1. **预派发／接续类**依赖游戏内 `UnitCastingInfo`／`UnitChannelInfo`／`SpellQueueWindow`／`GetNetStats`。Format 10 只发布已发生的公开事件和区间，不发布读条毫秒窗口；桌面端不得用本地计时猜测（会把猜测伪装成受限战斗信息）。
2. **抢占类**依赖动作栏停止宏、绑定键、0.5 秒确认窗、0.15 秒尾保护、0.75 秒 followup、精确 castGUID 身份。Next 离线模型与原版 `Dispatch.lua:1416-1569` 语义一致，但产品若接入需要扩大外部自动输入，触碰项目红线。
3. **`emergency`／`after=exit`** 在原版是维护策略与技能组之间的切换协议（`Maintenance.lua:82-116`）。Next 离线模型有 `emergency_exit_group` 标志，产品侧 `maintenance_dispatch.py:276` 明确拒绝 `emergency=True` 与 `after='exit'`。
4. **`adoptCurrentCast`** 之所以能接入，是因为它消费"已经发生的公开施法事件"并复用精确身份，不预测未来、不需停止宏。这与抢占类有本质区别。
5. **`after=resume`** 单独存在但没有触发源：紧急与抢占都未接入，所以它虽然在能力表中允许，实际不会产生生命周期切换。

## 四、配置兼容性说明（MAGE multi[1][2][3]）

当前工作区启用的 MAGE multi 方案中，条目 1/2/3 含尚未迁移的高级行为属性。逐条区分：

| 条目 | 属性 | 技能资格 | 策略条件 | 观察数据 | 高级属性 | 当前结果 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| multi[1] | `preempt` | 需按实时资格复核 | 独立求值 | 帧数据可用 | **未支持** | UNKNOWN：触发／抢占生命周期尚未接入 |
| multi[2] | `preempt` | 同上 | 同上 | 同上 | **未支持** | 同上 |
| multi[3] | `preempt` + `preemptChannel` | 同上 | `cdmBuff 400588/199273` 在增益存在帧求值为 **True** | 距离页在该条目未使用 | **未支持** | UNKNOWN 仅由抢占门禁造成 |

- **不得**自动关闭 `preempt` 或 `preemptChannel`；字段保留在用户配置中，UI 显示"未接入"并阻断新勾选。
- **不得**修改飞弹连射 CDM 条件：`400588/199273` 已验证有效。
- **不得**自动删除 `distance` 条件：目标帧缺页时保持 UNKNOWN，有页时按区间语义求值。
- **不得**修改原正式版 TEF/TEK。

## 五、合法替代方式与不可等价迁移

| 场景 | 可合法支持 | 不可等价迁移 |
| :--- | :--- | :--- |
| 读条尾部接续 | 只读提示"当前处于读条尾部窗口"；由用户在游戏内自行操作 | 桌面端用本地计时估计窗口并自动发键 |
| 抢占当前施法 | 只读诊断 + 提示用户按自己的宏手动打断 | 发送 `/stopcasting`、注入消息或扩大自动输入 |
| 紧急策略 | 保留配置、保留只读预览 | 自动执行紧急规则并切换技能组 |
| 距离条件 | 公开距离区间 + 明确 UNKNOWN | 用技能最大射程、固定距离或过期数据替代 |
| `adoptCurrentCast` | 已接入的只读身份沿用（实机待验） | 宣称已实机验证或扩展到引导以外的抢占场景 |

## 六、差分与验证结果

- `test_original_queue_differential.py`、`test_original_runtime_lifecycle.py`、`test_original_strategy_differential.py`、`test_original_sequence_differential.py`、`test_offline_lifecycle.py`、`test_condition_capability_registry.py`、`test_strategy_preview.py`、`test_format10_environment.py`：**1209 passed**，2 个 pytest 弃用告警与逻辑无关。
- 抢占四场景（无施法／普通读条／引导／施法状态未知）：原版 `Dispatch.lua:PreemptOrigin` 与 Next `offline_queue.preempt_origin` 完全一致；`preemptChannel` 语义与 `Dispatch.lua:1470` 一致。
- 所有结果为离线／只读证据，不构成实机派发验收。

## 七、仍需实机验证

1. `adoptCurrentCast` 在真实 `施法事件观察` 身份版本 2 下，跨事件环边界是否稳定（离线模型假设事件序号连续）。
2. 技能组跨轮的"成功后推进"与固定列表父额度结算在真实多轮战斗中的一致性。
3. 距离页恢复与目标连续切换的竞态（见距离可用性报告第七节）。
4. UI 的"未接入"标注是否在所有高级属性入口一致显示；历史配置导入后是否仍可见旧值。

## 八、边界声明

本轮未增加真实自动输入路径，未移植停止施法／抢占／预派发控制逻辑，未放开保护门禁，未修改用户 APL 配置，未修改正式版 TEF/TEK，未推送远端。唯一代码变更为只读解释层的键类型兼容访问器及回归测试，以及一处文档措辞修正。
