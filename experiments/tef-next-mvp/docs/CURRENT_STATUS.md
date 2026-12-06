# TEF Next／TEK Next 当前状态

更新时间：2026-12-06

本文件是实验项目唯一的当前状态入口。Stage41 状态已归档至 [Stage41 历史交接](CURRENT_STATUS_STAGE41_2026-12-05.md)。本轮产品化实现尚待用户进行职业技能、图标语义和30分钟性能实机验收；没有把离线或构建结果写成实机通过。

## 基线与范围

- 开发基线：`c4ea87200a4c0ff8fd87fe1b00b4a243dee1ccdd`。
- 工作区仅施工 `experiments/tef-next-mvp`；正式 TEF、正式 TEK、TEAP v3 和 Format 10 线协议未改。
- 不新增真实输入路径，不扩展派发能力，不删除或替换旧版、历史实验插件、Tk 工作台或已验证基线。
- 技术路线统一汇总于[实验技术路线汇总](TECHNICAL_ROUTES.md)，阶段施工细节见[产品化施工记录](PRODUCTIZATION_S1_S5_2026-12-06.md)。

## 当前交付候选

- TEF：`format10_lab/SpellbookCatalog.lua` 从当前角色公开法术书扫描精确 ID、名称、技能行、已学、被动、低级等级及精确身份可确认的未来条目；按 `SPELLS_CHANGED`、世界进入等事件刷新，不逐帧扫法术书。角色快照使用 `TEF10SpellbookCharacterDB`。
- TEK：PySide6 左侧技能库增加法术书来源、职业筛选、名称／ID 搜索、来源区分与可加入门禁；断开 AP 时仍可编辑已保存方案。Format 10 不含角色名称，界面明确显示“角色身份未提供”；公开职业匹配不冒充角色身份匹配。
- 资源：新增异步 CASCConsole 调用、BLP 转换、内容摘要去重、按 `wowf/Build` 缓存、资源进度和取消；光环及 CDM 身份保留来源与分类，不将相同数字 ID 合并。
- 性能：游戏侧显式性能采样；桌面侧采集、解析、帧质量、心跳、Qt 更新、HUD 绘制、CPU 和工作集统计，退出时写独立 JSON。
- 游戏内设置：Format 10 `ObservationPanel.lua` 提供总览、基础观察、光环、CDM、运行控制入口、资源索引和诊断七页；公开字段与 `UNKNOWN` 分开展示，现有光环／CDM 草稿和显式保存流程保留。命令映射和日志证据见[设置与日志复核](FORMAT10_UI_LOG_REVIEW_2026-12-06.md)。
- Qt 窗口：默认 1180×760，最大宽度 1280 逻辑像素，并按当前屏幕可用区域收缩；相关代码在 `tek_next/qt_prototype/workbench.py`。
- 资产文件、工具和测试数据保留在本机 `dist/tef-next-productization-20261206` 候选区；最新游戏端插件部署及备份位置见下文。原有程序、正式插件和实验插件基线保留。

## 实际测试结果

| 检查 | 结果 | 证据边界 |
|---|---|---|
| 实验项目全量回归 | 893通过、2跳过；25条既有 Pillow 弃用警告 | 使用 Qt 项目虚拟环境；离线自动化，不代表实机 |
| 仓库根回归 | 10通过 | 原正式项目回归检查 |
| Qt 构建专项 | 49通过 | Qt 工作台离线测试 |
| Lua 5.1 语法检查 | `format10_lab` 全部 Lua 文件通过 `lupa.lua51` 解析 | 仅解析语法 |
| Qt 候选构建及启动检查 | PyInstaller 6.21.0 `onedir` 构建成功；`--smoke-test` 成功；最新候选默认 1180×760、最大宽度 1280 逻辑像素 | 不证明 AP 或资源在游戏内工作 |
| Format 10 插件部署 | 31个文件与候选逐文件 SHA-256 一致；旧版目录已备份至游戏 `Interface` 下且位于 `AddOns` 之外 | 客户端进程运行中完成文件部署；尚未 `/reload` |
| CASCConsole 本机提取 | `wowf / 1.60.1.71309` 单 FileDataID 链路曾在本机成功 | 证明提取和转换链可行，不证明技能图标语义 |
| 法师／圣骑士完整目录及图标核对 | 待用户实机 | 必须逐项按游戏职业技能身份人工对照 |
| 30分钟 TEF／TEK 性能 | 待用户实机 | 本轮无实机性能结果 |

## 当前部署与旧版保护

- 实际运行客户端已由进程路径及 `.flavor.info` 核实为 `C:\Program Files (x86)\World of Warcraft\_forever_`，产品 `wowf`、Build `1.60.1.71309`。
- 最新 Qt 实验 TEK 候选：`dist/tef-next-ui-width-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `F95C551DB84A4DEC5714C1FDB770924CE4763F4C999FC623AAC04315C768BD4D`；默认窗口 1180×760，最大宽度 1280 逻辑像素。已通过 `--smoke-test`，当前实验候选进程已启动；屏幕布局仍待用户实测。此前产品化候选及历史产物均保留。
- 最新 Format 10 插件已部署到 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`，31个文件与候选逐文件哈希一致。原目录备份在 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\TEF_Format10_Probe.backup-20261206-104007`，位于 `AddOns` 之外。部署时游戏仍在运行，尚未 `/reload`，因此游戏内新菜单尚未生效或验收。
- 本机角色插件清单显示至少一个角色配置启用了旧 `TEF_State_Lab`，另一个配置已停用；当前登录角色无法从进程信息确定。重载前须在当前角色确认旧信号源已停用、仅启用一个实验 AP 来源。未改动任何角色插件启用配置。
- 不删除 `TEF_State_Lab`、正式插件或旧版 AddOns；Qt 候选与正式 TEK 分开构建及存放，未操作正式程序。

## 用户阶段验收

重载前先核对当前角色只启用一个实验 AP 信号源，再执行 `/reload` 和 `/tef10probe settings`；实际页面、配置保存和状态变化仍待用户实测。后续还需完成法师／圣骑士法术书与名称核对、未学及被动状态、图标语义、AP断线方案编辑恢复、资源同步／取消和30分钟性能采集。完整步骤见[验收计划](TEST_PLAN.md)。仅在这些结果返回后，才能更新实机结论。
