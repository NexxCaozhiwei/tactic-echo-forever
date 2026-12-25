# TEF Next／TEK Next 产品化施工记录（2026-12-06）

## 范围与保护

- 基线提交：`c4ea87200a4c0ff8fd87fe1b00b4a243dee1ccdd`。
- 仅施工 `experiments/tef-next-mvp`、实验测试和必要依赖；正式 TEF、正式 TEK、TEAP v3、Tk 工作台及 Format 10 线协议未改。
- 没有增加真实输入链、自动派发范围、战斗受限数据提取或新的协议字段。
- 候选部署前备份原 `TEF_Format10_Probe` 目录；原 `TEF_State_Lab`、正式插件与旧工作台未删除、覆盖或停用。

## S1：候选部署与验收准备

- 本机 Forever 由 `_forever_\.flavor.info` 确认为 `wowf`，客户端 Build 为 `71309`。
- 将当前源码的31个 Format 10 插件文件部署至 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`；31个文件逐一计算 SHA-256，部署目录与源码哈希一致。
- 原29文件候选已复制备份至 `dist/tef-next-productization-20261206/backups/TEF_Format10_Probe_before_productization_20261206`。`TEF_State_Lab` 和原版 AddOns 保留。
- 游戏当前未运行；本轮没有执行 `/reload` 或游戏内操作，插件新增采集尚未实机验证。
- 本机部署清单为 `dist/tef-next-productization-20261206/deployment-manifest.json`。

## S2：当前角色公开技能库

- 新增 `format10_lab/SpellbookCatalog.lua`，以 `C_SpellBook` 玩家法术书 API 为来源，使用事件触发扫描，限制条目数并校验返回值公开性、类型和精确 ID；记录技能行、名称、已学、被动、低级等级和未来法术条目类型。
- `spellID` 受限、错误、缺失或未来条目无精确 `spellID` 时不以名称、等级、动作栏或相邻 ID 替代；此类状态保留 `UNKNOWN`／`PARTIAL`。
- 保存至插件自有的 `TEF10SpellbookCharacterDB` 每角色变量。桌面解析器只读取本插件文件，允许角色文件内多个 `TEF10...` 变量共存，不执行 Lua 内容。
- Qt 技能库把法术书、动作栏、宏、物品、光环目录、CDM目录、方案引用分开显示，支持职业过滤、名称与精确 ID 搜索。已明确“未学”与“已学状态未知”，未来／被动／未学条目不能作为可施放技能加入方案。
- Format 10 不传角色名称，桌面明确标记角色身份未提供；职业相符不能证明该快照属于当前角色。
- 离线验证通过；Forever 实际角色法术书 API、法师与圣骑士名单、重载和切换角色待用户实机核对。
- API 对照参考[暴雪 SpellBook API 文档源码](https://github.com/Gethe/wow-ui-source/blob/live/Interface/AddOns/Blizzard_APIDocumentationGenerated/SpellBookDocumentation.lua)和[迁移说明](https://github.com/Gethe/wow-ui-source/blob/live/Interface/AddOns/Blizzard_Deprecated/11_0_0_SpellBookAPITransitionGuide.lua)。这些资料不是 Forever 客户端实机证明。

## S3：CASC 本地资源中心

- 新增 `tek_next/qt_prototype/casc_resources.py`：异步生成精确 FileDataID Listfile、调用本机 CASCConsole、转换 BLP、校验 PNG、用内容 SHA-256 去重、原子写资源索引、显示进度并允许取消；缓存路径按 `product/Build` 区分。
- Qt 工作台已把法术书、动作栏、宏、物品、光环配置与 CDM 的资源映射接入既有图标列表。CDM 以分类、精确 cooldownID 和 spellID 组成身份，不按普通数字 ID 合并。
- 已在本机 `wowf / 1.60.1.71309` 成功验证 CASCConsole 1.0.240 单 FileDataID 提取及转换链；历史200个连续 FileDataID POC 仅证明工具管线可用，不证明职业技能映射正确。
- 新 Qt 候选旁带本地 CASCConsole 1.0.240；发布压缩包 SHA-256 为 `005f18ddb4a90d92cc619262e67b217905144bd997ba5b0269babad29a62c439`，解压的 `CASCConsole.exe` SHA-256 为 `ebe3e3f8c880424c10cba82b9d1527d16128ef2df2cc84c9a8583db25143021e`；候选内执行 `--version` 返回 `1.0.0+351c140b79fce9c510ea4cf88735eec585d2e2ac`。
- 原始游戏图像及资源缓存留在本机，不进入 Git 或打包候选。
- 职业技能完整目录与真实图标的人工语义核对、资源批量同步和断点／取消实机操作待用户完成。

## S4：性能治理

- 新增 `format10_lab/Performance.lua`，显式命令 `/tef10probe perf start|stop|status` 统计公开采集模块耗时、完整帧耗时、变更格数、API／槽位计数、Lua 内存以及按帧耗时估算的单核当量。不会在未启动采样时建立高频性能记录。
- 新增 `tek_next/qt_prototype/performance.py`；桌面每秒采样当前 TEK 进程 CPU 时间和工作集，并以有界样本统计截图、Format 10 解析、观察循环间隔、AP 帧更新、重复心跳、过期帧、Qt 状态更新、技能库刷新及 HUD 绘制耗时。退出时把快照写入工作区 `logs/tek-next-performance-*.json`，界面可查看当前会话。
- `psutil` 加入 Windows 依赖，并被 PyInstaller 正式分析；资源 SavedVariables 扫描改为一次目录遍历的组合后台任务；角色信号已连接后才启动扫描，避免结果竞争。
- 本轮尚无用户的30分钟游戏与桌面联合数据。TEF 测得帧耗时单核当量不是操作系统进程 CPU；TEK 识别率是格式完整率，不是字段语义正确率。实测数据待用户阶段验收后回填[性能基线](PERFORMANCE_BASELINE.md)。

## S5：工作台易用性

- AP 断开后保留历史职业提示并能浏览、编辑和保存已有方案；实时职业与历史职业分开。
- 法术书快照名、职业、文件时间和已学状态分别展示；当前角色名不存在于 Format 10 中，界面明确不猜测。
- 资源刷新只刷新左侧资源列表及图标，不重建完整工作台。图标读取与资源同步继续在后台；新增资源进度、失败和取消提示。
- 修复游戏目录选择过早启动 SavedVariables 扫描导致 Qt 信号订阅尚未就绪的竞争；合并账号／角色数据发现为一个目录遍历。
- PySide6 灰白主题、三栏策略工作台和保存配置保持不变；没有另起一套工作台。

## 测试和构建实证

| 检查 | 实际结果 | 结论范围 |
|---|---:|---|
| `experiments/tef-next-mvp/tests` 全量 | 893通过、2跳过、25条既有 Pillow 弃用警告 | 离线回归 |
| `tests` 仓库根回归 | 10通过 | 正式代码未修改的回归检查 |
| Qt 构建专项 | 49通过 | Qt 工作台离线测试 |
| Lua 5.1 语法 | `format10_lab` 全部 Lua 文件通过 `lupa.lua51` 解析 | 语法，不验证游戏 API |
| 构建 | PyInstaller 6.21.0 `onedir` 成功 | 候选生成 |
| EXE 启动检查 | `--smoke-test` 成功并自动退出 | 不证明 AP 或游戏状态识别 |
| 插件部署完整性 | 31个插件文件 SHA-256 与源码一致 | 文件部署，不是 `/reload` 后实机通过 |

25条 Pillow 弃用警告来自既有 `Image.Image.getdata` 调用，不是本轮性能测试结果。

## 候选产物

- Qt 候选：`dist/tef-next-productization-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。
- Qt EXE SHA-256：`2458d8ab9082ab85be34497accd6a69300f987f354464a4e23d8c7321c5aa517`。
- 候选构建与工具清单：`dist/tef-next-productization-20261206/qt-candidate/candidate-manifest.json`。
- 游戏内插件部署与哈希清单：`dist/tef-next-productization-20261206/deployment-manifest.json`。
- 没有关闭、替换或自动启动任何旧版／正式程序。

## 需要用户完成的阶段测试

1. 在插件列表确认旧 `TEF_State_Lab` 未输出第二个实验 AP 信号源；启用独立 `TEF_Format10_Probe`。不要删除旧插件。为避免多源覆盖，同时确认测试窗口内只有一个 AP 输出源。
2. 登录法师后 `/reload`，检查 `/tef10probe spellbook status` 与 Qt 中职业、名称、ID、已学、被动、未来条目；登录圣骑士后重复并核对真实技能名单及图标。特别确认未学、受限、缺 ID 的字段不被误标。
3. 开启新 Qt 候选并保持派发停止；验证 AP 连接、历史方案断线浏览编辑、职业切换、保存／取消和技能库添加门禁。
4. 在“本地资源”先执行“同步本插件法术书快照”，再执行“同步缺失图标资源”；核对进度、命中、转换、重复、失败和取消，抽样人工比对技能图标语义。
5. 单独运行30分钟只读性能观察：`/tef10probe live`、`/tef10probe perf start`；保持游戏窗未最小化、AP 区域未遮挡，TEK 不覆盖采集区且派发停止；结束时 `/tef10probe perf stop`、`/reload`，关闭 TEK 后回传插件快照及工作区性能 JSON。

窗口模式、分辨率、游戏 UI Scale、Windows DPI、截图后端及焦点／遮挡情况随结果一并反馈。具体步骤已并入[验收计划](TEST_PLAN.md)。
