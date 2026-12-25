# 3.0.0 迁移说明

日期为2026-12-25。本轮把原 `experiments/tef-next-mvp` 实验主线产品化为 3.0.0 正式代码，并把旧 2.5.0 正式版与实验历史资料完整归档。用户明确选择：旧版完整快照归档、实验主线升根且历史入档、产品名与文件名更改但兼容标识保留；随后用户要求构建与部署，已按同一 naming 完成 EXE 构建、桌面快捷方式更新与游戏端插件部署，由用户进行实机测试。

## 目录映射

| 原位置 | 3.0.0 位置 | 说明 |
| --- | --- | --- |
| `experiments/tef-next-mvp/format10_lab/` | `Tactic Echo Forever/` | 游戏内插件主线，TOC 更名为 `Tactic Echo Forever.toc` |
| `experiments/tef-next-mvp/tek_next/` | `tactic_echo_console/` | Tactic Echo Console 桌面程序源码 |
| `experiments/tef-next-mvp/tek_lab/` | `tek_lab/` | Format 10 协议、调色板、布局与资源清单底层模块 |
| `experiments/tef-next-mvp/tests/` | `tests/` | 回归测试 |
| `experiments/tef-next-mvp/docs/` | `docs/` | 技术文档、审计与当前状态 |
| `experiments/tef-next-mvp/scripts/` | `scripts/` | 构建、启动与部署校验脚本 |
| `experiments/tef-next-mvp/assets/` | `assets/` | 默认图标与设计稿，另从旧 `tek/assets` 复制托盘图标 |
| `experiments/tef-next-mvp/build-tek-next-qt-workbench.ps1` | `scripts/build-tactic-echo-console.ps1` | 单文件构建脚本 |
| `experiments/tef-next-mvp/run-qt-source.ps1` | `scripts/run-tactic-echo-console-source.ps1` | 源码启动脚本 |
| 根目录旧 `Tactic Echo Forever/`、`tek/`、`docs/`、`scripts/`、`tests/` 等 | `archive/tef-2.5.0/` | 2.5.0 完整快照，含旧 README、CHANGELOG、VERSION、AGENTS 与根级脚本 |
| `experiments/tef-next-mvp/TEF_State_Lab/`、`dist/` 及历史实验脚本 | `archive/tef-next-mvp-history/` | Format 9 历史插件、部署备份与旧实验说明 |

## 命名与兼容标识

- 插件目录、TOC 文件名与 `## Title` 改为 `Tactic Echo Forever`，`## Version` 与 `VERSION` 改为 `3.0.0`，`## Notes` 同步更新。
- 桌面程序产品名、窗口标题、EXE 与固定产物目录改为 `Tactic Echo Console`；固定路径为 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe`。
- 根目录一键构建与源码启动脚本更名为 `一键构建Tactic Echo Console.bat`、`启动Tactic Echo Console.bat`、`启动Tactic Echo Console_无控制台.vbs`。
- 为保护用户既有配置，以下兼容标识保持不变：`/tef10probe` 命令、SavedVariables（`TEF10DB`、`TEF10CharacterDB`、`TEF10ControlsCharacterDB`、`TEF10SpellbookCharacterDB`）、桌面数据目录 `TEKNextQtWorkspace`；不读取旧版 `TEF_DB`。
- 游戏端插件按用户要求部署到正式名称 `Tactic Echo Forever`（原 2.5.0 目录先备份后替换为 3.0.0），不再使用实验目录名 `TEF_Format10_Probe`。
- `scripts/verify_format10_deployment.py` 两端均校验 `Tactic Echo Forever.toc`，默认游戏端目录为 `D:\Games\World of Warcraft\_forever_\Interface\AddOns`。

## 依赖闭合处理

- 新程序直接依赖旧 `tek/src` 的输入规划、物理输入保护、前台检测、SendInput 与失败跟踪等模块。为避免正式代码依赖归档目录，将 `tek/src` 全部 24 个 Python 模块迁入 `tactic_echo_console/tek_io/`，并同步替换内部导入。
- 托盘与资源路径解析从旧 `tek.app.app_paths` 独立为 `tactic_echo_console/app_resources.py`，源码运行与 PyInstaller 冻结两种布局与原实现一致。
- 归档中的 `archive/tef-2.5.0/tek` 保持完整不动，仅作后期学习参考。

## 版本同步与验证

- 已同步 `VERSION`、`Tactic Echo Forever/VERSION`、插件 TOC、`CHANGELOG.md`、根 `README.md`、`AGENTS.md` 与[3.0.0 基线](baselines/tef/BASELINE_3.0.0.md)。
- 差分测试原先读取仓库根的旧正式版插件 Lua 文件，已改为读取 `archive/tef-2.5.0/Tactic Echo Forever/`，保持原版对照语义不变。
- 源码修改后已执行全量离线回归与 Lua 5.1 语法检查：隔离临时目录后 `pytest -q tests` 结果为 `2501 passed, 4 skipped, 27 warnings`（退出码 0），插件 35 个 Lua 文件的 5.1 语法检查与主线和测试共 277 个 Python 文件的编译检查全部通过；具体边界见[3.0.0 基线](baselines/tef/BASELINE_3.0.0.md)。
- 历史文档中的产物名、相对路径与 SHA-256 保留原始记录语义，不回写为 3.0.0 新路径；确需按新布局定位时以本文件的目录映射表为准。

## 构建与部署结果

- 构建：`scripts/build-tactic-echo-console.ps1` 通过 186 项 Qt 回归、PyInstaller 打包与 `--smoke-test`；产物 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe`（42,608,773 字节，含后续键位与库分类调整），SHA-256 `52fc1908df890d883d14a4de449f0e1e2cdeb72c9b5b771e375a72134827963a`，同目录 `build_info.json` 记录版本 `3.0.0`、commit `9fc8fa35a29c4408958d9878df5fe79bc6c15add` 与一致的产物哈希。旧 `dist/tef-qt` 产物保留作回退。
- 快捷方式：桌面新建 `Tactic Echo Console.lnk` 指向新 EXE；原 `TEK-Next-Qt-Workbench.exe - 快捷方式.lnk` 同步重定向到新 EXE，避免误启动旧实验候选。
- 游戏端插件：旧 2.5.0 目录（54 文件）先备份至 `dist/deployment-backups/Tactic Echo Forever/3.0.0-migration-before-20261225-151132`（以 `archive/tef-2.5.0/Tactic Echo Forever` 完整快照补全，共 150 文件），随后清空目标目录并部署 3.0.0 的 38 个文件；`scripts/verify_format10_deployment.py` 校验 TOC 声明 35 项，缺失与不一致均为「无」，退出码 0。
- 构建与部署后全量回归 `pytest -q tests`：`2501 passed, 4 skipped, 27 warnings`；后续键位与库分类调整后为 `2515 passed, 4 skipped, 27 warnings`（退出码 0）。

## 实机验收边界

- 客户端游戏进程当前未运行，未执行 `/reload`；离线回归、语法检查、构建冒烟与部署哈希均不代表实机显示、点击、SendInput 或施法成功验收，需用户启动客户端 `/reload` 后逐项测试。
