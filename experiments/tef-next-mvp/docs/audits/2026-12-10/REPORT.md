# TEFN／TEK Next 与原版 TEF／TEK 差分审计报告

> 审计日期：2026-12-10　｜　审计基线：Git `e2de645d1f63eb0ff1d8425444a2a446d50aa653`（VERSION 2.5.0）
> 性质：**只读源码审计 + 离线合成事件回放**；未修改任何生产代码、未连接真实输入器、未推送远端。
> 证据与复现见 [EVIDENCE.md](EVIDENCE.md)；发现索引见本文第 3 节；原版逐项差分见 [ORIGINAL_TEF_TEK_COMPARISON.md](ORIGINAL_TEF_TEK_COMPARISON.md)。

---

## 1. 审计范围与授权边界

本轮按用户提示词完成八个专项：观察状态、游戏失败与起手确认、人工操作与回执身份、未确认记录与持久化、问题收集系统、性能开销、架构差异、版本追溯。审计对象为原正式版 TEF／TEK 与实验版 `experiments/tef-next-mvp`，诊断证据为 `tek-next-diagnostics-20261210-191836.zip` 与既有 `TEKN_DIAGNOSTIC_ASSESSMENT_2026-12-10.md`。

必须遵守的边界（与任务提示及 AGENTS.md 一致）：本轮只审计、只离线验证、只设计整改方案；不改正式版、不改宏兼容、不改协议、不放宽回执门控、不扩大外部自动输入、不删除历史证据、不重新引入历史技能隔离、不自动清除真实保护锁。离线测试通过不证明实机效果。

---

## 2. 结论摘要（先看这里）

**一句话：Next 版的保护与持久化骨架大量复用原版且方向正确，主要问题不在“保护过度”，而在“诊断计数口径”与“版本可追溯性”——把正常等待记为问题、把同一次失效按动态文本拆成多条、以及在冻结程序里取不到构建 commit。**

| 判断维度 | 结论 |
| :--- | :--- |
| 是否存在“重复、不必要、过度复杂”的保护 | **不存在大面积重复**。输入保护、速率、失败跟踪、人工代次、新鲜度均直接复用原版 `tek/src` 组件；Next 新增层主要是跨进程观察带来的归因需求 |
| 正常游戏行为是否被当成软件故障 | **部分存在**：观察失效（STALE/INVALID）被记入“问题库 WARNING”，且动态秒数造成重复分类。游戏失败 GAME_FAILURE 已正确记为 INFO |
| 历史未知是否被当成当前故障 | **没有**。历史未确认记录既不占在途槽，也不隔离技能（`unconfirmed_spell_ids()` 仅供诊断展示） |
| 诊断记录是否混同为运行控制状态 | **没有**。IssueCollector 明示为“诊断副本”，归档/写入失败均不触碰意图、输入记录与施法历史 |
| 是否存在额外性能开销 | **有但受控**。热点路径已有缓存、脏检查、限频；残余开销集中在观察失效时的问题 ingest 与轮询内的多次 `exists()/state()/snapshot()` |
| 版本可追溯 | **缺**：诊断包 `构建.commit = 未知（发布程序不含源码仓库）`，无法绑定源码版本 |

风险分布：**已确认缺陷 3 项、可能冗余 3 项、合理架构差异 6 项、正常现象无需修改 4 项、证据不足 2 项**。无一项属于“需要放宽保护”的缺陷。

---

## 3. 发现索引（全部发现）

结论分类取值为任务规定的七类：①原版已有成熟实现可参考；②Next 架构差异所必需；③Next 新增的合理机制；④Next 新增但可能冗余；⑤已确认的软件缺陷；⑥正常运行现象无需修改；⑦证据不足暂不处理。

| 编号 | 标题 | 等级 | 结论分类 | 是否需整改 |
| :--- | :--- | :--- | :--- | :--- |
| OBS-01 | 观察失效被记入问题库且按动态文本拆分成多条 | 中 | ⑤已确认缺陷 | 是（第一阶段） |
| OBS-02 | 观察状态缺少“正常等待／暂时不可用／持续异常／系统故障”分层 | 中 | ④可能冗余 + ①可参考 | 是（第一阶段） |
| OBS-03 | 冻结 EXE 无法取得 commit | 中 | ⑤已确认缺陷 | 是（第一阶段） |
| OBS-04 | WGC 失焦／reload 的短暂 STALE | 低 | ⑥正常现象 | 否 |
| REC-01 | 无起手终态一律 UNATTRIBUTABLE | 低 | ②架构差异必需 | 否（契约要求） |
| REC-02 | 人工代次承担多重语义 | 中 | ④可能冗余 | 观察，暂不改 |
| REC-03 | 跨层观察引入原版没有的归因不确定性 | 低 | ②架构差异必需 | 否 |
| REC-04 | 2163 次 GAME_FAILURE 为公开失败照实记录 | 低 | ⑥正常现象 | 否 |
| PER-01 | 历史账本 / 问题库重复保存与频繁全量序列化 | 低 | ③合理机制（已缓解） | 否（已有界滚动） |
| PER-02 | 高频轮询多次调用 `exists()/state()/snapshot()` | 低 | ④可能冗余 | 是（第一阶段，低侵入） |
| PER-03 | 观察失效时反复 ingest 与重复解析 | 低 | ④可能冗余 | 是（第一阶段） |
| PER-04 | 原版后台发布 / 限频机制未复用 | 低 | ①可参考 | 视情况（第二阶段） |
| ARCH-01 | `workbench.py` 承担过多领域逻辑 | 中 | ②架构差异（历史包袱） | 是（第三阶段） |
| ARCH-02 | 状态所有权分散（观察／意图／回执／持久化） | 中 | ②架构差异必需 | 否（需文档化） |
| EVI-01 | INVALID 底层根因（协议头／显示变换／DPI） | 中 | ⑦证据不足 | 否（需实机原始帧） |
| EVI-02 | 76 条记录是否“实际未起手” | 中 | ⑦证据不足 | 否（需人工核查） |

---

## 4. 专项结论

### 4.1 专项一：观察状态差分

原版 runner（`tek/src/runner.py:73-90`）在 `foreground_before_read.ok` 为 false 时**直接返回 `state="waiting"`／`tekState="Waiting"`，根本不调用 `frame_source.read()`**；并用 `next_interval_seconds()`（`runner.py:139-152`）对非前台／waiting 状态改用 `idle_interval_seconds=0.20` 降频。status_mapper（`tek/runtime/status_mapper.py:73-96`）把 `foreground_not_game` → `WaitingForForeground`、`frame_read_error` → `Waiting`、`stale_frame_freshness` → `Stale` 分开，均是**进程显示状态，不写入问题库**。这是①“原版已有成熟实现可参考”。

Next 的 `Format10Observer.read()`（`format10_observer.py:83-301`）返回 `VALID/OBSERVING/INVALID/SIMULATED/WAITING/STALE/REPLAY`，`FrameFreshness.accept()`（`format10_freshness.py:9-22`）负责新鲜度。离线验证（EVIDENCE 验证 2、3）证明：短暂 STALE 后新序号立即恢复（序列 `WAITING→VALID→STALE→WAITING`），持续无新帧则稳定 STALE。**观察状态机本身正确，没有把等待误判为故障**。

问题出在消费层：`workbench.py:3440-3442` 把任何 `INVALID/STALE` 以 `(status,reason)` 去重后 ingest 为 `observation_invalid` WARNING 问题。两条后果：
1. **正常等待被写入问题库**（OBS-01/02）：原版只显示为状态，Next 记入“问题”，于是 74 条问题里 24 条是 reload／失焦的暂时失效。
2. **动态文本重复分类**（OBS-01，已确认缺陷）：reason 来自 `wgc_matrix_capture.py:16` 的 `f"最近一帧已过期 {age:.3f} 秒"`，每次秒数不同；而 IssueCollector 的合并 key 是 `sha256([category, spellID, reason])`（`issue_collector.py:159`），秒数不同即 key 不同。诊断包里 24 条 OBSERVATION 的 reason 秒数各不相同（1.027 / 1.711 / 1.369 …）。离线验证 5 复现：动态秒数 → 3 类，固定原因 → 1 类。

建议区分五级（与任务要求一致）：**正常运行**（OBSERVING+VALID）、**正常等待**（DISCONNECTED／窗口最小化）、**暂时观察不可用**（STALE／短 INVALID）、**持续观察异常**（连续 N 秒或多会话 INVALID）、**观察系统故障**（解码器异常／采集后端失效且有堆栈）。只对后两级记 WARNING/ERROR，且 reason 归一时剥离动态数值。

### 4.2 专项二：游戏失败与起手确认

原版以游戏内事件为唯一权威：起手身份 `S.Identity(guid)`、运行代次 `generation`、回执序号 `receiptSerial`、请求序号 `requestSerial` 共同锁定一次尝试（`Dispatch.lua:5-67`、`:250-258`、`:527-568`），旧身份写入 `e.seen[guid]="retired"`（`:402`）。失败终态不推进、复用心跳重试，由 Runtime 门禁复核（`Runtime.lua:469` 的 `UNIT_SPELLCAST_SENT` 分支、`:834-844` 状态判断）。

Next 的 `ReceiptMatcher`（`receipt_matcher.py:41-150`）用公开 castGUID 令牌做同等身份匹配：`kind in (3,4,6)` 记录起手 token，`kind in (8,9,10,11)` 核 token 一致才结清成功/失败；不一致或缺失均 `_ambiguous()` 失败关闭。离线验证 10 证明：精确起手 + 同 token 成功 → `SUCCEEDED`；无起手终态 → `AMBIGUOUS / UNSTARTED_TERMINAL_UNATTRIBUTABLE`。这是②“跨层架构所必需”，行为与原版“无精确身份不推进”一致。

对 2163 次 GAME_FAILURE：`classify_event()`（`issue_collector.py:30`）明确记为 `GAME_FAILURE / INFO`，“公开游戏失败；不计成功或系统失败预算”。诊断包中其 occurrence 高是因为**同一个 request 有多条日志、跨 9 类**；`counts()`（`:219-225`）已过滤 INFO 不进界面按钮。判定为⑥“正常现象无需修改”，**不得**为降次数放宽门禁或伪造成功。

### 4.3 专项三：人工操作与回执身份（重点）

原版 `physical_input.py` 用 `PhysicalInputPause` 状态机管理人工持有与 `manual_epoch`（`:143-331`），`begin_manual_hold/end_manual_hold` 递增 epoch，`note_auto_dispatch` 记录自动派发；`engine.py` 在门禁中读 `dispatch_block_reason()`。真实人工按键与程序注入用 `injected` 参数区分。原版在**游戏进程内**消费 `UNIT_SPELLCAST_*`，事件与人工状态在同一时钟域。

Next 的 `input_protection.py` 完整复用 `PhysicalInputPause`、`DispatchRateLimiter`、`DispatchFailureTracker`、`WindowsPhysicalInputMonitor`（`:7-12`、`:31-43`），没有另造一套输入保护——这否定了“重复实现原版保护”的怀疑。差异在归因层：Next 通过 Format 10 公开事件环**跨进程**观测施法（`cast_history.py`、`bridge.py:279-293`），于是多出原版没有的“事件连续性／环缺口／人工代次变化”不确定性。

对 76 条的具体证据：
- **47 条 `UNSTARTED_TERMINAL_UNATTRIBUTABLE`**：`receipt_matcher.py:112-114`，终态无已确认起手 token 且 `unstarted_terminal_allowed` 为真但 `observed_at - issued_at` 超 0.75 秒，或人工代次变化 → 无法安全归因。证据是“时间窗/人工变化”，**不是**“实际未起手”。
- **24 条人工输入代次变化**：`manual_clear != True` → `_ambiguous('MANUAL_INPUT_CHANGED')`（`receipt_matcher.py:49-50`），证据是 `guard.epoch()` 在尝试期间变化。
- 3 条事件序号变化、1 条 EVENT_RING_GAP（`receipt_matcher.py:83-85`）、1 条 TERMINAL_WITHOUT_MATCHED_START（`:137`）。

**原版是否有等价情况**：有等价的“结果未知”，但原版在游戏内同一时钟域可更确定地关联 guid，且没有把它持久化成 76 条可展示历史。Next 因跨层观察产生新的归因不确定性，并把“无法安全归因”留为审计证据——这符合 `UNKNOWN ≠ FALSE` 契约，**不是缺陷**。REC-02（人工代次承担多重语义：既表示物理按住、又表示 TEAP manual_hold、又作归因判据）是可观察的耦合点，但当前行为正确，列为④“可能冗余”，仅建议观察，不改。

### 4.4 专项四：未确认记录与持久化

`PendingJournal`（`maintenance_journal.py`）与 `IssueCollector`（`issue_collector.py`）职责清晰分离：前者是**权威在途/历史输入记录**，后者是**仅诊断副本**。关键设计：
- 在途槽 `active` 与历史 `history` 分离；`defer_unconfirmed()`（`:377-385`）把未知写为 `UNCONFIRMED/REVIEW_RECORDED` 并**释放全局在途槽**（`active=record` 但 `exists()` 只对 `REVIEW_STAGES` 为真，`:128-131`）。
- 历史未知有界滚动：在线只留 `MAX_LIVE_REVIEWS=64`，更早的追加到 `.reviews.jsonl`（`:289-318`），写失败则保留在线、不丢数据。
- 读缓存按 `(mtime,size,ino)` 复用 + 1 秒强制重解析（`:87-101`），本进程写入后 `_remember()` 直接记住（`:51-58`）。
- 问题库 `MAX_ISSUES=1000`、`MAX_SEEN=50000`，满则 `_roll_out_one()` 转存归档让位（`:102-114`）；归档写失败则拒绝新记录，绝不静默丢弃。

离线验证 7/8/9 全部通过：76 条形态的历史未知不隔离技能、容量满后仍收数（滚出 5 条）、损坏账本返回 UNREADABLE 阻断。**没有发现无限增长、容量满后停记、归档丢证据、或持久化失败误放行**。PER-01 判定为③“已缓解的合理机制”。

### 4.5 专项五：问题收集系统重估

`IssueCollector.classify_event()` 已有分类骨架：`INFO`（GAME_FAILURE/CONFIRMED_*）、`WARNING`（RECEIPT_UNKNOWN/OBSERVATION/CONFIGURATION）、`ERROR`（INPUT_SYSTEM/PERSISTENCE/INTERNAL/LIFECYCLE），且普通资格／策略／前台等待直接返回 `None` 不入问题库（`:38-40`）。`counts()` 只统计非 INFO 且未归档，符合“界面问题数 ≠ 全量归档数”。

缺口是**状态维度不足**：缺少 NORMAL／WAITING／HISTORICAL／REVIEW_REQUIRED 的显式标签，导致“观察失效 WARNING”既混入当前问题数，又长期留档。建议引入任务给定的七分类模型，并把“当前活动问题数”与“历史警告数／历史未确认数／累计事件次数／已归档数／当前真实保护锁”六个计数分开显示（详见 [ISSUE_CLASSIFICATION_MATRIX.md](ISSUE_CLASSIFICATION_MATRIX.md)）。

### 4.6 专项六：性能检查

十项已知问题核实结果：

| 项 | 核实 | 结论 |
| :--- | :--- | :--- |
| 1 轮询重复 `exists/state/snapshot` | 一帧内多处调用（`workbench.py:243/343/578/2106/2415/3451` 等），但 `PendingJournal._data()` 有缓存 | ④可能冗余，低侵入优化空间 |
| 2 HUD `repr()` 缓存键 | 已改为 `icon.cacheKey()` 与 signature 比较（`hud.py:44-51`） | 已修复 |
| 3 HUD 重复 deepcopy／只读推荐 | `hud.py` 声明 `runtime_owned` 不重复拷贝；CURRENT_STATUS 记录原 463 微秒已降 | 已修复 |
| 4 法术书目录反复构建 | `ConfigCatalog` 来源 + 会话变化只重载一次（AGENTS 2026-12-09） | 已缓解 |
| 5 IssueCollector 高频全量写 | `_flush()` 每次 ingest 都整份写，但事件去重后频率低 | ④可优化（后台写） |
| 6 PendingJournal 历史增长 | 有界 64 + 独立归档 | 已缓解 |
| 7 Qt 内容未变重复 setText | HUD 有脏检查；workbench 部分 `setText` 仍无条件调用 | ④局部冗余 |
| 8 deque 反复创建 | `setdefault(name, deque(...))` 复用（`performance.py:53`） | 非缺陷 |
| 9 AP 更新间隔基准失真 | `observe_frame()` 只在帧身份变化时更新时间基准（`:64-80`） | 已实现防护 |
| 10 资源任务清理／过期结果 | `assets.py:326-335` 校验 identity/cache 变化，过期结果写 `resource_sync_stale` 不应用 | 已缓解 |

原版参考：`status_publisher.py` 的 `_snapshot_signature()`（`:35`）+ 1 秒 `stable_interval_seconds`（`:70`）后台合并发布，`trace_writer.py` 的 `_make_room_for()`（`:130`）按字节限频轮转，`runner.py` 的 idle_interval 降频。这三项是①“原版成熟实现可参考”，建议优先用于 PER-02/03/04。详见 [PERFORMANCE_REVIEW.md](PERFORMANCE_REVIEW.md)。

### 4.7 专项七：架构差异

两套项目都遵循“观察 → 状态 → 意图 → 门禁 → 输入 → 回执”主线，但所有权不同：原版把施法事件、意图、回执身份都放在**游戏内 TEF Lua + TEK 进程**，Revision／intent／决策缓存集中（`Runtime.intent`、APL revision）；Next 把观察放到 **Format 10 跨进程只读解码**，领域判断大量集中在 `workbench.py`（3545 行，含 poll、派发、回执、持久化、问题、资源）。ARCH-01 判定为“历史包袱，第三阶段拆分”，ARCH-02 为“架构差异所必需，但需文档化状态所有权”。详见 [RECEIPT_LIFECYCLE_REVIEW.md](RECEIPT_LIFECYCLE_REVIEW.md) 与本报告第 5 节。

### 4.8 专项八：版本追溯

`diagnostics_bundle.py:17-26` 的 `_repo_info()` 在**运行时**执行 `git rev-parse HEAD`。源码运行时（离线验证 12）能取到 `e2de645`；但冻结 EXE 不含 `.git`，因此诊断包里 `构建.commit = 未知（发布程序不含源码仓库）`——**无法把诊断包绑定到源码版本**（OBS-03，已确认缺陷）。必须**在构建期把版本信息写入冻结程序**（产品名、版本、commit、构建时间、产物路径、SHA256、协议版本、Schema 版本、捕获后端、游戏 Build），运行时只读。详见 [REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) 第一阶段。

---

## 5. 状态所有权对照（专项七交付）

| 状态 | 原版创建/修改/消费 | Next 创建/修改/消费 | 失效条件 |
| :--- | :--- | :--- | :--- |
| APL 策略 | TEF APL / revision | `strategy_preview` / `plan_model` | 配置代次变化 |
| 观察状态 | TEK runner / status_mapper | `Format10Observer` + `FrameFreshness` / workbench.poll | 会话／序号／超时 |
| 施法事件身份 | TEF Dispatch / `S.Identity(guid)` | `CastHistory` + `ReceiptMatcher` / workbench | 会话切换／环缺口／代次变化 |
| 运行意图 | `Runtime.intent`（唯一） | workbench 本地意图 + 游戏端控制区 | 手动停止／配置编辑／reload |
| 请求与回执身份 | generation+receiptSerial+request | request_id + castGUID + event_baseline | 精确终态／AMBIGUOUS |
| 持久化状态 | TEF SavedVariables（游戏内） | `PendingJournal` + `IssueCollector`（磁盘） | 有界轮转／归档 |
| HUD 推荐 | TEF Recommendation | `hud_recommendation`（只读独立） | 方案封存副本变化 |
| 问题收集 | TEK trace/status（无独立问题库） | `IssueCollector` 诊断副本 | 归档／滚动 |

---

## 6. 后续意见（三阶段整改，详见 REMEDIATION_PLAN.md）

- **第一阶段（低侵入）**：观察失效分类分层 + reason 归一（OBS-01/02）、构建期写入版本信息（OBS-03）、轮询内合并 journal 读取（PER-02/03）。不动任何门控与资格。
- **第二阶段**：问题库/账本职责再分层、后台发布与限频写入（PER-04）、资源任务生命周期收口。
- **第三阶段**：`workbench.py` 领域逻辑拆分（ARCH-01）、状态所有权文档化与测试固化。

**本轮不施工**，等待用户确认整改范围。所有发现均给出文件路径与准确行号、调用链、原版对应实现、差异、结论分类、验证边界，逐项见 [EVIDENCE.md](EVIDENCE.md)。
