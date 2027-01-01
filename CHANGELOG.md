## 3.0.0（2026-12-25）

- 将 TEF Next／TEK Next 实验主线产品化为正式版本：游戏内插件目录、TOC 与标题统一为 `Tactic Echo Forever`，Windows 桌面程序统一为 `Tactic Echo Console`，版本号递进至 3.0.0。
- 旧正式版 2.5.0 完整快照归档至 `archive/tef-2.5.0/`，实验历史资料（Format 9 插件、部署备份、历史实验脚本与旧说明）归档至 `archive/tef-next-mvp-history/`，仅供后期学习与取证，不参与构建与运行。
- 新程序底层输入与协议模块迁入 `tactic_echo_console/tek_io/`，资源解析迁入 `tactic_echo_console/app_resources.py`，不再依赖归档中的旧 `tek` 包。
- 保留用户既有配置兼容标识：`/tef10probe` 命令、SavedVariables（`TEF10DB` 等）与桌面数据目录 `TEKNextQtWorkspace` 不变；游戏端已部署到正式目录 `Tactic Echo Forever`，旧 2.5.0 完整快照保存在 `archive/tef-2.5.0/Tactic Echo Forever`。
- 固定构建产物路径更新为 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe`；根目录一键构建与源码启动脚本同步更名为 `一键构建Tactic Echo Console.bat`、`启动Tactic Echo Console.bat`、`启动Tactic Echo Console_无控制台.vbs`。
- 已构建独立 EXE 并更新桌面快捷方式，游戏端插件 35 项 TOC 声明逐一哈希一致；离线回归、语法检查与部署边界见[3.0.0 迁移说明](docs/MIGRATION_3.0.0.md)与[3.0.0 基线](docs/baselines/tef/BASELINE_3.0.0.md)。实机显示、点击与 SendInput 验收仍待用户执行。
- 界面调整：删除工作台标题中的「独立草稿」后缀与编辑器同名词，保留草稿保存与未保存提示机制；软件设置-HUD 新增键位字号（6～20 号）与主图标内九方向位置设置，保存在本地 `hud/*` 配置并即时生效；技能与资源库的「动作栏技能」分类同时展示动作栏宏，独立「宏」分类保留，条目仍标注实际来源。
- 增益维护更新：对全部 13 个职业开放；条目支持法术、宏与物品（物品仅限“增益与紧急”方案，只校验公开可用性／资源／冷却）；支持非战斗状态补增益／使用物品，脱战不依赖游戏端自动模式运行意图与门禁，仍保留前台、输入保护、动作身份与频率门禁。物品输入无公开施法回执，接口接受后按游戏结果未知独立留证并等待约 750 毫秒重新评估。
- 新增可选“增益优先于APL”全局调度（顶部复选框，默认关闭）：运行优先级 APL 或列表循环时，若增益维护存在明确可派发候选则先插入一次增益尝试；增益未知不抢占、继续 APL／列表；等 APL／列表在途输入回执结清后再插入；增益重评等待不阻塞 APL／列表；增益硬锁定强制停止整条组合运行；自动模式组合脱战保持活跃以允许脱战补增益。同步修复列表循环新候选启动时引用未定义变量 `expected[0]` 的既有缺陷。
- 新增自动更新与自动部署：源码启动时与远端 GitHub `main` 分支对比并下载快进同步（仅干净工作树执行，分叉或本地未提交改动时跳过且不覆盖本地内容），同步成功后写出重启信标并由启动器干净退出后重新启动 TEC；插件部署以本地项目 `Tactic Echo Forever` 目录为准，与 `<游戏目录>/Interface/AddOns/Tactic Echo Forever` 逐文件比对，不一致时提示并先备份旧目录再原子替换（不访问 GitHub REST API，不受匿名限流影响；冻结 EXE 内置插件目录）。软件设置新增「更新与部署」页，菜单新增「更新与部署」手动入口；冻结 EXE 无源码仓库时自动跳过源码同步。无控制台启动下全部 `git` 子进程与重启拉起均抑制新建控制台窗口；插件写入/校验/备份/完成阶段以进度条实时展示，部署写盘在后台线程执行。
- 2.5.0 及更早版本的完整更新记录见[归档更新日志](archive/tef-2.5.0/CHANGELOG.md)。
