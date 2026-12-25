## 3.0.0（2026-12-25）

- 将 TEF Next／TEK Next 实验主线产品化为正式版本：游戏内插件目录、TOC 与标题统一为 `Tactic Echo Forever`，Windows 桌面程序统一为 `Tactic Echo Console`，版本号递进至 3.0.0。
- 旧正式版 2.5.0 完整快照归档至 `archive/tef-2.5.0/`，实验历史资料（Format 9 插件、部署备份、历史实验脚本与旧说明）归档至 `archive/tef-next-mvp-history/`，仅供后期学习与取证，不参与构建与运行。
- 新程序底层输入与协议模块迁入 `tactic_echo_console/tek_io/`，资源解析迁入 `tactic_echo_console/app_resources.py`，不再依赖归档中的旧 `tek` 包。
- 保留用户既有配置兼容标识：`/tef10probe` 命令、SavedVariables（`TEF10DB` 等）与桌面数据目录 `TEKNextQtWorkspace` 不变；游戏端已部署到正式目录 `Tactic Echo Forever`，旧 2.5.0 备份于 `dist/deployment-backups/Tactic Echo Forever/3.0.0-migration-before-20261225-151132`。
- 固定构建产物路径更新为 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe`；根目录一键构建与源码启动脚本同步更名为 `一键构建Tactic Echo Console.bat`、`启动Tactic Echo Console.bat`、`启动Tactic Echo Console_无控制台.vbs`。
- 已构建独立 EXE 并更新桌面快捷方式，游戏端插件 35 项 TOC 声明逐一哈希一致；离线回归、语法检查与部署边界见[3.0.0 迁移说明](docs/MIGRATION_3.0.0.md)与[3.0.0 基线](docs/baselines/tef/BASELINE_3.0.0.md)。实机显示、点击与 SendInput 验收仍待用户执行。
- 界面调整：删除工作台标题中的「独立草稿」后缀与编辑器同名词，保留草稿保存与未保存提示机制；软件设置-HUD 新增键位字号（6～20 号）与主图标内九方向位置设置，保存在本地 `hud/*` 配置并即时生效；技能与资源库的「动作栏技能」分类同时展示动作栏宏，独立「宏」分类保留，条目仍标注实际来源。
- 2.5.0 及更早版本的完整更新记录见[归档更新日志](archive/tef-2.5.0/CHANGELOG.md)。
