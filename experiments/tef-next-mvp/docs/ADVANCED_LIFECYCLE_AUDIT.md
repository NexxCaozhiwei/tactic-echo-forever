# 高级运行生命周期专项审计

> 审计基准 commit：`3f93f4e`　｜　2026-12-10　｜　只读源码审计 + 离线差分验证
>
> 对应交付要求专项二：逐项审计原版高级生命周期迁移程度，每项按 10 个核对维度展开。本轮不改运行逻辑、不构建、不提交。

## 一、审计范围与方法

审计对象：预派发队列、读条接续、技能组组内/跨轮接续、引导尾部接续、主动中止当前施法、抢占、紧急策略及后续处理。

对每个功能核对 10 个维度：

1. 原版真实语义与源码入口
2. Next 配置字段是否保留
3. Qt UI 是否展示及是否标注未接入
4. 是否存在离线模型
5. 是否有差分测试
6. 产品代码是否真实调用
7. 保存/导出是否丢失字段
8. 只读预览与实际能力是否一致
9. 历史文档是否过度宣称
10. 缺口的技术/架构/合规归因

**最重要的架构事实**：原版高级生命周期全部在**游戏内 Lua 插件**里实现，直接使用 `UnitCastingInfo` / `UnitChannelInfo` / `C_CVar.GetCVar("SpellQueueWindow")` / `GetNetStats` / `GetBindingKey` / `GetActionInfo` / 动作栏 Stop 宏。Next 是**游戏外桌面 Qt 程序**，只能读 Format 10 暴露的观察帧并通过 SendInput 发键。原版依赖的施法进度、队列窗口、绑定键、宏身份等数据，在 Next 侧要么不存在，要么属于受限数据不得接入自动输入。因此这些功能**不能用"再实现一遍同样的算法"来等价迁移**。

## 二、逐项审计

### 1. 普通读条末尾预派发（F-09）

- **原版**：`Dispatch.lua:589-672` `CastQueueWindow` 在 `UnitCastingInfo` 读条尾部窗口内选中下一跳，`:673-705` `TryCastQueue` 通过现有输入链排队，`SequenceSucceeded` 成功后交换身份。窗口由 `TimingWindow`（`:444-475`）读 `SpellQueueWindow` CVar + `GetNetStats` 延迟补偿计算，上限 .5s。
- **配置**：Next 保留 `castQueue`/`castQueueLead`/`queueWindowMode`/`latencyCompensation` 等字段（历史配置兼容）。
- **UI**：无独立开关，属隐藏运行时能力。
- **离线模型**：`offline_queue.py:5-38` `cast_queue_candidate` 完整镜像窗口/身份/内部CD/奥冲层数/usage 校验。
- **测试**：`test_original_queue_differential.py`（20 项）与真实原版函数差分。
- **产品调用**：**无**。全仓库搜索 `cast_queue_candidate` 仅测试引用；`offline_queue.py` 未被任何产品模块 import。
- **保存/导出**：字段保留，无丢失证据。
- **预览一致性**：无预览声明该功能可用。
- **历史宣称**：矩阵文档一致标注"预派发未接入"，未发现宣称已迁移。
- **归因**：技术/合规——桌面端无读条进度与队列窗口公开数据。
- **结论**：**L3（仅离线模型）**。建议保留离线模型，产品明确不支持，不实现外部注入。

### 2. 固定列表读条接续（F-10）

- **原版**：`Dispatch.lua:642-671` 在队列窗口内按 `repeatCount` 计算 nextIndex，`Sequence.lua:706-733` 成功后接续。
- **Next 产品**：`list_loop.py:871-912` `succeeded()` 是**精确成功后**才推进步骤，不是尾部预排队。
- **离线**：`cast_queue_candidate` 覆盖该分支。
- **结论**：**L3（尾部预派发）+ L4（成功后推进）**。审计明确区分两者，禁止把"成功后推进"冒充"读条接续"。

### 3. 自定义 APL 候选准备（F-11）

- **原版**：`Dispatch.lua:504-518` `PrepareHandoff` 读条期间只读采样 APL 下一候选；`:622-641` `CastQueueWindow` 检查快照新鲜度后复用；`APL/Engine.lua:174-182` `PrepareQueueCandidate`。
- **Next**：`offline_queue.py:40-55` `select_apl_preparation` 离线镜像（EXISTING/CACHED/NEW 三分支）。
- **产品**：无调用。
- **结论**：**L3**。

### 4. 技能组组内读条接续（F-12）

- **原版**：`Dispatch.lua:500-525,579-585` + `SkillGroups.lua:236-247 KeepAllowed`（维持条件在接续时复核）。
- **Next**：离线模型覆盖；产品侧技能组 `maintain` 已 L4，但那是"成功后/每次重评"的维持判断，不是读条窗口内接续。
- **结论**：**L3（接续）+ L4（维持）**。

### 5. 技能组跨轮接续（F-13）

- **原版**：`Dispatch.lua:689-691` 队列在轮尾设 `q.nextRound`，`:714` 成功后 `Sequence.lua:352-363 PromoteQueuedRound` 推进轮次。
- **Next 产品**：`list_loop.py:824-829` `_advance_group_step` 在最后一步成功/跳过后 `round += 1`。这是"轮尾成功后推进"，具备轮次能力但**没有尾部预排队**。
- **离线**：`offline_queue.py:74-82,201-220` 完整镜像预排队跨轮。
- **结论**：**L3/L4 混合**。这是"部分迁移"的典型：能力结果相近，但触发时序本质不同（预派发 vs 回执后）。

### 6. 引导尾部接续（F-14）

- **原版**：`Dispatch.lua:556-588 ChannelTailAllowed`，`UnitChannelInfo` 校验 startMS/endMS、无 cast、战斗中、下一跳合法。
- **Next**：`offline_queue.py:57-72 channel_tail_allowed` 离线镜像。
- **产品**：无。
- **结论**：**L3**。

### 7. 主动中止当前施法（F-15/F-16）

- **原版**：`Dispatch.lua:1328-1412` 扫描 8 个动作栏，核验名为 `Stop`、正文 `/stopcasting` 的宏与绑定键，发布停止宏按键；`PreemptOrigin`/`PreemptCast` 区分读条与引导。
- **Next**：UI 有 `preempt`（F-15）/`preemptChannel`（F-16）勾选框但明确标注"（未接入）"并提示"已有值保留并在预览中阻断"；`offline_queue.py:125-192 PreemptionSimulation` 离线镜像 pending/followup/serial 4096 上限。
- **合规**：实现等价路径需要桌面端向游戏动作栏发停止宏键，属于扩大外部自动输入能力，与项目长期约束冲突。
- **结论**：**L2（配置/UI）+ L3（离线）**。

### 8. 抢占（F-17/F-18/F-20）

- **原版**：`Dispatch.lua:1443-1569` `PreemptCandidate`/`PreemptTick`：`.5s` 候选确认窗、`.15s` 尾保护、读条/引导身份校验、停宏后 followup；`WaitingPreemptReceipt`（`:1010-1023`）`.75s` 后续等待窗。
- **Next**：UI 标注未接入；能力表 `condition_capabilities.py:140-142` 限制 preempt/preemptChannel/emergency 仅 `False`；离线 `PreemptionSimulation`/`waiting_preempt_receipt` 镜像。
- **结论**：**L2+L3**。

### 9. 紧急策略及后续（F-19/F-27/F-28）

- **原版**：`APL/Custom.lua:609-621` 校验 emergency/after 字段；Evaluate 中紧急规则优先。
- **Next**：字段保留，UI 标注未接入，`after=resume` 支持但无实际紧急触发场景，`after=exit` 不支持。
- **结论**：F-19 紧急 **L2**，F-27 after=resume **L4（无触发源）**，F-28 after=exit **L2**。

### 10. 引导起手沿用 adoptCurrentCast（F-21）

- **原版**：`SkillGroups.lua:129-184` `AdoptCurrentCast` 把已观察到的引导起手计作组内首步，不重复发键。
- **Next 产品**：`list_loop.py:488-514` 入组时确认公开当前施法身份，`_observe_adopted_cast`（`:519-580`）跟踪终态；`test_list_loop.py` 及原版差分覆盖。
- **结论**：**L4（已接入产品路径）**——这是高级生命周期里唯一达到 L4 的项，因为它是"读取已发生事件并复用身份"，不依赖读条进度预测，也不需要扩大输入。

### 专项审计小结表

| 高级功能 | 原版入口 | 配置 | UI | 离线 | 产品 | 历史过度宣称 | 等级 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| F-09 读条预派发 | Dispatch:589-705 | 有 | 无 | 有 | 无 | 无 | L3 |
| F-10 列表读条接续 | Dispatch:642-671 | 有 | 无 | 有 | 无 | 无 | L3 |
| F-11 APL候选准备 | Dispatch:504-541 + Engine:174 | 有 | 无 | 有 | 无 | 无 | L3 |
| F-12 组内读条接续 | Dispatch:500-525 | 有 | 无 | 有 | 无 | 无 | L3 |
| F-13 跨轮接续 | Sequence:352-363 | 有 | 有 | 有 | 部分 | 需防混淆 | L3/L4 |
| F-14 引导尾部 | Dispatch:556-588 | 有 | 无 | 有 | 无 | 无 | L3 |
| F-15/16 主动中止 | Dispatch:1328-1442 | 有 | 有(标未接入) | 有 | 无 | 无 | L2+L3 |
| F-17/18 抢占+后续 | Dispatch:1443-1569 | 有 | 有(标未接入) | 有 | 无 | 无 | L2+L3 |
| F-19 紧急 | Custom:609-621 | 有 | 有(标未接入) | 部分 | 无 | 无 | L2 |
| F-20 preemptChannel | Custom:619-621 | 有 | 有(标未接入) | 有 | 无 | 无 | L2+L3 |
| F-21 引导起手沿用 | SkillGroups:129-184 | 有 | 有 | 有 | **有** | 无 | **L4** |

## 三、离线差分验证结果

本轮实际执行（隔离 LOCALAPPDATA + offscreen）：

```
test_original_queue_differential.py       （队列/抢占原版差分 20 项）
test_offline_lifecycle.py                  （生命周期模型 26 项）
test_original_runtime_lifecycle.py         （Runtime 原版差分 26 项）
test_original_sequence_differential.py     （Sequence 原版差分）
test_original_strategy_differential.py     （策略 1043 项基线）
test_original_maintenance_differential.py  （维护差分）
test_list_loop.py                          （列表/技能组 28 项）
test_priority_preview.py                   （APL 预览 45 项）
test_trigger_policy.py                     （触发额度）
test_receipt_matcher.py                    （回执匹配）
test_skill_eligibility.py                  （技能资格）
────────────────────────────────────────────
合计：1311 passed / 2 warnings
```

这些是合成状态与假输入器证据，**不代表实机施法/派发验收**。
