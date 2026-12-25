# 独立停止宏与抢占复核

> 审计日期：2026-12-11　｜　范围：原版停止宏身份、抢占时序、配置兼容与 Next 离线模型。
>
> 结论先行（2026-12-11 审计时）：停止宏不是普通技能宏。原版把它作为独立、唯一、可实时复核的输入身份域；审计时 Next 没有产品等价路径。
>
> 状态更新（2026-12-11 用户授权）：用户明确取消"不得扩大外部自动输入"限制，要求 Next 与正式 TEF/TEK 功能对齐。停止宏、抢占与读条尾部派发已在独立实验内按本文原版锚点接入实现，实现细节见 `RUNTIME_LIFECYCLE_IMPLEMENTATION_PLAN.md`。原版语义（唯一宏身份、发键前三次复核、独立 stopSerial 上限 4096、0.5s/0.15s/0.75s 时序、followup 身份退休）仍是实现必须遵守的约束；下文"不接入/禁止"表述为审计当时的历史结论，已被本授权取代。

## 一、停止宏与普通技能宏的职责区别

| 维度 | 普通技能宏 | 独立停止宏 |
| :--- | :--- | :--- |
| 用途 | 施放技能/序列步骤 | 只执行 `/stopcasting` 中止当前施法 |
| 原版身份 | `ActionSources.lua:43-57 ReadMacro` 要求宏正文精确引用技能 ID | `ActionSources.lua:59-67 StopMacro` 要求宏名恰为 `Stop`、正文 trim 后恰为 `/stopcasting` |
| 槽位发现 | `ActionSources.lua:79-114 ActionMacro/Action` 按动作 ID 与宏名核验 | `Dispatch.lua:1357-1380 StopMacroBindings` 扫 8 个动作栏 × 12 槽，要求唯一匹配 |
| 绑定核验 | `Dispatch.lua:979-997 VerifyCurrent` 用 `GetBindingKey` + token | `Dispatch.lua:1341-1356 StopMacroKey` 额外用 `GetBindingAction(key,true)` 确认实际生效绑定 |
| 发布链 | 普通 `Request` → pending → 回执 | `PreemptTick` → `Transport.stopSerial` → `PreemptPacket` 的独立序列 |
| 重复保护 | 精确回执/代次 | 序列一旦尝试即封存（`tek/src/engine.py:355-357` 同理），部分发送不重发 |
| Next 状态 | 产品只执行唯一技能动作；宏目录展示保留 | 无产品路径；`stopMacroSlot` 未发现保留，`offline_queue.PreemptionSimulation` 合成建模 |

## 二、原版停止宏生命周期（准确锚点）

1. **目录读取**：`ActionSources.lua:59-67` 只接受公开可验证的宏名和正文，返回 `{macroID, macroName, body}`。
2. **槽位扫描**：`Dispatch.lua:1328-1340 StopMacroAt` 检查 `C_ActionBar.GetActionInfo/GetActionInfo` 返回 `macro`，同时用 `GetActionText` 核对公开宏名；部分客户端动作编号不是宏索引，所以两者都要有。
3. **绑定发现**：`:1341-1356` 对每个候选键调用 `GetBindingAction(key,true)`，只接受实际映射到该命令的键。
4. **唯一性**：`:1394-1412 DetectStopMacro` 统计同一槽位出现次数，只有唯一命中才写入 `db.dispatch.stopMacroSlot`；否则返回“未找到可用停止宏”。
5. **发键前复核**：`:1381-1392 VerifyStopMacro` 再次核对槽位、宏 ID、正文、宏名、token 与键位。
6. **传输序列**：`Transport.lua:21-80 Encode/Paint` 对 stop 使用独立 `stopSerial`；一旦 `published` 不再重发。
7. **抢占时序**：`:1443-1569` 候选确认窗 .5s、原施法尾保护 .15s、队列存在时等待、宏必须唯一、序列上限 4096；`:1570-1589` 发布前第三次复核。
8. **后续候选**：`:1484-1505` 与 `:1010-1023` 在 0.75s 内重新确认；失败事件 `:1104-1120` 独立退休 followup 身份。

## 三、Next 对应状态与字段兼容

| 检查项 | 结论 | 证据 |
| :--- | :--- | :--- |
| `preempt` / `preemptChannel` | 旧值在行为配置中保留，UI 显示并标注未接入；能力表仅允许 False | `plan_model.py:45-58`、`workbench.py:868-871,1219-1220,1251-1264`、`condition_capabilities.py:140-141` |
| `emergency` / `after` | 旧值保留；`emergency` 仅 False 支持，`after` 仅 resume 支持，exit 阻断 | `condition_capabilities.py:142-143`、`workbench.py:870-871,1281-1283` |
| `stopMacroSlot` | 未发现 Next 方案模型、工作台或审计中保留该字段 | 全仓库 Next 源码搜索无该字段 |
| 宏身份/正文/绑定 | 无产品读取；只有普通动作目录展示，不执行宏 | `workbench.py` 动作目录相关入口；`condition_capabilities` 无停止宏能力 |
| `PreemptionSimulation` | 离线覆盖 pending/followup/cast failure/0.5s/0.15s/0.75s/4096 | `offline_queue.py:84-199` |
| 产品调用 | 无 | `offline_queue.py` 零产品 import |
| 预览声明 | 旧 true 值使候选返回 UNKNOWN 并提示“触发／抢占生命周期尚未接入” | `priority_preview.py:148-153` |
| 用户已有抢占设置 | 不被静默删除；编辑器可改回已支持值，未接入 true 值不可新增 | `workbench.py:1251-1293` |

## 四、逐项 11 维核对

| 功能 | 1. 原版实现/位置 | 2. Next 对应 | 3. 等级 | 4. 产品调用 | 5. 已有测试 | 6. 真实证据 | 7. 缺失原因 | 8. 可复用代码 | 9. 建议 | 10. 边界 | 11. 验收 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 停止宏目录身份 | `ActionSources.lua:59-67` | 无 | L0 | 无 | 无产品测试 | 原版源码 | 桌面无公开宏正文/动作栏等价数据；产品约束禁止扩大输入 | 无 | 不迁移，文档明确 | 不读受保护内存、不猜宏身份 | 产品无停止宏读取路径 |
| 停止宏槽位/绑定管理 | `Dispatch.lua:1328-1412,1381-1392` | 无 | L0 | 无 | 无 | 原版源码 | 同上 | 无 | 用户手动在游戏内配置 | 不自动改用户动作栏/绑定 | 无字段丢失静默改写 |
| 独立停止输入序列 | `Transport.lua:21-80`；`engine.py:355-357` stop 尝试即封存 | 无产品；`PreemptionSimulation.serial` 建模 | L3 | 无 | `test_original_queue_differential.py` | 合成 serial/4096 | 合规 | 离线序列模型 | 保持离线 | 不自动发停止键 | 产品无 `stopSerial` 发送路径 |
| 抢占候选确认 | `Dispatch.lua:1443-1483` | `offline_queue.py:107-123`；能力表阻断 | L2+L3 | 无 | 能力表/预览/队列差分 | 合成候选 | 需读条身份与停止宏 | `preempt_candidate` | 保留旧值，预览 UNKNOWN | 不放宽能力表 | true 值不可形成候选 |
| 发布前复核 | `Dispatch.lua:1506-1589` .5s/.15s/宏唯一/三检 | `PreemptionSimulation.tick/packet_valid` | L3 | 无 | 队列差分 | 合成时序 | 同停止宏 | 离线模型 | 知识存档 | 不等于产品能力 | 窗口边界与差分一致 |
| 抢占后 followup | `Dispatch.lua:1484-1505,1010-1023,1104-1120` | `offline_queue.py:158-199` | L3 | 无 | 队列差分 | 合成事件 | 无产品抢占 | followup 模型 | 不接入 | 不自动重发 | 产品无 followup 发键 |
| `preemptChannel` | `APL/Custom.lua:619-621`；`Dispatch.lua:1470` | 能力表仅 False；UI 标未接入 | L2+L3 | 无 | 能力表/预览/差分 | 字段+合成 | 同抢占 | 旧字段兼容 | 保持 | 不删除旧值 | 勾选新值被回滚并提示 |
| `emergency` | `APL/Custom.lua:614-621`；`Maintenance.lua:109-147` | 能力表仅 False；UI 标未接入 | L2 | 无 | 策略差分 | 合成字段 | 载体缺失 | 旧字段兼容 | 保持阻断 | 不伪装等价 | 不可形成运行候选 |
| `after=resume` | `APL/Custom.lua:612,617,621` | 能力表支持；无紧急触发源 | L4 字段 | 无紧急链 | 能力表测试 | 字段能力 | 无触发源 | 默认恢复语义 | 文档中加限定 | 不称紧急链已迁移 | resume 可用但无紧急触发 |
| `after=exit` | `APL/Custom.lua:617`；`Maintenance.lua:82-85,109-117` | 能力表仅 resume；UI 标未接入 | L2 | 无 | 无专项产品测试 | 无 | 需紧急/抢占载体 | 旧字段保留 | 保持阻断 | 不清空旧值 | 旧值可导出但候选 UNKNOWN |

## 五、产品化边界与替代方案

本轮**不接入外部自动停止宏**，不扩大自动输入能力。可研究的合法替代：

1. **只读抢占提示**：当候选被高优先级规则阻断且当前有公开施法事件时，状态栏显示“检测到更高优先级候选；请手动决定是否中止当前施法”。不使用读条剩余时间估算。
2. **用户主动操作**：用户可在游戏内使用自己的 Stop 宏；工作台只记录人工核查状态，不发键。
3. **游戏内原生宏**：保持原版正式 TEF 的游戏内实现不变；Next 不模拟、不注入。
4. **中止状态诊断**：用 `ReceiptMatcher` 的 FAILED/INTERRUPTED/AMBIGUOUS 与 `CastHistory.current_cast` 显示“已观察到中止/终态未知”，不自动重新发键。
5. **配置兼容**：保留 `behavior` 旧字段；`stopMacroSlot` 是否需要在未来导入/导出中保留，须由用户确认后再设计，不能本轮静默新增自动行为。

## 六、约束事项（2026-12-11 授权后仍生效）

- 停止宏身份必须来自游戏内公开 API（宏名 `Stop`、正文 trim 后恰为 `/stopcasting`、唯一动作栏槽位、`GetBindingAction(key,true)` 生效绑定），不得读取动作栏内存、宏正文私有数据或未公开绑定。
- 把 `PreemptionSimulation` 接入 Workbench 执行链时，必须保留其 pending/followup/serial 上限 4096、0.5s/0.15s/0.75s 时序与身份校验，不得简化为无身份重发。
- 放宽 `condition_capabilities.py` 中 preempt/emergency/after=exit 门禁仅允许在独立实验运行链内形成候选；必须保留公开数据质量、前台、物理输入保护与精确回执门禁。
- 用户已有抢占设置不得静默删除；旧值继续显示、保存、导出；无公开停止宏绑定或数据未知时仍不得形成抢占候选。

## 七、验收标准

1. Next 产品源码不存在停止宏扫描、宏正文判定、停止键发布路径。
2. `offline_queue.py` 除测试外零调用。
3. 旧配置导入后 `preempt/preemptChannel/emergency/after=exit` 值仍在 UI 与导出中可见，且预览返回 UNKNOWN/阻断。
4. 能力表与 UI 文案一致：未接入项明确标注。
5. 所有新增说明不得把 L2/L3 写成 L4，也不得声称实机抢占可用。
