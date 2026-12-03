# TEFN 能力矩阵

以当前代码为准；“实机通过”仅指历史记录中明确的有限场景，不推及本次新增工作台、全部职业或场景。标记说明：**实现**＝代码存在；**离线**＝相关自动测试通过；**实机**＝历史指定场景获用户确认或记录；**有限**＝有边界或缺少覆盖；**未实现**＝当前源码未提供。能力项中的问题按[审计问题目录](TEFN_POST_CONSTRUCTION_AUDIT.md)分级和说明。

| 能力及正式 Studio 对照 | 当前实验实现与数据类别 | 状态与证据 | 缺口／优先级 |
| :--- | :--- | :--- | :--- |
| 职业、等级、战斗、移动、存活 | 游戏公开接口；未知保持未知 | 实现、离线、历史有限实机；[Core.lua](../TEF_State_Lab/Core.lua) 第146行 | 多职业、异常及重载待验，P2 |
| 目标关系、类别、距离、可见敌人数 | 公开接口与有界探针；人数是可见姓名板上下界 | 实现、离线、用户有限实机确认；[环境路线](TECHNICAL_ROUTES.md)第三节 | A01；非全场人数，失控、更多目标和边界待验，P1 |
| 当前生命、当前资源、法力 | 公开查询及原生视觉五档分开；不是公开精确值 | 实现、离线，生命／法力有限实机；[资源](../TEF_State_Lab/ResourceSignal.lua) | 其他资源、边界及 UI 状态区分，P2 |
| 目标生命 | 原生视觉十档，目标不存在或未知时失效 | 实现、离线、有限实机；[目标生命路线](TARGET_HEALTH_PIPELINE.md) | 临界点、切目标、死亡待验，P2 |
| 光环存在及热力三层 | 原生视觉显示与公开精确正向命中分开；nil 不等于不存在 | 实现、离线；多个指定光环及热力三层有限战斗实机；[光环路线](VERIFIED_AURA_PIPELINE.md) | A03；不代表任意光环／层数，P1 |
| 奥冲层数 | 四个原生进度阈值，桌面显示视觉结果 | 实现、离线、历史有限实机；[ColorSignal.lua](../TEF_State_Lab/ColorSignal.lua) 第64行 | A04、A11；需到期、失效和目标客户端安全复核，P1 |
| 技能冷却、可用、资源不足、范围 | 独立信号；公开接口与原生视觉分开，不等于整体可施放 | 实现、离线、有限实机；[技能路线](VERIFIED_SKILL_PIPELINE.md) | 公共冷却、无冷却、充能、目标与特殊技能待验，P2 |
| 玩家／目标读条、引导、打断 | 公开事件加原生时长／布尔视觉区间 | 实现、离线、有限实机；[施法路线](CAST_SIGNAL_PIPELINE.md) | 目标不可打断真值、事件及边界待验，P2 |
| 96按钮、精确身份、按键 | 96个按钮组，另扫描180动作槽；按键只支持有限键及单修饰符 | 实现、离线、历史有限实机；[ActionCatalog.lua](../TEF_State_Lab/ActionCatalog.lua) | A05；完整绑定和特殊栏待验，P2 |
| 现有技能宏 | 严格核对宏名、正文和公开代表技能；正文不传输 | 实现、离线、用户脱战确认；[MacroSources.lua](../TEF_State_Lab/MacroSources.lua) | 条件分支与战斗、目标变化待验；不授权收紧，P2 |
| 物品、饰品与武器 | 公开直接物品动作，动作槽状态接口 | 实现、离线、用户有限脱战确认；[ActionCatalog.lua](../TEF_State_Lab/ActionCatalog.lua) | 物品宏、装备槽宏与战斗待验；不猜测，P2 |
| 职业／角色配置、草稿、保存／取消 | 观察清单按职业；角色有独立 SavedVariables | 实现、离线，新增路径实机待验；[ProfileManager.lua](../TEF_State_Lab/Config/ProfileManager.lua)、[CharacterProfile.lua](../TEF_State_Lab/Config/CharacterProfile.lua) | A03、A08；保存不改变信号，P1 |
| 光环公开能力目录／选择 | 固定历史槽及自由配置草稿；无公开能力白名单和双列表 | 有限、未完成；[ObservationValidator.lua](../TEF_State_Lab/Observation/ObservationValidator.lua) | A03，P1 |
| CDM目录 | 手动发现四分类，保留分类与冷却ID；发现不等于活动状态 | 实现、离线；新路径实机待验；[CDMCatalog.lua](../TEF_State_Lab/Observation/CDMCatalog.lua) | A03、A04；实际观察接线及冲突待验，P1 |
| 新工作台／旧编辑器 | 七页，列表与预算草稿；单窗切换、中文名称 | 实现、离线；新版样式及切换待实机；[Workspace.lua](../TEF_State_Lab/UI/Workspace.lua) | A08、A10，P2 |
| AP 显示、位置、隐藏 | 固定16、128及3×3物理像素；显示／隐藏 | 实现、离线、历史有限实机；[PixelGeometry.lua](../TEF_State_Lab/PixelGeometry.lua) | 几何编辑、拖动未实现；新长条未批准，P2 |
| 格式9与接收器 | 32×35，公开字节和局部扩展各自校验，视觉格独立 | 实现、离线、部分历史实机；[协议审计](AP_PROTOCOL_REVIEW.md) | A02；非整帧原子校验，P1 |
| 资源索引与桌面查看 | FileDataID 元数据、有限 Lua 字面量解析，手选 BLP 转换 | 实现、离线、实机待验；[AssetCatalog.lua](../TEF_State_Lab/Observation/AssetCatalog.lua) | A09；CASC及20项对照未完成，P2 |
| 状态仓库、失效和日志 | 桌面 StateStore／分片仓库，独立帧和字段质量；日志最近5分钟 | 实现、离线、有限实机；[state_store.py](../tek_lab/state_store.py) | A01、A06、A07；游戏端统一仓库缺失，P1～P2 |
| 原正式 Studio APL、技能组、输入、派发 | 实验无此链路 | 未实现，**按本任务明确排除，非缺陷** | 不纳入实验施工，不接正式 TEAP v3 |

报告中的历史“实机”来源见[技术路线](TECHNICAL_ROUTES.md)及其链接；光环公开能力、原生可显示能力和桌面显示结果的公开性不可互相推断。日志滚动删除意味着历史文件未必仍可核验。
