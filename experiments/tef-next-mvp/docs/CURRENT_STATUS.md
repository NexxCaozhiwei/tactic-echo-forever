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
- 资产文件、工具、测试数据位于本机 `dist/tef-next-productization-20261206` 候选区；游戏端插件候选单独放置，不覆盖正式插件目录。原有程序和实验插件保留。

## 实际测试结果

| 检查 | 结果 | 证据边界 |
|---|---|---|
| 实验项目全量回归 | 893通过、2跳过；25条既有 Pillow 弃用警告 | 使用 Qt 项目虚拟环境；离线自动化，不代表实机 |
| 仓库根回归 | 10通过 | 原正式项目回归检查 |
| Qt 构建专项 | 49通过 | Qt 工作台离线测试 |
| Lua 5.1 语法检查 | `format10_lab` 全部 Lua 文件通过 `lupa.lua51` 解析 | 仅解析语法 |
| Qt 候选构建及启动检查 | PyInstaller 6.21.0 `onedir` 构建成功；`--smoke-test` 成功；最新候选默认 1180×760、最大宽度 1280 逻辑像素 | 不证明 AP 或资源在游戏内工作 |
| 插件候选文件部署 | 31个文件与源码 SHA-256 一致；旧29文件目录已备份 | 文件核对，不代表游戏重载后通过 |
| CASCConsole 本机提取 | `wowf / 1.60.1.71309` 单 FileDataID 链路曾在本机成功 | 证明提取和转换链可行，不证明技能图标语义 |
| 法师／圣骑士完整目录及图标核对 | 待用户实机 | 必须逐项按游戏职业技能身份人工对照 |
| 30分钟 TEF／TEK 性能 | 待用户实机 | 本轮无实机性能结果 |

## 当前部署与旧版保护

- 游戏路径按本机 `.flavor.info` 和执行文件核验；候选部署位置及源哈希在本机 `dist/tef-next-productization-20261206/deployment-manifest.json`。
- 最新 Qt 实验 TEK 候选：`dist/tef-next-ui-width-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `F95C551DB84A4DEC5714C1FDB770924CE4763F4C999FC623AAC04315C768BD4D`；默认窗口 1180×760，最大宽度 1280 逻辑像素。已通过 `--smoke-test`，当前实验候选进程已启动；屏幕布局仍待用户实测。此前产品化候选及历史产物均保留。
- 最新 Format 10 插件源码候选单独位于 `dist/tef-next-ui-width-20261206/addon-candidate/TEF_Format10_Probe`，未复制到游戏目录，也未进行 `/reload`；所以七页设置工作台尚未在游戏里验收。此前产品化阶段部署过的文件是较早候选，不代表本轮新设置界面已经部署。
- 当前游戏加载的插件应仅包含独立 Format 10 候选路径；不删除 `TEF_State_Lab`、正式插件或旧版 AddOns。测试前须确认没有两个实验 AP 信号源同时输出。
- Qt 候选与正式 TEK 分开构建及存放；未自动关闭或替换任何正式程序。

## 用户阶段验收

需要用户在 Forever 客户端实际完成法师／圣骑士法术书与名称核对、未学及被动状态、图标语义、AP断线方案编辑恢复、资源同步／取消和30分钟性能采集。完整步骤见[验收计划](TEST_PLAN.md)。仅在这些结果返回后，才能更新实机结论。
