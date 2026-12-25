# TEK Next 奥术飞弹 APL 异常及原版策略兼容性专项审计

- 审计日期：2026-12-10
- 审计对象：TEF Next 实验项目 `experiments/tef-next-mvp`，对照正式版 `Tactic Echo Forever/`
- 范围：只读审计 + 只读离线差分验证
- 约束遵守：本轮**未**修改任何生产代码、未修改用户 APL 配置、未改变正式版 TEF/TEK、未扩大自动输入能力、未构建、未提交、未推送远端
- 结论摘要：初始描述中的「问题 2（CDM 信号通道用错）」经专项核查**被推翻**；真正阻断是问题 1（抢占生命周期门禁）与问题 3（距离数据暂不可用）。详见第一节与第四节。

## 固化原则（2026-12-10 用户确认）

1. CDM 目录身份与实际光环身份属于不同命名空间：飞弹连射 `400588/199273` 是 CDM 目录与冷却条目身份，`400589` 是光环身份，`10212` 是技能身份。
2. 不要求 CDM SpellID 与 Aura SpellID 相等；原版 `APL/Packs/Mage/Talents.lua:293` 亦以 `400588` 登记 `missile_barrage`。
3. 不根据两个 ID 不同就认定信号通道错误；同一会话 373 个可比较帧中 372 帧状态一致（99.7%），唯一差异是 53ms 刷新瞬态。
4. 不自动替换用户配置的观察来源：`cdmBuff 400588/199273` 在增益存在帧离线求值为 True，用户配置有效且本轮未改。
5. 所有身份映射必须保留来源、质量及客户端 Build 证据；缺失、冲突或未知时保持 UNKNOWN。
6. 不将 `NATIVE_VISUAL` 伪装为 `PUBLIC`，也不把受限战斗信息接入外部自动输入。

上述原则已同步至仓库根与实验项目的 `AGENTS.md`。

---

## 0. 报告结构

1. 三个问题的独立根因
2. 原版对应实现和准确源码位置
3. Next 对应实现和实际调用关系
4. CDM 与光环身份核查证据
5. 高级属性兼容性矩阵
6. 距离条件支持矩阵
7. 受影响配置统计
8. 已确认事实、推测及待验证事项
9. 分阶段整改建议
10. 离线差分测试结果

---

## 1. 三个问题的独立根因

审计使用工作区当前 MAGE「multi／冰法」APL 与最新公开帧（`tef-lab-20261210-225250-a96d1e00.2.jsonl`，观察帧 2026-12-10T14:54:51Z）离线复现，结论如下。

### 问题 1：multi[3] 因 preempt 被判 UNKNOWN —— 成立，属「高级行为属性未迁移」而非资格问题

- 复现结果：`multi[3] sid=10212` → `result=None, reason=触发／抢占生命周期尚未接入`。
- 触发条件：`behavior.preempt=true` 与 `behavior.preemptChannel=true`（两者均为 true）。Next 的 `priority_preview.py:148-153` 把 `preempt / preemptChannel / emergency / after!=resume` 中任一项列为整条 UNKNOWN 门禁，跳过全部条件求值。
- 根因性质：**Next 尚未实现原版的「停止宏 + 精确回执 + 后续候选」抢占运行态协议**，因此对所有带该属性的条目保守判 UNKNOWN。这与技能资格、buff 信号均无关。
- 关键澄清：原版中 `preempt` **不是**资格条件，也不是 boost 条件；它是派发层在「已产生普通候选」之后决定是否抢占当前施法的高级行为属性。原版 `APL/Custom.lua:606-621` 把 `preempt/preemptChannel` 作为 `behavior` 字段清洗，`APL/Engine.lua:138` 先正常 `Evaluate` 出候选，抢占候选由 `Dispatch.lua:1484-1505` 的 `PreemptFollowupCandidate` 在**回执之后**覆盖，不参与首轮资格判定。

### 问题 2：配置用 cdmBuff 400588 而飞弹连射光环是 400589 —— 判定为「非错误配置」

- 复现结果：在飞弹连射为真帧，`cdmBuff{category:2, cooldownID:199273, cdmSpellID:400588}` 离线求值 = `(True, '')`，即条件正确读到 buff 为真。
- 专项核查（第四节详证）：`CDM 400588/cooldownID 199273` 与 `光环 400589` 是**同一飞弹连射 buff 的两种合法身份**：前者是 CDM 提示框的公开目录身份，后者是光环观察身份。两者在 373 个可比较帧中 372 帧取值一致（99.7%），状态转换次数均为 5，唯一不一致为 53 ms 的瞬态差（CDM 晚一帧）。
- 结论：**不能**因为两个 SpellID 不同就判定信号通道错误；当前 `cdmBuff 400588` 配置在本客户端是正确且有效的。原版法师包 `APL/Packs/Mage/Talents.lua:293` 也把 400588 登记为 `missile_barrage`（Missile Barrage）天赋，佐证 400588 是该 buff 的目录身份。

### 问题 3：multi[8] 因 distance 缺数据被判 UNKNOWN —— 成立，属「数据暂时不可用」而非能力缺失

- 复现结果：`multi[8] sid=10212` → `result=None, reason=公开状态未知：distance`。
- 专项核查（第六节详证）：Next **具备**公开距离观察能力。`strategy_preview.py:209-215` 从 `环境观察原始页` 的 page 2 读取公开距离区间，能力表 `condition_capabilities.py:46` 登记 `distance` 为 `Format 10 公开距离区间`。在 page2=660 的真实帧上，`distance min=0 max=30` 离线求值 = `(True, '')`。
- 数据现状：在会话 `tef-lab-20261210-225250-a96d1e00.2` 的 127 帧中，page2 仅 23 帧有值、104 帧缺失；全局 24139 帧按字符串键统计为 0，按运行时整数键统计则有真实区间值（见第六节键类型说明）。当前 multi[8] 的 UNKNOWN 是**采样帧恰好缺距离页**，不是协议或注册表缺失。
- 边界声明：距离区间重叠时必须返回 UNKNOWN（实测 `min=15 max=18` 对区间 (10,20] → UNKNOWN），不得用技能射程、固定距离或猜测值替代。

---

## 2. 原版对应实现和准确源码位置

所有路径相对仓库根 `G:/CODES/tactic-echo-forever/`，原版目录为 `Tactic Echo Forever/`。

### 2.1 抢占（preempt / preemptChannel）

| 职责 | 源码位置 | 说明 |
|---|---|---|
| 行为字段清洗 | `APL/Custom.lua:606-621` | `CleanBehavior` 仅接受 PUBLIC 字段；`preemptChannel = preempt==true and channel==true`；「行为只消费精确成功；诊断和未知采样均不得重新授权」(605) |
| 边沿策略观察 | `APL/Custom.lua:656-660` | `ObservePreemptPolicies` 只对 `behavior.preempt && trigger=="edge"` 条目重新武装 |
| 触发额度 | `APL/Custom.lua:662-669` | `PolicyAllowed`；`trigger` 支持 continuous/edge/combat/target |
| 普通候选求值（不含抢占） | `APL/Engine.lua:138` | `Evaluate(state,...)` 得到普通候选；抢占候选在之后才覆盖 |
| 抢占后续候选覆盖 | `APL/Engine.lua:139-145` | `PreemptFollowupCandidate` 返回时，用 `PREEMPT_FOLLOWUP_OVERRIDE` 覆盖普通候选 |
| 抢占原施法识别 | `Dispatch.lua:1416-1427` | `PreemptOrigin`：当前起始施法已派发 → `{channel=false}`；引导输入锁 → `{channel=true}` |
| 当前施法匹配 | `Dispatch.lua:1428-1442` | `PreemptCast`：`UnitCastingInfo/UnitChannelInfo` + S.Public 校验 + 身份匹配 |
| 抢占候选（核心语义） | `Dispatch.lua:1443-1483` | 检查 runtime/intent/settings/模板/战斗；`behavior.preempt` 必须有；`candidate.spellID==origin.spellID` 或 `(origin.channel and not behavior.preemptChannel)` 则拒绝 |
| 后续候选复核 | `Dispatch.lua:1484-1505` | 0.75 s 窗口内复核策略与目标身份 |
| 停止请求发起 | `Dispatch.lua:1506-1569` | `PreemptTick`：需 stopMacroSlot、remaining>0.15、无既有队列、唯一停止宏绑定、serial≤4096 |
| 停止包授权 | `Dispatch.lua:1570-1587` | `PreemptPacket`：0.5 s 窗口内复核，授权后 `p.authorized=true` |
| 引导结束 / 中断回执 | `Dispatch.lua:1142-1162, 1280-1287` | `PREEMPT_CHANNEL_ENDED` / `PREEMPT_INTERRUPTION_CONFIRMED` 写入 `preemptFollowup` |
| 等待后续回执 | `Dispatch.lua:1010-1021, 1104-1117` | `WaitingPreemptReceipt`，成功/失败分别处理 |
| 清理 | `Runtime.lua:106-107, 130-133` | 切换引擎时清空 preemption/preemptProtected/preemptFollowup/preemptReceipt 等 |

### 2.2 CDM 与光环身份

| 职责 | 源码位置 | 说明 |
|---|---|---|
| CDM 目录构建 | `APL/PublicConditions.lua:149-176` | `CDMCatalog`：`GetCooldownViewerCategorySet` → `GetCooldownViewerCooldownInfo(cooldownID)` → `spellID`；目录身份 = (category, 目录 spellID, cooldownID) |
| CDM 观察求值 | `APL/PublicConditions.lua:184-294` | `CDM(rows)`：**只按目录 spellID 精确匹配**（220-223：`Exact directory spellID only; overrides/linked spells are not identity`），帧按 cooldownID 反查，读 `isActive`/可见性 |
| 活动隐藏语义 | `APL/PublicConditions.lua:256-271` | buff 条目可因公开不活动而隐藏（`PUBLIC_INACTIVE_HIDDEN`），面板整体隐藏不授权 |
| 光环 ID 独立保留 | `APL/PublicConditions.lua:296-308` | `readAuraApplications`：注释「目录 ID 和帧缓存中的光环 ID 分别保留」；光环 ID 来自 `auraDataCached.spellId`，仅作附加诊断 |
| 冲突检测 | `APL/PublicConditions.lua:269-271` | 观察冲突 → `CDM_CONFLICT` + uncertain，不猜值 |
| 策略条件读取 | `APL/Custom.lua:365-367` | `cdmBuff/cdmCooldown` 按 `buff:<spellID>` / `cooldown:<spellID>` 从 `strategyCDM` 取值 |
| 法师天赋身份 | `APL/Packs/Mage/Talents.lua:293` | `{"missile_barrage", "Missile Barrage", ..., 400588, 105802, 1, true}` |

### 2.3 distance

| 职责 | 源码位置 | 说明 |
|---|---|---|
| 精确距离 | `APL/PublicConditions.lua:92-101` | `UnitDistanceSquared("target")` + `S.Public(checked,"boolean")` + `math.sqrt`；不可得返回原因 |
| 区间探针 | `APL/PublicConditions.lua:25-40, 40-90` | 固定物品距离探针（5/8/10/15/20/25/30/35/40 码）；`C_Item.IsItemInRange`，产出 `(low, high]` 估测区间，不伪造精确码数 |
| 采样与缓存 | `APL/PublicConditions.lua:102-110` | `SampleDistance`：精确优先，不可得时实时取区间，「不使用 HUD 缓存」 |
| 区间比较 | `APL/PublicConditions.lua:111-133` | 下界开区间、上界闭区间；不确定返回 nil |
| 策略条件求值 | `APL/Custom.lua:354-361` | `min/max` 分别用 `ge/le` 比较，任一 false → false，任一 nil → nil |
| UNKNOWN 处理 | `APL/Custom.lua:542-544`、`APL/PublicConditions.lua:775` | `distanceReason` 原样保留，不转成通过 |
| 范围资格（区别） | `APL/Custom.lua:245`、`APL/State.lua:314-316` | `C_Spell.IsSpellInRange(id,"target")` 是技能范围资格，与用户显式距离条件是两个不同概念 |
| UI 配置 | `CustomAPLEditor.lua:476, 483` | 「码数：下限～上限（含边界）」 |

---

## 3. Next 对应实现和实际调用关系

### 3.1 抢占

- 能力表：`condition_capabilities.py:126-145` `is_mode_value_supported` 中 `preempt / preemptChannel / emergency` 在 priority/list/maintenance 都只登记 `False`；`after` 只登记 `resume`。
- APL 入口：`priority_preview.py:148-153` 命中 `preempt/preemptChannel/emergency/after!=resume` → `result=None, reason='触发／抢占生命周期尚未接入'`，`unknown.append(index)`；最终 `priority_preview.py:387` 汇总 status=UNKNOWN。
- 列表入口：`list_loop.py:311-314` arm 时同样拒绝这些属性；`BEHAVIOR_FIELDS` 在 `list_loop.py:25`。
- UI：`workbench.py:868-870` 三个复选框标注「未接入」，tooltip 明示「已有值保留并在预览中阻断」；`workbench.py:1244-1257` 用能力表决定是否可交互；`workbench.py:1274-1276` 把未支持属性列入「当前配置包含未接入属性」提示。旧值保留、不允许新开 true。
- 离线模型：`offline_queue.py:84-123` `preempt_origin / preempt_cast_matches / preempt_candidate`；`offline_queue.py:125-192` `PreemptionSimulation`（含 pending/followup/回执/中断观察）；`offline_lifecycle.py` 负责时序窗口。这些是**纯离线只读模型**，无产品调用链——即能力语义已被建模，但尚未接入运行入口。
- 调用关系（实际运行路径）：`workbench` → `preview_priority`（只读预览）/`ListLoopRun`（列表）→ `evaluate_row`（`maintenance_preview.py`）→ 能力表；抢占属性在到达 `evaluate_row` 之前就被门禁拦截。

### 3.2 CDM 与光环

- `strategy_preview.py:143-176` `public_state()`：按能力表算 `allow_native_cdm / allow_native_aura`（147-151），校验帧新鲜度（153）。
- `strategy_preview.py:236-261`：公开 CDM 分页 → `cdm_state(..., public_only=True)`；NATIVE_VISUAL 分页仅在 `allow_native_cdm` 时按精确身份补全（263-274）。
- `maintenance_preview.py:8-54` `cdm_state()`：以 `(category, cooldownID)` 为身份键，`cdm_identity_spell` 存目录 spellID；`observed_value` 对 NATIVE_VISUAL 要求 reason=8 + 显式授权，质量不伪装成 PUBLIC。
- `maintenance_preview.py:306-371` `evaluate_row` 的 `cdmBuff/cdmCooldown` 分支：支持 `cooldownID+cdmSpellID` 精确匹配、`cdmSpellID` 反查、`spellID` 旧式身份；身份不唯一/缺失/质量不符一律 UNKNOWN；356-368 对 AP 原因码做诊断翻译。
- `maintenance_preview.py:57-82` `aura_presence_state`、`:84-134` `aura_stack_state`：保留 NATIVE_VISUAL/OBSERVATION_ONLY 原样标签，不伪装 PUBLIC。
- `maintenance_preview.py:241-272` `auraPresence` 求值：需 `allow_native_aura`（由 `observation_source_allowed('auraPresence','NATIVE_VISUAL',mode)` 决定，priority/list 为真）+ 唯一启用槽 + 原生来源质量。

### 3.3 distance

- 能力表 `condition_capabilities.py:46` 登记 `distance` 为 PUBLIC，参数 min/max/op/threshold，上限 2000。
- `strategy_preview.py:209-215` 从 `环境观察原始页` page 2 解码；页由 `format10_observer.py:114` 以整数键写入，过滤 4095 哨兵。
- `maintenance_preview.py:181-195` `distance_compare`：支持精确值与区间；区间重叠返回 None。
- `maintenance_preview.py:277-284` `evaluate_row` distance 分支：min→`ge`、max→`le`，结果为 None 时 reason=`公开状态未知：distance`。
- UI：`workbench.py:1325`、`editors.py:216-217`、`inspector.py:90` 提供距离条件编辑（上限 2000/非整数可填）。
- 区别：`skill_eligibility.py:100-101` 与 `priority_preview.py:343-345` 明示单位距离不适用只表示「目标操作覆盖」，不证明真实施法距离——**技能范围资格与用户距离条件严格分离**。

---

## 4. CDM 与光环身份核查证据

### 4.1 身份定性

| ID | 身份类型 | 证据 |
|---|---|---|
| 400588 | CDM 提示框目录 spellID / Missile Barrage 天赋 ID；同时作为飞弹连射 buff 的 CDM 观察身份 | 原版 `Talents.lua:293`；`PublicConditions.lua:149-176, 220-223`；工作区 CDM 观察行 `category=2, spellID=400588, cooldownID=199273, source=PUBLIC, quality=PUBLIC` |
| 199273 | CDM 条目的 cooldownID（帧/目录关联身份） | 同上；`PublicConditions.lua:245-253` 按 cooldownID 匹配帧 |
| 400589 | 飞弹连射的**光环** spellID（NATIVE_VISUAL/OBSERVATION_ONLY） | 工作区 `光环观察` 行 `spellID=400589, condition=presence, source=NATIVE_VISUAL, quality=OBSERVATION_ONLY` |
| 10212 | 奥术飞弹在本客户端的施法技能 ID（非 5143） | 工作区 `动作目录`：`id=10212 name=奥术飞弹`；APL multi[3]/[8] `spellID=10212` |

### 4.2 同会话同时间窗趋势一致性

数据源：`tef-lab-20261210-222948-a1f9cbfb.{2,3,4}.jsonl`，共 379 个公开帧。

| 指标 | 结果 |
|---|---|
| 可比较帧（两者均为布尔） | 373 |
| 取值一致帧 | 372（99.7%） |
| 不一致帧 | 1 |
| 光环 400589 状态转换次数 | 5 |
| CDM 400588 状态转换次数 | 5 |

状态转换序列（UTC 时间，光环 / CDM）：
- 14:49:27 True/True → 14:49:32 False/False → 14:49:40 True/True → 14:50:09 False/False → 14:51:30 True/True → 14:51:37 False/True（53 ms 瞬态）→ 14:51:37 False/False。

### 4.3 逐项排查结论

1. **CDM 条目映射是否正确**：正确。400588 在目录与帧中按 cooldownID 199273 精确匹配，`source=PUBLIC, quality=PUBLIC`。
2. **CDM SpellID 与光环 SpellID 是否允许不同**：允许且应保留。原版 `PublicConditions.lua:296-308` 明确「目录 ID 和帧缓存中的光环 ID 分别保留」。400588（CDM 目录）与 400589（光环）是同一 buff 的不同命名空间 ID。
3. **CDM 活动状态读取语义是否正确**：正确。`category=2` 属 buff 类别，`value=true` 来自公开 `isActive`；不活动隐藏语义与 UNKNOWN 处理见 `PublicConditions.lua:256-271`。
4. **是否存在观察对象/目录/身份匹配错误**：无。CDM 条件用 `(category=2, cooldownID=199273, cdmSpellID=400588)` 三元精确匹配，`cdm_state` 的 `cdm_identity_spell` 校验通过。
5. **是否存在跨时间帧错误比较**：无。所有比较在同一公开帧内完成；`observed_value` 要求 `now-stamp<=0.5` 的新鲜度。
6. **原版 TEF 对该类 CDM 条目的处理方式**：按目录 spellID 精确匹配，光环 ID 仅作诊断，冲突返回 UNKNOWN；`cdmBuff{category:2, cooldownID:199273, cdmSpellID:400588, value:true}` 完全符合原版语义。

补充：NATIVE_VISUAL 未被伪装为 PUBLIC——CDM 公开行 `source=PUBLIC/quality=PUBLIC`，光环行 `source=NATIVE_VISUAL/quality=OBSERVATION_ONLY`，求值链路（`maintenance_preview.py:31-37, 75-81, 262-269`）对来源质量做硬校验。受限战斗信息未接入任何外部自动输入能力。

---

## 5. 高级属性兼容性矩阵

图例：✅ 已接入｜⚠️ 旧值保留但阻断/不支持新值｜❌ 未接入

| 属性 | 原版职责 | Next priority | Next list | Next maintenance | UI 状态 | 诊断原因 |
|---|---|---|---|---|---|---|
| `trigger=continuous` | 持续派发 | ✅ | ✅ | ✅ | 可选 | — |
| `trigger=edge` | 条件由假变真重触发 | ✅ | ✅ | ❌ | maintenance 禁用 | `PolicyAllowed` 边沿额度 |
| `trigger=combat` | 每战斗一次 | ✅ | ✅ | ❌ | maintenance 禁用 | 战斗边界 epoch |
| `trigger=target` | 在原版中为每个目标触发一次，并带选择周期回退 | ✅（选择周期回退层） | ✅（选择周期回退层） | ❌ | 可选（maintenance 禁用） | 2026-12-25 接入：公开 `目标代次` 规范化为 `SELECTION:<n>` 按选择周期单次消费；未接入 GUID 优先层，不推断目标实体 GUID |
| `scope=entry/spell` | 额度范围 | ✅ | ✅ | entry only | 受限可选 | — |
| `preempt` | 派发层抢占当前施法（停止宏+回执） | ⚠️ 阻断 UNKNOWN | ⚠️ 阻断 | ⚠️ 阻断 | 显示「未接入」，旧值保留，禁勾新值 | `触发／抢占生命周期尚未接入` |
| `preemptChannel` | 允许抢占引导 | ⚠️ 阻断 | ⚠️ 阻断 | ⚠️ 阻断 | 同上，依赖 preempt | 同上 |
| `emergency` | 紧急规则 | ⚠️ 阻断 | ⚠️ 阻断 | ⚠️ 阻断 | 同上 | 同上 |
| `after=exit` | 技能组退出后操作 | ⚠️ 阻断 | ⚠️ 阻断 | ⚠️ 阻断 | 可选但提示未接入 | 同上 |
| `targetMode=auto` | 自动目标 | ✅ | ✅ | ✅ | 可选 | — |
| `targetMode=self` | 自身目标 | ❌ | ❌ | ✅ | 受限 | 能力表 priority/list 只登记 auto |
| `targetMode=friendly/enemy/ground` | 指定目标 | ❌ | ❌ | ❌ | 不可选 | 无主动选目标能力 |
| `adoptCurrentCast` | 技能组沿用已确认的当前施法身份 | 不适用（非 APL 行属性） | ✅ 只读候选路径已接入（`list_loop.py:488-514,519-580,752`） | ❌ | L4（见 FEATURE_PARITY_MATRIX） | 仅在技能组入口消费公开施法事件；实机派发未验 |

重点核查结论：**Next 没有把高级行为属性与普通技能资格混淆到「静默通过」的程度**；恰恰相反，它把所有未迁移高级属性统一保守判为 UNKNOWN 并在 UI 明示，防止误派发。问题是这些属性仍留在用户配置中持续产生 UNKNOWN，而运行入口尚未具备原版那套生命周期协议。

---

## 6. 距离条件支持矩阵

| 维度 | 原版 TEF | Next | 判定 |
|---|---|---|---|
| 精确距离来源 | `UnitDistanceSquared("target")` + S.Public | `环境观察原始页` page 2 编码区间 | 来源不同但均为公开数据 |
| 公开性校验 | `S.Public(checked,"boolean")` + 数值校验 | `_bounds` 编码区间，只接受合法范围 | 等价保守 |
| 区间回退 | `C_Item.IsItemInRange` 固定物品探针 → `(low, high]` | 客户端直接提供 page 2 区间 | 都能比较区间 |
| 缓存机制 | 实时采样，不使用 HUD 缓存（102-103） | 帧同步（0.5 s 新鲜度） | 等价 |
| 适用目标 | target / nameplate（40-43） | 当前目标（page 2 固定） | Next 仅当前目标 |
| UNKNOWN 处理 | 区间重叠/不可得 → nil，保留 distanceReason | 重叠 → None，reason `公开状态未知：distance` | 一致 |
| 技能范围资格 | `C_Spell.IsSpellInRange` 独立 | `skill_eligibility.py` 独立，明示不等于真实距离 | 已分离 |
| 能力注册表 | `conditionKinds` 含 distance | `CONDITION_CAPABILITIES['distance']` PUBLIC | 已登记 |
| 当前数据可用性 | 游戏内实时采样 | 会话 `.2` 帧 23/127 有 page2；全局 24139 帧曾为 0（字符串键统计假象） | **数据暂不可用**（非能力缺失） |

结论：Next 具备公开距离条件支持；当前 UNKNOWN 源于采样帧缺距离页。禁止通过固定距离、技能最大射程或猜测替代真实距离。待验证：为何该会话多数帧 page2 缺失（可能是客户端未启用该观察页或距离超出采样条件），需在 TEFN 侧确认观察配置。

---

## 7. 受影响配置统计

数据源：`workspace.json → imported.apl.custom`（当前启用）与 `imported.classProfiles`（全职业草稿），只读统计。

### 7.1 当前启用 APL（apl.custom）

| 项目 | 数量 | 位置 |
|---|---|---|
| 含 `preempt=true` | 3 | MAGE/multi[1] sid=13033、[2] sid=10181、[3] sid=10212 |
| 含 `preemptChannel=true` | 3 | 同三条 |
| 含 `emergency=true` | 0 | — |
| 含 `after!=resume` | 0 | — |
| 含 `distance` 条件 | 5 | MAGE/multi[6][7][8][9]、SHAMAN/single[2] |
| 含 `cdmBuff` 条件 | 7 | 主要 MAGE |
| 含 `auraPresence` 条件 | 3 | — |
| 其他未迁移高级属性（arcaneBlastStacks/comboPoints/cdmStacks/target） | 0 | — |

> 2026-12-25 更新：上述 0 条为当时草稿统计。连击点 `comboPoints` 已按原版 1.1.11／1.1.12 技术文档接入 Format 10 公开观察页，仅潜行者可用；奥冲层数与 CDM 层数仍未接入。

### 7.2 全职业草稿（classProfiles）

| 项目 | 数量 | 位置 |
|---|---|---|
| 含 `distance` 条件 | 2 | HUNTER:base/single[5] sid=14260 |
| 含 preempt/preemptChannel/emergency | 0 | — |

### 7.3 其他职业/方案 UNKNOWN 来源（MAGE 最新帧实跑）

- `MAGE/single`：3 条 UNKNOWN，原因均为「动作目录中没有精确技能身份」（非本审计三类问题）。
- `MAGE/multi`：4 条 UNKNOWN —— [1][2][3] 抢占生命周期（问题 1）、[8] distance（问题 3）。
- `MAGE/third`：1 条 UNKNOWN，原因「动作目录中没有精确技能身份」。
- 结论：问题 1 的影响面为 MAGE/multi 前三条；问题 3 影响 distance 条目共 5 条；**未发现其他职业因抢占属性产生新 UNKNOWN**（当前启用配置中 preempt 仅 MAGE 有）。

---

## 8. 已确认事实、推测及待验证事项

### 已确认事实（有源码或实测证据）

1. 原版 `preempt/preemptChannel` 是派发层行为属性，不参与首轮 APL 条件求值；需停止宏、精确回执、0.5/0.75 s 窗口与后续候选复核。
2. Next 的 priority/list 入口对 `preempt/preemptChannel/emergency/after!=resume` 一律判 UNKNOWN，UI 明示未接入且旧值保留（不自动清除）。
3. `offline_queue.py` 已建模原版抢占语义（四场景差分一致），但未接入产品运行链。
4. 400588（CDM 目录 spellID/cooldownID 199273）与 400589（光环 spellID）是同一飞弹连射 buff 的两种身份，99.7% 帧一致。
5. 在 buff 为真帧，`cdmBuff 400588` 条件离线求值为 True —— CDM 信号通道正确。
6. Next 具备公开距离条件能力（page2 区间 + 能力表），当前 multi[8] UNKNOWN 源于该帧缺距离页。
7. 距离区间重叠时正确返回 UNKNOWN，不用技能射程替代。

### 推测（尚需验证）

1. 该会话多数帧 page2 缺失，可能是客户端未开启对应观察页或距离采样受战斗/目标条件限制。
2. 400589/400588 的 53 ms 瞬态差来自 CDM 提示框刷新与光环视觉刷新的时序差，属正常采样抖动。

### 待验证事项

1. 在 TEFN 侧确认 `环境观察原始页` page 2 的启用条件与采样频率，说明为何 104/127 帧缺失。
2. 若决定迁移抢占属性，需评估停止宏绑定、回执容量（serial≤4096）、输入保护等完整协议，而非仅放开门禁。
3. 400588 在当前客户端稳定为公开 CDM 身份，但其他客户端 Build 可能不同；原版亦提示「CDM 需在本机核对」。

---

## 9. 分阶段整改建议

> 本轮不实施任何整改，仅提出方向供确认。

**阶段 A（诊断与可见性，不改行为）**
- A1：在只读诊断中对 `preempt/preemptChannel/emergency/after!=resume` 的 UNKNOWN 细化 reason，明确「高级属性未接入」与「条件不满足」的区分（当前已有统一文案，可加字段级明细）。
- A2：为 distance 缺数据帧增加「距离观察页不可用」的专门诊断标签，与「距离条件不满足」区分。
- A3：在工作区配置统计报告中列出受影响条目清单，供用户自行决定。

**阶段 B（能力补齐，需独立评估）**
- B1：若产品决定支持抢占，按原版 Dispatch 协议实现运行态：PreemptOrigin/Cast → Candidate → StopMacro + serial → 回执等待 → Followup 复核；接入前保持 UNKNOWN 门禁不变。
- B2：距离页稳定性：在 TEFN 侧确认并稳定 page2 采样；不引入任何固定/猜测距离替代。
- B3：其他高级属性（emergency/after/target trigger）按原版语义逐项评估，不批量放开。

**阶段 C（配置治理，用户自主）**
- C1：由用户自行决定是否关闭某些条目的 `preempt`（本轮明确不建议由工具批量改配置）；关闭后 multi[1][2][3] 会进入正常条件求值。
- C2：multi[8]/[9] 的 distance 条件在数据页不可用期间会持续 UNKNOWN；用户可选择等待数据或调整方案设计（不得伪造距离）。

红线（本轮及后续整改必须遵守）：不关闭用户高级行为配置来规避问题、不删除保护条件、不增加外部自动输入能力、不把 NATIVE_VISUAL 伪装为 PUBLIC、不改变正式版 TEF/TEK。

---

## 10. 离线差分测试结果

### 10.1 抢占四场景差分（本轮新增，只读）

方法：用 lupa Lua 5.1 加载原版 `Safety.lua` + `Dispatch.lua`，构造最小 engine/dispatch 快照，调用真实 `D:PreemptOrigin(d)`；Next 侧调用 `offline_queue.preempt_origin()`。

| 合成场景 | 原版 `PreemptOrigin` | Next `preempt_origin` | 一致 |
|---|---|---|---|
| 无施法 | NONE | NONE | ✅ |
| 普通读条 | spellID=5143, channel=false | spellID=5143, channel=false | ✅ |
| 引导 | spellID=5143, channel=true | spellID=5143, channel=true | ✅ |
| 施法状态未知（dispatched/generation 不可确认） | NONE | NONE | ✅ |

`preemptChannel` 语义差分（Next `preempt_candidate`，与原版 `Dispatch.lua:1470` 一致）：

| 原施法 | preemptChannel=false | preemptChannel=true |
|---|---|---|
| 普通读条 | 候选=10212（可抢占） | 候选=10212（可抢占） |
| 引导 | 候选=None（不可抢占） | 候选=10212（可抢占） |

### 10.2 能力表与运行入口差分

- `is_mode_value_supported('preempt', True, mode)` 在 priority/list/maintenance 均为 False；False 均为 True —— 与 UI「禁勾新 true、保留旧 true」一致。
- 真实帧复现：`multi[3]` → `触发／抢占生命周期尚未接入`；`multi[8]` → `公开状态未知：distance`。

### 10.3 CDM 与距离条件求值差分

- 飞弹连射为真帧：`cdmBuff 400588/199273` → `(True, '')`；`cdmBuff 400647` value=false → `(True, '')`。
- 距离页 page2=660 → 区间 (10,20]：`distance min=0 max=30` → `(True, '')`；`min=15 max=18` → `(None, '公开状态未知：distance')`。

### 10.4 回归测试套件

- 命令：pytest（隔离 LOCALAPPDATA/TMPDIR，basetemp 独立目录）
- 覆盖：`test_original_queue_differential.py`、`test_offline_lifecycle.py`、`test_original_strategy_differential.py`、`test_condition_capability_registry.py`、`test_original_sequence_differential.py`
- 结果：**1168 passed, 2 warnings**（warnings 为 pytest parametrize 弃用提示，与被测逻辑无关）
- 测试产生的临时目录已清理；未修改任何生产代码或配置。

---

## 附：审计边界声明

- 本轮全部验证为只读：加载源码、读取工作区配置与日志、运行离线函数与 pytest；未写入生产代码、未写入用户配置、未构建、未提交、未推送。
- 唯一写操作为生成本报告文件；未改动上一轮遗留的 HUD/单实例/focusOut 修复等工作区改动。
- 为什么初始判断被推翻：初判仅比较两个 SpellID 不同即断定信号通道错误；专项审计按「同会话同时间窗趋势 + 真实条件求值验证」重新取证，确认 400588 的 CDM 条件在 buff 为真帧求值为 True，故不构成错误配置。这符合「不得仅依据两个 SpellID 不同就宣称信号通道错误」的审计要求。
