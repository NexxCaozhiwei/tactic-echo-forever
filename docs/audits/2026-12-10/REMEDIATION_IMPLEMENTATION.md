# 第一阶段整改实施记录（R1+R2+R3）

> 实施时间：2026-12-10　｜　基线 commit：`e2de645`　｜　性质：仅实验项目 `experiments/tef-next-mvp`，未改正式版 TEF/TEK、未改协议/宏兼容/门控。
> 依据：[REMEDIATION_PLAN.md](REMEDIATION_PLAN.md) 第一阶段；用户确认范围「全部 R1+R2+R3」，B 类 76 条待核查输入「保持原样」。

---

## 1. 本轮改了什么

| 项 | 对应缺陷 | 改动文件 | 核心变更 |
| :--- | :--- | :--- | :--- |
| R1 观察失效归一与分层 | OBS-01 / OBS-02 | `tek_next/issue_collector.py`、`tek_next/qt_prototype/workbench.py` | 新增四层状态分类（NORMAL/WAITING→不入库、TRANSIENT→不入库、PERSISTENT→WARNING、FAULT→ERROR）；reason 归一剥离动态秒数（`过期 1.027 秒`→`过期 <N> 秒`）；连续失效超过 10 秒才升级为问题 |
| R2 构建期版本信息 | OBS-03 | `tek_next/build_info.py`（新增）、`tek_next/write_build_info.py`（新增）、`tek_next/qt_prototype/diagnostics_bundle.py`、`build-tek-next-qt-workbench.ps1` | 打包后把 commit/版本/构建时间/产物路径/SHA256/协议/Schema/采集后端写入 EXE 同目录 `build_info.json`；运行时只读，缺失回落 UNKNOWN 不报错 |
| R3 轮询合并读与脏更新 | PER-02 / PER-03 | `tek_next/qt_prototype/workbench.py` | `_poll_once` 一帧只读一次 `maintenance_journal.exists()` 并全帧复用；状态文本加签名比较，内容不变不重复 setText/setToolTip |

新增测试：`tests/test_observation_issue_remediation.py`（7）、`tests/test_build_info_remediation.py`（5）、`tests/test_poll_merge_read_remediation.py`（3）。

---

## 2. 红线遵守情况（逐项核对）

| 红线 | 本轮状态 |
| :--- | :--- |
| 不放宽 ReceiptMatcher 时间窗/身份判据 | 未触碰，无改动 |
| 不把 UNKNOWN 记为成功 | 未触碰 |
| 不自动结清 76 条待核查 | 未触碰，B 类按用户决定保持原样 |
| 不删历史证据 / 不改来源质量文案 | 未触碰；OBS-01 仅归一 reason，不删除旧条目 |
| 不改协议 / 门禁 / 资格 | 未触碰 |
| 不改正式版 TEF/TEK | 未触碰，全部改动在实验项目内 |
| 正常等待不再记为故障 | R1 达成：STALE/INVALID 短时失效与 DISCONNECTED/WAITING 均不入库 |

R1 的持续阈值 `OBS_PERSISTENT_SECONDS=10.0`，恢复有效帧即清零计时；带堆栈的底层异常才判 FAULT。这遵循「正常游戏行为不是软件故障、历史未知不是当前故障」。

---

## 3. 验证结果

- **全量回归**：`2095 passed, 27 warnings`（基线 2076，新增 19 项通过，无回归）。
- **构建验证**：`build-tek-next-qt-workbench.ps1` 成功产出 `dist/tef-remediation-20261210/TEK-Next-Qt-Workbench/`，启动检查 116 passed。
- **OBS-03 闭环**（冻结 EXE 导出绑定）：
  - `build_info.json` 的 `commit` = `e2de645d1f63eb0ff1d8425444a2a446d50aa653` = 当前 HEAD；
  - `artifact_sha256` = `100f19ca…e29b7` = 实际 EXE 的 SHA256（逐字节一致）；
  - `version=2.5.0`、`protocol=Format 10`、`schema=diagnostics-bundle-v1`、`capture_backend=wgc` 齐全。
- R1 离线回放：不同秒数归一为 1 条；STALE→恢复不产生问题；持续超阈值才记 1 条；FAULT 记 ERROR。
- R3：传入本帧副本后 `exists()` 零重复调用；相同状态文本不重复 setText。

---

## 4. 已知边界与后续

- `game_build` 字段仍为 UNKNOWN：诊断包不读取游戏客户端 Build，需实机补充时另行处理（非本阶段范围）。
- R1 的 10 秒阈值为经验值，实机若出现「持续失效但很快恢复」被记为问题，可调高阈值；不影响保护。
- 第二阶段 R4（问题库/账本三分层）、R5（后台限频发布）、R6（资源任务生命周期）及第三阶段 R7/R8 未施工，等待另行确认。
- 本次仅离线验证 + 构建验证；**未做实机 IN-GAME 复核**，最终以实机诊断包为准。
