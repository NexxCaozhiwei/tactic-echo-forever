# 原版 TEF／TEK 与 Next 差分矩阵

> 本文件逐项对照八个专项的原版实现与 Next 实现，给出差异、是否属于合理架构差异、结论分类。
> 行号基于审计基线 `e2de645`。原版路径相对仓库根，Next 路径相对 `experiments/tef-next-mvp`。

结论分类缩写：①可参考　②架构差异必需　③新增合理　④新增可能冗余　⑤已确认缺陷　⑥正常现象　⑦证据不足。

---

## 1. 观察状态与采集异常

| 场景 | 原版实现（文件:行） | Next 实现（文件:行） | 差异 | 分类 |
| :--- | :--- | :--- | :--- | :--- |
| 游戏未启动／不在前台 | `runner.py:73-90` 前台检查失败直接返回 Waiting，不读帧；`status_mapper.py:74-75` → WaitingForForeground | `bridge.py:186-197` 无窗口 → DISCONNECTED，`store.invalidate` | 语义一致：都属显示状态，不写问题库 | ② |
| 窗口最小化 | `windows_foreground.snapshot()` ok=false → Waiting | `bridge.py:284-287`（Format9）未发现可见窗口 → DISCONNECTED | 一致 | ② |
| Reload／读不到数据 | `runner.py:102-121` 帧读取异常 → state=error／tekState=Waiting | `format10_observer.py:84-86` 解码异常 INVALID 并 reset | Next 记入问题库（见下行） | ④ |
| 心跳停止 | `status_publisher.py` 后台线程 + 1 秒稳定快照 | `bridge.py:241-246` 每 5 秒 format10_heartbeat | 都是低频，方向一致 | ③ |
| 暂时无数据是否入问题库 | **不入**：Waiting/Stale 仅是进程状态 | **入**：`workbench.py:3440-3442` INVALID/STALE → observation_invalid WARNING | **关键差异**：Next 把正常等待记为问题 | ⑤（OBS-01） |
| 动态 reason 去重 | 原版 status 签名稳定（`status_publisher.py:35-57`） | reason 含 `{age:.3f}`（`wgc_matrix_capture.py:16`），合并 key 含 reason（`issue_collector.py:159`） | 同一次失效拆成多条问题 | ⑤（OBS-01） |
| 等待降频 | `runner.py:139-152` idle_interval 0.20s | `bridge.py:258` 固定 `SAMPLE_INTERVAL_SECONDS` | 原版更精细；Next 可复用 | ①（OBS-02） |
| 状态分层 | Waiting/WaitingForForeground/Stale/Blocked/ErrorLocked（`status_mapper.py:9-24`） | OBSERVING/WAITING/STALE/INVALID/DISCONNECTED/SIMULATED/REPLAY | Next 有 VALID/质量双轴，表达更丰富但未映射到“等待 vs 故障” | ④（OBS-02） |
| 恢复后历史展示 | 原版状态快照实时覆盖 | Next 历史问题留存但标 resolved/归档；界面 `counts()` 过滤 | 合理：审计需要保留历史 | ③ |

原版低开销机制可复用于 Next 只读观察：`idle_interval` 降频（`runner.py:139`）、`_observe_non_dispatch_freshness` 观察帧不重复扫描（`safety_gate.py:82-119`）、稳定快照签名 + 1 秒合并发布（`status_publisher.py:35-57,150-210`）。均不触碰来源质量与保护条件，可安全用于展示层。

---

## 2. 游戏失败与起手确认

| 环节 | 原版（Dispatch.lua / Runtime.lua） | Next（receipt_matcher.py / cast_history.py） | 差异 | 分类 |
| :--- | :--- | :--- | :--- | :--- |
| 起手身份 | `S.Identity(guid)` + `initiation`（Dispatch:57-67,527-568） | castGUID token + `event_baseline`（receipt_matcher:101-109） | 等价：都以公开唯一身份锁定起手 | ② |
| 运行代次 | `generation` + `receiptSerial` + `requestSerial`（Dispatch:250,382） | `session` + `event_baseline` + request_id | 等价的三元组身份 | ② |
| 重复终态 | `e.seen[guid]="retired"`（Dispatch:402） | `tokens` 去重 + `last_sequence`（cast_history:143-159；receipt:65） | 原版墓碑 vs Next 8 条环窗口去重 | ② |
| 晚到终态 | `waitReceipt` + `HasCurrentInitiation`（Dispatch:788-805） | `last_sequence` 保留 + 精确 token 匹配（receipt:138-149） | 一致 | ② |
| 无法归因终态 | 无精确 initiation 不推进，心跳重试 | `_ambiguous('UNSTARTED_TERMINAL_UNATTRIBUTABLE')`（receipt:112-114） | Next 显式分类并记录，原版静默不推进 | ③ |
| 普通游戏失败 | 不计成功、失败重试（Runtime:469 等） | `GAME_FAILURE / INFO`（issue_collector:30） | 一致 | ② |
| 无起手（6603 自动攻击） | 专门动作状态确认（AGENTS 契约） | `AUTO_ATTACK_PUBLIC_SUCCESS` 单批唯一接受（receipt:117-125） | Next 有专门分支 | ③ |
| 事件来源 | 游戏内 UNIT_SPELLCAST_* 同一时钟域 | Format10 公开事件环（bridge:279-293）跨进程 | **根差异**：跨层观察引入连续性/环缺口判断 | ② |

2163 次 GAME_FAILURE：`counts()`（issue_collector:219-225）过滤 INFO，不进界面问题按钮；按 request 去重而非按日志行。属⑥正常现象，**不得**放宽门禁降次数。

---

## 3. 人工操作与回执身份

| 维度 | 原版（physical_input.py / engine.py） | Next（input_protection.py / maintenance_journal.py） | 差异 | 分类 |
| :--- | :--- | :--- | :--- | :--- |
| 人工持有状态机 | `PhysicalInputPause`（physical_input:143-331） | **直接复用** `PhysicalInputPause`（input_protection:8,72） | 零重复实现 | ③ |
| 人工代次 | `_manual_epoch` 递增（physical_input:192,229） | `guard.epoch()` 读取同一状态（input_protection:165,171） | 同源 | ② |
| 注入 vs 真实输入 | `injected` 参数区分（physical_input:216,237） | 沿用组件，无自行注入 | 一致 | ② |
| 频率/失败跟踪 | `DispatchRateLimiter` / `DispatchFailureTracker` | **直接复用**（input_protection:10-11,188-220） | 零重复实现 | ③ |
| 当前请求身份 | generation + requestSerial（游戏内） | request_id + input_outcome + stage（磁盘） | Next 跨进程持久化 | ② |
| 未知回执处理 | 游戏内不推进，跨进程无（同域） | `defer_unconfirmed` 释放在途槽、保留证据（journal:377-385） | Next 新增的合理机制 | ③ |
| 代次语义 | 仅人工持有 | 人工持有 + TEAP manual_hold + 归因判据 | 承担多重语义，耦合点 | ④（REC-02） |
| 归因不确定性 | 低（同域 guid 确定） | 高（跨层事件环） | 架构差异所必需 | ②（REC-03） |

结论：没有“Next 重复实现原版保护”的证据。76 条 UNCONFIRMED 的原版等价物是“游戏内未知不推进”，但原版不把它持久化展示；Next 的展示是审计增强（③）。

---

## 4. 未确认记录与持久化

| 维度 | 原版 | Next | 差异 | 分类 |
| :--- | :--- | :--- | :--- | :--- |
| 权威账本位置 | 游戏内 TEF SavedVariables | 磁盘 `PendingJournal`（maintenance_journal.py） | 跨进程必需 | ② |
| 在途/历史分离 | 内存 pending + 墓碑 | `active` + `history` + 归档三区（journal:157-385） | Next 更显式 | ③ |
| 历史未知轮转 | 无等价（游戏内不持久化） | 在线 64 + `.reviews.jsonl` 归档（journal:289-318） | 新增，写失败不丢 | ③ |
| 读缓存 | 不适用 | `(mtime,size,ino)` + 1 秒强制重解析（journal:87-101） | 新增 | ③ |
| 容量上限 | 墓碑有界 | 问题库 1000 类滚动、事件身份 5 万裁剪（issue_collector:151-163） | 都避免无限增长 | ② |
| 容量满后 | 不适用 | 转存归档让位，仍收数（验证 8：滚出 5、仍收数） | 无“永久停止记录”缺陷 | ③ |
| 持久化失败 | 游戏内不写盘 | UNREADABLE 阻断 + 错误提示（journal:108-115；验证 9） | 保守正确 | ③ |

---

## 5. 问题收集系统

| 分类 | 原版 | Next（IssueCollector） | 分类 |
| :--- | :--- | :--- | :--- |
| NORMAL | 正常帧不记录 | `classify_event` 返回 None（:38-40） | ③ |
| WAITING | 显示状态不记录 | 部分误记为 WARNING（OBS-01） | ⑤ |
| INFO | trace/status | GAME_FAILURE/CONFIRMED_* = INFO（:28-35） | ③ |
| WARNING | 无独立问题库 | RECEIPT_UNKNOWN/OBSERVATION（:27,38） | ③/④ |
| ERROR | dispatchError → Blocked | INPUT_SYSTEM/PERSISTENCE/INTERNAL（:22-33） | ② |
| HISTORICAL | 日志轮转 | archive.jsonl + resolved（:89-114） | ③ |
| REVIEW_REQUIRED | 无等价 | UNCONFIRMED / 人工核查入口 | ③ |

---

## 6. 性能

| 机制 | 原版 | Next | 分类 |
| :--- | :--- | :--- | :--- |
| 磁盘状态发布 | 后台线程 + 稳定签名 + 1 秒合并（status_publisher） | 同步 `_flush`（issue_collector:75-87） | ①可参考（PER-04） |
| 日志限频轮转 | 按字节 `_make_room_for`（trace_writer:130） | 事件去重 + 有界滚动 | ② |
| 缓存键 | 稳定快照签名 | HUD 用 `cacheKey()`，账本用 mtime/size/ino | ③ |
| 脏更新 | APL revision / intent | HUD signature 脏检查、观察日志签名 | ③ |
| 等待降频 | idle_interval 0.20s | 固定采样间隔 | ①可参考（OBS-02） |

---

## 7. 架构与版本

| 维度 | 原版 | Next | 分类 |
| :--- | :--- | :--- | :--- |
| 领域逻辑位置 | 分散在 Runtime/Dispatch/Engine | 集中于 workbench.py（3545 行） | ②历史包袱（ARCH-01） |
| 状态所有权 | 游戏内 + TEK 进程 | 游戏端 + Python + 磁盘账本 + Qt | ②必需但需文档化（ARCH-02） |
| 版本追溯 | VERSION + 构建期写入 TOC/Config | 运行时 `git rev-parse`（diagnostics_bundle:17-26） | ⑤冻结 EXE 取不到（OBS-03） |
| 诊断包 commit | 不适用 | `未知（发布程序不含源码仓库）` | ⑤ |
