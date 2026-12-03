# TEFN 性能审计与测试方案

本文件区分**代码调用频率**、离线机制和**未测实机性能**。0.2秒是默认目标间隔，不是实测帧率或延迟；用户可设置0.1～1秒，实际受游戏帧率、前后台和控件可见性影响。问题证据、影响、建议和验收详见[审计目录](TEFN_POST_CONSTRUCTION_AUDIT.md)对应编号。

| 路径 | 源码与调用机制 | 审计结论 |
| :--- | :--- | :--- |
| 主采集／绘制 | [Core.lua](../TEF_State_Lab/Core.lua) 第185、339、348、469～485行：一个信号 Frame 的 OnUpdate，默认0.2秒刷新，逐格比较1120个值，只对改变字节绘制。 | P2，A06：循环、临时表和视觉绘制成本待测；隐藏时 Frame 的 OnUpdate 行为须客户端确认。 |
| 动作栏与宏 | [ActionCatalog.lua](../TEF_State_Lab/ActionCatalog.lua) 第87～157行扫描180槽及96按钮；[MacroSources.lua](../TEF_State_Lab/MacroSources.lua) 第46～100行单轮缓存和必要时宏目录查找；[Core.lua](../TEF_State_Lab/Core.lua) 第447、471行切目标及5秒兜底置脏。 | P2，A05：不把目标事件简单删除，保留动态宏与物品；先分别统计接口次数及延迟。 |
| CDM 原生探针 | [Core.lua](../TEF_State_Lab/Core.lua) 第350行每次刷新调用；[ColorSignal.lua](../TEF_State_Lab/ColorSignal.lua) 第64～95行最多检查200子项并绘制4个阈值。 | P1 安全疑点 A04、P2 性能风险：是否有重复无用工作及成本须量化。 |
| CDM公开目录 | [CDMCatalog.lua](../TEF_State_Lab/Observation/CDMCatalog.lua) 第13～45行由用户手动刷新，四分类各最多128项；[Names.lua](../TEF_State_Lab/Observation/Names.lua) 第14～39行进行名称查询。 | P2：目录不等于状态，刷新期间的调用及大目录卡顿待测。 |
| 光环与施法 | [Aura.lua](../TEF_State_Lab/Aura.lua) 第36行每轮两项；[CastSignal.lua](../TEF_State_Lab/CastSignal.lua) 第64、112行事件加视觉阈值；[Core.lua](../TEF_State_Lab/Core.lua) 第473行战斗中约2秒附加奥冲诊断。 | P2：两条路径可能重复调用，次数及客户端开销待测；不得读取或持久化 Secret 原值。 |
| 姓名板、距离 | [Environment.lua](../TEF_State_Lab/Environment.lua) 第67、93、194行按页采样，最多40姓名板，每个可能有距离探针；部分状态逐页轮转。 | P2：只代表可见对象，页间不原子；按人数和半径分别计数与测耗时。 |
| 视觉信号 | [CooldownSignal.lua](../TEF_State_Lab/CooldownSignal.lua) 第8、92行创建384个纹理，每次最多24按钮分组；[CastSignal.lua](../TEF_State_Lab/CastSignal.lua) 创建时间阈值条。 | P2：固定纹理数不等于总 Frame 数；初始化失败残留见 A11，需预热／反复打开计数。 |
| UI | [Workspace.lua](../TEF_State_Lab/UI/Workspace.lua) 第193行按切页、搜索及手动刷新重建文本；[ObservationPanel.lua](../TEF_State_Lab/Observation/ObservationPanel.lua) 第100行逐显示行查公开名称。无新增 UI OnUpdate。 | P2：A10；隐藏页不持续轮询，但搜索刷新96行及反复名称查询开销待测。 |
| 桌面截图、解码、绘制 | [main.py](../tek_lab/main.py) 第522、600、625行分别约200毫秒采样和100毫秒渲染；失焦等另有分支。 | P2：实际时间含截图、窗口查询和处理；独立记录截图、解析、绘制与线程调度。 |
| 日志 | [diagnostics.py](../tek_lab/diagnostics.py) 第31、56、98行：逐条打开／刷新，每5秒清理并可能读写整个会话文件。 | P2，A07：磁盘I/O和瞬时内存待测；不能凭旧5分钟日志还原30分钟。 |

## 可重复测试

1. 记录客户端版本及构建号、插件源码聚合哈希、桌面哈希、Windows与DPI、显示器及主屏、分辨率、窗口模式、UI Scale、垂直同步、截图后端、姓名板设置、角色／职业、动作栏与宏数量、观察数量；不得记录 Secret 原值。
2. 分别采集空闲、战斗、目标快速切换、动作栏及宏修改、姓名板0／10／20／40、配置面板开／关、遮挡／失焦／最小化、重载／切图；保持同一设备对照。战斗状态由操作者记录游戏画面真值，不自动输入。
3. 每组预热至少2分钟、连续采样至少5分钟；联合稳定性连续至少30分钟，另分别比较8／16／32观察预算。当前清单不驱动实际信号，不能把改变预算当作实际负载对照。
4. 记录采集、解析、绘制、全链时间的次数、p50/p95/max、CPU时间与墙钟、进程工作集、插件CPU／内存（注明客户端分析功能）、完整帧尝试／有效／无效／过期、刷新间隔和事件漏检；按采样区与独立游戏真值对照。
5. 每次保存配置、工具版本、日志起止、场景变更、窗口前台／遮挡标记和异常；导出不会保留个人宏正文和 Secret。将Pillow截图成功率、基础帧有效率和35行完整扩展率分开。
6. 现有诊断只有最近一次游戏端耗时，桌面计时有限样本并在关闭时落盘；需要先改造有界的验收记录才可可靠复盘30分钟。不得从离线模拟或历史一次摘要推导实机阈值或通过结论。

当前 [PERFORMANCE_BASELINE.md](PERFORMANCE_BASELINE.md) 中的历史摘要缺连续场景信息，只作有限诊断，不构成验收基线。
