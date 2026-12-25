# TEK Next K0～K1 审计与施工记录

基线日期：2026-12-03；HEAD：`3eb74a8e9371e7fede4b55df73870264d09b5689`。审计时工作区已有大量未提交的实验改动，HEAD 不代表完整工作区。范围仅为 `experiments/tef-next-mvp`，未改正式插件、正式桌面程序及 TEAP v3。

## 源码核对与迁移对照

| 功能 | 原版实际依据 | 新工作台现状及下一步 |
|---|---|---|
| 工作台、方案选择 | `Tactic Echo Forever/StudioWorkbench.lua` 的 `SaveStudio`、`StudioActiveRows`；`SequenceEditor.lua`、`CustomAPLEditor.lua` 分别维护固定序列与 APL 草稿 | 三栏和分标签已实现；真实方案读取、切换、编辑和保存未实现，K3 迁移 |
| 容量 | `SequenceEditor.lua`、`CustomAPLEditor.lua` 为父列表 16；`SkillGroups.lua` 的 `MaxSteps=36` | 待 K3 按当前源码实现；设计稿旧的 8 步不是当前限制 |
| 条件、触发和配额 | `CustomAPLEditor.lua` 的 `strategyKinds`、`strategyTriggerControls`；`APL/Custom.lua` 条件校验和求值 | 界面仅列出待迁移说明；`cdmBuff`、`cdmCooldown` 待迁移，`cdmStacks` 为已移除条件，不能视为支持 |
| 宏、物品、精确身份 | `StudioTools.lua`、实验 `TEF_State_Lab/ActionCatalog.lua` 和 `tek_lab/batch_catalog.py` | 本轮没有新目录或类型转换；K2 核对公开目录，K3 保留类型、未知身份及宏代表技能边界 |
| 运行和输入 | `tek/README.md` 与 `tek/app`；正式执行有前台、输入、新鲜度等门禁 | 独立保留；新界面没有输入接口，观察按钮停用，K2 仅接公开观察 |
| AP 信号 | 实验 `TEF_State_Lab/ColorSignal.lua`、`tek_lab/protocol.py`、`tek_lab/layout.py`、`tek_lab/state_store.py` | 当前源码为 Format 9，32×35 格、每格3×3物理像素；K1 未接收，界面显示未连接和协议未确认 |
| 数据质量 | `tek_lab/state_store.py` 区分 PUBLIC、SIMULATED、NATIVE_VISUAL 和 UNKNOWN；心跳过期失效 | K2 必须新增只消费 PUBLIC 的适配层；不可把原生染色结果当公开策略输入 |
| TEFN 职业光环/CDM 配置 | `TEF_State_Lab/Observation/ObservationManager.lua` 与 `docs/WORKSPACE_P2_P6_2026-12-03.md` | 已保存的配置尚未接入 Format 9 实际信号，不能宣称已监控 |
| HUD、日志、资源 | `tek_lab/main.py`、`diagnostics.py`、`asset_manifest.py` | 原实验保留；新工作台诊断折叠壳已实现，真实诊断与 HUD 后续施工；资源页不新增 |
| 方案迁移与离线验证 | `Tactic Echo Forever/APL/Custom.lua`、`SkillGroups.lua` 与对应测试 | 未实现；K3 只用安全格式解析并保留未知字段，K4 对照旧语义，不执行导入代码 |

## K1 已实现与局限

独立 Tk 窗口提供灰白主题、可调整的三栏、三个编辑标签、空技能表、详情区域、默认折叠诊断和顶部保存入口。角色、实际方案和 AP 均显示未知或未接入；无模拟技能和绿色假连接。工作区名称支持保存、取消、原子替换和保留未知字段；损坏或未知版本文件拒绝覆盖。该文件仅属于实验，**不是原版方案格式，也不保存策略**。方案树、技能添加和观察等控件尚未接入。未实现工作区布局持久化、详情收起、滚动详情和 DPI 多档验收，因此 K1 为部分完成，不能宣称全部验收。

环境未安装 PySide6，K1 沿用现有桌面实验使用的 Tk；Qt 打包与许可未验证。启动 `启动TEKNext工作台.cmd` 需要本机 Python 和 Tk；没有构建或替换 EXE。

实际窗口截图：[K1 截图](TEK_NEXT_K1_SCREENSHOT.png)。截图为未连接、空配置状态，不能证明游戏连接。界面自动测试仅覆盖窗口创建、诊断开合及草稿保存取消、损坏文件保护；分辨率、缩放和手工键盘交互仍待验收。

## K2 施工计划

1. 审核 Format 9 接收、校验、会话、帧有效性和字段质量，建立只读 PUBLIC 字段投影；隔离 `NATIVE_VISUAL`、`SIMULATED` 和 UNKNOWN，不能用于策略或输入。
2. 将截图与解码放到独立工作线程，队列有界；实现启停、异常退出和界面线程交付。
3. 明确区分断开、等待新心跳、有效、过期、遮挡、重载和错误；协议身份须由有效帧确认，不从程序启动推断。
4. 对公开动作身份、宏和物品分别显示来源与质量；缺失或冲突保持未知，不能将同数字不同类型合并。
5. 覆盖离线模拟、截断、错误校验、重载与过期，再进行客户端和窗口模式实机核对；不得据离线结果宣称实机通过。

## 本轮验证

- 实验测试：`python -m pytest -q experiments/tef-next-mvp/tests`，181 项通过、25 条警告；其中新增工作台测试 4 项通过。
- 正式插件及实验插件共 90 个 Lua 文件通过 Lua 5.1 语法检查；`git diff --check` 通过，Git 提示既有文件换行符转换。
- 检查受版本控制的 209 个 Markdown 文件，以代码块外长英文句子作机械筛查，未发现疑似英文自然语言段落；该筛查不替代逐篇人工审阅。
- 截图为本机创建窗口后的实际画面，仅证明窗口可显示；未进行游戏连接、多分辨率或 DPI 测试。
- 正式项目基线契约与 Lua 模拟回归通过；正式 Python 回归 262 项及 23 个子测试通过，另有 249 项和 2 项 unittest 通过。测试中的故障与输入提示为测试输出，不能作为游戏输入实测结论。
