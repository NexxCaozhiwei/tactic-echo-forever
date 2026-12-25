# TEF 3.0.0 基线

日期为2026-12-25。3.0.0 由 TEF Next／TEK Next 实验主线产品化而来，游戏内插件与桌面程序统一命名为 `Tactic Echo Forever` 与 `Tactic Echo Console`。本版继承[当前状态](../../CURRENT_STATUS.md)与[技术路线汇总](../../TECHNICAL_ROUTES.md)中记录的实验主线实现及未验证边界；旧 2.5.0 行为见[2.5.0 基线](../../../archive/tef-2.5.0/docs/baselines/tef/BASELINE_2.5.0.md)。

## 当前行为

- 游戏内插件位于 `Tactic Echo Forever/`，TOC 为 `Tactic Echo Forever.toc`，版本 3.0.0；Format 10 唯一在线矩阵，AP 信号框支持 `Ctrl+左键` 启停、`Ctrl+右键` 进入运行设置，无 Ctrl 或 Secret 状态点击一律阻断。
- 桌面程序为 `Tactic Echo Console`，源码位于 `tactic_echo_console/`，底层输入与协议模块位于 `tactic_echo_console/tek_io/`，固定产物路径为 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe`。
- 条件能力注册表管理 `PUBLIC` 与 `NATIVE_VISUAL` 来源入口；来源和质量标签原样保留，不伪装成公开精确值。缺失、过期、身份冲突、颜色不稳定与类型错误保持未知或无效。
- 技能资格采用未知放行策略：`in_range`、`usable`、`power_ok` 与目标关系／目标方式未知不作否决；冷却仅明确冷却中阻断，UNKNOWN 放行且保留原始 UNKNOWN；已知 `false`、明确敌友冲突、技能身份与输入保护仍生效。
- 问题库、诊断包与归档仅为只读取证副本，不修改运行意图、权威输入记录或保护锁；未确认回执不再触发全局暂停与同技能隔离，技能组按组从头重来。

## 兼容与验收

- 目标客户端为 Forever／Infinite 1.60.1（Interface 16001）。`/tef10probe` 命令、SavedVariables（`TEF10DB` 等）与桌面数据目录 `TEKNextQtWorkspace` 保持兼容；游戏端已部署到正式目录 `Tactic Echo Forever`，不读取旧版 `TEF_DB`。
- 已执行全量离线回归（`2501 passed, 4 skipped, 27 warnings`，退出码 0）、35 个插件 Lua 文件的 5.1 语法检查与 277 个 Python 文件的编译检查；构建期 186 项 Qt 回归与 EXE 冒烟通过，游戏端部署校验逐文件哈希一致，具体范围见[3.0.0 迁移说明](../../MIGRATION_3.0.0.md)。
- 桌面快捷方式已指向 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe`；实机显示、点击、SendInput、施法回执与性能基线仍需用户在客户端 `/reload` 后单独验收。离线测试、构建和部署哈希不证明实机通过。
