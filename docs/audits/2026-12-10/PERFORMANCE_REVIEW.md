# 性能审查：重复读取、计算与持久化开销

> 结合提示词列出的 10 项已知源码问题逐项核实，对照原版缓存/脏更新/状态修订号/合并刷新/日志限频/后台写入机制。
> 区分“真实重复工作”与“必要最终保护校验”；优先不改变运行行为的展示/诊断/资源管理优化。

---

## 1. 十项核实结果总表

| # | 已知问题 | 核实结论 | 证据位置 | 分类 | 建议 |
| :-- | :--- | :--- | :--- | :--- | :--- |
| 1 | Workbench 轮询重复 `exists()/state()/snapshot()` | **部分属实**：调用点分散，但有读缓存兜底 | `workbench.py:243/428/649/667/2106/2411/3441`；`maintenance_journal.py:87-101` | ④可能冗余 | 一帧一次汇总读取 |
| 2 | HUD 完整对象 `repr()` 缓存键 | **已修复**：改用 `cacheKey()` 标量 | `hud.py:45,48`；CURRENT_STATUS 记载原 463 微秒/帧 | ③已优化 | 无需改 |
| 3 | HUD 重复 `deepcopy()` 与只读推荐求值 | **部分属实**：调用方已声明 `runtime_owned` 跳过 | `hud.py:44-51`；CURRENT_STATUS | ③已优化 | 无需改 |
| 4 | 法术书属性目录观察循环反复构建 | **已缓解**：会话变化只后台重载一次 | `AGENTS.md:66`、`CURRENT_STATUS.md:17` | ③ | 无需改 |
| 5 | IssueCollector 高频全量写问题库 | **已缓解**：写时临时文件 + fsync + 事件去重 + 有界滚动 | `issue_collector.py:75-87,129-182` | ③ | 可异步化（第二阶段） |
| 6 | PendingJournal 历史无限增长 | **已缓解**：在线 64 + 归档 + 普通历史 512 | `maintenance_journal.py:14-17,289-318` | ③ | 无需改 |
| 7 | Qt 控件内容未变仍重复 setText | **部分属实**：HUD 有脏检查，workbench 部分状态无 | `hud.py:40,46,50`；`workbench.py:3453-3456` | ④ | 一帧签名比较 |
| 8 | Performance 反复创建 deque | **不属实**：`setdefault` 复用 | `performance.py:53,75` | ⑥正常 | 不改 |
| 9 | AP 更新间隔被重复心跳刷新失真 | **已防**：同 session+tick 计为重复心跳，不刷时间基准 | `performance.py:64-80` | ③ | 无需改 |
| 10 | 资源异步任务清理/过期结果 | **已缓解**：identity+cache 校验，过期结果不应用 | `assets.py:326-335`；CURRENT_STATUS | ③ | 无需改 |

**结论**：10 项中 6 项已修复或已缓解，1 项不属实，3 项属“低价值、可低侵入优化”（#1/#5/#7）。**没有一项是必须修复的性能故障。**

---

## 2. 热点路径分析

### 2.1 观察循环（`bridge.py:185-258`）
每轮：WGC 目标签名比较 → 截图 → `reader.read()` 解码 → `post(result)` → 性能记录 → 日志签名比较 → `wait(SAMPLE_INTERVAL)`。
- 有效帧：签名 `format10_log_signature` 变化才写日志（:237-240），5 秒心跳（:242-246）——限频到位。
- 失效帧：`reader.reset()` 清状态，异常时计数“观察异常”（:252-257）。**每次失效状态变化都会触发 workbench 的 observation_invalid ingest**（见 2.2）。

### 2.2 轮询与问题 ingest
`workbench.py:3432-3442`：`poll` → `_poll_once` → 取 `events.get_nowait()`；若 INVALID/STALE 且 `(status,reason)` 变化 → `issue_collector.ingest`。
- 动态 reason（秒数）导致同一失效反复通过去重（OBS-01），每次 ingest 都会算 hash、可能写盘。
- 轮询内 `maintenance_journal.exists()/state()/snapshot()` 在多处调用（`workbench.py` 多行），虽有 `PendingJournal._data()` 缓存（mtime/size/ino + 1 秒），但每次仍要 `stat()` 一次并构造数据。属低价值可优化项（PER-02/03）。

### 2.3 HUD
`paintEvent`（`hud.py:112-144`）每次绘制记录耗时；`set_snapshot/set_details/set_recommendation` 均做签名比较，内容不变不 `update()`（:36-51）。`dispatch_event` 用 240ms 单次定时器合并脉冲（:52-53）。**已充分脏更新**。

### 2.4 持久化写入
`IssueCollector._flush`（`issue_collector.py:75-87`）与 `PendingJournal._replace`（`maintenance_journal.py:142-155`）都用“临时文件 + fsync + os.replace”原子写，写后 `_remember()` 记住内容避免下一轮重解析。**正确性优先，写频率由事件去重控制**，不是高频路径。

---

## 3. 原版可复用机制（①可参考）

| 原版机制 | 位置 | 可复用于 Next |
| :--- | :--- | :--- |
| 稳定快照签名 + 1 秒合并发布 | `status_publisher.py:35-57,150-210` | Qt 状态栏/HUD 状态只写变化项；问题计数 1 秒聚合 |
| `idle_interval` 等待降频 | `runner.py:139-152` | 观察 INVALID/窗口不可见时降低采样频率 |
| 观察帧不重复扫描 | `safety_gate.py:82-119` | 无效帧跳过资格/法术书重算 |
| 按字节日志轮转 | `trace_writer.py:130-145` | 问题归档已有界，可参考其优先级策略 |
| APL revision / Runtime.intent 单一权威 | AGENTS 契约 | 减少 workbench 内重复状态副本 |

---

## 4. 优化建议（不改变运行行为，按优先级）

1. **PER-03（第一阶段，低风险）**：`workbench._poll_once` 对 observation_invalid 的 reason 做归一（剥离 `\d+\.\d+ 秒`），并把“持续失效”用计数器/时间窗判定，只对升级后的事件 ingest；恢复时清零。消除 OBS-01 的重复写盘，不改任何门禁。
2. **PER-02（第一阶段，低风险）**：在 `_poll_once` 开头一次性读取 `journal.exists()/state()/snapshot()` 到本地变量供本轮复用，避免多处 `stat()`。纯展示层，不改保护判断结果。
3. **PER-04/PER-07（第二阶段）**：参考原版 status_publisher，把“问题计数、诊断状态、HUD 文本”做成 1 秒合并发布 + 签名比较，进一步减少 `setText`/写盘。
4. **不要做**：不要为降开销跳过最终保护校验（`preflight/recheck`、精确回执、持久化失败阻断）——这些是必要校验，非冗余。

---

## 5. 边界
- HUD 463 微秒/帧等历史测量来自 `CURRENT_STATUS.md` 记载，本轮未重新基准测试。
- 未做长时间运行剖析（profiling）；本结论基于源码静态分析与合成事件回放，不证明实机 CPU/内存表现。
- 所有优化建议均不改资格、门禁、回执、来源质量与 Secret 语义；施工需用户确认。
