# Qt 原型构建与验收

## 环境

本机验证环境：Windows 11 x64、Python 3.14.5、PySide6 6.10.1、Qt 6.10.1、PyInstaller 6.21.0。依赖仅安装在 `build/tek-next-qt-venv`，不修改原 Tk 环境。可用以下命令重建：

```powershell
pwsh.exe -NoLogo -NoProfile -Command "python -m venv build/tek-next-qt-venv"
pwsh.exe -NoLogo -NoProfile -Command "& ./build/tek-next-qt-venv/Scripts/python.exe -m pip install 'PySide6==6.10.1' 'PyInstaller==6.21.0'"
pwsh.exe -NoLogo -NoProfile -Command "& ./experiments/tef-next-mvp/build-tek-next-qt.ps1"
pwsh.exe -NoLogo -NoProfile -Command "& ./experiments/tef-next-mvp/run-tek-next-qt.ps1"
```

默认构建脚本生成迁移工作台 `TEK-Next-Qt-Workbench`，默认运行脚本优先启动该可执行程序；没有构建产物时启动 Qt 工作台源码。Q1 模拟原型保留在 `qt_app.py`，不作为默认程序。

日常本机开发改用稳定源码启动器：双击仓库根目录的 `启动TEK-Next-Qt工作台.bat`，或直接运行 `experiments/tef-next-mvp/run-qt-source.ps1`。它不构建、不生成 `_internal`，依赖已装的 venv 与源码，改代码后下次启动即生效；独立 EXE 构建仍用于未装 Python 的机器。分工、实现要点与验证边界见[Qt 工作台稳定源码启动器](QT_SOURCE_LAUNCHER.md)。

目录式原型程序为 `dist/tek-next-qt-prototype/TEK-Next-Qt/TEK-Next-Qt.exe`，应保留同目录 `_internal`。源码启动入口为 `experiments/tef-next-mvp/run-tek-next-qt.ps1`。原型布局设置位于独立的 `%LOCALAPPDATA%/TEKNextQtPrototype/layout.ini`，不读取或覆盖 Tk 工作区。构建运行 `--smoke-test`，截图使用 Windows 平台真实窗口抓取；这不等于在无 Python 的另一台电脑完成验证。

## 许可证及交付

Qt for Python 提供 LGPLv3/GPLv3 和商业许可，实际发行前须根据所选许可核对 Qt 组件、动态库替换、许可文本及第三方声明；参考 [Qt for Python 官方许可说明](https://doc.qt.io/qtforpython-6/) 和 [第三方许可清单](https://doc.qt.io/qtforpython-6/licenses.html)。本地原型不是发布包，尚未完成法律或发行合规确认。目录式输出保留 Qt 平台插件和依赖，完整性、图片插件与其他 Windows 环境仍需后续验收。

## 本轮验证

运行 `experiments/tef-next-mvp/tests/test_qt_prototype.py` 检查三栏、诊断默认折叠和独立布局文件；打包脚本运行可执行文件启动检查。截图在 `dist/tek-next-qt-prototype/qt-preview-exe.png`，由打包后的程序实际渲染并抓取。本机输出目录共 118,460,304 字节，主 EXE 的 SHA-256 为 `854E2E807F86F85448CD45890E0E88836ED2966F638D1F624D6A15F9A48BF882`；实际确认包含 `qwindows.dll` 和 `qjpeg.dll`。真实配置、AP 和输入未接入，未进行多显示器、DPI、无 Python 机器及 30 分钟性能测试。

## 迁移候选

后续的独立工作台候选使用 `build-tek-next-qt-workbench.ps1`，输出到 `dist/tek-next-qt-workbench`，不覆盖 Q1 原型或 Tk。独立环境还需 `pillow`、`pywin32` 和 `pytest`；候选使用 `%LOCALAPPDATA%/TEKNextQtWorkspace`，手动导入 Tk 工作区或原版配置时只读来源。当前仍未完成全部功能迁移，不应作为默认工作台。

资源菜单可选择实验插件的资源清单，或把用户已提取的 BLP 转换到工作区的 `resource-cache`；仅使用公开且身份匹配的 FileDataID，缺图或冲突使用占位。资源清单路径保存在 Qt 独立布局设置中，下次启动时后台重新加载；不会自动访问 CASC，也不向仓库提交游戏原始资源。

2026-12-05 stage9 候选输出到 `dist/tek-next-qt-workbench-stage9/TEK-Next-Qt-Workbench`。Qt 定向测试26项通过，PyInstaller `--smoke-test` 通过；实验全量测试741项通过，另有25条警告。EXE SHA-256：`DB3A8518E77F496B132C7C0A44D03ECF35B529EF9A916DD84A2015ADD504B321`。程序已启动；增益单次实验输入保护仍需游戏内专项测试。

2026-12-05 stage14 候选输出到 `dist/tek-next-qt-workbench-stage14/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。构建时 Qt 定向测试29项通过，PyInstaller `--smoke-test` 通过。随后加入 Qt 级假输入器端到端回归，当前 Qt 定向测试30项、完整实验套件755项均通过，另有25条既有警告。EXE SHA-256：`3806F433227CFCB8E7FFEC40834D98AB2E70EFBC5D3BF2F1A3995C990F73EF0C`；测试增补未改变工作台运行代码。本机工作台已启动；Format 10 公开动作资格接入后真实游戏输入和战斗状态仍需实机验收。

本轮将默认启动和构建入口统一到迁移工作台。stage10 输出为 `dist/tek-next-qt-workbench-stage10/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，通过构建脚本中的 Qt 定向测试和 PyInstaller `--smoke-test`；实验全量回归741项通过，另有25条警告；根 README 回归262项及23个子测试通过，全部158个 Lua 文件通过 Lua 5.1 语法检查。EXE SHA-256：`B6B975024312A70E96E0E5076CD268CEF022B8AD2E28AF39FACD49F8392471F7`；已启动进程 PID 3108。真实 Format 10 连续采样、假输入器端到端对照、真实输入保护行为、DPI／多屏、30分钟性能及玩家实机验收均尚未完成；不得把打包启动或离线测试视为实机派发成功。

stage11 为策略条件类型原位编辑更新版，输出到 `dist/tek-next-qt-workbench-stage11/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。Qt 定向测试27项、实验全量回归742项通过，PyInstaller `--smoke-test` 通过；EXE SHA-256：`CB8384ECD226E6EF9E247AF115764ADFFEE0FFC64F68919F391CCDE612908046`；已启动进程 PID 36568。真实游戏内策略表现及输入保护仍需人工验收。

stage12 增加 Format 10 新鲜公开状态上的只读策略条件预览；原生视觉、缺失字段和过期帧不参与求值。输出到 `dist/tek-next-qt-workbench-stage12/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。Qt 定向测试28项、实验全量回归747项通过，PyInstaller `--smoke-test` 通过；EXE SHA-256：`7DBA5A8F57912E6DB9F15C11B4128DFE6926994168A01EE5A1F33023F61A5C26`；已启动进程 PID 11224。预览仅解释策略条件，不证明资格、优先级或真实派发。

stage13 增加增益维护逐项只读诊断，列出策略结果、公开技能资格、动作身份、按键唯一性及输入保护帧身份的阻断原因。候选保留 Format 10 原生视觉与自动输入链隔离；当前 Format 10 缺少单次实验要求的公开技能资格及输入保护帧身份，诊断明确显示这些缺口，不把有效观察当成派发许可。输出到 `dist/tek-next-qt-workbench-stage13/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`。Qt 定向测试29项、实验全量回归750项通过，PyInstaller `--smoke-test` 通过；EXE SHA-256：`7AFBE7ADAC3957ACE0001CF2F00D310C380B7AA374EFEDC8FF9C7D3D624FB249`；已启动进程 PID 5688。该候选的输入派发仍未完成游戏内验收。

stage16 接入 Format 10 游戏内控制区及 TEK 单次增益维护门禁：许可、信号开关、模式、自动启动、派发意图、门禁阶段与控制代次均独立编码；控制代次在初选、末次复核和持久锁中保持一致。游戏侧新增设置面板、每角色控制保存及空闲按键覆盖绑定；战斗中延迟应用绑定，检测到原生或其他插件冲突时拒绝绑定。手动模式可按既有契约脱战维护；自动模式要求公开战斗；半自动当前明确阻断，尚未接入按键边沿触发。缺失、损坏或互相矛盾的控制字段均不授权派发。Qt 定向测试30项、实验全量回归766项、根 README 测试262项及23个子测试通过；仓库466个 Lua 文件通过 Lua 5.1 语法检查；PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage16/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`5D337D97040519FD1A6BF4CA8DFA37B0D68F33B74946A28B580F8BFAD5F37487`；本机已启动，进程 PID 14580。游戏内控制面板、快捷键冲突检测、门禁状态变化和实机派发仍未验证；不得把离线测试与启动成功视为游戏实测。

stage17 接入半自动触发键的 Format 10 版本 2 字段，并让 TEK 单次增益实验复用既有物理键盘钩子：按下创建一次授权，抬起后保留 250 毫秒宽限；发键前仍核对 AP 控制代次、会话、技能候选、前台窗口、物理输入和触发授权。未设置、键位冲突、前台改变或授权失效都会阻断。版本 1 控制区仍可解码，但没有触发键，不能启用半自动派发。Qt 定向测试30项、实验全量回归771项、根 README 测试262项及23个子测试通过；差异空白检查及快捷键 XML 解析通过，PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage17/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`85B3C24F70CD8021EA78D96701C982638AA6FE77337D7D91A8ADA640D30EF6D0`；本机已启动，进程 PID 36624。游戏内半自动键设置、物理按下／抬起边沿、设置键冲突、真实派发与持续运行尚未实测；本实现只覆盖单次增益实验，未完成连续派发、完整 APL／技能组或成功回执。

stage18 加固半自动触发键所有权：触发键必须在游戏基础绑定与临时绑定中均为空，并且不能与启停／开门／关门键重复；收到 `UPDATE_BINDINGS` 后重新检查。若键被占用或绑定状态变未知，Format 10 将触发键编码为未设置并增加控制代次，TEK 会在条件判断和末次复核中拒绝在途派发。Lua 模拟测试覆盖绑定占用、运行时冲突、代次递增及冲突解除后的恢复。Qt 定向测试30项、实验全量回归771项、根 README 测试262项及23个子测试通过；PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage18/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`BF469730062F56838E9607CFEDFD7FDEE1E77B0B7D2F957F44FA56200350E153`；本机已启动，进程 PID 31428。仍未做游戏内快捷键、半自动按下／抬起、AP 代次刷新及实际派发验收。候选链路仍仅用于单次增益实验，不代表完成连续运行、一般优先级 APL 或技能组派发。

stage19 将 Format 10 的动作目录公开资格接入策略条件状态，并同时用于只读预览及单次增益实验判定：`usable` 使用公开可用与资源状态，`range` 使用公开范围，`cooldown` 使用公开就绪值取反，`learned` 使用明确已学状态。多个同 ID 动作只有在状态全部明确且一致时才参与条件判断；缺项、冲突和未知保持未知。该映射不读取原生视觉颜色。新增合成测试覆盖四种条件及重复动作冲突。Qt 定向测试30项、实验全量回归775项、根 README 测试262项及23个子测试通过；PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage19/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`43D32354025DB6155BDBCD91CA6C4F488B3AD1412393F1BD8EC391BD8C0B5DF9`；本机已启动，进程 PID 29340。该映射只是一个策略条件堵点的修复；优先级／列表循环／技能组通用执行器和游戏实测仍未完成。

stage20 修正策略求值中的公开环境条件：确切整数码距不再误报未知；失控条件使用三态逻辑，未知不再误判为正在失控；公开目标类型加入中立，并解析完整目标公开属性供诊断；单次增益执行复用策略预览的 Format 10 公开状态解析，接入目标类型、目标距离、可见敌人数、指定半径敌人数和失控条件，同时继续用已保存的配置分页校验 CDM 身份、数量与代次。原生视觉颜色和奥冲阈值未接入自动输入。新增回归覆盖距离、目标属性、中立目标、失控未知及真实求值入口。实验测试748项通过、2项跳过；Qt 定向测试30项通过；根 README 测试262项及23个子测试通过；22个 Format 10 Lua 文件通过 Lua 5.1 语法检查，差异空白检查通过。PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage20/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`E4924E9173EB45C12B742ED2905146EF0F9E09132A2C322806DCC0B04D642F02`；本机已启动，进程 PID 36156。以上为离线回归及本机启动证据，尚无游戏内派发证据；完整优先级／列表循环／技能组运行时、精确回执关联、目标属性策略编辑与实机性能验收仍未完成。

stage21 在 Qt 优先级推荐页增加整份方案的只读候选预览：按顺序显示每个直接技能条目的策略和公开资格结果，并指出首个条件满足、ID 与唯一按键明确的候选。格式 10 缺字段、技能身份重复、按键冲突、技能组、目标扩展和抢占语义未迁移时显示具体阻断原因，不发输入。实验测试753项通过、2项跳过；Qt 定向测试31项通过；根 README 测试262项及23个子测试通过；PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage21/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`CC13CC81EC3E4940D49B4A25C767C1CAEFB20CDD4DDBD58EF24510BD0B9F1948`；本机已启动，进程 PID 36688。预览不代表实际输入。接下来仍须把经过验证的候选接入输入保护单次执行，再完成回执关联、普通序列／优先级／技能组连续运行、完整动作类型和实机验收。

stage22 在 stage21 的只读优先级预览上增加用户手动启动的一次性优先级派发入口。入口只接受已保存、启用且当前选中的优先级方案，按职业核对当前技能条目；候选接入既有前台、输入保护、AP 新鲜度、游戏端许可／模式／门禁、按键唯一性、末次状态复核、请求日志和持久待核查锁。一次最多发送一项；没有精确成功回执时保持锁定，不自动推进或重试。新增假输入器端到端 Qt 回归。实验全量测试755项通过、2项跳过；Qt 定向测试32项通过；根 README 回归262项及23个子测试通过；`git diff --check`、Python 编译及 PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage22/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`684C5F2B4CDFD99F35F7CDFA0D3BA78ED7E670817955871BEEA9E8D9611549FD`；本机已启动，进程 PID 33928。以上仅证明离线假输入器路径和可执行文件启动，未证明游戏内发送或成功回执；完整 APL／固定序列／技能组连续执行、精确回执关联及实机输入验收仍未完成。

stage23 补齐 Format 10 施法事件采集中的两个缺口：注册此前漏掉的 `UNIT_SPELLCAST_SUCCEEDED`，并新增 `UNIT_SPELLCAST_SENT` 事件种类3；发送事件按实际 API 参数位置读取技能 ID。事件仍使用原有序号和8条环形历史，不改格位和帧长。TEK 能区分观察到的发送事件与成功事件，但两者目前都不带可与桌面尝试证明相同的请求身份，因此仍不能作为精确成功回执或授权连续推进。实验全量测试755项通过、2项跳过；Qt 定向测试32项通过；根 README 回归262项及23个子测试通过；139个受版本控制的 Lua 文件通过 `lupa.lua51` 的 Lua 5.1 `loadstring` 语法检查；`git diff --check`、Python 编译及 PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage23/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`66A4554F65DE56B7560DBB68FC2DCFF149EB33E85B6BF34DE3A1EDBCE8243C2C`；本机已启动，进程 PID 35776。未进行游戏内事件订阅、输入或施法成功实测。

stage24 将事件序号作为一次性优先级请求身份的一部分：派发决策必须包含有效事件基线；同一请求的发送前复核若发现事件序号变化则失败关闭。持久待核查记录与审计日志保存请求来源和事件基线，以便后续诊断；这些字段不证明事件由该请求产生，不触发解锁或推进。新增缺失基线阻断、事件序号变化阻断及持久记录测试。实验全量测试756项通过、2项跳过；Qt 定向测试32项通过；根 README 回归262项及23个子测试通过；139个受版本控制的 Lua 文件通过 `lupa.lua51` 语法检查；`git diff --check`、Python 编译及 PyInstaller `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage24/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`339E96B892C0AA7D7B7AB0577B9DC09550BE1F97BE44F19818AF27A135E5C219`；本机已启动，进程 PID 36852。尚未进行游戏内事件、请求关联或真实输入验收。
stage25 在 Format 10 事件记录中增加短期 `castGUID` 身份令牌：AP 只对公开字符串分配单调令牌，不向 TEK 传送或持久化原始 GUID；事件记录扩为8字节，继续占用原事件区保留格位，不改变矩阵尺寸。TEK 同时兼容旧标记213（无身份）与新标记214，并在优先级单次尝试后检查事件序号连续性、同一技能起手及同一令牌终态。旧身份、丢失事件、玩家干预、会话改变或技能冲突都会进入歧义锁定；观察到成功／失败只写入诊断，不解除跨进程持久锁，也不授权下一次派发。当前只完成回执观察，尚未实现连续优先级推进、列表循环／技能组推进，也没有真实游戏内验证。测试与构建数据待本阶段完整回归后补录。
stage25 验收记录（2026-12-05）：Qt 独立 Python 环境全量实验回归794项通过、25条既有 Pillow 弃用警告；构建脚本内 Qt 定向回归33项通过；项目根回归262项及23个子测试通过；139个受版本控制的 Lua 文件通过 Lua 5.1 语法检查；`git diff --check`、Python `compileall`、PyInstaller 构建与 `--smoke-test` 通过。候选路径 `dist/tek-next-qt-workbench-stage25/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`706E882923249475FD5EDDE992E2F0DE3B9C9C13CD1EB48849ACCCD314235FFF`；已关闭 stage24 实验进程，当前 stage25 进程 PID 6444。窗口实看为正常工作台，因未发现可见游戏窗口而显示 DISCONNECTED；没有进行游戏内施法事件、真实输入或连续派发验证。原正式版 TEK 未停止或替换。

## 2026-12-05 stage36：优先级技能组连续派发

优先级方案现在能以父条目优先级进入技能组，并保留组内执行游标。组内技能仍通过单次输入保护、持久待核查记录和精确 `castGUID` 回执；失败不推进，成功接续下一步。整组完成后才扣除父条目次数。修复组内第二步及之后末次复核使用原始序号导致单条列表验证失败的问题；每个新组步骤绑定当前施法事件序号。添加两步技能组假输入器测试，验证第一步成功后第二步确实被派发，并在第二步成功后结束整组。

验收：实验项目全量回归835项通过、25条既有 Pillow 弃用警告；项目根完整 pytest 回归1060项通过、2项跳过、25条警告及23个子测试通过；构建脚本内 Qt 定向回归39项通过；139个受版本控制的 Lua 文件通过 `lupa.lua51` 语法检查；`compileall` 和 `git diff --check` 通过；PyInstaller 构建与 `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage36/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`17B0F7481D5A235240C169C7D0F0AF9DEA0C77FB7881641A3F5E0BD47422FEFC`，运行进程 PID 22328。实验插件24个源码文件已备份并部署到 ``E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe``，源与目标逐文件 SHA-256 一致；备份位于 `dist/deployment-backups/TEF_Format10_Probe-before-stage35`。未重载游戏，未实测游戏内派发、战斗门禁或切换目标；正式 TEK 未停止或替换。

## 2026-12-05 stage37：技能组目标切换结束处理

补上技能组在目标代次变化、且方案只有一个技能组时的完成态短路。目标切换使组状态机完成后，现在直接返回 `COMPLETED`，不再继续读取不存在的下一行并误报 UNKNOWN。新增固定列表回归覆盖该边界。

验收：实验项目全量回归836项通过、25条既有 Pillow 弃用警告；项目根完整 pytest 回归1061项通过、2项跳过、25条警告及23个子测试通过；构建脚本内 Qt 定向回归39项通过；139个受版本控制的 Lua 文件通过 Lua 5.1 语法检查；`compileall` 和 `git diff --check` 通过；PyInstaller 构建与 `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage37/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`0CA90595A59839BA473A17D11938F5BA032B26875964CB94711B1408CFE0347F`，运行进程 PID 29372。该修复只涉及桌面执行状态机；游戏目录中的实验插件与源码仍逐文件一致，未重载游戏，未实测游戏内派发、战斗门禁或切换目标；正式 TEK 未停止或替换。

## 2026-12-05 stage38：条件重触发

优先级推荐和列表循环开始支持原版“条件重触发”语义：只有策略条件明确不满足时才重新武装，条件未知不改变额度；精确成功回执才消耗一次触发。重复施法条目在配置次数完成后消耗；技能组父策略在首个组内步骤精确成功后消耗，组内技能按各自策略记录。额度有界，超限时失败关闭。每目标、每战斗、抢占和紧急语义仍未接入。

验收：实验项目全量回归841项通过、25条既有 Pillow 弃用警告；Qt 构建专项39项通过，包含假输入器下成功、失败、回执身份不匹配和技能组的验证；项目根 pytest 262项及23个子测试通过，TEF Lua 模拟393项通过，TEK unittest 249项及插件 unittest 2项通过，基线契约检查通过；159个 Lua 文件通过 Lua 5.1 语法检查；Python 编译和 `git diff --check` 通过；PyInstaller 构建及 `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage38/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`119DAAE768FE960669F4CBCAB36BAEA13572ECF5478F154FCCD7BC5EFD6DC978`，进程 PID 28824。已关闭 stage37 实验候选；正式 TEK 未操作。游戏内条件变化、成功回执及重触发仍待实机验证。

## 2026-12-05 stage39：每战斗触发

优先级推荐和列表循环接入 `trigger=combat`，支持本条目额度及按技能共享额度。派发前要求当前策略满足、战斗状态明确为战斗中；成功额度关联候选时记录的战斗代次。只有观察到明确脱战后再进战才开启新一轮；未知状态不推进代次。列表循环在脱战时停留等待，不越过当前条目。额度总数与条件重触发共用256条上限，超限失败关闭。每目标触发、抢占与紧急语义仍未接入。

验收：实验项目全量回归851项通过、25条既有 Pillow 弃用警告；Qt 构建专项42项通过；项目根 pytest 262项及23个子测试通过，TEF Lua 模拟393项通过，TEK unittest 249项及插件 unittest 2项通过，基线契约检查通过；159个 Lua 文件通过 Lua 5.1 语法检查；Python 编译和 `git diff --check` 通过；PyInstaller 构建及 `--smoke-test` 通过。候选路径为 `dist/tek-next-qt-workbench-stage39/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`87B894E3DCD4975068E99AF44F6F8A68CA9C04507BF7525078689C56D1CD1767`，进程 PID 23448。已关闭 stage38 实验候选；正式 TEK 未操作。游戏内脱战／进战边界、成功回执及跨战斗额度仍待实机验证。

## 2026-12-05 stage41：配置入口与工作台派发开关

TEF Format 10 实验插件新增光环／CDM观察配置面板，可从 `/tef10probe obsui` 直接打开，或从 `/tef10probe settings` 控制页进入。面板分别管理最多16项光环和16项 CDM观察配置，按当前角色暂存并显式保存；未定义或身份不明的项目继续保持未知，关闭面板不会暗中保存。新版插件部署到 `E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`，25个源码文件与实验源码逐文件 SHA-256 一致，部署前副本保存在 `E:\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe.backup-20261205-observation-ui`。游戏尚未 `/reload`，因此面板的游戏内交互与配置实际采集效果仍待复核。

TEK Next 工作台标题栏增加“启动优先级派发／启动列表循环”开关。它只启动当前选中、已保存且启用的方案；运行后同一按钮变为“停止派发”。尚未选中可派发方案时按钮禁用。该控件复用已有运行入口、门禁、输入保护和精确回执，没有单独增加发键路径。

验收：实验全量回归821项通过、2项跳过、25条既有 Pillow 弃用警告；派发开关与 Format 10 插件定向回归14项通过、1项因平台依赖跳过；`git diff --check` 通过。stage41 可执行文件位于 `dist/tek-next-qt-workbench-stage41/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `89D75ABAA766475880A5FAD873E0B55AEF4141DEC7D4F16F74FC80D91F13141C`，当前进程 PID 31480。窗口辅助树确认标题栏开关存在；由于尚无选中方案，当前呈禁用态。实机派发、游戏 `/reload` 后的面板保存／采集、职业切换及长期稳定性仍未验收。正式 TEK 未替换，TEAP 线格式未改。


## 2026-12-05 Stage41 收口复核

历史 Stage39 记录为实验851项通过，Stage41 记录为821项通过、2项跳过。收口时对基线提交 `640e29d75a3ec74ff544c01c9b60daf02e4c2359` 的实验测试目录执行收集得到866项；当前同一路径实测873项通过。Stage41原记录缺少完整命令和测试清单，无法还原其823项与866项之间的43项差异。详见[当前状态与交接](CURRENT_STATUS.md)。

当前源码已构建至 `dist/tek-next-qt-workbench-stage41-closure/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`7EF6DEF15BD763EDC796A718E85EA2D607BB2B02D1D99DC7ED9F23CD3A3BD922`。Qt专项47项通过，PyInstaller `--smoke-test` 成功；候选未人工打开验收，也未替换正式TEK。实验套件873项、根回归262项及23个子测试、Lua 5.1语法解析164个文件通过；另有25条 Pillow 弃用警告。

游戏目录仍部署25文件旧版，源码为29文件；本轮未更新部署、未执行游戏内 `/reload`。新版面板、职业恢复、派发及30分钟观察均待实机验收。构建与离线测试不能证明游戏内功能通过。

## 2026-12-06 窗口宽度约束候选

最新 Qt 候选默认窗口为1180×760逻辑像素，最大宽度限制为1280逻辑像素，并按当前屏幕可用宽高收缩；恢复已保存几何后也会重新约束窗口位置和尺寸。输出位于 `dist/tef-next-ui-width-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`F95C551DB84A4DEC5714C1FDB770924CE4763F4C999FC623AAC04315C768BD4D`。Qt构建专项49项通过，PyInstaller构建和 `--smoke-test` 通过；候选已启动，但真实显示器尺寸、高 DPI 和三栏布局仍待人工检查。旧 Stage41 记录保留为历史证据，当前状态以 [当前状态清单](CURRENT_STATUS.md) 为准。
