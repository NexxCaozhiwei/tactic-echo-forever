# TEF Next／TEK Next 当前状态

更新时间：2026-12-06

本文件是实验项目唯一的当前状态入口。Stage41 状态已归档至 [Stage41 历史交接](CURRENT_STATUS_STAGE41_2026-12-05.md)。本轮产品化实现尚待用户进行职业技能、图标语义和30分钟性能实机验收；没有把离线或构建结果写成实机通过。

## 2026-12-06 专项代码审计整改

- 施工基线为 `01e5c5c347be35298ed416282ccfe4ff6ef0e3ae`；只修改 `experiments/tef-next-mvp` 下的 Format 10 光环观察、TEK Next 策略预览/Qt 条件编辑和相应测试，没有改正式 TEF、正式 TEK、TEAP v3 或 Format 10 线协议。
- Format 10 普通光环不再依赖 `SetApplicationBar`；阈值光环才创建应用数状态条。阈值模式用未匹配底色，普通存在模式使用匹配色；同槽切换模式时同步更新阈值和覆盖层。容器固定槽重配 API、初始化时机和真实游戏生命周期仍待实测。
- 单条策略预览现在和完整优先级预览一样保留公开 CDM 精确 `(分类, CooldownID)` 身份及关联 SpellID。新增同状态差分用例。
- 原生视觉 `auraPresence` 仍可出现在观察诊断中，但策略求值固定 UNKNOWN，不具备公开派发资格；Qt 不允许新建该条件，旧配置只读保留。未把光环颜色转换为外部自动输入依据。
- 本轮实验项目全量离线回归：`919 passed, 0 skipped`，含 25 条 Pillow 弃用警告；Qt 构建脚本另运行界面专项 `58 passed`。新增同一 CDM 条件跨单条预览、完整优先级、离线求值、条件编辑及保存读取的差分用例，并覆盖单槽 200 次观察配置修订仍复用同一容器。一次旧诊断测试错误地把原生视觉光环当作可派发条件，已改为验证 `UNKNOWN` 后全量复跑通过。以上不证明插件客户端容器行为、真实输入或施法成功。
- 2026-12-06 20:12（北京时间）由当前工作区源码构建独立 Qt `onedir` 候选，构建脚本中的 `--smoke-test` 成功。候选为 `dist/tef-next-audit-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`D283C1B53FA9ADE2EAB8C403233CBCB3D83259DE5E8A86C67BB72145AC4343B5`。未部署或替换正式 TEK；正式 TEK 和游戏进程均保持原样。之后确认正式 TEK 的两个进程记录可能是 PyInstaller 单文件程序的父子进程，不能据进程数认定为两份实例。
- 随后以独立 `LOCALAPPDATA` 数据目录启动该候选（PID `19232`），从正常 Qt 工作台读取到实时 Format 10 状态：会话 `1419612135`、序号 `30464`、代次 `1`、质量 `VALID`，实时职业为圣骑士，角色身份仍为未提供。游戏客户端为 `wowf 1.60.1.71309`；观察日志为 `dist/tef-next-audit-20261206/candidate-data/TEKNextQtWorkspace/logs/tef-lab-20261206-201547-8c1b7204.jsonl`。当前工作区方案为空，APL 未启动，游戏意图关闭、门禁为 0；未触发任何输入。该结果证明本次观察帧成功，不证明持续稳定或派发成功。隔离数据位于 `dist/tef-next-audit-20261206/candidate-data/`。
- 2026-12-06 20:27（北京时间）仅更新实验插件 `E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe\Format10Aura.lua`；更新前文件备份到 `dist/deployment-backups/TEF_Format10_Probe/audit-aura-20261206-202706/Format10Aura.lua`，备份 SHA-256 为 `6CAF881A7663098766F6F65C49FEC459D1B775640A3411660FC9786541ED7A0C`。当前源码与游戏目录目标文件 SHA-256 均为 `324813C30FA7D502742593554942ABDBA42982CAE570D1384C1934A5D64FECCC`。没有执行 `/reload`；游戏当前会话仍运行旧 Lua，须脱战重载后才能实测本轮修改。
- 2026-12-06 20:36（北京时间）完整部署最新实验插件：部署前目标中的25个文件完整备份至 dist/deployment-backups/TEF_Format10_Probe/full-format10-deploy-20261206-203607/；将 experiments/tef-next-mvp/format10_lab 的31个文件复制到 E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe。部署前目标缺少源码中的6个文件；部署后31个相对路径及 SHA-256 均与源码一致，TOC SHA-256 为 14D45672A90F034A7404FA3BD1CB521D1728DBB1B139C8D73F794E9D08F069C9。运行中的游戏进程 PID 27488 路径为 E:\World of Warcraft\_forever_\Wow.exe，.flavor.info 显示产品 wowf。没有执行 /reload；磁盘文件已更新，但游戏尚未加载新版 Lua。
- 2026-12-06 21:02:31（北京时间）构建并启动优先级输入保护诊断候选。maintenance_dispatch.py 的保护预检失败记录现附带候选技能 SpellID 与 APL 行号。首轮打包从 C 盘旧 worktree 混入缺少 SemiAutoTrigger 的旧依赖，启动错误已查明并关闭；随后从 G 盘仓库根目录重建。最终程序位于 dist/tef-next-seal-diagnostics-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe，SHA-256 为 025C6CFBE96651DC6B51314E45A1A8E90174E532C681143757590928859FDBB8；实验候选 PID 35456，窗口标题正常，沿用隔离工作区 dist/tef-next-audit-20261206/candidate-data。构建脚本内含测试，本次未运行测试或 smoke test；只确认构建结束和程序窗口启动。正式 TEK 与游戏 PID 27488 均未操作。
- 本轮没有在游戏内手动施放或取消光环。此前审计的 `INVALID` 仍是历史故障证据；本次单帧 `VALID` 不抹除该问题。Format 10 光环容器生命周期、公开 CDM 变化、GUI 中手动配置后保存/重载，以及同一候选的输入与精确回执闭环仍待验收。
- APL 条件来源、求值边界、新旧 TEK 迁移差异和明确实机复核步骤见[专项整改记录](TEFN_TEK_NEXT专项审计整改_2026-12-06.md)。技术文档索引已加入[技术路线汇总](TECHNICAL_ROUTES.md)。

## 2026-12-06 APL 优先级未知项回落修正

- 用户指出 APL 应按优先顺序继续寻找可派发技能。原版 `Tactic Echo Forever/APL/Custom.lua` 的 `C:Evaluate` 会逐行求值并记录结果，只选择首个 `allowed == true` 的条目；前序 `false` 或 `nil` 不终止扫描。旧实验版额外把较高行的 UNKNOWN 当作整张表的停止条件，这是迁移错误。
- 实验版现保留行级三态：未知行的 `result` 仍为 `None` 并显示具体原因，但不会把未知改成假，也不会遮住后续明确满足条件的行；已知未学、冷却、不可用、资源不足或超距的行记为不满足并继续检查。`skipUnavailable` 不再改变 APL 优先级求值，固定列表循环仍保留自己的设置语义。
- Qt 属性页将该设置标注为“固定序列不可用跳过”；APL 主列表行上禁用该开关但保留保存值，固定列表及技能组步骤仍可编辑。
- 失效／过期整帧、全局职业与派发资格、游戏前台、输入所有权、身份新鲜度及输入保护继续独立阻断整次尝试。已经开始且等待精确回执的技能组仍保留生命周期等待，避免从在途组状态跳走。
- 相关回归119项通过，涵盖优先级预览、技能组等待回落、单次尝试、Qt 工作台和输入保护。此前15:31—15:32日志中，第1至3项未知、第4和第5项可用；旧代码错误地在选候选前停止，且没有输入封存或发送。修复只纠正候选选择语义，不代表游戏内已成功发键或施法。
- 最终 Qt 构建专项56项通过，PyInstaller `onedir` 构建和 `--smoke-test` 通过。候选为 `dist/tef-next-apl-priority-fallthrough-r3-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`19B737877BA681D283FD6ACD06E75B2382D6F4451850BBD3735007489C1B4BA1`。旧实验候选已关闭，当前实验候选 PID `25892`，窗口显示“TEK Next Qt · 迁移候选”。最终候选启动后的最新窗口显示 Format 10 `INVALID`（协议头或显示变换无法唯一确认），实时职业未知，且 APL 派发尚未启动；因此最新 AP 连接及派发仍待用户实测。

## 2026-12-06 16:03—16:04 实机输入链路复核

- 检查优先级审计日志 `tef-lab-20261206-160311-18284a22.jsonl` 与 `tef-lab-20261206-160351-3b7099f9.jsonl`。第一会话记录 `priority_armed` 1次、`priority_ready` 1次、等待30次、手动停止1次；包含8次前台与采集窗口不一致、6次等待新鲜帧、5次人工输入仍按下、3次游戏不在前台，以及4次当时无候选和2次全局状态未知。
- 第二会话记录 `priority_armed` 1次、`priority_ready` 1次、等待47次；其中14次 `manual_input_held`、14次 `manual_wait_freshness`、11次 `window_process_mismatch`、4次 `manual_release_delay`、3次前台窗口与采集窗口不一致、1次游戏端运行意图未开启。所有输入保护类等待均发生于“输入保护预检”。该预检在 `attempt_once()` 的首次 `run.choose()` 已得到候选之后执行，因此第二会话已能选出候选，但没有通过输入保护。
- 两份会话均没有 `priority_attempt_sealed`、`priority_attempt`、`input_sent` 或成功／失败回执，故本次实机确实没有调用按键发送。代码链路存在：`maintenance_dispatch.py::attempt_once` 通过保护后调用 `protection.dispatcher.dispatch(plan)`；`InputProtection` 使用 `WindowsSendInputDispatcher`，其 `dispatch()` 最终调用 Win32 `user32.SendInput`。这只证明源码接线存在，不证明本次真实调用成功。
- 当前首要阻断是游戏前台与截图采集窗口必须匹配，并且物理按键释放后须等待释放延迟和新鲜 AP 帧。Qt 重新获得焦点不会撤销 APL 运行意图，但游戏不在前台时仍禁止真实发键。实际复测时先在 Qt 启动 APL，再让 WoW 保持前台；释放所有键鼠输入并等待保护状态解除，不要在派发时切回 Qt。完整日志仅能证明本轮未到输入调用，不能据此认定 SendInput 函数本身已实机验证。
- 当前派发阻断已拆成可验收代办，包含窗口身份、人工输入释放与新帧、游戏端意图、按键调用证据和精确游戏回执，见[TEFN剩余工作](TEFN_REMAINING_WORK.md)。旧 Format 9 待办仅作历史留档，见[归档说明](archive/2026-12-02/REMAINING_WORK_2026-12-02.md)。

## 2026-12-06 派发待办整理与提交前验证

- 当前实机结论仍是：发送器已接入源码，但最新会话没有越过输入保护预检；所有待办和各自的完成条件已汇总到[TEFN剩余工作](TEFN_REMAINING_WORK.md)。旧的 Format 9 `REMAINING_WORK.md` 保留原文并移至[历史归档](archive/2026-12-02/REMAINING_WORK_2026-12-02.md)，活动入口已改为当前待办。
- 实验 pytest：911项通过、2项跳过；正式项目基线契约通过；正式 TEF 模拟回归393项通过，覆盖 Lua 5.1/TOC 与来源规则检查；项目根 pytest 262项通过、23个子测试通过；TEK unittest 249项通过；插件验收包装 unittest 2项通过。验收包装中的 `WindowsSendInputDispatcher` 是 `MagicMock`，未产生真实按键。
- `compileall` 通过；使用 `lupa.lua51` 对仓库346个 Lua 文件逐一执行 `loadstring` 语法编译，全部通过；本轮修改的7份 Markdown 相对链接均有效；对246份受版本控制的 Markdown 扫描，未发现符合英文自然语言判定的段落。上述均为离线检查，不改变“实机派发待验证”结论。

## 2026-12-06 运行设置合并与游戏内 HUD

- 派发设置已并入现有 Format 10 设置窗的“运行”页；`RuntimeControls.openPanel()` 现在打开 `ObservationPanel`，不再创建第二个 `TEF10ControlPanel` 窗口。`/tef10probe runtime` 也进入同一页。
- 同页提供游戏端许可、AP 信号、运行模式、派发开始／停止、门禁开／关、快捷键、半自动触发键及 HUD 显示和位置设置。开始按钮复用现有许可与门禁流程；手动模式持续开门，自动／半自动模式仍等待战斗。停止按钮撤销运行意图并关闭门禁。以上按钮没有新的输入或发键路径。
- 新增默认显示于屏幕右下方的 `TEF10DispatchHUD`，提供“开始派发”“停止派发”和“打开设置”三个入口；“打开设置”直接进入同一设置窗的运行页。HUD 通过顶部专用标题栏拖动；旧版保存的锁定偏好会在首次升级时解锁一次，之后设置页仍可锁定、解锁或恢复默认位置。
- HUD 明确显示模式、意图、门禁、游戏端许可与 AP 信号，并提示“门禁放行不等于技能已发送”。这些状态不表示 APL 条件已满足或 TEK 已实际发键。
- 最近一次完整实验回归为908项通过、2项跳过；加入 HUD 设置入口及默认可拖动后，受影响的 Lua 控制测试为18项通过。上一轮 Qt 构建专项54项通过，Qt 候选启动检查成功。完整回归在本次最后两项 HUD 调整之前完成，不能称为本次最终源码的全量回归。
- Qt 候选位于 `dist/tef-next-dispatch-hud-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `EFC95D8D31F69C4D46471D1E70BCB5E100642608BE516280E976057028AA9F6B`。本次新增按钮属于 Lua 游戏插件，不改变该 Qt 可执行文件。
- 最新 `RuntimeControls.lua` 已更新到 Forever 插件目录，源文件与目标 SHA-256 均为 `65FCEDE9FD9AD48065EF6C71823B3244B55B0EF6DDA292933E7FC6035C5E98FD`；部署前文件备份于 `dist/deployment-backups/TEF_Format10_Probe/hud-drag-handle-20261206/`。相关18项 Lua 控制测试通过。游戏必须在脱战后重载，才会加载专用标题栏和旧锁定偏好迁移；当前游戏会话尚未实机验证该修复。
- 2026-12-06 15:12—15:14（北京时间）实测未派发。优先级日志 `tef-lab-20261206-151202-894bee9f.jsonl`、`151258-7bfd58e7.jsonl` 和 `151310-0fdeada2.jsonl`：先出现“游戏端运行意图未开启”，随后第1项 `PALADIN` 技能 `20163` 的 `cdmBuff` 为 UNKNOWN，阻止候选选择。日志没有记录该 CDM 条件对应的精确冷却 ID、分类和匹配观察行，因此无法从这批记录判断是目录缺项、分页不完整还是具体身份未匹配；UNKNOWN 不能当成“不存在”。
- 同轮 `151310-0fdeada2.jsonl` 于15:14:10记录“请先保存工作区草稿，再启动优先级派发”。工作区于15:14:15保存后，`tef-lab-20261206-151416-62aea207.jsonl` 在15:14:17进入“输入保护预检”，阻断原因为“游戏不在前台：`window_process_mismatch`”，随后因“工作台获得焦点”停止。该次未到实际输入调用。
- 角色／方案也不匹配：日志运行身份是 `PALADIN`；当前保存的 `PALADIN.single` 只有一个启用项 `20163`。五个条目 `1240047`、`1239700`、`10212`、`10181`、`5019` 存在于 `MAGE.single`。若这五项是本次要测的方案，测试时游戏公开职业必须是法师；否则 TEK 会按圣骑士身份读取圣骑士方案。
- 同时段未发现 `attempt_sealed`、`input_sent` 或等价的输入调用记录。原始 AP 日志在15:11:57从一次读取变换无效恢复到 `VALID`，所以不能把本轮失败简单归因于 AP 全程未连接。检查时仅发现实验 Qt 候选进程；更早正式 TEK 占用导致启动失败的记录不代表本轮最新阻断。当前没有成功派发证据。
- 2026-12-06 15:21:19—15:22:28（北京时间）新增17条 `priority_start_failed`，全部原因为“正式 TEK 正在运行或进程状态未知”。当时进程枚举列出两个同路径 `dist/tek-eb68d44/TEK-TEF.exe` 记录；仅凭进程数不能确认是两份独立实例。这些启动请求在派发启动前即被拒绝，没有新的 `priority_armed`、候选求值或输入调用；源码门禁位于 `tek_next/qt_prototype/workbench.py` 的维护启动入口及 `tek_next/maintenance_dispatch.py:290`。本轮仍无 `attempt_sealed` 或 `input_sent`。
- 用户报告关闭正式版后再次检查：正式 `TEK-TEF.exe` 进程现已退出，只检测到实验 Qt 候选进程。但优先级审计文件仍最后写于15:22:28，未出现关闭正式版后的新启动或运行事件；当前无法从日志证明用户已经在 Qt 中重新启动策略引擎。游戏 HUD 的“开始派发”只设置游戏端运行意图和门禁，不会启动 Qt 优先级引擎。下一轮需在 Qt 保存方案并启动派发，然后让游戏保持前台；产生新审计事件后才能诊断后续阶段。

## 2026-12-06 Qt APL 后台待命修复

- 15:31—15:32 的实机优先级日志确认：Qt 工作台重新获得焦点会触发 `priority_stopped`；旧版 `_focus_disarms()` 将 APL 优先级运行直接停止。现已改为 APL 优先级派发跨 Qt 焦点变化继续待命；列表循环保留原焦点停止行为。方案选择／保存状态变化、手动停止、输入保护失败、世界／会话变化等原有停止条件不变。
- 后台待命不等于后台发键。`InputProtection.preflight()` 和发送前复核仍要求 WoW 为前台窗口且采集窗口身份、帧新鲜度、人工输入状态及按键绑定均有效。Qt 获得焦点时，派发只能等待，不能发键。
- 修正前的实机记录尚未派发：法师 `single` 第1项 `1240047` 的 `cdmBuff`、第2项 `1239700` 的 `arcaneBlastStacks`、第3项 `10212` 的 `cdmBuff` 均为 UNKNOWN；第4项 `10181` 与第5项 `5019` 在部分快照明确满足。旧实现的错误行级短路阻止了候选选择，会话又在15:32:55因 Qt 工作台重新获得焦点结束。无 `attempt_sealed`、`input_sent` 或回执事件。最新详细 AP 原始日志仍停在15:12，不能从当前日志进一步拆分 CDM／层数字段 UNKNOWN 的具体来源；APL 顺序回落已由本节顶部列出的新候选修正，尚无新实机派发证据。
- 焦点待命修复回归：Qt 工作台、维护派发及输入保护专项97项通过；独立 Qt 构建专项55项通过，PyInstaller 构建及启动烟雾测试通过；`git diff --check` 通过。未运行新的全项目回归，也未发生游戏实机发键。
- 新 Qt 候选已启动：`dist/tef-next-background-apl-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `472B072A0E7B5F9636E4D95272A13C5522197670EB7AA0BC2478769B4365DC5F`。旧实验 Qt 候选已正常关闭；正式 TEK 未操作。

## 本轮 APL 工作台最小可用候选

- 首次运行缺少 `workspace.json` 时建立可编辑空工作区；选择公开识别职业或离线手动职业时，按原版 `single`、`multi`、`third` 固定槽补齐三个 APL 方案，默认仅启用方案一。已有职业配置及未保存草稿不被覆盖；导入旧方案仍是可选入口。
- 左侧直接显示方案名称；主工作台复用现有新增技能、策略条件、排序、撤销重做和显式保存入口，并补齐方案复制与清空。右侧属性区增加统一滚动，修复高级设置展开后的控件重叠。
- 独立空目录的 Qt 主窗口验收：选择法师、新增精确 ID `116`、`133`、`5143`，建立并编辑公开战斗条件，调整顺序，重命名并保存；关闭重开后名称、顺序与条件完整恢复。随后选择圣骑士，三个空槽出现且法师方案未丢失。此流程由实际 Qt 主窗口组件完成，输入框响应由测试脚本提供；截图保存在本机 `dist/tef-next-apl-workbench-20261206/acceptance-scripted/qt-apl-condition-after-restart.png`。
- 最新独立 EXE 位于本机 `dist/tef-next-apl-workbench-20261206/qt-delivery/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `E85FA425271E8C15DF1F42699EF406C69F914B58DC3550AEF2155FD817BBFDD9`。未替换旧实验程序及正式 TEK。
- 最新 EXE 在另一全新数据目录启动后，日志记录到 75 帧 `format10_public_state`；公开职业编号 2、等级 31、存活 1、动作公开资格质量 `VALID`。日志区间为 2026-12-06 03:10:10.886～03:10:14.552 UTC，后续持续连接和用户实际操作仍待验收。原生视觉字段仍保留原来源，不作公开值或实际派发证明。
- 本轮回归：实验项目 896 通过、2 跳过；正式项目 `tek/tests` 与 `tests` 共 262 通过及 23 个子测试通过；Lua 5.1 共 121 个文件语法通过；Qt 构建专项 52 通过，PyInstaller 构建和 `--smoke-test` 成功。均不等同游戏内完整运行验收。

## 基线与范围

- 历史产品化开发基线：`c4ea87200a4c0ff8fd87fe1b00b4a243dee1ccdd`。本轮用户指定 GitHub 基线 `c85fb98d584fe97f1f68db5c5ecf5f695d8c336e`；施工前本地 `HEAD` 为 `91534517c5cf21c3416f40a483bb51a8d92ea24b`。
- 工作区仅施工 `experiments/tef-next-mvp`；正式 TEF、正式 TEK、TEAP v3 和 Format 10 线协议未改。
- 不新增真实输入路径，不扩展派发能力，不删除或替换旧版、历史实验插件、Tk 工作台或已验证基线。
- 技术路线统一汇总于[实验技术路线汇总](TECHNICAL_ROUTES.md)，阶段施工细节见[产品化施工记录](PRODUCTIZATION_S1_S5_2026-12-06.md)。

## 当前交付候选

### 2026-12-06 Qt 增益维护与光环／CDM条件

- Qt 增益维护改为用户手动启动的持续评估；最多16条已保存条目按列表索引从高到低检查，首条明确满足且公开技能资格通过的技能成为候选。较高优先级条目为未知时会阻断，不跳到后续条目。
- 历史实现记录（已由本文件顶部的专项审计修订）：当时曾将 `auraPresence` 作为可配置条件读取 AP 原生光环观察，并保留 `NATIVE_VISUAL / OBSERVATION_ONLY` 质量；该条件现已固定返回 UNKNOWN，不参与策略派发，Qt 仅只读保留旧配置。`cdmBuff`／`cdmCooldown` 仍只消费完整公开 CDM 分页。
- 光环和 CDM 的数据来源与身份继续分开；原记录中的 AND 组合规则仅适用于其有效的策略条件，未知状态不得被视觉“光环不存在”覆盖。
- 每次输入仍需 `castGUID` 事件基线、持久身份封存、人工输入代次未变、前台和输入保护复核。只有匹配成功／失败终态才重新评估；状态未知、日志失败或回执歧义保留持久锁并停止后续输入。手动停止不删除在途锁。
- 本次改动及离线回归不证明游戏内实际派发；用户尚未手动验收。工作台和游戏的真实前台、门禁及输入状态仍须在当前客户端逐项检查。
- 本轮定向回归118项通过（增益求值、来源区分、优先级诊断、Qt持续维护、方案模型及分享码）；Qt 构建脚本中的界面回归54项通过；PyInstaller 独立目录构建及 `--smoke-test` 成功。随后复跑包含最新原生视觉端到端假输入器场景的相关集合101项通过，另17项方案模型／分享码测试通过。新候选为 `dist/tef-next-continuous-maintenance-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`3A25304FBC87ED1D46ED93634D219E7FDDEF2F8BD05DF764867D2861C5E22883`。以上均为离线证据，不代表游戏实机派发通过。
- 用户 13:24（北京时间）持续维护日志记录：工作台已启动 1 条增益条目，随后等待原因是 `公开状态未知：cdmBuff`；该日志没有 `maintenance_attempt_sealed` 或 `input_sent`，本次没有进入实际输入调用。尝试选择器会先验证 AP 帧新鲜度、职业／存活和游戏控制门禁，再求值策略，因此该记录显示阻断发生于 CDM 条件求值。旧建议曾提出改用 `auraPresence`，现已由 2026-12-06 专项审计撤回：Format 10 光环状态是 `NATIVE_VISUAL / OBSERVATION_ONLY`，不能作为运行条件；若缺少公开 CDM 状态，必须保留 UNKNOWN。原始观察日志已到 2 MiB 上限，无法复原该次阻断帧的完整字段。修订依据见[专项审计整改记录](TEFN_TEK_NEXT专项审计整改_2026-12-06.md)。
- 同轮修正游戏端手动门禁：手动模式执行“打开门禁”改为立即进入 `gate=1` 并持续放行，直到用户手动关门、撤销意图、关闭许可／AP 信号或切换世界；15 秒等待战斗超时仅保留给自动与半自动模式。门禁 Lua 回归 4 项通过、`git diff --check` 通过。`RuntimeControls.lua` 已单文件部署到 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe\RuntimeControls.lua`，源文件与目标 SHA-256 均为 `217C88E221A7068D9B0643902AEE9BBD57B68650D5C4C75C557BB595587BDEDB`；旧文件备份于 `dist/deployment-backups/TEF_Format10_Probe/manual-gate-open-continuous-20261206/RuntimeControls.lua`。客户端仍运行，尚未 `/reload`，所以新门禁行为尚未在当前游戏会话加载或实机验证。
- 2026-12-06 13:47（北京时间）维护审计日志 `C:\Users\CZW\AppData\Local\TEKNextQtWorkspace\maintenance-audit\tef-lab-20261206-133420-fd9ff243.jsonl` 的快照中，出现 `maintenance_armed` 1 次、`maintenance_ready` 1 次及等待记录；没有 `maintenance_attempt_sealed`、`maintenance_attempt` 或 `input_sent`。等待原因主要为 `manual_wait_freshness`、`manual_input_held`、`window_process_mismatch`、`manual_release_delay` 和“前台窗口与采集窗口不一致”，另有“观察帧已过期”及一次“游戏端运行意图未开启”。前台／人工输入类记录标注在“输入保护预检”阶段：代码先执行 `run.choose()`，再执行 `protection.preflight()`（`tek_next/maintenance_dispatch.py:281-285`），说明这些记录对应的候选已通过该次策略求值，但在实际输入前被保护阻断；单次运行意图未开启仍是独立的游戏端门禁原因。日志证明没有实际按键调用，不能据此宣称已派发。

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
| 实验项目全量回归 | 908通过、2跳过；25条既有 Pillow 弃用警告 | 完整回归在最新 HUD 设置按钮和默认拖动调整之前；调整后受影响的18项 Lua 控制测试通过 |
| 正式项目回归 | 262通过、23个子测试通过 | `tek/tests` 与根目录 `tests` |
| Qt 构建专项 | 52通过 | Qt 工作台离线测试 |
| Lua 5.1 语法检查 | 121个 Lua 文件通过 `lupa.lua51` 解析 | 仅解析语法 |
| Qt 候选构建及启动检查 | PyInstaller 6.21.0 `onedir` 构建成功；`--smoke-test` 成功；最新候选默认 1180×760、最大宽度 1280 逻辑像素 | 不证明 AP 或资源在游戏内工作 |
| Format 10 插件部署 | 31个文件与源码逐文件 SHA-256 一致；部署前25个文件备份至 dist/deployment-backups/TEF_Format10_Probe/full-format10-deploy-20261206-203607/ | 游戏进程运行中完成磁盘部署；尚未 /reload，未验证客户端已加载新版 |
| CASCConsole 本机提取 | `wowf / 1.60.1.71309` 单 FileDataID 链路曾在本机成功 | 证明提取和转换链可行，不证明技能图标语义 |
| 法师／圣骑士完整目录及图标核对 | 待用户实机 | 必须逐项按游戏职业技能身份人工对照 |
| 30分钟 TEF／TEK 性能 | 待用户实机 | 本轮无实机性能结果 |

## 当前部署与旧版保护

- 本次核验运行中的客户端进程 PID 27488，实际路径为 E:\World of Warcraft\_forever_\Wow.exe；.flavor.info 产品为 wowf，当前部署目标为同一客户端目录。先前记录的 C 盘路径不是本次正在运行的客户端路径。
- 上一 Qt 候选为 `dist/tef-next-ui-width-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。本轮 APL 候选路径、校验值与验收结果见上文；默认窗口 1180×760，最大宽度 1280 逻辑像素。旧候选进程及历史产物均保留，未替换用户活动程序。
- Format 10 插件当前部署目录为 E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe。2026-12-06 20:36 全量部署前的25个插件文件已备份至 dist/deployment-backups/TEF_Format10_Probe/full-format10-deploy-20261206-203607/；部署后31个文件逐一与 experiments/tef-next-mvp/format10_lab 的相对路径及 SHA-256 一致。20:27 的 Format10Aura.lua 单文件历史备份仍保留于 dist/deployment-backups/TEF_Format10_Probe/audit-aura-20261206-202706/。游戏进程仍在运行，本轮没有 /reload，新版代码尚待客户端加载和实机验收。
- 本机角色插件清单显示至少一个角色配置启用了旧 `TEF_State_Lab`，另一个配置已停用；当前登录角色无法从进程信息确定。重载前须在当前角色确认旧信号源已停用、仅启用一个实验 AP 来源。未改动任何角色插件启用配置。
- 不删除 `TEF_State_Lab`、正式插件或旧版 AddOns；Qt 候选与正式 TEK 分开构建及存放，未操作正式程序。

## 用户阶段验收

重载前先核对当前角色只启用一个实验 AP 信号源，再执行 `/reload` 和 `/tef10probe settings`；实际页面、配置保存和状态变化仍待用户实测。后续还需完成法师／圣骑士法术书与名称核对、未学及被动状态、图标语义、AP断线方案编辑恢复、资源同步／取消和30分钟性能采集。完整步骤见[验收计划](TEST_PLAN.md)。仅在这些结果返回后，才能更新实机结论。

## 2026-12-06 移除正式 TEK 进程依赖

- 按用户明确要求，TEK Next 不再扫描、读取或依赖正式 `TEK-TEF.exe` 的存在与运行状态。已移除工作台启动前、候选选择前及末次输入复核前的正式版进程检查。
- TEK Next 仍使用自身 Format 10 观察、已保存方案、实时技能资格、游戏端运行意图与门禁、WoW 前台和采集帧新鲜度、物理输入保护、持久尝试锁及精确回执。`MaintenanceLease` 只限制 TEK Next 自身的实验输入实例，不连接正式 TEK。
- 本次未修改正式 TEK、正式 TEF 或 AP 协议。旧实验候选 PID `35456`、`35156` 已正常关闭；新候选使用原隔离工作区启动，PID `19540`，路径为 `dist/tef-next-no-formal-tek-gate-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `9A564CFAE8D9E2E7005A8CD9A6DB641E87E52C19A11163BF6730FB24E583E787`。PyInstaller 6.21.0 `onedir` 构建成功；未运行测试或 smoke test，也未实测游戏内派发。正式 TEK 保持运行但不再阻止该候选。

## 2026-12-06 普通派发输入保护调整

- 最新优先级审计日志 `tef-lab-20261206-230426-014db64a.jsonl` 共记录 23 条事件：候选为圣骑士 `SpellID 20163`；7 次游戏前台不匹配、2 次前台窗口与采集窗口边界不匹配、5 次人工按键仍按住、6 次等待新鲜帧、1 次松键宽限。没有 `priority_attempt` 或 `input_sent`，说明事件均在发键前被拦截。
- 确认 Format 10 观察器收到的是矩阵截图裁切边界，而输入保护拿它与完整游戏客户区比较，造成几何校验不匹配。现在观察帧身份记录完整客户区边界，矩阵截图仍仅用于读取信号。
- 按用户要求，TEK Next 的普通 `auto`／`manual` 派发不再执行输入保护预检和派发前输入保护复核；游戏端门禁、最新候选重算、尝试封存、持久审计、精确回执及异常抬键恢复仍保留。`semi` 半自动模式仍要求实际触发键和前台复核。
- 普通模式当前不再检查游戏前台或玩家物理按键所有权；Windows `SendInput` 会发给当时的前台窗口。此项为实验版行为，正式 TEF、正式 TEK 与 TEAP v3 未修改。
- 工作台按钮及状态文字已改为“半自动输入监控”，表示它只供半自动触发流程使用，不再描述成普通派发门禁。独立候选已构建于 `dist/tef-next-input-unprotected-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `75A41DDD855B93E1947A21803763E968650DE400091913DACF4636E8C4BDC2F7`；未运行自动测试、启动检查或游戏内验证，也未替换正在运行的工作台。

## 2026-12-06 普通派发前台目标校验恢复

- 用户确认此前没有实际施法。工作台按确认流程人工解除待决锁，`maintenance-pending-v1.json` 现已不存在；`maintenance-audit` 写入了 `maintenance_manual_unlock`，没有把旧请求记为成功或失败。
- 后续两次审计（23:20:47、23:23:06，北京时间）均记录 `input_sent=true`，但施法事件序号未匹配，请求进入 `AMBIGUOUS`；用户再次确认没有施放。当前前台观察显示魔兽不在前台。由于 Windows `SendInput` 始终作用于当前前台窗口，前台错误是最可能原因；审计没有保存两次发送瞬间的窗口句柄，无法对历史发送目标作绝对确认。
- 普通 `auto`／`manual` 模式现只保留游戏前台目标检查：验证前台进程及客户区边界与 Format 10 采集窗口一致，并在复核和末次发送前再次确认。人工按键占用和松键后新鲜帧门禁仍跳过；`semi` 仍使用完整触发键保护。该检查确保按键目标是采集的魔兽窗口。
- 新候选构建于 `dist/tef-next-foreground-target-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `A427A717759CF2D60B40C1222716E1F164BA0F434490C2C175A183DC82EE529E`。仅完成 PyInstaller 构建；未运行自动测试、启动检查或游戏内验证，也没有替换当前工作台。APL 当前可启动，但本轮没有自动启动它。

## 2026-12-06 23:26 再次未获得施法回执

- 新审计 `C:\Users\ASUS\AppData\Local\TEKNextQtWorkspace\priority-audit\tef-lab-20261206-232602-15e4c9ba.jsonl` 记录优先级方案圣骑士第三套、`SpellID 20163`、第1行、按键令牌6。23:26:02 写入 `input_sent=true`；公开施法事件序号保持13且没有匹配事件；23:26:06 回执转为 `AMBIGUOUS`，原因包含施法事件连续性或人工输入状态不明。
- 新持久锁位于 `C:\Users\ASUS\AppData\Local\TEKNextLab\maintenance-pending-v1.json`，请求号 `e32775d187094750a485cad71a40fd06`，状态 `PENDING`。这不是先前已人工解除的请求；本记录未清除此新锁，也未把它记为成功或失败。
- 当前运行中的工作台仍是旧 `tef-next-input-unprotected-20261206` 候选，而加入前台目标复核的新候选尚未启动。此次发送记录未保存发送瞬间的前台窗口句柄，因此不能证明按键实际落在魔兽还是其他前台窗口；前台误投仍是可能原因，不是已证实结论。
- 新候选需要在锁经核查处理、旧实验运行退出后实际启动，且魔兽处于前台，再观察目标复核与施法回执。未进行上述步骤，未声称派发已修复或通过实机验收。

## 2026-12-06 APL 未确认尝试解锁与重试修复

- 23:37 的优先级日志先因全局目标检查显示“友方或未知目标”；同一会话后续于23:41记录 `SpellID 20163` 的 `input_sent=true`，随后回执为 `AMBIGUOUS`。用户反馈焦点输入框出现字符“2”；日志未记录发送瞬间的窗口句柄，不能断言该字符落入哪个窗口，也不能把 `input_sent=true` 当作游戏施法成功。
- 活动持久记录原为 `C:\Users\ASUS\AppData\Local\TEKNextLab\maintenance-pending-v1.json`，请求号 `aa0f4cc5a7134d5c85d32710da256e23`，来源 `priority`、技能 `20163`、状态 `PENDING`。按用户要求已从活动路径移除，原 JSON 保存在 `maintenance-pending-v1.unlocked-20261206-235806.json`；不推断旧尝试成功或失败。
- `maintenance_dispatch.py` 不再把无目标／友方目标作为所有 APL 条目的全局阻断；仅显式选择敌对或友方目标的条目检查对应关系，`auto`、`self`、`ground` 不受该全局检查阻断。未知回执时保留当前候选；750 毫秒内未观察到施法起手则等待150毫秒并重试当前候选，只有精确成功回执才推进序列。
- Qt 与旧 Tk 工作台不再因历史 `PENDING` 记录拒绝新派发；持久尝试记录只作审计。前台目标复核仍保留，以避免 `SendInput` 投向其他桌面应用。
- 最新独立候选已重新构建并启动：`dist/tef-next-apl-dispatch-retry-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，PID `27104`，SHA-256 `CC7A88E9C0C8F6F0786023386C048956AB274E990A24B091A5330D859ECAED7E`。仅完成 PyInstaller 构建和进程启动核对；未运行自动测试、启动冒烟测试或游戏内派发验收。新候选的实际派发结果仍待用户实测。

## 2026-12-07 00:02 实机确认单次派发成功与持续派发缺口

- 用户确认游戏内派发成功。优先级日志 `C:\Users\ASUS\AppData\Local\TEKNextQtWorkspace\priority-audit\tef-lab-20261207-000223-cdd6eeb9.jsonl` 记录圣骑士第三方案的 `SpellID 20163`：请求号 `803d629ec07f40fc96f165f71a5b2e8d` 于00:02:25.721发送；同一 `castToken=6` 的施法成功事件于00:02:26.114匹配，序号7，回执为 `SUCCEEDED`。这是本轮首个有精确事件关联的实机派发成功证据。
- 成功后日志没有再次发送该技能。00:02:26.325 的策略诊断显示“本方案使用次数已完成”；工作区中的该行只有 `spellID: 20163` 与 `enabled: true`，未保存 `repeatCount`，而求值器默认次数为1。故当前证据证明单次派发成功，但不证明持续循环正常；持续派发被默认单次额度截断，待另行确定 APL 中重复使用次数的预期语义。
- 00:02:39.974 日志记录用户从工作台停止派发。该次测试没有修改方案次数配置，也没有据此声称连续派发通过。
- 本次成功记录更新了实机结论；此前关于未获得派发回执的历史记录保留为当时状态，不被改写。
- 回归补充：`maintenance_journal.py` 在损坏旧记录时不再以异常或持久锁阻断新请求；可读的旧未确认请求进入历史，不作为门禁。相关定向测试37项通过。实验测试除需 Qt 原生运行时的 `test_casc_resources.py` 外共856项通过、2项跳过；宿主 Python 无可直接导入的 PySide6 Qt DLL 运行环境，因此 Qt 专项未在本轮执行。正式仓库基线契约检查、TEF Lua模拟/TOC回归及根 pytest 均通过；具体命令结果见本轮提交记录。
