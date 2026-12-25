# 实验项目文档审计与分层清理记录

日期：2026-12-10

## 一、审计范围与方法

- 范围：`experiments/tef-next-mvp` 下全部 94 份 `.md`。其中 `dist/` 打包目录内的 numpy 等第三方 LICENSE 属于构建产物，不是项目文档，不纳入清理。
- 方法：静态扫描标题、状态声明行、日期、相互引用关系与文档相似度，交叉核对 `docs/archive/README.md` 的归档契约与项目 `AGENTS.md` 的"历史证据不得丢失"约束。
- 用户确认的清理力度：**分层清理归档**；临时探针**仅删文档**（探针代码保留）。

## 二、核心发现

1. 文档形成密集交叉引用网：多数文档被引用 2–9 次（`CURRENT_STATUS.md` 49 次、`TECHNICAL_ROUTES.md` 19 次、`TEST_PLAN.md` 17 次）。物理删除被引用的历史文档会造成大量断链，因此不采用批量删除。
2. 已有归档机制但长期只归档 1 份：`docs/archive/` 下原先仅有 `2026-12-02/REMAINING_WORK_2026-12-02.md`。
3. 相似度检测未发现内容重复的文档对（最高相似度 0.32，为同系列不同主题），无需去重。
4. 真正符合"旧／过期／临时"的可清理项分为三类，见下节。
5. `AP_PROTOCOL_SPEC.md` 标题写"格式 9 规范"，但正文含"格式 10 候选评估"章节且被 6 处引用为协议主文档，**属于当前有效文档，未加历史标注**。
6. 两份孤儿文档（零引用）实为当前有效文档：`EXPERIMENT_AUDIT_2026-12-10.md`、`QT_UI_WORKBUDDY_REDESIGN_2026-12-10.md`，已纳入技术路线汇总索引。

## 三、清理动作（已执行）

### 1. 临时探针文档：删除

- 删除 `docs/ARCANE_STACK_PROBE_TEMP_2026-12-10.md`。该文档标题自带"验证后删除"，所记录的验证方法与结论已并入 `docs/CURRENT_STATUS.md` 的"2026-12-10 通用光环层数候选"章节，证据不丢失。
- 按用户决定，探针代码 `tek_next/qt_prototype/arcane_stack_probe.py`、`workbench.py` 三处引用与对应测试**保留**，本次不做代码清理、不重新构建。

### 2. 过时入口文档：归档并加历史声明

- `docs/CURRENT_STATUS_STAGE41_2026-12-05.md` 移入 `docs/archive/2026-12-05/`。该文档形成时自称"唯一当前状态入口"，实际早已被 `CURRENT_STATUS.md` 取代，留在顶层易误导。
- 归档文档顶部加历史声明，链接回当前状态、技术路线与剩余工作；正文按原样保留。
- 修复 `docs/CURRENT_STATUS.md` 中 2 处指向该文档的链接为归档路径。
- 在 `docs/archive/README.md` 增加归档索引条目。

### 3. Format 9 历史文档：原地保留并加顶部标注

以下 10 份描述 Format 9 阶段实现／证据的文档，正文原样保留，仅在标题下加统一历史标注（指向当前状态、协议规范与技术路线汇总）：

- `STATE_MODEL.md`、`AP_PROTOCOL_REVIEW.md`、`CONFIGURED_OBSERVATION_2026-12-04.md`、`NEXT_EXPERIMENT_BASELINE_2026-12-04.md`
- `FIELD_TEST_REPORT.md`、`SECRET_VISUAL_CAPABILITIES.md`、`CAST_SIGNAL_PIPELINE.md`、`TARGET_HEALTH_PIPELINE.md`、`VERIFIED_AURA_PIPELINE.md`、`VERIFIED_SKILL_PIPELINE.md`

另有 5 份历史文档此前已有自我标注或纠偏说明，本次不重复添加：`LAB_FORMAT.md`、`ARCHITECTURE_P0_P1.md`、`FORMAT10_LAYOUT_PROPOSAL.md`、`TEK_NEXT_APL_PATH.md`、`NATIVE_COLOR_SIGNAL.md`。

### 4. 索引补链

- `docs/TECHNICAL_ROUTES.md` 末尾补 2026-12-10 三组条目：通用光环层数与类型探测、实验文档审计与分层清理。将 `EXPERIMENT_AUDIT_2026-12-10.md`、`QT_UI_WORKBUDDY_REDESIGN_2026-12-10.md`、本文档纳入索引，消除孤儿文档。

## 四、未清理项及理由

- 所有被 2 次以上引用的阶段施工／审计／复核文档（如 `TEFN_POST_CONSTRUCTION_AUDIT.md`、`WORKSPACE_P2_P6_2026-12-03.md`、`CDM原生染色与APL复核_2026-12-07.md` 等）：作为历史证据链保留，删除会造成断链且违反"历史证据不得丢失"约束。
- `dist/` 内第三方 LICENSE：构建产物，非项目文档。
- 当前有效入口与规范类文档（`CURRENT_STATUS.md`、`TECHNICAL_ROUTES.md`、`TEFN_REMAINING_WORK.md`、`AP_PROTOCOL_SPEC.md`、`CONDITION_CAPABILITY_REGISTRY.md`、`SPELL_ELIGIBILITY_MATRIX.md` 等）：不动。

## 五、验证

- 全库链接完整性检查：所有 `.md` 相对链接目标存在（含归档新路径）。
- 本次为纯文档改动，未触碰 Lua／Python 源码（探针代码按用户决定保留），回归测试应按既有结论有效；如需可在下次构建时统一复核。
