# 第三阶段整改实施记录（R7+R8）

> 实施时间：2026-12-10　｜　构建时 HEAD：`3f93f4e`（用户同期提交的 UI commit，本阶段改动在其之上）　｜　性质：仅实验项目 `experiments/tef-next-mvp`，未改正式版 TEF/TEK、协议、门控、资格。
> 依据：[REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) 第三阶段；用户指令「开始第三阶段，R7 和 R8 一起做」。

## 0. 顺序与安全网

按"R8 先落地、再 R7"执行：先用状态所有权事实源与契约把八状态域的权威边界固定下来，再做领域逻辑搬迁，确保重构期间有可判定的所有权约束兜底。这与 ARCH-01「逐段迁移、行为零差异、分段可回退」的要求一致。

## 1. R8：状态所有权单一事实源（无运行影响）

| 交付 | 内容 |
| :--- | :--- |
| `docs/audits/2026-12-10/STATE_OWNERSHIP.md`（新增） | 基于 REPORT 第 5 节，固化八状态域（APL 策略/观察状态/施法身份/运行意图/请求回执身份/持久化/HUD 推荐/问题收集）的唯一写入权威、只读消费方、失效条件与禁止项；定义"新增/修改状态先更新本表与契约测试，再改代码"的流程 |
| `tests/test_state_ownership_contract.py`（新增 4 项） | 契约1 派发门禁只读账本、不写账本、问题数不进门禁；契约2 游戏门禁只读公开控制区、不改写本地意图；契约3 HUD 推荐只读快照不回写；契约4 问题库快照 scope 声明无控制权 |
| `experiments/tef-next-mvp/AGENTS.md` | 「产品化长期约束」新增状态所有权指针 |

## 2. R7：workbench 领域逻辑第一段拆分（行为零差异）

### 拆了什么、为什么先拆这段

workbench（3591 行）此前已导入大量独立服务（receipt_matcher / cast_history / dispatch_records / input_protection 等），架构拆分已相当深入。本次选取**仍留在 workbench 内的两段纯判断逻辑**作为第一段：

- `_dispatch_start_readiness`（派发就绪判定，~47 行）
- `_dispatch_game_gate`（游戏门禁判定，~16 行）

选取理由：输入是只读状态、输出是 `(bool, reason)` / `str`，无 I/O、无 Qt、无副作用，最容易做到行为等价与差分验证，且不触碰任何门控/资格/保护语义。

### 怎么拆

| 交付 | 内容 |
| :--- | :--- |
| `tek_next/dispatch_readiness.py`（新增） | 不可变 `ReadinessContext` 数据类 + 两个纯函数 `dispatch_start_readiness(ctx)` / `dispatch_game_gate(control,fields)`。判断顺序与文案**逐字保留**，不做任何逻辑改写 |
| `workbench.py` | 两个方法改为薄委托：采集只读快照后调用服务；`journal_exists` 传参语义（本帧副本 vs 自行读取）与 `latest_fields` 只读提取完全保持 |
| `tests/test_dispatch_readiness_differential.py`（新增 3 项） | **差分测试**：把迁移前原始逻辑逐字保留为 golden 参考，用 20+ 合成场景（含全部阻断分支、增益/APL/列表循环各路径、门禁全分支）对比服务输出，逐字一致；并验证 workbench 薄委托与直接调用服务结果相同 |

### 行为等价证据

- 差分测试对派发就绪的每个分支（维护启动/派发已启动/保护锁/账本待核查/工作区错误/脏/未保存/空选择/职业不符/增益四分支/APL 六分支/列表循环/无效页面）逐一对比 golden 与服务的 `(bool, reason)`，全部相等。
- 游戏门禁 14 组控制状态逐字对比文案，全部相等。
- 派发相关既有回归（test_qt_workspace / test_dispatch_failure_boundaries / test_maintenance_dispatch）160 passed。

## 3. 与原版差异及解释（遵循「差异必须解释」）

- 原版 Runtime/Dispatch/Engine 是进程内的服务分层；Next 的实验约束是"行为零差异、分段可回退"，因此本次只搬**纯判断**到独立模块，UI 编排仍留在 workbench，不一次性大重构 3591 行文件。这是对"新增机制必须证明必要性"的遵循：只抽能独立测试且能差分验证的部分。
- 数据类 `ReadinessContext` 只是只读输入快照，不是新的权威状态源；运行意图仍以游戏端控制区为唯一权威（见 STATE_OWNERSHIP 第 4 域）。

## 4. 红线遵守情况

| 红线 | 本轮状态 |
| :--- | :--- |
| 不改门控/资格/保护语义 | 未改：判断顺序与文案逐字保留，差分证明等价 |
| 不改协议/宏兼容/正式版 TEF-TEK | 未触碰 |
| 不把 UNKNOWN 记成功、不动 76 条历史、不改来源质量 | 未触碰 |
| 运行意图单一权威 | 契约2 固化：门禁只读公开控制区，不写本地意图 |

## 5. 验证结果

- **全量回归**：`2113 passed, 27 warnings`（基线 2106 + 新增 7，零回归）。
- **差分测试**：20+ 就绪场景 + 14 门禁场景逐字等价；workbench 委托一致。
- **构建验证**：`build-tek-next-qt-workbench.ps1` 产出 `dist/tef-phase3-20261210/`，smoke 116 passed；`build_info.json` 的 `commit` = HEAD `3f93f4ee2ef…`、`artifact_sha256` = `89da6711…ea4ce` = 实际 EXE 逐字节一致。

## 6. 已知边界与后续

- 本次仅拆"派发就绪 + 游戏门禁"这一段；workbench 其余领域逻辑（tick_maintenance / tick_priority / 重试链等）仍留在类内，需在后续分段按同样差分方法迁移，每次独立验收。
- 未做实机 IN-GAME 复核，最终以实机诊断包为准。
- 构建 smoke 需隔离 `LOCALAPPDATA`（本机真实账本有实验遗留 UNCONFIRMED 记录，不改不删）；见第二阶段记录。
- 回退：撤销本阶段三处改动（服务模块、薄委托、文档/测试）即可，运行行为不变。
