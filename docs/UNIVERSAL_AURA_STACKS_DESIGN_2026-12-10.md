# 通用光环层数接入设计

日期：2026-12-10
状态：**已施工，测试通过，待实机验证**。用户四点要求：不限职业和光环、明确 TEFN 观察配置数量、QT 策略条件支持存在／特定层数／范围、不明事项先问。

## 施工记录（2026-12-10）

- `condition_capabilities.py`：`auraPresence` 参数扩为 `('value','spellID','min','max')`，来源文案改为存在／阈值观察；`classes` 保持 None（不限职业），`modes` 保持 `('priority','list')`（增益维护不开放）。
- `maintenance_preview.py`：新增 `aura_stack_state()`，按同 spellID 的连续阈值 1..N 聚合精确层数，前缀真值模式才成立，全灭为 0 层，重复／缺项／乱序／来源质量不符／过期均保持 UNKNOWN；`condition()` 的 `auraPresence` 分支有 min/max 走层数、无 min/max 保持存在性。
- `strategy_preview.py`：`public_state()` 注入 `aura_stacks`。
- `strategy_validation.py`：`clean_condition()` 支持光环层数范围（0–255 整数、min≤max），旧 value 配置兼容。
- QT（`condition_dialog.py`、`inline_condition.py`）：光环条件采用双模——状态下拉与 min/max 同显，填层数走范围、不填走存在性；旧配置与新配置保存往返兼容。
- 测试：新增 `tests/test_aura_stacks.py`（15 项），覆盖聚合规则、能力表、校验、求值、来源授权、状态注入与 QT 往返。
- 回归：`pytest experiments/tef-next-mvp/tests -q` 结果 **2051 passed / 2 skipped**；本次未改动 Lua 文件，Lua 5.1 语法检查不涉及。
- 待实机验证：战斗中用已配置的连续阈值光环确认聚合层数与 QT 条件触发；离线测试与构建不证明实际派发成功。

## A 路线：光环类型探测回填（2026-12-10 追加施工）

用户选择 A 路线：在 TEFN 配置侧提供"探测光环是 HELPFUL 还是 HARMFUL"的能力，解决手动填错 filter 导致同一 spellID 阈值观察混入两种过滤、被判 UNKNOWN 的问题（实测中奥冲 400573 冻结槽预设 HARMFUL，而 HELPFUL 条目混杂即属此类）。

- 新增 `TEF_State_Lab/Observation/AuraTypeProbe.lua`：`detect(spellID)` 用客户端公开 `C_UnitAuras.GetPlayerAuraBySpellID()` 的 `isHelpful` 判定类型，经 `issecretvalue` 公开校验（光环表、spellId、isHelpful 均须非 Secret）；身份不符、玩家身上不可见、接口不可用、Secret 值一律 UNKNOWN，不伪装真值。返回字符串 `HELPFUL`／`HARMFUL` 或 `nil + 原因`。
- 来源边界：探测值属 PUBLIC，仅用于配置录入辅助；不写入运行时观察、不改写 NATIVE_VISUAL／OBSERVATION_ONLY 标签、不参与资格判定。
- `ObservationManager.patchFilter()`：显式回填方法，只改 filter；`unresolved` 条目在用户探测后落成有据可依的 `unit=player` + `mode=presence`（不猜层数），已确定条目只改 filter；全程经完整 profile 校验。
- 两个触发入口，均须用户主动操作、不自动回填：`obs probe 职业 aura 序号` 聊天命令；高级观察编辑器"探测类型"按钮（探测字段中的 spellID，填入类型字段，仍需显式暂存／保存）。
- TOC 在 `ActiveObservationPlan.lua` 之后加载 `AuraTypeProbe.lua`；`addAura` 仍保持 unresolved 不自动探测的既有契约。
- 测试：新增 `tests/test_aura_type_probe.py`（8 项），覆盖公开 HELPFUL/HARMFUL 判定、接口缺失／不可见／身份不符／Secret／非法 ID 的 UNKNOWN、显式回填校验、unresolved 落成 presence、命令与编辑器按钮入口、探测不改运行时标签。

### TEK QT 平台改动评估：无需改动

结论：**A 路线不需要对 TEK QT 平台做任何代码改动**，理由如下：

- QT 条件编辑（`condition_dialog.py`／`inline_condition.py`）的 `auraPresence` 条件只有 `spellID` 与 `min/max`，不含也不产生 filter；filter 是 TEFN 观察配置层属性，随 AP 帧格 `光环观察` 原样带入。
- QT 聚合层 `aura_stack_state()` 已同时接受 HELPFUL/HARMFUL，且已实现"同一 spellID filter 必须一致、混杂判 UNKNOWN"。探测回填把 TEFN 配置统一成单一 filter 后，QT 侧无需任何调整即可正确聚合出层数。
- 工作台"光环观察配置"仅作为技能库浏览来源（身份／图标查找），不是 filter 编辑入口；诊断链路已能输出"混入增益与减益过滤"的 UNKNOWN 原因。
- 实证：以四条统一 HELPFUL 的阈值观察喂入 `public_state`，聚合层数正确；混入两种 filter 判 UNKNOWN（见 `tests/test_aura_stacks.py`）。因此探测回填在 TEFN 侧完成即可，QT 侧行为自动正确。

## 一、关键结论（先回答配置数量问题）

**同一个光环要读出 1–N 精确层数，TEFN 里需要配 N 条观察记录**（同一个 spellID、同一单位／过滤、阈值分别为 1、2、3、…、N），不是配 1 条。

- 原因：TEFN 每条光环观察只存**一个 spellID + 一个可选阈值**（`ObservationPanel.lua:451-454`、`ActiveObservationPlan.lua:18`），AP 帧每个槽只传一个 `threshold`（`Format10Aura.lua:208`）。原生应用数条是 `minApplications=maxApplications=阈值`（`Format10Aura.lua:107`），一条记录只能表达「是否达到该阈值」这一个布尔。
- 精确层数由桌面把 N 条布尔**聚合成一个整数**：阈值 1..N 连续、状态「亮在前灭在后」时推断层数 = 亮的数量；含未知、身份不一致或顺序错乱则为 UNKNOWN。
- 例：要判断「奥冲是否 ≥3 层」只需配 1 条阈值 3；要能表达「恰好 2 层」「2–4 层」「当前层数」则需配阈值 1、2、3、4 四条。

**这是本轮相对此前奥冲四格方案的关键改进**：不再硬编码 400573/400574，任意职业、任意可观察光环都能用同一套机制。

## 二、实测验证（本设计的数据基础）

用 4 条同 spellID、阈值 1–4 的观察记录喂入聚合原型：

| 四格状态 | 推断层数 |
|---|---|
| 亮亮灭灭 | 2 |
| 亮亮亮亮 | 4 |
| 灭灭灭灭 | 0 |
| 亮灭亮灭（顺序错乱） | UNKNOWN |
| 只有阈值 1,2,3（缺 4） | 3 |

同时确认现有 `aura_presence_state()`（`maintenance_preview.py:57-82`）会把同 spellID 的多条记录判为「光环身份重复或冲突」→ UNKNOWN，**必须新增独立的层数聚合函数**，不能复用存在性函数。

## 三、四层改动清单

### 1. 游戏端 / AP 协议：**不改**

- TEFN 已能配置多条同 spellID 不同阈值的观察，AP 帧已携带 threshold 字段。
- 已验证的四格通道（`Format10Arcane.lua`，1787–1790）保持独立不动。

### 2. 桌面解码（`format10_observer.py`）：**不改**

- `fields['光环观察']`（`:194-222`）已逐条带 spellID／threshold／condition／value／source／quality／observed_at。

### 3. 状态构造（`maintenance_preview.py`）：新增聚合函数

```
aura_stack_state(observations, now) -> {spellID: {
    value: 0..N 或 None, source, quality, observed_at, reason, thresholds}}
```

规则：

- 只收 `enabled=True`、`condition='threshold'`、`reason_code=9`、`unit='player'`、`filter` 为 `HELPFUL` 或 `HARMFUL`（**用户已确认增益／减益一并开放**）、`source=NATIVE_VISUAL`、`quality=OBSERVATION_ONLY`、时间在新鲜度窗口内的记录。
- `filter` 按 TEFN 配置原样带入聚合结果诊断，**不改写来源或质量标签**；同一 spellID 的聚合只允许相同 filter，增益／减益混入视为身份冲突 → UNKNOWN。
- 按 spellID 分组；同 spellID 的阈值必须连续从 1 开始，状态必须「真在前、假在后」，否则 UNKNOWN。
- 层数 = 真值数量；`value` 是聚合出的整数，**保留 NATIVE_VISUAL／OBSERVATION_ONLY 来源质量，不写成 PUBLIC 精确数值**。

接入：`strategy_preview.public_state()` 增加 `'aura_stacks': aura_stack_state(...)`。

### 4. 能力表与求值（`condition_capabilities.py`、`maintenance_preview.py`）

- `auraPresence` 参数从 `('value','spellID')` 扩为 `('value','spellID','min','max')`，`status` 保持 `LIMITED`，`classes` 保持 None（**放开职业限制**，任意职业可用）。
- `creatable` 保持 True、`modes` 保持 `('priority','list')`（增益维护仍不开放，沿用 12-08 授权边界）。
- 求值分支：有 min/max 时走层数比较（读 `state['aura_stacks'][spellID]`），无 min/max 时保持原存在性语义（读 `state['aura_presence'][spellID]`，仍仅 `condition='presence'`）。
- 不新增条件类型，不突破 12-09「五类 12 种」契约。
- 用户 2026-12-10 确认：增益维护模式**仍不开放**光环条件，`modes` 与实验契约边界保持 `('priority','list')`。

### 5. QT 编辑器（`condition_dialog.py`、`inline_condition.py`）

- 把 `auraPresence` 纳入 `NUMERIC` 集合，使 min/max 输入框对光环条件显示。
- 光环条件的 SpellID 输入框保留（必填），状态值下拉在数值模式隐藏（沿用 NUMERIC 通用逻辑）。
- 保存／加载兼容：旧 `auraPresence` 只有 value+spellID，仍按存在性求值；新配置带 min/max 走层数。

### 6. 边界

- 减益光环（`filter=HARMFUL`）与增益光环（`filter=HELPFUL`）**一并纳入**层数聚合（用户 2026-12-10 确认）；同一 spellID 的多条阈值观察必须 filter 一致，混入两种过滤视为身份冲突 → UNKNOWN。目标单位的公开查询仍未开放，层数聚合只接受 `unit=player`。
- 增益维护模式、正式 TEF/TEK/TEAP v3 **不动**。
- UNKNOWN 仍不否决、不伪装真值：层数聚合失败时条件返回 UNKNOWN，按实验契约处理。

## 四、验证计划

- 单元：层数聚合（连续／缺层／顺序错乱／过期／来源不符／职业不限）、能力表参数、求值存在性兼容、QT 表单 min/max 显隐、保存往返。
- 回归：条件能力表、预览、求值、QT、全量 pytest、Lua 5.1 语法。
- 实机：用你已配置的 4 条阈值光环在战斗中确认四格聚合层数；本设计稿**未做实机验证**。

## 五、用户确认记录（2026-12-10）

1. 配置形态：**同一个光环 4 个阈值** —— 本设计聚合假设成立。
2. 减益光环：**一并开放** —— 增益／减益都做层数聚合，按配置 filter 字段反推，已在第三节第 3 点落实。
3. 增益维护模式：**仍不开放** —— 光环条件保持仅在 APL／固定列表生效，已在第三节第 4 点落实。

## 六、施工结论

用户于 2026-12-10 明确「开始施工」后已按四层清单完成实施与回归，详见文首施工记录。代码层已闭合；实机层数与派发触发仍需在客户端实测确认，不因离线测试通过而宣称实机通过。
