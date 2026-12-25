# 原版 TEK/TEF 派发频率审计（2026-12-13）

> 只读审计。范围：正式版 `tek/src`（Python 运行时）与 `Tactic Echo Forever/`（STUDIO Lua）。
> 未修改任何正式版或实验版代码；未构建、未提交。

## 1. 原版派发频率的三个层级

原版把"频率"分成三件事，各管各的，互不替代：

| 层级 | 机制 | 原版值 | 出处 |
|---|---|---|---|
| 采样心跳 | Lua `Transport` OnUpdate 聚合 | 每 `ConditionSampleInterval = 0.05s`（50ms）Pulse 一次；或 `HandoffWakeDue()` 立即唤醒 | `Config.lua`、`Transport.lua:128-136` |
| 输入限流 | Python `DispatchRateLimiter` 滑窗 | 全局 **10 次/秒**，滚轮 **5 次/秒**，1s 滑窗；预留槽在晚门禁拒绝时回滚 | `dispatch_rate_limiter.py:35-36,52-55` |
| 失败升级 | Python `DispatchFailureTracker` | 5s 内 3 次 SendInput 异常升级，成功即清空 | `dispatch_failure_tracker.py:18-19` |

原版 Python 运行时的采样间隔：活跃 **0.05s**、空闲 **0.20s**；半自动按住且需快采时降到 **0.010s**（10ms）。出处 `runner.py:13,22,139-152`。

原版 APL 求值同样按 `ConditionSampleInterval`（50ms）节流：已有快照且 `now-last < 0.05s` 直接复用，不重复求值。出处 `APL/Engine.lua:111-128`、`Recommendation.lua:115-124`、`APL/State.lua:399`。

## 2. 原版"派发后再评估"节奏

- 失败重试 `retryDelay`：默认 **0.15s**，UI 可调 0～0.5s（`Runtime.lua:48`，`UI.lua:512`）。
- `DeferRetry()` 在 APL 模式下会先 `Invalidate()` 再等待 `retryDelay`；`RetryReady()` 判定 `now-startedAt >= delay` 才放行（`Runtime.lua:271-290`）。
- 普通起手超时：请求发出后 **0.75s** 仍无起手 → `CONTINUOUS_INITIATION_TIMEOUT` + `DeferRetry()`（`Dispatch.lua:775-785`）。
- HUD 单发窗口 **0.75s**（`Dispatch.lua:1030`）；开门拉怪窗 `GatePullWindow = 15s`（`Runtime.lua:4`）。
- 起手/回执等待：有当前起手或 `waitReceipt == receiptSerial` 时一直等回执，不按固定延时发下一键（`Dispatch.lua:792-795`）。

**结论：原版没有任何"成功后再等 N 毫秒"之外的固定按键节拍。** 按键间隔由「条件满足 → Transport 心跳对齐（≤50ms）→ 发键 → 精确回执结算 → retryDelay（失败才等）」决定。成功路径上原版和实验版都不设最小间隔，频率由游戏语义（GCD/冷却/条件）主导。

## 3. 原版抢占频率语义（关键对照）

`PreemptTick`（`Dispatch.lua:1506-1569`）逐帧（50ms 心跳）执行，窗口如下：

- **候选确认**：`preemptEligibleAt` 只记录候选首次成立时刻并写日志（`candidateConfirmedAt`），**没有 `now - preemptEligibleAt >= 0.5` 这类阻塞判断**。候选一旦成立、停止宏唯一、`remaining > 0.15`，当帧即发停止请求。
- 原施法尾保护 `remaining <= 0.15s` 不放行（`:1530-1531`）。
- 停止请求 pending 有效期 `now - pending.at >= 0.5s` 或代次/目标/施法变化即清除（`:1510-1518`）。
- 停止后 followup 复核窗 `now - p.at >= 0.75s`（`PreemptFollowupCandidate`，`:1488`）。
- 尾窗提前量 `castQueueLead / groupQueueLead / channelTailLead`：上限 0.5s，且 `min(客户端 SpellQueueWindow, 0.5, lead+延迟补偿)`，延迟补偿上限 0.15s（`:444-475`）。
- 停止宏序号上限 4096（`:1553-1556`）。

## 4. 实验版与原版逐项对照

| 项 | 原版 | 实验版 | 一致? |
|---|---|---|---|
| 采样/心跳 | 50ms（Lua/Python 活跃） | 100ms（实际配置 `app-settings.json`；默认 200ms，可选 100/200/300/500） | **否**，实验版慢一倍 |
| APL 求值节流 | 50ms | 随轮询 100ms | 否（同源差异） |
| 全局输入限流 | 10/s、滚轮 5/s | 直接复用原版 `DispatchRateLimiter` | **是** |
| 失败升级 | 5s/3 次 | 复用 `DispatchFailureTracker` | **是** |
| 失败重试 delay | 0.15s，UI 0～0.5s | 成功后再评估 0.05s / 失败 0.15s（`workbench.py:58-59`） | 大体是，成功分支多一个 50ms |
| 停止宏序号上限 | 4096 | 4096 | **是** |
| 抢占尾保护 | 0.15s | 0.15s（`TAIL_PROTECT`） | **是** |
| 抢占 pending 有效期 | 0.5s | 0.5s（`CANDIDATE_WINDOW` 在 pending 分支复用） | **是** |
| 抢占 followup 窗 | 0.75s | 0.75s（`FOLLOWUP_WINDOW`） | **是** |
| **抢占候选确认窗** | **无（候选成立当帧发）** | **0.5s（`CANDIDATE_WINDOW`，连续同身份满 0.5s 才封存）** | **否，实验版额外更保守** |
| 尾窗提前量 | min(客户端窗口,0.5)，≤0.5s | `predispatch_lead` 实际 0.4s（默认 0.3s） | 接近，实验版不吃客户端 SpellQueueWindow |

## 5. 审计发现

### 发现一：实验版抢占多出 0.5s 候选确认窗，这是打断慢的最大单项

- 原版 `PreemptTick` 记录 `preemptEligibleAt` 仅用于审计日志，**不阻塞**；候选成立当帧就请求停止。
- 实验版 `preemption_controller.py:175-186` 要求同一身份连续满 `CANDIDATE_WINDOW=0.5s` 才封存发键。
- 实测（7 次真实打断，审计日志 2026-12-13）：起手→封存中位 **604ms**，正是这段额外等待；端到端中位 **1086ms**。
- 这解释了"读条→打断→再读条延时高"的体感：**主要不是原版设计，而是实验版自己加的保守窗**。

### 发现二：实验版心跳 100ms，原版 50ms

- 原版 Transport 与 Python 活跃采样都是 50ms；实验版实际配置 100ms（默认 200ms）。
- 影响：所有以帧推进的窗口（候选窗、followup、回执观察）对齐误差从 ≤50ms 变成 ≤100ms。
- 但注意：这不是端到端 1 秒的主因（主因是发现一的 0.5s 窗 + 等游戏端停条），调快心跳收益有限。

### 发现三：实验版其余频率参数与原版高度一致

限流、失败升级、尾保护、pending 有效期、followup 窗、序号上限都对齐原版。说明实验版的频率骨架是有意照原版搭的，差异集中在"候选确认"和"心跳节拍"两处。

### 发现四：原版抢占是"当帧触发 + 审计留痕"，实验版是"确认后再触发"

原版把候选确认时刻写进 `candidateConfirmedAt` 供事后审计，属于可观测性设计；实验版把它升级成触发前置条件。这是设计取向差异，不是 bug，但带来可感知的 0.5s 延迟。

## 6. 学习结论（供决策，未施工）

1. 若目标是"打断更快"，与原版对齐的唯一大动作是**取消/缩短实验版的 0.5s 候选确认窗**，回到原版"候选成立即封存"。预计省 ~0.5s。风险：候选抖动（光环/触发瞬变）可能导致误打断；原版靠 50ms 采样缓存 + 门禁抑制抖动，实验版若去掉确认窗应同步确认 100ms 轮询下的抗抖是否够。
2. 心跳 50ms 对齐原版：收益是 ≤50ms 的对齐精度，改动小（配置即可），但不要指望它显著改善体感。
3. 成功后再评估 50ms 是实验版比原版多的一小段，量级很小，可忽略。
4. 不建议动限流/失败升级/尾保护/followup/序号上限——这些已与原版一致，且是安全边界。

本轮未改任何代码；以上为审计与学习结论。
