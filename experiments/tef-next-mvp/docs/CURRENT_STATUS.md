# TEF Next／TEK Next 当前状态

更新时间：2026-12-06

本文件是实验项目唯一的当前状态入口。Stage41 状态已归档至 [Stage41 历史交接](CURRENT_STATUS_STAGE41_2026-12-05.md)。本轮产品化实现尚待用户进行职业技能、图标语义和30分钟性能实机验收；没有把离线或构建结果写成实机通过。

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
- 2026-12-06 15:21:19—15:22:28（北京时间）新增17条 `priority_start_failed`，全部原因为“正式 TEK 正在运行或进程状态未知”。进程检查确认有两个正式版进程，路径均为 `dist/tek-eb68d44/TEK-TEF.exe`。这些启动请求在派发启动前即被拒绝，没有新的 `priority_armed`、候选求值或输入调用；源码门禁位于 `tek_next/qt_prototype/workbench.py` 的维护启动入口及 `tek_next/maintenance_dispatch.py:290`。本轮仍无 `attempt_sealed` 或 `input_sent`。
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
- 策略新增独立 `auraPresence` 条件，读取 AP 光环视觉观察并保留 `NATIVE_VISUAL` 来源及 `OBSERVATION_ONLY` 质量；身份仅对现有已验证映射（10157、22783）开放，过期、遮挡、冲突及未验证身份保持未知。`cdmBuff`／`cdmCooldown` 继续使用公开 CDM 观察，只有配置这些条件时才要求完整 CDM 分页。
- 光环和 CDM 在数据结构、类型选择和求值中分开；同一“使用”策略组内多个条件仍按 AND 求值，未知 CDM 不能被“光环不存在”覆盖。
- 每次输入仍需 `castGUID` 事件基线、持久身份封存、人工输入代次未变、前台和输入保护复核。只有匹配成功／失败终态才重新评估；状态未知、日志失败或回执歧义保留持久锁并停止后续输入。手动停止不删除在途锁。
- 本次改动及离线回归不证明游戏内实际派发；用户尚未手动验收。工作台和游戏的真实前台、门禁及输入状态仍须在当前客户端逐项检查。
- 本轮定向回归118项通过（增益求值、来源区分、优先级诊断、Qt持续维护、方案模型及分享码）；Qt 构建脚本中的界面回归54项通过；PyInstaller 独立目录构建及 `--smoke-test` 成功。随后复跑包含最新原生视觉端到端假输入器场景的相关集合101项通过，另17项方案模型／分享码测试通过。新候选为 `dist/tef-next-continuous-maintenance-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`3A25304FBC87ED1D46ED93634D219E7FDDEF2F8BD05DF764867D2861C5E22883`。以上均为离线证据，不代表游戏实机派发通过。
- 用户 13:24（北京时间）持续维护日志记录：工作台已启动 1 条增益条目，随后等待原因是 `公开状态未知：cdmBuff`；该日志没有 `maintenance_attempt_sealed` 或 `input_sent`，本次没有进入实际输入调用。尝试选择器会先验证 AP 帧新鲜度、职业／存活和游戏控制门禁，再求值策略，因此此阻断不是“AP 未接入”的证据；它落在 CDM 条件求值。当前条目把 `cdmBuff=false` 用作缺少 10157 光环的替代条件，但 CDM 观察为空时只能得到 UNKNOWN。应改为单独的 `auraPresence`（10157、不存在），并移除无意添加的 CDM 条件。原始观察日志已到 2 MiB 上限，最近原始帧较早，无法从它复原该次阻断帧的完整字段。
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
| Format 10 插件部署 | 31个文件与候选逐文件 SHA-256 一致；旧版目录已备份至游戏 `Interface` 下且位于 `AddOns` 之外 | 客户端进程运行中完成文件部署；尚未 `/reload` |
| CASCConsole 本机提取 | `wowf / 1.60.1.71309` 单 FileDataID 链路曾在本机成功 | 证明提取和转换链可行，不证明技能图标语义 |
| 法师／圣骑士完整目录及图标核对 | 待用户实机 | 必须逐项按游戏职业技能身份人工对照 |
| 30分钟 TEF／TEK 性能 | 待用户实机 | 本轮无实机性能结果 |

## 当前部署与旧版保护

- 实际运行客户端已由进程路径及 `.flavor.info` 核实为 `C:\Program Files (x86)\World of Warcraft\_forever_`，产品 `wowf`、Build `1.60.1.71309`。
- 上一 Qt 候选为 `dist/tef-next-ui-width-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。本轮 APL 候选路径、校验值与验收结果见上文；默认窗口 1180×760，最大宽度 1280 逻辑像素。旧候选进程及历史产物均保留，未替换用户活动程序。
- Format 10 插件部署目录为 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`；完整插件部署时的旧目录备份位于 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\TEF_Format10_Probe.backup-20261206-104007`。此后对运行设置和 HUD 所改的三个 Lua 文件及后续 `RuntimeControls.lua` 均已增量部署并逐文件比对 SHA-256；相关备份位于 `dist/deployment-backups/TEF_Format10_Probe/merged-controls-hud-20261206-145711/`、`hud-settings-button-draggable-20261206/` 与 `hud-drag-handle-20261206/`。游戏进程仍在运行，尚未 `/reload`，因此最新菜单和 HUD 尚未由客户端加载或实机验收。
- 本机角色插件清单显示至少一个角色配置启用了旧 `TEF_State_Lab`，另一个配置已停用；当前登录角色无法从进程信息确定。重载前须在当前角色确认旧信号源已停用、仅启用一个实验 AP 来源。未改动任何角色插件启用配置。
- 不删除 `TEF_State_Lab`、正式插件或旧版 AddOns；Qt 候选与正式 TEK 分开构建及存放，未操作正式程序。

## 用户阶段验收

重载前先核对当前角色只启用一个实验 AP 信号源，再执行 `/reload` 和 `/tef10probe settings`；实际页面、配置保存和状态变化仍待用户实测。后续还需完成法师／圣骑士法术书与名称核对、未学及被动状态、图标语义、AP断线方案编辑恢复、资源同步／取消和30分钟性能采集。完整步骤见[验收计划](TEST_PLAN.md)。仅在这些结果返回后，才能更新实机结论。
