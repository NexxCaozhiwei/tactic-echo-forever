# TEFN 能力矩阵

以当前代码为准；“实机通过”仅指历史记录中明确的有限场景，不推及本次新增工作台、全部职业或场景。标记说明：**实现**＝代码存在；**离线**＝相关自动测试通过；**实机**＝历史指定场景获用户确认或记录；**有限**＝有边界或缺少覆盖；**未实现**＝当前源码未提供。能力项中的问题按[审计问题目录](TEFN_POST_CONSTRUCTION_AUDIT.md)分级和说明。

| 能力及正式 Studio 对照 | 当前实验实现与数据类别 | 状态与证据 | 缺口／优先级 |
| :--- | :--- | :--- | :--- |
| 职业、等级、战斗、移动、存活 | 游戏公开接口；未知保持未知 | 实现、离线、历史有限实机；[Core.lua](../TEF_State_Lab/Core.lua) 第146行 | 多职业、异常及重载待验，P2 |
| 目标关系、类别、距离、可见敌人数 | 公开接口与有界探针；人数是可见姓名板上下界 | 实现、离线、用户有限实机确认；[环境路线](TECHNICAL_ROUTES.md)第三节 | A01；非全场人数，失控、更多目标和边界待验，P1 |
| 当前生命、当前资源、法力 | 公开查询及原生视觉五档分开；不是公开精确值 | 实现、离线，生命／法力有限实机；[资源](../TEF_State_Lab/ResourceSignal.lua) | 其他资源、边界及 UI 状态区分，P2 |
| 目标生命 | 原生视觉十档，目标不存在或未知时失效 | 实现、离线、有限实机；[目标生命路线](TARGET_HEALTH_PIPELINE.md) | 临界点、切目标、死亡待验，P2 |
| 光环存在及热力三层 | Format 10 为 `NATIVE_VISUAL / OBSERVATION_ONLY`；APL／列表可配置任意正整数 SpellID，但须匹配唯一启用的玩家 HELPFUL 存在槽并通过三个不同 AP 序号颜色稳定确认；阈值只表示达到门槛 | 任意 ID 编辑、策略求值和缺失观察 UNKNOWN 已离线回归；Qt 候选已构建并启动；未作新 ID 实机复验 | 新光环的真实颜色变化、减益、目标光环、阈值条件及重载后的 AP 双态待实机复验，P1 |
| 奥冲层数 | Format 10 提供原生阈值视觉观察，不提供策略可用的公开数值层数 | 显示实现、离线；历史显示经验不能证明数值策略已接入 | `arcaneBlastStacks` 当前无公开映射，策略返回 UNKNOWN，P1 |
| 技能冷却、可用、资源不足、范围 | 独立信号；公开接口与原生视觉分开，不等于整体可施放 | 实现、离线、有限实机；[技能路线](VERIFIED_SKILL_PIPELINE.md) | 公共冷却、无冷却、充能、目标与特殊技能待验，P2 |
| 玩家／目标读条、引导、打断 | 公开事件加原生时长／布尔视觉区间 | 实现、离线、有限实机；[施法路线](CAST_SIGNAL_PIPELINE.md) | 目标不可打断真值、事件及边界待验，P2 |
| 96按钮、精确身份、按键 | 96个按钮组，另扫描180动作槽；按键只支持有限键及单修饰符 | 实现、离线、历史有限实机；[ActionCatalog.lua](../TEF_State_Lab/ActionCatalog.lua) | A05；完整绑定和特殊栏待验，P2 |
| 现有技能宏 | 严格核对宏名、正文和公开代表技能；正文不传输 | 实现、离线、用户脱战确认；[MacroSources.lua](../TEF_State_Lab/MacroSources.lua) | 条件分支与战斗、目标变化待验；不授权收紧，P2 |
| 物品、饰品与武器 | 公开直接物品动作，动作槽状态接口 | 实现、离线、用户有限脱战确认；[ActionCatalog.lua](../TEF_State_Lab/ActionCatalog.lua) | 物品宏、装备槽宏与战斗待验；不猜测，P2 |
| 职业／角色配置、草稿、保存／取消 | 观察清单按职业；角色有独立 SavedVariables | 实现、离线，新增路径实机待验；[ProfileManager.lua](../TEF_State_Lab/Config/ProfileManager.lua)、[CharacterProfile.lua](../TEF_State_Lab/Config/CharacterProfile.lua) | A03、A08；保存不改变信号，P1 |
| 光环公开能力目录／选择 | 固定历史槽及自由配置草稿；无公开能力白名单和双列表 | 有限、未完成；[ObservationValidator.lua](../TEF_State_Lab/Observation/ObservationValidator.lua) | A03，P1 |
| CDM目录 | 手动发现四分类，保留分类与冷却ID；发现不等于活动状态 | 实现、离线；新路径实机待验；[CDMCatalog.lua](../TEF_State_Lab/Observation/CDMCatalog.lua) | A03、A04；实际观察接线及冲突待验，P1 |
| CDM 活动状态进入 APL | Format 10 通过公开目录分类／冷却 ID和唯一子控件识别，`NATIVE_VISUAL`需跨三个不同 AP 序号稳定；仅显式 APL 优先级／列表路径接收，来源不冒充 `PUBLIC` | Qt 回归 `70 passed`，但未单独回归 Format 10 稳定逻辑；Qt 候选已构建、未部署。最新日志第1行25780因身份配置不符未进入输入，详见[日志核查](APL派发与AP信号核查_2026-12-07.md) | PALADIN的 `25780` 应配置为分类2／冷却ID200289；身份正确后的颜色方向、APL双态和实际输入仍待实机确认，P0～P1 |
| 新工作台／旧编辑器 | 七页，列表与预算草稿；单窗切换、中文名称 | 实现、离线；新版样式及切换待实机；[Workspace.lua](../TEF_State_Lab/UI/Workspace.lua) | A08、A10，P2 |
| AP 显示、位置、隐藏 | 固定16、128及3×3物理像素；显示／隐藏 | 实现、离线、历史有限实机；[PixelGeometry.lua](../TEF_State_Lab/PixelGeometry.lua) | 几何编辑、拖动未实现；新长条未批准，P2 |
| Format 9 与接收器 | 32×54，共 1728 格；公开字节、局部扩展和视觉格分开校验 | 实现、离线、部分历史实机；[协议规范](AP_PROTOCOL_SPEC.md) | 保留为历史成功基线，不据此认定 Format 10 等价，P1 |
| Format 10 与接收器 | 160×16；公开字段与原生视觉区域分开解码，配置观察分页有代次与完整性检查 | 实现、离线；历史日志曾有 `INVALID`，当前最新修改未构建或实机复验 | 协议接收、页面完整性和容器重配需在同一候选上验收，P0～P1 |
| 资源索引与桌面查看 | FileDataID 元数据、有限 Lua 字面量解析，手选 BLP 转换 | 实现、离线、实机待验；[AssetCatalog.lua](../TEF_State_Lab/Observation/AssetCatalog.lua) | A09；CASC及20项对照未完成，P2 |
| 状态仓库、失效和日志 | 桌面 StateStore／分片仓库，独立帧和字段质量；日志最近5分钟 | 实现、离线、有限实机；[state_store.py](../tek_lab/state_store.py) | A01、A06、A07；游戏端统一仓库缺失，P1～P2 |
| TEK Next 策略编辑、优先级预览及技能组 | Qt 工作区可编辑实验方案；公开条件由 `strategy_preview.py` 求值；APL优先级／列表路径可显式读取身份精确且稳定的 CDM，以及映射光环的 `NATIVE_VISUAL` | Qt 回归 `70 passed`，候选构建及启动冒烟成功；未部署／实机复验，不代表原版语义全部迁移 | 未验证光环及阈值光环保持 UNKNOWN；奥冲层数／连击点／CDM层数缺少可用公开映射；抢占、目标方式、宏／物品执行等仍不完整 |
| TEK Next 受保护派发 | `SingleAttempt`、输入保护、`WindowsSendInputDispatcher` 与精确回执关联 | 源码接线存在，离线保护回归通过；附件审计日志尚无实机发送/回执闭环 | 输入门禁不可放宽；须在同一构建和日志中验证候选、调用、结果，P0 |
| 原版 TEK 完整运行语义 | 原版 Engine、速率限制、失败跟踪及动作生命周期 | 新版未整体复用；存在独立实现和明确能力差异 | 配置导入或发送器复用不能视为完整迁移；逐项差分验收 |

报告中的历史“实机”来源见[技术路线](TECHNICAL_ROUTES.md)及其链接；光环公开能力、原生可显示能力和桌面显示结果的公开性不可互相推断。日志滚动删除意味着历史文件未必仍可核验。
