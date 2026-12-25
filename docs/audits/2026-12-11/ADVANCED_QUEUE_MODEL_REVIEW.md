# 高级接续与预派发模型复核

> 审计日期：2026-12-11　｜　范围：原版预派发/接续语义、Next `offline_queue.py`、`offline_lifecycle.py`、产品侧 `list_loop.py`/`cast_history.py`/`priority_preview.py`。
>
> 核心判断：Next 已有较完整的**离线预派发知识模型**。审计时产品侧只有“成功回执后推进”和“已发生施法身份沿用”；用户于 2026-12-11 取消旧限制后，阶段四已在独立实验内接入真实的停止宏抢占与非技能组读条尾部候选封存。下表“产品调用/建议/边界”保留为审计时事实，阶段四补充见文末“阶段四状态更新”。

## 一、六种容易混淆的能力

| 能力 | 含义 | 原版位置 | Next 现状 | 是否等于完整预派发 |
| :--- | :--- | :--- | :--- | :--- |
| 成功回执后推进 | 精确 SUCCEEDED 后才改 index/round/额度 | `Sequence.lua:475-489`、`SkillGroups.lua:210-216` | `list_loop.py:871-912`、`workbench.py:2814-2902` | 否 |
| 已有施法身份沿用 | 观察到的公开起手计作组内首步，不重复发键 | `SkillGroups.lua:129-184` | `cast_history.py:172-191`、`list_loop.py:488-580`、`workbench.py:2997-3083` | 否 |
| 只读下一候选解释 | 当前状态快照下解释“若继续会选谁”，不授予输入 | `APL/Engine.lua:166-182`、`Dispatch.lua:477-545` | `priority_preview.py:67-170`；`offline_queue.py:40-55` 离线 | 否 |
| 游戏原生技能队列 | 客户端 SpellQueueWindow 的真实队列窗口 | `Dispatch.lua:438-475` 读 CVar/NetStats；`:589-705` 在其内请求 | Format 10 无等价公开数据 | 否，且不可在桌面端重建 |
| 离线预派发模型 | 用合成快照验证窗口/身份/usage/内部CD分支 | 无（原版是运行时代码） | `offline_queue.py:5-82,84-220`、`offline_lifecycle.py:24-32,664-705` | 否，零产品调用 |
| 实际自动输入 | 在窗口内向输入链发布下一跳 token | `Dispatch.lua:673-705 Request(true,q)` | 无 | 否，且本轮明确不实现 |

## 二、逐项 11 维核对

| 功能 | 1. 原版实现/位置 | 2. Next 对应实现 | 3. 等级 | 4. 产品调用 | 5. 已有测试 | 6. 真实证据 | 7. 缺失原因 | 8. 可复用代码 | 9. 建议 | 10. 边界 | 11. 验收 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 普通读条尾部窗口 | `Dispatch.lua:589-672` + TimingWindow `:438-475` | `offline_queue.py:5-38`；`offline_lifecycle.py:24-32` | L3 | 无 | `test_original_queue_differential.py` | 合成 Lua/纯函数一致 | 无公开读条进度/队列窗口 | `cast_queue_candidate`、`timing_window` | 保留模型，产品声明不支持 | 不估算、不反推、不发键 | 差分通过；产品无调用 |
| 固定列表尾部接续 | `Dispatch.lua:642-671` repeatCount 计算 nextIndex | `offline_queue.py:26-38`；产品 `list_loop.py:871-912` 成功后推进 | L3+L4 | 仅成功后路径 | 队列+列表测试 | 合成状态/回执 | 预排队不可得 | 重复数/usage 校验 | 分层标签 | 不混淆时序 | 成功前不步进 |
| APL 下一候选缓存 | `Dispatch.lua:504-518,622-641`；`Engine.lua:174-182` | `offline_queue.py:40-55`；产品 `priority_preview.py:67-170` | L3 | 预览有调用，队列模型无 | `test_priority_preview.py`、`test_original_queue_differential.py` | 只读预览 + 合成快照 | 同目标/新鲜度语义无法完整取得 | 三分支缓存判断 | 保持只读解释 | 候选不授权；快照过期回 UNKNOWN | 产品不调用 `select_apl_preparation` |
| 技能组组内尾部 | `Dispatch.lua:500-525,579-585`；`SkillGroups.lua:236-247` | `offline_queue.py:20-22,37`；`list_loop.py:735-763` maintain | L3+L4 | 仅 maintain 路径 | 队列+列表测试 | 合成维持条件 | 预排队不可得 | KeepAllowed 校验思路 | 分层表述 | maintain 未知保留组 | 未知不清组；FALSE 按 exit |
| 技能组跨轮预排队 | `Dispatch.lua:689-691,714`；`Sequence.lua:352-363` | `offline_queue.py:74-82,201-220`；`list_loop.py:815-829` 成功后跨轮 | L3+L4 | 仅成功后路径 | 队列+列表测试 | 合成 queued round | 预排队不可得 | `promote_queued_round`、轮次状态 | 保持混合等级 | 不提前进轮 | 成功下一轮才推进 |
| 引导尾部 | `Dispatch.lua:556-588` | `offline_queue.py:57-72` | L3 | 无 | 队列差分 | 合成 channel 字段 | 无引导进度 | `channel_tail_allowed` | 不实现 | 不反推终点 | 错误 startMS/ID 返回 False |
| 当前引导沿用 | `SkillGroups.lua:129-184` | `cast_history.py:141-191`、`list_loop.py:488-580` | L4 | 有 | `test_cast_history.py`、`test_list_loop.py` | 合成 castGUID | 无 | active_cast/adopted_cast | 保留 | 不重复发键；会话变化失效 | 沿用成功不重复输入 |
| 队列身份交换 | `Dispatch.lua:706-733 SequenceSucceeded` | `offline_lifecycle.py:692-705 promote_queue`；`offline_queue.py:201-220` | L3 | 无 | `test_offline_lifecycle.py` | 合成队列身份交换 | 产品无预排队 | `Identity/queued/promote_queue` | 保持离线 | 新身份未知时不推进 | 身份不符不 promote |
| 内部 CD / 层数依赖防接续 | `Dispatch.lua:650-658`；`APL/Custom.lua:372-381` | `offline_queue.py:33-37`；`offline_lifecycle.py:67-93` | L3 / 部分 L4 | 内部 CD 在产品资格中消费；接续防重无产品路径 | `test_offline_lifecycle.py`、`test_cast_history.py` | 合成 CD/成功历史 | 预排队不可得 | `OfflineCooldowns`、`CastHistory.ready` | 保持 | 不得用估算层数授权 | 内部 CD 未就绪时不接续 |
| 自动攻击/魔杖专用交接 | `Dispatch.lua:599,654-658`；`Sequence.lua:329-350,483-487` | `list_loop.py:612-613` 明确未迁移；`attack_confirmation.py` 另有状态确认 | L1+L3 | 有自动攻击状态确认，不等于专用交接 | `test_attack_confirmation.py`、`test_original_sequence_differential.py` | 合成状态转换 | 专用 handoff 未迁移 | 自动攻击确认服务 | 单独任务评估 | 不把 6603 当普通精确施法 | 不伪造法术成功 |

## 三、离线模型覆盖度

### `offline_queue.py`

| 函数 | 覆盖原版 | 关键约束 | 产品引用 |
| :--- | :--- | :--- | :--- |
| `cast_queue_candidate:5-38` | `CastQueueWindow` 主分支 | 公开状态、窗口、repeatCount、组边界、APL 准备、内部 CD/层数、目标/usage/身份一致 | 无 |
| `select_apl_preparation:40-55` | APL 候选缓存/新求值 | EXISTING/CACHED/NEW，候选前后目标身份一致 | 无 |
| `channel_tail_allowed:57-72` | `ChannelTailAllowed` | channel 起止与 receipt start 一致、无 cast、战斗中、组维持/下一跳 | 无 |
| `promote_queued_round:74-82` | `PromoteQueuedRound` | guid/generation/completed/round/serial 全部一致 | 无（仅被本文件内部调用） |
| `preempt_origin/cast/candidate:84-123` | 抢占候选 | 当前或引导 origin、目标/采样/证据/绑定有效 | 无 |
| `PreemptionSimulation:125-192` | 抢占 pending/followup/failure | .5s 确认、.15s 尾保护、4096 上限、.75s followup | 无 |
| `waiting_preempt_receipt:194-199` | `WaitingPreemptReceipt` | 0.75s 且代次/索引/序列/目标一致 | 无 |
| `promote_queued_attempt:201-220` | `SequenceSucceeded` 队列交换 | APL 快照回填、身份保留、失败清空 | 无 |

### `offline_lifecycle.py`

- `:24-32 timing_window` 是原版窗口计算的纯函数；被 `offline_queue.py:3` 复用。
- `:50-65 OfflineRetry` 镜像 DeferRetry/RetryReady；`:664-705` 覆盖 offer/reserve_queue/queued_start/promote_queue。
- `:714-739 receipt` 覆盖精确成功/失败、usage、策略额度、维护紧急标记；不连接观察器或输入。
- `:188-199` 明确“只用于离线差分，不连接观察器或输入”。

**结论**：离线覆盖足够作为知识存档和差分基线。它不是产品能力，也不应被后续“统一架构”工程顺手接入运行链。

## 四、阶段四状态更新（用户授权后）

用户取消旧限制后，以下产品路径已在 `experiments/tef-next-mvp` 内接入：

1. **精确剩余时间**：第十版 AP 的 `Format10Lifecycle.lua` 公开 `startMS/endMS/spellID`；颜色条剩余时间仍只作 `NATIVE_VISUAL` 诊断。
2. **读条尾部候选封存**：`cast_tail_controller.py` 在 0.5 秒窗口内封存当前 APL 非技能组候选；上一条精确终态结清后由 `attempt_once(cast_expected=...)` 复核派发。
3. **抢占与停止宏**：`preemption_controller.py` 保留原版候选窗、尾保护、serial 与 followup 语义，经既有 `InputProtection` 发键。
4. **能力表**：`preempt/preemptChannel/emergency/after=exit` 已是支持值，不再被预览一律阻断。
5. **技能组**：组内与跨轮预排队仍未在桌面端提前发键，沿用成功后推进；这是当前残项，不得伪装成已实现。

## 五、仍然禁止的路径

- 从 Format 10 的截图颜色、冷却或部分事件反推 `SpellQueueWindow` 或精确数值。
- 用 `offline_queue.py` 的直接 import 实现“统一生命周期服务”。
- 把成功回执后推进改名为“预派发已接入”。
- 读取受保护内存、绕过 Secret 值或客户端限制。
- 在未知、冲突、过期或前台变化时放宽输入门禁。

## 六、验收标准

1. 全仓库除测试外无 `offline_queue.py` 导入；可用静态搜索复核。
2. 文档中每个接续项均带“成功后/尾部窗口”限定。
3. 当前施法沿用仅消费精确公开身份，目标/会话/代次变化时失效。
4. 只读预览不会调用 `attempt_once` 或任何输入器。
5. 差分测试保持通过；若模型调整，必须同时更新原版对照说明。
