# Tactic Echo Forever 3.0.0

![版本](https://img.shields.io/badge/版本-3.0.0-64d8cb?style=flat-square)

Tactic Echo Forever 是面向 Forever／Infinite 客户端（1.60.1，Interface 16001）的游戏内插件与桌面控制台组合。游戏内插件负责 Format 10 公开状态观察、策略条件与运行控制；Windows 桌面程序 **Tactic Echo Console** 负责窗口捕获、AP 信号解码、技能策略求值、输入保护与派发。

3.0.0 由原 TEF Next／TEK Next 实验主线产品化而来；原 2.5.0 正式版完整快照归档在 `archive/tef-2.5.0/`，实验历史资料归档在 `archive/tef-next-mvp-history/`，均仅供后期学习与取证，不参与构建与运行。

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `Tactic Echo Forever/` | 3.0.0 游戏内插件（TOC `Tactic Echo Forever.toc`，版本 3.0.0） |
| `tactic_echo_console/` | Tactic Echo Console 桌面程序源码与打包规格 |
| `tactic_echo_console/tek_io/` | 随主线迁入的底层输入保护、前台检测与 SendInput 模块 |
| `tek_lab/` | Format 10 线协议、调色板、布局与资源清单底层模块 |
| `assets/` | 默认技能图标、托盘图标与设计稿 |
| `tests/`、`docs/`、`scripts/` | 回归测试、技术文档与构建／部署校验脚本 |
| `archive/tef-2.5.0/` | 旧正式版 2.5.0 完整快照 |
| `archive/tef-next-mvp-history/` | Format 9 历史插件、部署备份与历史实验脚本 |

## 游戏内使用

将 `Tactic Echo Forever/` 目录复制到客户端 `Interface/AddOns/` 后执行：

```text
/reload
/tef10probe live
/tef10probe settings
/tef10probe runtime
```

`/tef10probe` 命令、SavedVariables（`TEF10DB`、`TEF10CharacterDB`、`TEF10ControlsCharacterDB`、`TEF10SpellbookCharacterDB`）保持兼容，不读取旧版 `TEF_DB`。AP 信号框支持 `Ctrl+左键` 启停、`Ctrl+右键` 进入运行设置；无 Ctrl 或 Secret 状态时点击一律阻断。

## 桌面程序

- 日常源码启动：`启动Tactic Echo Console.bat`（带控制台）或 `启动Tactic Echo Console_无控制台.vbs`（无黑框），调用 `scripts/run-tactic-echo-console-source.ps1`，改代码后下次启动即生效。
- 独立 EXE 构建：`一键构建Tactic Echo Console.bat`，调用 `scripts/build-tactic-echo-console.ps1`，固定产物为 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe`，同目录附 `build_info.json` 与可选 `tools/CASCConsole`。
- 桌面数据目录沿用 `TEKNextQtWorkspace`，保留原工作区配置与审计记录；增益账本目录已兼容迁移为 `TacticEchoLab`，旧 `TEKNextLab` 目录保留供取证与回退，Windows 命名互斥体保持不变。
- 自动更新与自动部署：源码启动时与远端 GitHub `main` 分支对比并快进同步（仅干净工作树，绝不覆盖本地改动），有更新时由启动器在干净退出后重新启动 TEC；插件以本地项目 `Tactic Echo Forever` 目录为准与 `<游戏目录>/Interface/AddOns/Tactic Echo Forever` 逐文件比对，不一致时提示并先备份再原子替换（备份最多保留 5 份，位于 `TEKNextQtWorkspace/deploy-backups`，不影响 `WTF/SavedVariables`；不访问 GitHub REST API，不受匿名限流影响，冻结 EXE 内置插件目录）。写入／校验／备份／完成阶段显示进度条。可在「软件设置 → 更新与部署」页开关或手动触发，也可通过「更新与部署」菜单检查；冻结 EXE 不含源码仓库时自动跳过源码同步。无控制台启动下 `git` 子进程不弹出命令行窗口。

3.0.0 已构建独立 EXE（SHA-256 `f9e85120cc36e948c9c5924d6d360a712700a5e45a9b8bfef50e5521068004dc`，对应提交 `d1a82e2`），桌面 `Tactic Echo Console.lnk` 指向新产物，原 `TEK-Next-Qt-Workbench.exe - 快捷方式.lnk` 也已重定向到新 EXE；游戏端 `D:\Games\World of Warcraft\_forever_\Interface\AddOns\Tactic Echo Forever` 已由旧 2.5.0 更新为 3.0.0，旧版 2.5.0 完整快照（150 文件，含部署前游戏端 54 文件）保存在 `archive/tef-2.5.0/Tactic Echo Forever`。实机显示、点击与 SendInput 仍待用户测试。软件设置-HUD 支持键位字号 6～20 号与主图标内九方向位置；技能与资源库「动作栏技能」分类同时显示宏，独立「宏」分类保留。已完成的显示层去实验化整改与后续待办见 [3.0.0 去实验化整改与未尽事项](docs/3.0.0_去实验化整改与未尽事项.md)。

## 开发检查

```text
"build/tek-next-qt-venv/Scripts/python.exe" -m pytest -q tests
"build/tek-next-qt-venv/Scripts/python.exe" -c "from pathlib import Path; from lupa.lua51 import LuaRuntime; [LuaRuntime(unpack_returned_tuples=True).execute('assert(loadstring(...))', p.read_text(encoding='utf-8')) for p in Path('Tactic Echo Forever').rglob('*.lua')]"
py scripts/verify_format10_deployment.py
```

- `scripts/verify_format10_deployment.py` 默认校验源码 `Tactic Echo Forever` 与游戏端 `D:\Games\World of Warcraft\_forever_\Interface\AddOns\Tactic Echo Forever` 的 TOC 与逐文件哈希一致性。
- `PUBLIC`、`NATIVE_VISUAL` 是来源／质量标识，`UNKNOWN` 不等于 `FALSE`；离线回归、构建与部署哈希不代表实机显示、SendInput 或施法成功。

## 关键文档

- [3.0.0 迁移说明](docs/MIGRATION_3.0.0.md)
- [3.0.0 基线](docs/baselines/tef/BASELINE_3.0.0.md)
- [当前状态](docs/CURRENT_STATUS.md)
- [技术路线汇总](docs/TECHNICAL_ROUTES.md)
- [条件能力注册表](docs/CONDITION_CAPABILITY_REGISTRY.md)
- [项目约束](AGENTS.md)
- [更新日志](CHANGELOG.md)
