# 高级运行生命周期实施方案

> 审计日期：2026-12-11　｜　状态：阶段一审计定稿；阶段二、阶段三已完成；阶段四按用户授权接入真实自动能力。
>
> 本方案严格区分：已审计事实、建议、用户授权。用户已明确取消“受限战斗信息不得接入外部自动输入”的旧限制，要求独立实验 `experiments/tef-next-mvp` 与正式 TEF/TEK 对齐，实现自动停止宏、自动抢占、读条尾部派发与自动输入；门禁仍要求公开 API、新鲜度、前台、物理输入保护与精确回执。正式 TEF/TEK、TEAP v3 与线协议不受影响。

## 一、审计包与测试证据

本轮六份文档：

1. `RUNTIME_LIFECYCLE_PARITY_MATRIX.md`
2. `ORIGINAL_TEF_RUNTIME_DESIGN_REVIEW.md`
3. `RETRY_AND_TAKEOVER_REVIEW.md`
4. `ADVANCED_QUEUE_MODEL_REVIEW.md`
5. `STOP_MACRO_AND_PREEMPTION_REVIEW.md`
6. `RUNTIME_LIFECYCLE_IMPLEMENTATION_PLAN.md`（本文件）

离线只读测试命令（从 `experiments/tef-next-mvp` 运行，offscreen + 系统 Python）：

```bash
QT_QPA_PLATFORM=offscreen \
PYTHONPATH=".../tek_next;.../experiments/tef-next-mvp;.../Tactic Echo Forever" \
python -m pytest \
  tests/test_original_queue_differential.py \
  tests/test_offline_lifecycle.py \
  tests/test_original_runtime_lifecycle.py \
  tests/test_original_sequence_differential.py \
  tests/test_original_strategy_differential.py \
  tests/test_original_maintenance_differential.py \
  tests/test_receipt_matcher.py \
  tests/test_cast_history.py \
  tests/test_list_loop.py \
  tests/test_trigger_policy.py \
  tests/test_priority_preview.py \
  tests/test_condition_capability_registry.py \
  tests/test_maintenance_journal.py \
  tests/test_maintenance_dispatch.py \
  tests/test_dispatch_readiness_differential.py \
  tests/test_dispatch_failure_boundaries.py \
  tests/test_input_protection.py \
  tests/test_qt_workspace.py \
  tests/test_state_ownership_contract.py \
  tests/test_skill_eligibility.py \
  tests/test_issue_collector.py -q
```

结果：**1543 passed / 0 failed / 43.04s**。这些是合成状态、原版 Lua 差分、假输入器和 Qt offscreen 证据，**不是实机施法、真实 SendInput 或游戏端回执验收**。

## 二、架构结论：本轮不新增服务

用户要求“任何新增服务都必须证明现有模块无法合理承担该职责”。逐域评估如下：

| 职责 | 现有承担者 | 是否足以承担 | 结论 |
| :--- | :--- | :--- | :--- |
| 回执状态 | `receipt_matcher.py` + `maintenance_journal.py` | 足以 | 不新增 |
| 运行意图 | `Workbench` + 暂停快照 + `dispatch_readiness.py` | 足以，但编排权需文档化 | 不新增 |
| 列表/技能组状态 | `list_loop.py` | 足以 | 不新增 |
| 人工操作所有权 | `input_protection.py` 复用原版 TEK 组件 | 足以 | 不新增 |
| 失败原因分类 | `dispatch_outcome.py` + `receipt_matcher.failure_code` | 足以 | 不新增，可在现有模块内加纯 helper |
| 历史证据 | `cast_history.py` + `PendingJournal` + `IssueCollector` | 足以 | 不新增 |
| 能力支持声明 | `condition_capabilities.py` + UI 提示 + `priority_preview.py` | 足以 | 不新增 |
| 只读高级模型 | `offline_queue.py` + `offline_lifecycle.py` | 足以 | 不新增，也不接入产品 |

**结论**：不为“统一架构”新建 `LifecycleService`/`TakeoverService`/`QueueService`。若后续确需去重，只能在现有模块内抽纯函数，并由差分测试证明零行为变化。

## 三、阶段一：审计定稿（本轮已完成，待用户确认）

### 范围

- 完成六份中文文档。
- 核对当前源码、调用链、配置兼容、历史报告迁移等级。
- 运行离线只读测试。

### 已达成验收

- 六份文档均覆盖 11 个指定维度。
- 每项高级能力标注 L0～L4 与产品/离线/UI边界。
- 发现新增缺口：原版 `takeover` 配置未在 Next 保留，游戏内人工施法接管 L0。
- 1543 项离线测试通过。
- 未改生产逻辑、用户配置、正式版、协议或远端。

### 回退

仅新增文档；如需撤回，删除本审计目录即可，不影响运行代码。

## 四、阶段二：减少重复编排与补齐诊断（已施工）

### 目标

在不改变能力范围、不放宽保护的前提下，减少 `Workbench.tick_priority` 与 `Workbench.tick_sequence` 中重复的回执解释逻辑，并补齐人工接管/物理输入边界的只读诊断。

### 已落地改动

1. 在 `receipt_matcher.py` 内新增纯函数，例如 `interpret_observation(matches, receipt, ...)`，返回统一结构：`terminal / basis / ambiguous_reason / resolved_request_id`。阶段一仍以现有 `observe()` 行为为准。
2. `Workbench.tick_priority`、`Workbench.tick_sequence` 改为调用该纯函数；各自保留状态推进差异（APL 从首项重评、列表保留当前步骤）。
3. 在状态栏/诊断面板显示：
   - 物理输入保护状态来自 `InputProtection.diagnostics()`；
   - `foreign_cast_observed` 表示为“观察到其他技能事件，非本次输入归因”，不自动暂停运行意图；
   - `takeover` 配置状态明确显示“原版字段未保留/未接入”。
4. 更新 `docs/audits/2026-12-10/STATE_OWNERSHIP.md` 与 `test_state_ownership_contract.py`，把“回执解释纯函数只读、Workbench 仍是编排权威”写清。

实际落地：`interpret_observation()` 返回 `terminal/basis/ambiguous_reason/resolved_request_id/observed/reason`；两个 tick 仅用 `terminal` 与 `observed` 进入既有状态推进分支。`InputProtection.diagnostics()` 新增 `manual_epoch/frame_session/frame_fresh`，诊断面板逐帧只读展示。

### 不做什么

- 不新增独立服务类或新锁。
- 不改 `ReceiptMatcher` 的成功/失败判据。
- 不改 UNCONFIRMED 的保留与人工核查语义。
- 不把其他技能事件自动变成 takeover pause。
- 不放宽 `condition_capabilities.py`。

### 验收标准

- 原阶段一 1543 项全部继续通过；阶段二/三后定向回归为 1564 passed / 0 failed。
- 新增纯 helper 的原版/现版差分测试通过；APL 与列表的 terminal 行为逐项一致。
- 人工事件、epoch 变化、AMBIGUOUS、持久化失败四类场景的 UI 文案与 journal 状态符合 `RETRY_AND_TAKEOVER_REVIEW.md` 十类语义。
- `git diff` 中不得出现对 `condition_capabilities.py` 门禁值的放宽。
- 不调用真实输入器；所有测试仍为 offscreen/假输入器。

### 回退方案

- 纯 helper 采用“新函数 + 原分支保留”的最小替换；若差分失败，恢复 Workbench 原调用块。
- 诊断文案为纯 UI 层改动，可单独回退，不影响回执状态。
- 状态所有权文档与契约测试同步回退。

## 五、阶段三：高级接续/停止宏的只读研究（已施工）

### 目标

完善离线模型和只读功能，不把 L2/L3 提升为产品 L4。

### 建议改动

1. **离线模型补齐**：为 `offline_queue.py` 增加当前尚未显式覆盖的边界用例（如 adopted cast 与 queued cast 交错、followup 与 target change 交叠），只加到测试/纯函数层。
2. **只读提示原型**：在 UI 中以“能力说明”展示：
   - 当前配置含 `castQueue/groupQueue/channelTail` 时说明“原版尾部窗口语义未迁移”；
   - 当前配置含 `preempt/emergency/after=exit` 时说明“未接入，旧值保留”；
   - `stopMacroSlot` 缺失时说明“停止宏身份未保留”。
3. **用户主动方案**：整理游戏内手动 Stop 宏与工作台暂停/核查的操作指引；不新增自动发键。
4. **配置兼容决策项**：是否在未来方案中保留 `takeover` 与 `stopMacroSlot` 原始值（只保存/导出，不执行），需用户单独确认。本轮未获得该单独确认，保持原值不保留、不执行。

实际落地：`offline_queue.py` 新增 `adopted_cast_interleaving()`（排队/抢占与沿用公开起手交错）与 `followup_preempt_target_boundary()`（followup 与目标/代次/绑定变化交叠），仅测试引用；诊断面板增加尾部窗口、抢占/紧急/退出旧值、停止宏与 takeover 的只读说明；用户主动操作指引见 `MANUAL_LIFECYCLE_GUIDE.md`。

### 不做什么

- 不让 `offline_queue.py` 被产品 import。
- 不接入 `PreemptionSimulation`。
- 不实现停止宏、自动抢占、读条尾部自动派发。
- 不通过估算/反推读取受限施法信息。

### 验收标准

- 全仓库除测试外仍无 `offline_queue.py` 调用。
- UI 文案不含“已实现预派发/抢占/停止宏”之类表述。
- 离线模型新增用例均有原版锚点或明确说明为 Next 产品决定。
- 旧字段导入/导出测试证明值未丢失；不可执行值仍被预览阻断。

### 回退方案

- 离线用例与只读文案均可独立删除，不影响运行链。
- 若配置保留方案引发兼容争议，恢复阶段二前的导入/导出行为，不删除用户配置。

## 五之一、阶段四：真实自动生命周期接入（已施工）

### 授权与范围

用户原话：取消此前限制，按原版 TEF/TEK 实现自动停止宏、自动抢占、读条尾部派发与自动输入，必要时修改 `AGENTS.md`。补充提示：第十版 AP 已有获取当前施法剩余时间的能力。施工范围仅 `experiments/tef-next-mvp` 与项目约束文档，不改正式 TEF/TEK、TEAP v3 或 Format 10 线协议。

### 已落地改动

1. **游戏内公开采集**：新增 `format10_lab/Format10Lifecycle.lua` 并加入 TOC。通过 `GetMacroInfo`、动作栏与绑定 API 发现唯一 `Stop` / `/stopcasting` 宏；通过 `UnitCastingInfo` / `UnitChannelInfo` 的公开数值写入精确 `startMS/endMS/spellID`。颜色条剩余时间继续由 `Format10Casts.lua` 提供，作为 `NATIVE_VISUAL` 诊断。
2. **桌面协议解码**：`format10_observer.py` 解码 AP 矩阵生命周期页，输出 `生命周期观察`；有效、冲突、未知、空闲分别标注，不把视觉区间冒充精确值。
3. **能力表与 UI**：`condition_capabilities.py` 支持 `preempt/preemptChannel/emergency/after=exit`；`priority_preview.py` 不再把这些旧值一律标为未接入；Workbench 高级开关与诊断面板显示真实公开生命周期状态。
4. **自动抢占**：新增 `preemption_controller.py`，保留 0.5 秒候选窗、0.15 秒尾保护、0.75 秒 followup、4096 serial、同原施法一次停止请求。`Workbench` 在已确认起手的当前施法期间求值 APL 候选，封存停止宏 serial，经既有输入保护链发键；停宏成功后按原候选复核。
5. **读条尾部派发**：新增 `cast_tail_controller.py`。在 0.5 秒尾部窗口内封存当前 APL 候选；上一条精确回执结清后复核目标、代次、配置行与读条身份，再由 `attempt_once(cast_expected=...)` 完成派发。`SingleAttempt` 增加 `cast_expected` 复核，避免换成另一条读条后仍派发。
6. **输入保护复用**：停止宏与尾部派发都复用 `InputProtection` 的前台、物理按键、人工 epoch、帧新鲜度、频率额度与失败锁定，不新增第二条绕过链。

### 边界与残项

- 当前尾部接续先覆盖非技能组 APL 候选；技能组步骤沿用既有成功后推进，不在当前读条结束前预排队。
- `takeover` 仍不进入自动链；人工施法只作为归属诊断。
- 停止宏必须由用户按公开规则在游戏内配置；工作台不创建、不修改宏。

### 验收

新增 `test_format10_lifecycle.py`、`test_format10_lifecycle_decoder.py`、`test_preemption_controller.py`、`test_cast_tail_controller.py` 与 Workbench 接入测试；离线测试均使用假输入器和合成公开帧，不代表实机验收。

## 六、跨域规则（阶段一至四共同遵守）

1. 原版优先参考，差异必须解释；不为正常运行现象重建锁定/异常/恢复/持久化机制。
2. 诊断记录、问题库、HUD 文案都不是运行权威。
3. 每个状态只有一个写入权威；其他模块只读投影或诊断副本。
4. `PUBLIC`/`NATIVE_VISUAL` 是来源，`UNKNOWN/STALE/INVALID` 是有效性，不得互推。
5. 未知只按现有已确认的产品决定放行；不得借“未知放行”扩大到高级生命周期。
6. 前台、物理输入保护、人工输入 epoch、帧新鲜度、动作身份唯一、精确回执保持原要求。
7. 不修改正式 TEF/TEK、TEAP v3、Format 10 线协议；不绕过 Secret 值限制。
8. 本轮不推送远端；所有产物仅落本地审计目录。

## 七、决策状态

1. 是否按阶段二执行“回执解释纯函数 + 只读诊断”，而不新增服务？
2. 是否接受把 `takeover` 定义为“配置未保留、游戏内接管 L0”，并在 UI/文档中明确说明？
3. 阶段三是否只做离线模型与只读提示，完全不接入自动停止宏？
4. 是否需要在未来方案中保留 `stopMacroSlot`/`takeover` 原值（只保存不执行）？若需要，应作为独立配置兼容任务，不混入运行逻辑改造。

用户于本轮明确要求“根据文档将相关功能接入”，据此执行阶段二与阶段三，并按上述边界施工。第 4 项未获单独确认，未改变配置兼容行为。
