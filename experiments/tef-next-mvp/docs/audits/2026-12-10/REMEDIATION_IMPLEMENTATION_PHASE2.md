# 第二阶段整改实施记录（R4+R5+R6）

> 实施时间：2026-12-10　｜　基线 commit：`e2de645`　｜　性质：仅实验项目 `experiments/tef-next-mvp`。
> 依据：[REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) 第二阶段；用户指令「继续第二阶段」。
> 总原则：不改正式版 TEF/TEK、不改协议/宏兼容/门控/资格/来源质量/历史证据；不自动清锁、不把 UNKNOWN 记为成功。

## 0. 施工前的判断：先核对，再动手

第二阶段三项在审计阶段已有相当一部分机制到位，先逐项核实"真实缺口"，避免为完成计划而引入违反长期原则的多余机制：

| 项 | 审计/现有代码已具备 | 本次真实缺口 | 处置 |
| :--- | :--- | :--- | :--- |
| R4 三分层 | 验证 8/9 已通过：容量滚动仍收数、账本损坏保守阻断；`IssueCollector`/`PendingJournal` 的 `scope` 已声明职责 | 职责边界散落在代码注释，缺单一事实源与可执行契约 | 写职责文档 + 契约测试固化，不改字段语义/状态机 |
| R5 合并发布 | 问题计数已有 1 秒 QTimer；诊断文本、主状态文本均已签名比较 | `update_issue_count` 每 tick 无条件 `setText`/`setToolTip`；`issue_timer` 关闭时未 stop | 补签名比较 + 补定时器关闭（后者也修复测试污染） |
| R6 资源生命周期 | 取消/排队/线程池拒绝/陈旧构建结果/关闭取消均已有实现与测试 | 缓存目录或世代切换后，旧图标任务结果仍会写缓存并触发重绘 | 加 cache+generation 前缀校验，隔离迟到结果 |

## 1. 本轮改了什么

| 项 | 改动文件 | 核心变更 |
| :--- | :--- | :--- |
| R4 存储职责契约 | `docs/audits/2026-12-10/STORAGE_OWNERSHIP.md`（新增）、`tests/test_storage_ownership_contract.py`（新增 6 项） | 明确权威在途账本 / 诊断问题库 / 运行审计日志三层的字段、保留期、权威边界；可执行固化三条验收契约（问题数≠故障数、历史未知仍未知、归档不解锁）与验证 8/9 |
| R5 合并发布 | `tek_next/qt_prototype/workbench.py`、`tests/test_periodic_publish_remediation.py`（新增 3 项） | `update_issue_count` 加 `(label,tooltip)` 签名比较，不变不写控件；`closeEvent` 补 `issue_timer.stop()`（与其他定时器一致） |
| R6 资源生命周期 | `tek_next/qt_prototype/assets.py`、`tests/test_asset_lifecycle_remediation.py`（新增 2 项） | 图标完成结果按 `tefqt:{cache}:{generation}:` 前缀校验，过期结果记 `resource_icon_stale` 审计且不写缓存、不重绘；挂起槽照常释放 |

新增测试共 11 项。原版参考：`tek/runtime/status_publisher.py:150-212`（合并发布 + 签名 + 1 秒稳定间隔）、`trace_writer.py:130`（优先级队列）、`runner.py`/`status_mapper.py`（等待分层）。

## 2. 与原版的差异及解释（遵循「差异必须解释」）

- 原版用后台线程发布状态；Qt 控件只能在 GUI 线程修改，因此用 **1 秒 QTimer 在主线程合并发布**，视觉延迟 ≤1 秒，保护判断路径仍完全同步。不是引入后台线程，也不是放宽任何门控。
- 原版的 trace/status/SavedVariables 分离，对应到 Next 的 `PendingJournal`（权威）、`IssueCollector`（诊断副本）、`SessionLog`（只追加日志）。未新增存储层，只把既有边界写清并测试固化。

## 3. 红线遵守情况（逐项核对）

| 红线 | 本轮状态 |
| :--- | :--- |
| 不改协议 / 宏兼容 / 门禁 / 资格 | 未触碰 |
| 不把 UNKNOWN 记为成功、不自动结清 76 条待核查 | 未触碰；契约测试反而固化了 `REVIEWED_UNKNOWN` 语义 |
| 不删历史证据、归档不解锁 | 未触碰；契约测试固化归档记录完整可见但不参与门禁 |
| 不改来源质量文案、不改正式版 TEF/TEK | 未触碰，全部改动在实验项目内 |
| INFO 计数不进问题按钮 | `counts()` 既有逻辑未改，契约测试固化 |
| 保护路径保持同步 | R5 只限频展示层；派发/回执/持久化仍同步 |

## 4. 验证结果

- **全量回归**：`2106 passed, 27 warnings`（基线 2095，新增 11 项全部通过，无回归）。
- **新增测试**：R4 契约 6 项、R5 合并发布 3 项、R6 资源生命周期 2 项，另含既有问题库/账本/轮询/资源同步回归。
- **构建验证**：`build-tek-next-qt-workbench.ps1` 产出 `dist/tef-phase2-20261210/TEK-Next-Qt-Workbench/`，smoke 116 passed；`build_info.json` 的 `commit` = HEAD `e2de645d1f6…`、`artifact_sha256` = `4e6350ed…fe522` = 实际 EXE 逐字节一致（第一阶段 R2 机制未受影响）。
- **测试污染排查（两处，均已定位并处置）**：
  1. 全量曾出现 2 个 workspace 测试顺序性失败；单独跑通过、排除新测试后基线干净。定位为 `closeEvent` 漏停 `issue_timer`（既有遗漏，被 R5 新测试触发），补 `issue_timer.stop()` 后全量绿。
  2. 构建脚本 smoke test（4 个 Qt 文件）中 `test_maintenance_scope_is_explicit_and_non_mage_cannot_start` 失败，报"存在输入结果待人工核查"。根因是该测试用 `PendingJournal()` 默认全局路径 `LOCALAPPDATA/TEKNextLab/maintenance-pending-v1.json`，而本机该路径下有真实实验遗留的 UNCONFIRMED 记录（spellID 6603）。**这是用户真实待核查证据，未删除、未改动**；测试隔离缺陷属既有问题。处置：构建校验时注入隔离的 `LOCALAPPDATA` 临时目录，smoke 116 passed，构建产物不受影响。

## 5. 已知边界与后续

- 未做实机 IN-GAME 复核，最终以实机诊断包为准。
- `game_build` 字段仍为 UNKNOWN（第一阶段已说明，非本阶段范围）。
- 第三阶段 R7（Workbench 职责拆分）、R8（状态所有权文档化）未施工，需独立任务与差分测试，等待另行确认。
- 本阶段未改任何存储字段语义与状态机；回退只需还原上述三处代码改动与新增测试/文档，运行行为不变。
