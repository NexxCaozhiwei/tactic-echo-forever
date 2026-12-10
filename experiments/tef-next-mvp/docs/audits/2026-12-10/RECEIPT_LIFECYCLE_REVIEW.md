# 回执与人工操作生命周期审计

> 专项三重点交付。按 request_id 抽取代表性案例离线回放，给出原版与 Next 的行为差分。
> 全部使用公开/合成事件，未绕过 Secret 值限制、未扩大外部自动输入能力。

---

## 1. 六层事件语义（任务要求逐项区分）

| 层 | 语义 | 原版证据 | Next 证据 |
| :--- | :--- | :--- | :--- |
| 1 | 输入接口接受 | TEK SendInput 返回 sent | `input_outcome=INTERFACE_ACCEPTED_GAME_PENDING`（journal:198-211） |
| 2 | 游戏产生施法事件 | UNIT_SPELLCAST_SENT | Format10 `施法事件观察`（format10_observer:279-293） |
| 3 | 游戏确认起手 | `S.Identity(guid)` + initiation（Dispatch:57-67） | kind 3/4/6 记录 cast_token（receipt:101-109） |
| 4 | 游戏确认失败 | kind 9/11 + token 匹配 | 同（receipt:138-149） |
| 5 | 游戏确认成功 | kind 8 + token 匹配 | 同（receipt:142-149） |
| 6 | 结果未知 | 不推进、心跳重试 | `_ambiguous()` → UNCONFIRMED（receipt:19-21） |

**关键**：层 1（接口接受）绝不能推断层 5（成功）。Next 的 `mark_input_outcome()`（journal:198）明确写“该状态仍等待公开游戏事件，绝不代表施法成功”；原版 AGENTS 契约同样规定“未知时钟阻断、不以控件显示推断 Secret 真值”。两套系统在这一红线一致。

---

## 2. 起手身份建立与终态处理差分

### 原版（游戏内同域）
- 起手：`ObserveDeliveryInitiation(id, guid)` 在 `session/generation/requestSerial/spellID` 匹配时写入 `row.initiatedAt/row.guid`（Dispatch:57-67）；`SetInitiation` 记录 originGUID（:513）。
- 终态：精确 guid 与 spellID 匹配才结清；晚到终态用 `waitReceipt` 与 `HasCurrentInitiation()`（:788-805）。
- 退休：`e.seen[guid]="retired"`（:402），旧身份不再匹配新尝试。
- 失败：不推进、由 Runtime 心跳重试（Runtime:469 等）。
- 归因不确定性低：事件与人工状态在同一时钟域，guid 唯一。

### Next（跨进程只读观察）
- 起手：`ReceiptMatcher.begin(Attempt)` 锁定 `request_id/session/event_baseline/spell_id/issued_at`（receipt:5-39）；`observe()` 中 kind 3/4/6 记录 `cast_token`。
- 终态：kind 8 成功 / 9-11 失败，必须 token 与起手一致、spellID 一致（:138-149）。
- 退休：`last_sequence` 递增 + castGUID 环窗口去重（cast_history:143-159）。
- 失败：AMBIGUOUS / FAILED 均不写成功；UNCONFIRMED 由 `defer_unconfirmed()` 保留（journal:377）。
- 归因不确定性高：跨层事件环需额外判断连续性、环缺口、人工代次。

**差分结论**：底层语义等价（都以公开唯一身份锁定起手、精确终态才推进），Next 的额外判断全部源于“跨进程观察”这一架构差异（分类②，必需），不是重复实现原版保护。

---

## 3. 代表性案例离线回放（EVIDENCE 验证 10）

### 案例 A：无起手终态（对应 47 条 UNSTARTED_TERMINAL_UNATTRIBUTABLE）
```
合成事件：request_id=r, session=100, event_baseline=10, spellID=2495, issued_at=1.0
观察事件：sequence=11, kind=9(FAILED), spellID=2495, castToken=999
人工代次：True（未变化），observed_at=5.0（距 issued 4 秒 > 0.75 秒窗口）
```
- **Next 结果**：`state=AMBIGUOUS`，`failure_code=UNSTARTED_TERMINAL_UNATTRIBUTABLE`，返回空（不结清）。依据 `receipt_matcher.py:112-114`：`kind in (9,11)` 且无 cast_token 且超窗 → 无法归因。
- **原版结果**：无 `initiation` 的失败终态不推进 APL，保留 investigation，由 Runtime 复核。
- **差分**：Next 显式命名并持久化“无法归因”，原版静默不推进；保护强度一致，Next 更可观测（分类③）。
- **证据边界**：47 条的证据是“超确认窗 / 人工代次变化”，**不是**“实际未起手”。日志不能证明技能是否真的起手。

### 案例 B：精确起手后成功
```
起手：sequence=11, kind=4(START), spellID=2495, castToken=555
终态：sequence=12, kind=8(SUCCESS), spellID=2495, castToken=555
```
- **Next 结果**：`state=SUCCEEDED`，`basis=MATCHED_CASTGUID_TERMINAL`（验证 10 第二部分）。
- **原版结果**：guid 匹配 + spellID 匹配 → 记成功、推进序列。
- **差分**：一致。

### 案例 C：人工输入代次变化（对应 24 条）
- `observe(manual_clear=False)` → `_ambiguous('MANUAL_INPUT_CHANGED')`（receipt:49-50）。证据是 `guard.epoch()` 在尝试期间递增。
- 原版：人工持有期间自动派发本就被 `PhysicalInputPause.dispatch_block_reason()` 阻断；若变化发生在尝试后，同样不结清。
- 差分：一致；Next 多一条分类记录。

### 案例 D：事件环缺口（1 条 EVENT_RING_GAP）
- `fresh[0][0] != expected` 或序号不连续 → `_ambiguous('EVENT_RING_GAP')`（receipt:83-85）。
- 原版同域事件无“环缺口”概念（事件直接回调），这是跨层观察新增的保护（分类②）。

---

## 4. 人工代次语义耦合（REC-02，④可能冗余）

原版 `_manual_epoch` 只表示“人工按键持有代次”（physical_input:192/229/275）。Next 中同一个 `guard.epoch()` 同时用于：
1. 物理输入阻断（`dispatch_block_reason()`）；
2. 派发前后凭据复核（`preflight`/`recheck` 的 `manual_epoch`，input_protection:165/171）；
3. 回执归因判据（`manual_clear`，workbench:2493/2811 → receipt:49）。

这是可观察的语义叠加，但**当前行为正确**：三种用途都要求“同一代次”，叠加并未放宽或误判。列为④“可能冗余／耦合”，建议第二阶段用带名字的独立快照字段替代重复读取，但**本轮不改**（改可能影响保护时序）。

---

## 5. 76 条记录的最终判定

| 项 | 判定 |
| :--- | :--- |
| 是否为软件缺陷 | **否**。是 `UNKNOWN ≠ FALSE` 契约的保守行为 |
| 是否证明“实际未起手” | **否**。只能证明“无法安全归因”（EVI-02，证据不足） |
| 是否占用当前在途槽 | **否**。`defer_unconfirmed` 后 `exists()` 为 False（验证 7） |
| 是否隔离技能 | **否**。`unconfirmed_spell_ids()` 仅诊断展示（workbench:667） |
| 是否自动结清 | **否**，也未建议；需用户逐条人工核查 |
| 是否重复计为多个系统故障 | 部分：26 条 RECEIPT_WARNING 是历史审计证据，不应与“当前故障数”混用（见分类矩阵） |

**禁止事项复核**：本审计未绕过 Secret 限制、未接入受限战斗信息到自动输入、未扩大外部自动输入能力、未删除历史证据、未自动清锁。
