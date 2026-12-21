# TEF Next／TEK Next 上线方案（草稿，决策待确认）

> 性质：上线准备方案草稿。本文只做审计归纳与交付物设计，**不修改 VERSION、构建信息、运行代码，不重新构建，不生成发布包，不替换老版本，不提交推送**。
>
> 编制日期：2026-12-21　｜　依据：`VERSION=2.5.0`、功能等价矩阵（审计基准 `3f93f4e`，2026-12-10）、当前状态清单、正式版交付脚本 `Tactic Echo Forever/scripts/deliver.py`。
>
> 三个决策项（版本号、发布包形态、文档落地与提交）由用户后续拍板，本文各项均给出推荐基线与备选，未拍板前不落地。

## 1. 上线结论

实验版在桌面工具链层面已接近可交付，但实机验收与高级生命周期存在硬缺口，不具备"一刀切替换老版本作为唯一主力"的条件。建议按影子运行 → 只读试用 → 受控派发 → 完整替换分级推进。上线准备（版本号、基线、发布包、入口文档）可以先做，与实机验收并行，不构成提前替换。

关键约束（继承 `AGENTS.md`）：旧 TEF/TEK 保持独立稳定版和回退路径，不得删除、覆盖或停用；更新实验版只关闭实验版进程；实验候选与正式程序的工作区和产物隔离。

## 2. 现状审计

| 项 | 现状 | 上线影响 |
| :--- | :--- | :--- |
| 版本号 | Next 构建读取仓库根 `VERSION=2.5.0`，与正式 TEF 同号 | 需独立版本号，否则产物与正式版无法区分 |
| product 名 | `build_info.json` 写"TEK Next Qt 独立实验候选" | 正式上线需改正式产品名 |
| game_build | 固定 `未知（构建信息未注入…）` | 满意度项，非阻塞；实机绑定后回填 |
| 发布形态 | onedir 目录 `dist/tef-qt/TEK-Next-Qt-Workbench/`（EXE + `_internal` + `build_info.json` + `tools/CASCConsole`），约 288 MiB | 与正式插件 ZIP 是两套体系，需独立发布规范 |
| 入口 | 根 `一键构建TEK_QT工作台.bat`、`启动TEK-Next-Qt工作台.bat`，`dist/tef-qt` 固定路径 | 基础已具备，桌面快捷方式可长期有效 |
| 工作区 | `%LOCALAPPDATA%/TEKNextQtWorkspace`，与 `TacticEchoForever`/`TacticEcho` 隔离 | 不自动迁移，需手动导入并人工核对 |
| 功能等价 | 42 项：L4=20、L3=9、L1/L2=8、L5=0 | L5 缺口是升格为主力的主要障碍 |
| 实机证据 | 历史单点派发成功（如 2026-12-07 20163 精确令牌匹配），均属旧候选 | 当前构建无连续/多职业/长时间验收 |
| 性能基线 | 最新记录仅 0.817 秒、800×800、识别率为 null | 30 分钟联合性能未采集 |

## 3. 三个待确认决策

| 编号 | 决策项 | 推荐基线 | 备选 | 当前状态 |
| :--- | :--- | :--- | :--- | :--- |
| D1 | 独立版本号 | `2.5.0-next.1` | `1.0.0-next.1`／沿用 `2.5.0`（不推荐） | 待用户拍板 |
| D2 | 发布包形态 | onedir 目录 ZIP + SHA256 回执 + 清单 | 固定目录不打包／两者都产出 | 待用户拍板 |
| D3 | 文档落地与提交 | 写入实验 `docs`，随上线工作提交同步 | 仅写不提交／只出方案不改文件 | 待用户拍板 |

本文按推荐基线设计，但不执行 D1～D3 对应的写文件动作。

## 4. 版本号方案（依赖 D1）

- 若采用 `2.5.0-next.1`：Next 需脱离仓库根 `VERSION`，使用独立版本源（建议 `experiments/tef-next-mvp/VERSION_NEXT`，单行纯 ASCII），构建脚本 `build-tek-next-qt-workbench.ps1` 的 `--version-file` 指向它；仓库根 `VERSION` 不动，正式版不受影响。
- `write_build_info.py` 需支持正式 `product` 名（新增 `--product` 已支持，构建脚本显式传入即可，无需改脚本逻辑）。
- 版本变更同步范围（Next 侧）：`VERSION_NEXT`、Next 基线文档、Next CHANGELOG 条目、构建信息产物。`Tactic Echo Forever` 侧的 `VERSION`/`Config`/`TOC`/`Bootstrap`/`CHANGELOG`/基线不因 Next 上线而改动。

## 5. 发布包方案（依赖 D2）

发布包以 onedir 产物为单位，不使用正式插件的单文件 225 文件 ZIP 模板（形态不同）。推荐结构：

```
dist/tef-qt-release/
├── <版本>/                              # 例如 2.5.0-next.1，待 D1 确认
│   ├── TEK-Next-Qt-Workbench.zip         # 单根目录 ZIP，根为 TEK-Next-Qt-Workbench/
│   ├── TEKNEXT-<版本>-delivery.json      # SHA256 回执 + 清单
│   └── SHA256SUMS.txt                    # ZIP 与回执的校验值
```

回执字段设计（参照正式版 delivery.json，启用边界一律如实标注 `in_game_verified:false`）：

| 字段 | 内容 |
| :--- | :--- |
| `version` / `product` | Next 版本与正式产品名 |
| `commit` / `build_time_utc` | 构建期注入，与 `build_info.json` 一致 |
| `artifact` | EXE 路径与 SHA256，与 `build_info.json` 一致 |
| `capture_backend` | `wgc` |
| `bundle` | ZIP 内文件数、每个文件 SHA256、单根目录断言 |
| `workspace` | 默认工作区路径、隔离说明、导入入口清单 |
| `parity` | 功能等价统计快照（L4/L3/L1L2/L5 数量、审计基准 commit） |
| `acceptance` | 已完成/待完成的实机项，逐项 `in_game_verified` |
| `rollback` | 回退说明：老 TEF/TEK 保持原样，固定目录可覆盖重建 |

发布脚本（拟新增，依赖 D2 落地）：`experiments/tef-next-mvp/scripts/package_release.py`，职责为单根打包 + 逐文件 SHA256 + 回执生成 + 单根目录断言，不部署、不替换任何程序。

## 6. 基线文档方案

在 `docs/baselines/` 下为 Next 建立独立基线序列（与正式版 `docs/baselines/tef/` 分开，避免混淆），首份对应推荐基线 `BASELINE_NEXT_2.5.0-next.1.md`，内容含：版本、提交、产物 SHA256、功能等价快照、已验证/未验证边界、实机验收清单、回退路径。仅在 D1 确认后创建。

## 7. CHANGELOG 方案

在实验侧 CHANGELOG（拟新增 `experiments/tef-next-mvp/CHANGELOG.md`，与仓库根 CHANGELOG 分离）新增上线条目：版本号、日期、本次纳入的能力、明确未迁移/未实机项、与正式版的关系说明。仓库根 `CHANGELOG.md` 的 2.5.0 条目不动。

## 8. 入口方案

现有入口已满足长期有效要求，无需新建：

- 固定产物路径 `dist/tef-qt`（每次构建覆盖同一目录，桌面快捷方式不失效）。
- 根 `一键构建TEK_QT工作台.bat`：隔离临时目录，避免污染真实工作账本。
- 根 `启动TEK-Next-Qt工作台.bat`：源码直启；发布后另有 EXE 目录入口。
- 上线文档补一节"入口与快捷方式说明"，说明有三个入口及其适用对象，明确**不修改正式版快捷方式**。

## 9. 分级上线准入清单

| 级别 | 状态 | 准入条件 | 当前是否满足 |
| :--- | :--- | :--- | :--- |
| L0 影子运行 | 可开始 | 只观察不派发；AP 稳定、图标、HUD、多分辨率/DPI 正常 | 基本满足，DPI/多屏待核 |
| L1 只读试用 | 待办 | HUD + 配置/方案编辑保存；法术书、图标、配置导入人工核对通过 | 未满足 |
| L2 受控派发 | 未满足 | 单技能人工开启、前台短时、连续成功无遗留核查锁、30 分钟只读性能达标 | 未满足 |
| L3 完整替换 | 未满足 | 多职业多场景连续派发、高级生命周期差异逐项确认、版本与发布包齐全、回退演练通过、用户明确授权停用老版本 | 未满足 |

## 10. 不替换老版本的保障

- 不改正式 `VERSION`/`TOC`/`Config`/`Bootstrap`，不动 `dist/tef`、`dist/standalone-build`、`dist/tek`。
- 不修改任何正式版快捷方式或桌面图标。
- 发布会回执、基线、CHANGELOG、打包脚本全部落在 `experiments/tef-next-mvp` 与 `dist/tef-qt-release`，与正式产物隔离。
- 上线准备阶段不关闭任何进程；当前实验版 Qt 进程（PID 25432）不在本方案操作范围内。

## 11. 落地顺序（D1～D3 确认后）

1. 确认 D1 版本号 → 新建 `VERSION_NEXT`，构建脚本 `--version-file` 改指向它，product 名改正式名（此时才重新构建）。
2. 确认 D2 形态 → 实现 `package_release.py`，在冒烟通过后产出 ZIP + 回执 + SHA256SUMS。
3. 确认 D3 → 创建基线文档、实验 CHANGELOG 条目、入口说明。
4. 全量回归 + 构建 + 打包 + 校验回执 SHA256。
5. 提交同步（仅当 D3 选择提交）。
6. 按第 9 节分级准入推进实机验收，L3 之前不替换老版本。

## 12. 本轮边界声明

本文为草稿方案，未修改任何版本源、构建信息、运行代码、正式产物或快捷方式；未构建、未打包、未提交、未推送；未关闭或替换任何进程。所有写文件动作待 D1～D3 确认后执行。
