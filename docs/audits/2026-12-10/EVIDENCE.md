# 证据、源码位置与验证结果

> 本文件记录审计的证据链：关键源码位置（文件:行）、调用链、日志依据、12 项离线验证的输入/输出与边界。
> 验证环境：`build/tek-next-qt-venv/Scripts/python.exe`，`_audit_verify.py`（合成事件，未连接真实输入器）。

---

## 1. 审计基线证据

| 项 | 值 | 来源 |
| :--- | :--- | :--- |
| Git HEAD | `e2de645d1f63eb0ff1d8425444a2a446d50aa653` | `git rev-parse HEAD` |
| 工作区 | main，存在此前 UI 改动的未提交文件 | `git status --short --branch` |
| VERSION | 2.5.0（根与 TEF 一致） | `VERSION` / `Tactic Echo Forever/VERSION` |
| 诊断包 | `tek-next-diagnostics-20261210-191836.zip`，1.6M，导出 19:18:36 | 桌面路径 |
| 诊断包 commit | `未知（发布程序不含源码仓库）` | `status.json.构建.commit` |
| 诊断包组件/协议 | `TEK Next Qt 独立实验候选` / `Format 10` | `status.json` |

**边界**：诊断包构建 commit 未知，**不得**认定它来自当前 `e2de645` 对应的 EXE。

---

## 2. 关键源码位置索引

### 原版（相对仓库根）
| 主题 | 文件:行 | 内容 |
| :--- | :--- | :--- |
| 前台不可用直接 Waiting | `tek/src/runner.py:73-90` | 不读帧、返回 waiting |
| 等待降频 | `tek/src/runner.py:139-152` | idle_interval 0.20s |
| 帧读错误 → Waiting | `tek/src/runner.py:102-121` | state=error/tekState=Waiting |
| 状态分层 | `tek/runtime/status_mapper.py:9-24,73-96` | WaitingForForeground/Waiting/Stale/Blocked/ErrorLocked |
| 快照超时降级 | `tek/runtime/status_mapper.py:109-124` | is_snapshot_stale / stale_snapshot |
| 观察帧不重复扫描 | `tek/src/safety_gate.py:82-119` | _observe_non_dispatch_freshness |
| 后台合并发布 | `tek/runtime/status_publisher.py:35-57,150-210` | 稳定签名 + 1 秒 |
| 按字节日志轮转 | `tek/runtime/trace_writer.py:130-145` | _make_room_for |
| 人工代次状态机 | `tek/src/physical_input.py:143-331` | manual_epoch / begin/end_manual_hold |
| 起手身份 | `Tactic Echo Forever/Dispatch.lua:57-67,527-568` | S.Identity(guid)/initiation |
| 身份退休 | `Tactic Echo Forever/Dispatch.lua:402` | e.seen[guid]="retired" |
| 晚到终态 | `Tactic Echo Forever/Dispatch.lua:788-805` | waitReceipt/HasCurrentInitiation |
| UNIT_SPELLCAST_SENT | `Tactic Echo Forever/Runtime.lua:469` | 起手确认分支 |
| 状态判断 | `Tactic Echo Forever/Runtime.lua:834-844` | WAIT/CASTING/WAIT_RECEIPT |

### Next（相对 experiments/tef-next-mvp）
| 主题 | 文件:行 | 内容 |
| :--- | :--- | :--- |
| 帧新鲜度 | `tek_lab/format10_freshness.py:9-22` | accept() → WAITING/VALID/STALE/REPLAY/INVALID |
| 观察解码 | `tek_next/format10_observer.py:83-301` | INVALID reset；施法事件环 :279-293 |
| DISCONNECTED/STALE | `tek_next/bridge.py:186-217` | 无窗口→DISCONNECTED；WgcFrameTimeout→STALE |
| 观察日志签名去重 | `tek_next/bridge.py:235-251` | signature != previous |
| 动态秒数 source | `tek_next/wgc_matrix_capture.py:13-17` | `f"最近一帧已过期 {age:.3f} 秒"` |
| 观察问题 ingest | `tek_next/qt_prototype/workbench.py:3440-3442` | INVALID/STALE → observation_invalid |
| 问题分类 | `tek_next/issue_collector.py:18-40` | classify_event |
| 问题合并 key | `tek_next/issue_collector.py:159` | sha256(category,spellID,reason) |
| counts 口径 | `tek_next/issue_collector.py:219-225` | 非 INFO 未归档 |
| 滚动/归档 | `tek_next/issue_collector.py:102-125,151-163` | 转存让位，仍收数 |
| 回执身份/归因 | `tek_next/receipt_matcher.py:41-150` | 起手 token、终态匹配、AMBIGUOUS |
| UNSTARTED 判据 | `tek_next/receipt_matcher.py:112-114` | 无起手 + 超 0.75s → 无法归因 |
| 环缺口判据 | `tek_next/receipt_matcher.py:83-85` | EVENT_RING_GAP |
| 施法历史 | `tek_next/cast_history.py:60-170` | 会话/职业切换、环去重 |
| 输入保护复用 | `tek_next/input_protection.py:7-12,31-43` | 复用原版组件 |
| 凭据复核 | `tek_next/input_protection.py:159-175` | preflight/recheck |
| 权威账本 | `tek_next/maintenance_journal.py` | 分阶段、有界、归档、缓存 |
| 未知不隔离 | `tek_next/maintenance_journal.py:373-375` | unconfirmed_spell_ids 仅诊断 |
| 诊断包 commit | `tek_next/qt_prototype/diagnostics_bundle.py:17-26` | 运行时 git rev-parse |
| HUD 脏检查 | `tek_next/qt_prototype/hud.py:36-51,112-144` | signature/cacheKey 比较 |
| 性能 deque | `tek_next/qt_prototype/performance.py:53,64-80` | setdefault 复用；心跳不刷基准 |
| 资源过期结果 | `tek_next/qt_prototype/assets.py:326-335` | identity/cache 校验 |

---

## 3. 调用链

1. **观察失效 → 问题**：`bridge.run_format10`（截图/解码） → `events.put(result)` → `workbench._poll_once:3438` 取事件 → `:3440` ingest → `IssueCollector._ingest:134` → `classify_event:38` → `:159` 生成 key → `:185` 写盘。
2. **输入尝试 → 回执**：`workbench` 派发（:2811 起） → `ReceiptMatcher.begin` → `observe`（施法事件） → 精确匹配 SUCCEEDED/FAILED 或 `_ambiguous` → `journal.resolve/defer_unconfirmed`。
3. **版本追溯**：构建 EXE（未注入版本） → 运行时 `diagnostics_bundle.runtime_diagnostic_snapshot` → `_repo_info()`（无 .git）→ `commit=未知` → 写入 `status.json`。

---

## 4. 日志依据（诊断包）

- `issues.json`：74 条；OBSERVATION 24 条 reason 秒数分别 1.027/1.711/1.369/1.025/0.685/0.345…（证明动态文本）。
- `status.json`：构建 commit 未知；观察字段质量 4 项全 0；会话/帧序号 null；76 条未确认输入（47+24+3+1+1）。
- `logs/logs/tef-lab-20261210-191722-5bd35666.jsonl`：11:17:22 observe_start → 11:17:23 VALID（55 条公开帧）→ 11:18:28 STALE → 11:18:29 INVALID（既有诊断报告的时序）。
- 未发现 error/exception/traceback 崩溃堆栈（既有诊断报告结论，本轮复核一致）。

---

## 5. 十二项离线验证结果（`_audit_verify.py`，exit=0）

| # | 验证项 | 输入 | 输出 | 结论 |
| :-- | :--- | :--- | :--- | :--- |
| 1 | 游戏失焦/等待分类 | `map_process_state` 三种 reason | `WaitingForForeground` / `Waiting` / `Stale` | 原版正确区分等待与过期 |
| 2 | 短暂观察异常后恢复 | 会话100 序号1→2→2(超时)→3 | `WAITING→VALID→STALE→WAITING` | 恢复后立即VALID，无误判 |
| 3 | 持续观察异常识别 | 同序号持续无新帧 | 连续 5 次 `STALE` | 持续失效稳定识别为等待，不误报系统故障 |
| 4 | 普通失败 vs 系统故障 | 5 类事件 | GAME_FAILURE=INFO、回执未知=WARNING、输入异常=ERROR、资格/前台等待=None | 分类正确，等待不入库 |
| 5 | 重复问题合并 | 动态秒数3条 vs 固定原因3条 | 3 类 vs 1 类 | **确认动态文本拆条缺陷（OBS-01）** |
| 6 | 活动 vs 历史区分 | `counts()` + `capacity()` | counts=1；容量 1000/50000 上限可见 | 口径分离成立 |
| 7 | 76条保留且不隔离 | seal→calling→outcome→defer_unconfirmed | 未确认1、技能集{2495}仅诊断、state=CLEAR、exists=False | 不占在途槽、不隔离、仍保留证据 |
| 8 | 容量上限与长期增长 | 1005 条不同原因 | 在线 1000、rolled_out=5、仍收数 | 无“满后停记”缺陷 |
| 9 | 持久化读写故障 | 损坏 issues.json / journal.json | 读取错误提示、账本 UNREADABLE | 失败阻断，不放行 |
| 10 | 双系统差分 | 无起手终态 / 精确起手成功 | AMBIGUOUS vs SUCCEEDED | Next 与原版保护强度一致 |
| 11 | HUD/观察重复计算防护 | 源码静态检查 | HUD signature 脏检查、cacheKey、观察日志签名去重均为真 | 已充分脏更新 |
| 12 | 版本追溯准确性 | 源码运行时 `_repo_info()` | 源码可取 e2de645；诊断包为未知 | **确认冻结 EXE 追溯缺陷（OBS-03）** |

---

## 6. 验证边界与禁止项复核

- 全部为离线合成事件与源码静态分析，**未运行真实输入器、未连接游戏、未做实机截图**；测试通过不证明游戏效果。
- EVI-01：INVALID 底层原因（协议头/显示变换/DPI）未确认，需实机原始帧；不虚构日志。
- EVI-02：76 条是否“实际未起手”未知，仅证明无法安全归因。
- 本轮未改源码、未删断言、未放宽门控、未清锁、未推送远端；`_audit_verify.py` 为临时验证脚本，验证完成后删除。
