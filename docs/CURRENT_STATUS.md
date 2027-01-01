# Tactic Echo Forever 3.0.0 当前状态

## 2026-12-25 战斗中移动信号修复与无控制台源码启动器图标缓存对齐

两项迁移遗留问题修复：① 游戏端 `PublicState.lua` 的移动字段优先取公开布尔 `IsPlayerMoving()`，仅在接口缺失或非公开时回退 `GetUnitSpeed("player")`；此前战斗中 `GetUnitSpeed` 被 secret 化导致 `移动` 恒为 255（20922「奉献」站定条件不派发的根因），脱战才出现 0/1。② 无控制台源码启动器 `qt_workbench_launcher.py` 的 `REPO` 由 `parents[3]` 修正为 `parents[1]`（迁移后少一级目录，日志与 `PYTHONPATH` 曾落到 `G:\`）；`qt_prototype/assets.py` 源码分支共享图标缓存的 repository 由 `parents[4]` 修正为 `parents[2]`，使源码启动与 EXE 一样复用 `local-data/resource-cache`（71619 Build 344→600 条映射、165→189 个 PNG），解决无控制台启动获取图标不全。新增 `tests/test_format10_probe.py` 战斗公开布尔用例与 `tests/test_source_launcher_icon_cache.py` 3 项路径／缓存契约测试；定向回归 58 passed，`tests` 全量 `2522 passed, 3 skipped, 1 failed`（唯一失败为 HEAD 既有基线 `test_cast_tail_handoff_preheats_then_fires_at_wake`），`pythonw.exe --smoke-test` 退出码 0。已部署游戏端 `PublicState.lua`（SHA-256 `eaafae5f…`）至 `E:\World of Warcraft\_forever_\Interface\AddOns\Tactic Echo Forever`，`verify_format10_deployment.py` 校验 TOC 35 项缺失与不一致均为「无」；游戏内仍需 `/reload` 后实机复验站定派发。

## 2026-12-25 使用策略规则组间改为 OR

按用户选择的「全局统一改成 OR」方案，把「使用策略」多个规则组之间由 AND 改为 OR；组内条件仍为 AND，跳过策略仍为 OR 且优先，跳过状态未知时不授权。`evaluate_row`（`tactic_echo_console/maintenance_preview.py`）新增对称三态 `_or`（True 优先、无 True 时有 None → None、全 False → False），空使用策略集仍视为允许；优先级派发、列表循环、技能组父策略、维护诊断与只读预览均统一走 `evaluate_row`，一处生效。同步更新 6 处界面文案（`workbench.py` 三处、`inspector.py`、`main_window.py`、`editors.py`）。

这是相对原版 2.5.0 的主动语义偏离，会**放宽所有已保存 APL 行**的使用策略门禁（例如智慧／愤怒圣印的两条规则现为 OR，挂智慧圣印且法力回到 70–100 即可切愤怒）。`tests/test_original_strategy_differential.py` 的多组 use 差分用例改为逐组合断言手算 OR 三态期望，并保留原版单向下界对照（跳过与原版一致、原版 AND 满足时 OR 必满足）；`tests/test_maintenance_preview.py` 新增组内 AND／组间 OR、空使用策略与跳过未知不授权用例。

验证：定向回归 235 passed；全量回归 `2518 passed, 2 skipped, 2 failed`，其中 `test_predispatch.py::test_cast_tail_handoff_preheats_then_fires_at_wake` 为 HEAD 既有基线失败，`test_qt_workspace.py::test_qt_pause_preserves_group_quota_and_stop_is_not_reset` 为并发时序、单跑通过；`py_compile` 与 `git diff --check` 通过。重建固定路径 EXE（Qt 回归 186 passed、冒烟通过，SHA-256 `081f8fd21359da98500600769a330b46f83f74aa565e81ce847c61ad31d96d72`）并启动控制台 PID 10220 / 31768；本轮仅改桌面端，游戏端插件未改动。已知限制：仍待游戏内 `/reload` 解决 10 档色阶错配，否则 mana 全 `None` 时圣印规则 1 仍为 UNKNOWN；改动未提交、未推送。

## 2026-12-25 HP／MP／职业能量改为 10% 十档

按用户要求把 AP 矩阵中自身生命（1771）、当前资源（1772）、法力（1773）由 20% 五档改为 10% 十档，与目标生命（1791，原已十档）统一；四项仍各占 1 格，未新增格位，也没改动协议、布局或采集坐标。游戏端 `Format10Resources.lua` 改为统一创建 10 点 Step 色阶曲线并交 `UnitHealthPercent`／`UnitPowerPercent` 原生染色；桌面端 `format10_observer.py` 三项解码 `count` 改 10、`strategy_preview.py` 的 `count` 统一 10、`band_selection.py` 中 `health`／`resource`／`mana` 的 `BAND_COUNT` 改 10，Qt 档位控件与条件能力说明同步使用十档。`RESOURCE_BANDS[10]` 沿用既有 Lua／Python 逐值一致色阶（目标生命已在用），来源与质量保持 `NATIVE_VISUAL`／`OBSERVATION_ONLY`，未知仍为未知；旧的 5 档边界（20 的倍数）均为 10 档边界，已保存 `min`/`max` 无需迁移，原选中一档 `[20,39]` 在新界面展开为相邻两档 `[20,29]`、`[30,39]`。

验证：定向回归 59 passed（含 Lua 曲线 10 点断言、观察者 1771／1772／1773 十档解码、条件求值与真实 Qt 十档控件）；全量回归 `2515 passed, 2 skipped`，3 项读条尾窗时序用例在全量并发下失败，单独复跑 2 项通过、1 项为 HEAD 既有基线失败，与本次改动无关；Lua 5.1 语法与 Python 编译检查通过。已部署游戏端 `Format10Resources.lua`（SHA-256 `c8706aa2380e079915b80aa09e6f067d2a4038ec25158c5681f8bea986cda787`），`verify_format10_deployment.py` 校验 TOC 35 项无缺失、无不一致；重建固定路径 EXE（SHA-256 `a1a32f5f6fc4f8096899402ebf4278d84051f5a3687e8ccad542993629cbda49`，Qt 回归 186 passed、冒烟通过）并启动控制台。客户端运行中但尚未 `/reload`，十档实机显示与条件求值待用户重载后验证；色阶更细可能令采样噪声下 UNKNOWN 概率略升，不作精确百分比宣称。

## 2026-12-25 TEC 键位与资源库三项界面调整

按用户反馈修订桌面程序：① 删除工作台标题中的「独立草稿」后缀与 `editors.py` 说明中的同名词，草稿保存与未保存提示等运行契约不变；② 软件设置-HUD 增加键位字号（6～20 号整数，默认 11）与主图标内 3×3 九方向位置（左上／上中／右上／左中／居中／右中／左下／下中／右下，默认左上，允许与模式按钮重叠不避让），经 `HudController` 保存至 `hud/keycap_font_size`、`hud/keycap_position` 并即时应用；③ 技能与资源库「动作栏技能」分类同时展示动作栏技能与宏，独立「宏」分类仍保留，条目来源标签不变。新增 `tests/test_keycap_settings_and_library.py` 14 项，全量回归 `2515 passed, 4 skipped, 27 warnings`，35 个 Lua 5.1 语法与 278 个 Python 编译检查通过。已重建固定路径 EXE（42,608,773 字节，SHA-256 `52fc1908df890d883d14a4de449f0e1e2cdeb72c9b5b771e375a72134827963a`，`build_info.json` 版本 3.0.0），186 项 Qt 回归与冒烟通过，两个桌面快捷方式仍指向该固定路径；游戏端插件未改动，无需重新部署。实机显示与交互待用户测试。

## 2026-12-25 3.0.0 构建、快捷方式与游戏端部署

按用户要求完成构建与部署：独立程序 `dist/tactic-echo-console/Tactic Echo Console/Tactic Echo Console.exe` 构建通过（186 项 Qt 回归与 `--smoke-test`，SHA-256 `ec5a6281edfe5dfc9a768f9228ad06d4ee133eedfd0fc4a448fd5a4106fd4f97`，`build_info.json` 版本 3.0.0）；桌面新建 `Tactic Echo Console.lnk` 并把原 `TEK-Next-Qt-Workbench.exe - 快捷方式.lnk` 重定向到新 EXE。游戏端 `D:\Games\World of Warcraft\_forever_\Interface\AddOns\Tactic Echo Forever` 旧 2.5.0（部署前 54 文件）已与 `archive/tef-2.5.0/Tactic Echo Forever` 完整快照（150 文件）核对一致，逐字节相同的重复备份已于清理审计后移除，随后替换为 3.0.0 的 38 个文件，部署校验器报告 TOC 声明 35 项缺失与不一致均为「无」。部署后全量回归 `2501 passed, 4 skipped, 27 warnings`。客户端未运行、未 `/reload`，实机显示、点击与 SendInput 待用户测试；详见[3.0.0 迁移说明](MIGRATION_3.0.0.md)与[3.0.0 基线](baselines/tef/BASELINE_3.0.0.md)。

## 2026-12-25 实验主线产品化迁移至 3.0.0

将 `experiments/tef-next-mvp` 实验主线升格为正式代码：游戏内插件目录与 TOC 更名为 `Tactic Echo Forever`，桌面程序更名为 `Tactic Echo Console`，版本递进至 3.0.0；旧 2.5.0 完整快照归档至 `archive/tef-2.5.0/`，实验历史资料归档至 `archive/tef-next-mvp-history/`。`/tef10probe` 命令、SavedVariables、桌面数据目录保持兼容；新程序底层输入模块迁入 `tactic_echo_console/tek_io/`。源码迁移与离线验证结果见[3.0.0 迁移说明](MIGRATION_3.0.0.md)与[3.0.0 基线](baselines/tef/BASELINE_3.0.0.md)。

## 2026-12-25 Format 10 AP 信号框美化与交互改造

公开字节调色板改为四色相族 256 色、视觉语义色与资源档位色阶改为高对比多色阶，Lua 与 Python 逐值一致且两种 gamma、容差 ±2 下唯一可解码；AP 矩阵原点改为客户区 `(20,20)` 物理像素，桌面采集新增 `FORMAT10_X/Y` 且格式 9 原坐标不变；移除原独立 `TEF10DispatchHUD` 及 `runtime hud` 命令，AP 信号框改为 `Ctrl+左键` 启停（默认开启，外框鲜绿／琥珀／灰三态）、`Ctrl+右键` 进入运行设置，无 Ctrl 或 Secret 状态一律阻断点击以防误触，外框 1 物理像素不覆盖采样区；同时调增 Qt HUD 主技能图标键位提示字号（8→11）与黑色阴影（偏移 1→2、透明度 210→235）。离线 Lua／Python 与部署一致性校验已完成，客户端实际显示与点击尚需游戏内 `/reload` 后实机核对；详见[Format 10 AP 信号框美化与交互改造](FORMAT10_AP_BAR_VISUAL_REDESIGN_2026-12-25.md)。

## 2026-12-25 连击点实机复验与 0～5 六档区间

用户 `/reload` 后实机复验：新会话 519 帧公开状态中 478 帧出现 `连击点观察`（质量 PUBLIC、职业码 4、数值 0／1／2、最大值 5），2098「刺骨」的 `公开状态未知：comboPoints` 归零，出现 4 次「策略满足，但技能当前不可用」与 4 次输入尝试（`INTERFACE_ACCEPTED_GAME_PENDING`／`WAITING_PUBLIC_RECEIPT`），无精确 `SUCCEEDED` 回执，因此仅确认信号与策略求值通过，不宣称实机施放成功。随后按用户要求把 `comboPoints` 编辑界面改为 0～5 六个单值档位的连续多选（`band_selection.py`、`band_range_picker.py`、条件弹窗与内联编辑器），选择结果写回既有 `min`/`max`；求值仍兼容 0～10 旧配置，超出 0～5 的旧阈值不擅自高亮或改写。详见[Format 10 条件信号接入说明](FORMAT10_CONDITION_SIGNALS_2026-12-25.md)。

## 2026-12-25 潜行者连击点按原版技术文档接入 AP

按原版 1.1.11／1.1.12 技术文档，在实验 Format 10 游戏端新增 `Format10ComboPoints.lua`（读取潜行者公开 `UnitPower(ComboPoints)`，编码到零基 `p[1506..1512]`），桌面端 `format10_observer.py` 解析校验、`strategy_preview.public_state()` 构造带来源质量记录；`comboPoints` 升级为 `PUBLIC`、仅潜行者全部模式可新建，按 0～10 整数含边界求值并保留 `连击点来源 PUBLIC`。Secret、缺失、非整数、越界、非潜行者或离线裸注入均保持 UNKNOWN，当前资源 5 档仍表示能量百分比而非连击点。新增 `tests/test_combo_points_signal.py` 5 项与 `tests/test_combo_points_qt.py` 2 项真实 PySide6 交互；项目本地 venv 全量回归 `2487 passed, 3 skipped, 1 failed`，唯一失败仍为 HEAD 基线既有的读条尾窗时序用例。未改正式 TEF／TEK 或构建产物，离线与离屏 Qt 测试不代表实机派发验收。详见[条件能力注册表](CONDITION_CAPABILITY_REGISTRY.md)。

## 2026-12-25 目标分类／生物类型／是否玩家／死亡状态接入策略

将已解码的 Format 10 公开环境页 1 拆为四项 `PUBLIC` 条件：`targetClassification`（7 种分类）、`targetCreatureType`（14 种生物类型）、`targetIsPlayer`（玩家／NPC）、`targetDead`（已死亡／存活），全部模式可新建，来源与求值保持三态；页缺失、过期、4095 或未定义生物类型编码均保持 UNKNOWN。枚举与中文标签统一由能力表 `values` 提供，Qt 条件弹窗、内联编辑器、策略摘要及旧版编辑器同步接入；新增 `tests/test_target_details_conditions.py` 5 项与 `tests/test_target_details_qt.py` 2 项（真实 PySide6 交互）全部通过。项目本地 venv 全量回归 `2479 passed, 3 skipped, 1 failed`，唯一失败仍为 HEAD 基线既有的读条尾窗时序用例；`py_compile` 与基线契约检查通过。详见[条件能力注册表](CONDITION_CAPABILITY_REGISTRY.md)。（同日稍后已按原版 1.1.11／1.1.12 文档新增 Format 10 连击点公开观察页，`comboPoints` 升级为潜行者 `PUBLIC`，见本文件顶部条目。）

## 2026-12-25 四类 Format 10 条件信号接入 TEK Qt 技能策略

按统一条件能力注册表接入四类实验 AP 信号：

- 生命／资源／目标生命档位：新增 `health`、`resource`、`mana`、`targetHealth`（`NATIVE_VISUAL`／`OBSERVATION_ONLY`，仅 `priority`／`list` 消费，`public` 与 `maintenance` 不消费并保持未知）。
- 目标施法／可打断／时长：新增 `targetCasting`、`targetInterruptible`、`targetCastDuration`、`targetCastRemaining`；时长允许 0–10 秒小数，区间保守三态。
- 每目标触发 `trigger=target`：在 `priority`／`list` 启用，以公开 `目标代次` 规范化为 `SELECTION:<n>` 实现原版选择周期回退层（每周期单次消费、256 容量、身份未知阻断），不推断目标实体 GUID；GUID 优先层保持未接入。
- `enemies` 区间计数：状态改为 `PUBLIC`，保留精确计数并新增公开区间 `enemy_bounds`，按保守三态比较。

同日追加 HP／MP 档位连续多选控件（未选默认白色、选中主题高亮，点两端选中间，写回 `min`/`max`），并按 Format 10 阶梯曲线修正档位唯一归属边界（如实际 40 只属于 `[40,59]`），使滞回阈值 `0..39`／`80..100` 与各档位比较全程无 UNKNOWN。随后审计修正区间点击状态机：`QAbstractButton` 先翻转再发出 `clicked(checked)`，旧实现把点击后的集合当作点击前集合导致无法选中／扩展／缩回；现由 `band_selection.next_selection()` 按点击前选择与 `checked` 计算新区间，并在写回 `min`/`max` 时阻断 `textChanged` 回写，避免清空选择后被反向同步重新全选。新增 `tests/test_format10_condition_signals.py` 6 项、`tests/test_band_selection.py` 5 项、`tests/test_band_range_picker_qt.py` 3 项（真实 PySide6 点击／高亮／`min`/`max` 双向同步）通过，更新注册表、优先级与过时的条件数量断言（12→20）。项目本地 venv（`build/tek-next-qt-venv`，PySide6 6.10.1）在 `QT_QPA_PLATFORM=offscreen` 下全量回归 `2472 passed, 3 skipped, 1 failed`；唯一失败 `test_predispatch.py::test_cast_tail_handoff_preheats_then_fires_at_wake` 在 HEAD 基线同样失败（`2457 passed, 3 skipped, 1 failed`），属既有时序问题。`py_compile` 与基线契约检查通过；未修改 Lua、正式 TEF／TEK、构建产物或部署，离屏 Qt 测试不代表实机派发验收。详见[接入说明](FORMAT10_CONDITION_SIGNALS_2026-12-25.md)与[条件能力注册表](CONDITION_CAPABILITY_REGISTRY.md)。

## 2026-12-24 奥冲 CDM 身份变化定位（400574→400573）与原链路恢复验证

按 `VERIFIED_AURA_PIPELINE.md` 复刻 CDM 四格链路到临时插件：初版按历史 `400574` 匹配报 `NO_400574(scanned=22)`；`/tefdye list` 显示奥冲 CDM 条目为 `cdmID=199342 spellID=400573`，即客户端 CDM 目录身份由 400574 变为 400573（与光环 ID 一致）。切到 400573 后，4 层奥冲下四格全部亮绿，状态 `400573 applications=SECRET secret=true|OK`，Secret 值原样交 `StatusBar:SetValue` 由原生控件染色。12-22 起退化根因确认为 CDM 身份变化，已更新 `Format10Arcane.lua`（CDM 匹配 400573 并兼容历史 400574，诊断码 8 改为 `NO_400573`）、`format10_observer.py` 与测试，部署游戏端并重建单文件工作台；待游戏内 `/reload` 后做奥冲条件派发实机复测，本次修改不自动授予派发资格。详见[实测报告](奥冲四组四层原生染色对照实测_2026-12-24.md)。

## 2026-12-24 奥冲四组×四层原生染色对照实测（原生路线判定不可用）

临时人工观察插件 `arcane_dye_probe`（不接 TEK QT、不写 Format 10 payload）对 `400573`／`400574` × `HELPFUL`／`HARMFUL` 四组、每组 1～4 层同轮染色，并以 `400589 HELPFUL` 作阳性对照。4 层奥冲在身时 `/tefdye` 为 `ready=true buttons=20 error=nil`，`/tefdye aura` 为 `400573:PRESENT applications=4 secret=false`、`400574:NIL`、`400589:PRESENT applications=0 secret=false`，`/tefdye scan 400500 400700` 仅命中 400573 与 400589。面板前四行按钮全不渲染，仅阳性对照行显示 4 格且未亮绿条。判定：原生 `AuraContainer.includeSpellIDs` 对 400573 两向过滤均不匹配，原生 C 染色对奥冲不可用；当前客户端公开光环 API 可读出层数 4，跨场景稳定性待验证，不得据此直接接入派发或放宽 NULL 语义。报告见[奥冲四组四层原生染色对照实测](奥冲四组四层原生染色对照实测_2026-12-24.md)。

## 2026-12-23 奥冲层数原生染色交接（已提交同步，下一步四组对照待实施）

路线 1（原生 C 染色）已部署 `HELPFUL 400573`（1777–1781）与 `HARMFUL 400573`（1782–1786）同轮对照，按钮数=10。实机结论：原生染色机制在战斗中正常（同会话 `400589 HELPFUL` 163 帧中 85 帧 True、`12536 HELPFUL` 10 帧 True），但 `400573` 两组十格战斗内 227 帧全 False，公开 API 全 `16 PUB_NIL`，CDM 四格全 `None`；四次战斗→脱战切换首帧 CDM 稳定解出 4 层，证明战斗中确有层数。已排除像素解码、槽位启用与 HELPFUL／HARMFUL 方向；未排除 `AuraContainer` 的 `includeSpellIDs` 认 `400574` 而非 `400573`（历史上 400574 绑容器时未补启用，不构成有效对照）。下一步做 `400573`／`400574` × `HELPFUL`／`HARMFUL` 四组同轮对照；若全灭则回 CDM 400574 条目本身或按 `UNKNOWN` 处理，不放宽 NULL 语义。游戏端 SHA-256 `401d41b8...`／`d3aa5c0c...`，固定路径 EXE `2676d9bd...`（`build_info.json` commit 仍为构建时 HEAD `daba6e9`）。交接文档、证据表、回退与边界见[奥冲层数原生染色交接](奥冲层数原生染色交接_2026-12-23.md)。

## 2026-12-23 奥冲光环层数条件派发异常排查（CDM 优先顺序修正，待实机验证）

21:44 复测战斗内仍报 `12 NO_AURA_CACHE`。对照 12-21 正常版本（战斗内 60 级法师稳定解出 1～2 层、仅走 CDM），已将 `Format10Arcane.lua` 调整为 CDM 优先、公开光环 API 仅作兜底，区分 `14 CACHE_NOT_ACCESSIBLE` 与 `12 NO_AURA_CACHE`，并新增 `last_detail` 记录原始错误文本。奥冲＋观察器专项 45 passed；Lua SHA-256 `53e371f3...` 已部署，待 `/reload` 后战斗叠层复测。详见[排查报告](奥冲光环层数条件派发异常排查_2026-12-23.md)第七节。

## 2026-12-23 奥冲光环层数条件派发异常排查（战斗内 Secret 门禁修正，待实机验证）

21:36 复测日志显示脱战时 `CDM_VIEWER` 可正确读出 2／3 层，进入战斗立即失败，定位到本轮新增的 `issecrettable`／`canaccesstable` 前置门禁误否决了含 Secret 字段的公开缓存表。已移除前置否决、把公开光环 API 分支整体纳入 `pcall`，并把失败阶段细分为独立诊断码（12 `NO_AURA_CACHE`、13 `FORBIDDEN_AURA_CACHE`、14 `CACHE_NOT_ACCESSIBLE`、15 `OTHER`）。奥冲专项 44 passed；新 EXE SHA-256 `cbb19312...` 已重建启动，游戏端 `Format10Arcane.lua`（SHA-256 `344f0f96...`）已部署，待 `/reload` 后战斗内复测。详见[奥冲光环层数条件派发异常排查](奥冲光环层数条件派发异常排查_2026-12-23.md)第六节。

## 2026-12-23 奥冲光环层数条件派发异常排查（取证改动已部署，信号源待修复）

用户报告 `auraPresence(400573, 0..1)` 条件不能正常派发。配置核对确认条件已保存且「状态」留空属层数范围模式预期；实机诊断包显示四格通道 `奥冲观察.CDM层数阈值` 全帧为 `None`，游戏端公开诊断码为 `9`（`UNKNOWN_APPLICATIONS`）或 `11`（`SETVALUE_FAILED`），12-21 曾正常输出 1／2 层、12-22 起全灭。窗口按 0 层放行奥冲，尾部前瞻门槛 `cap=1` 改排队寒冰箭／奥术飞弹，顶层带抢占的奥冲又用停止宏打断该技能，形成失败循环。已补公开诊断码、准备失败退避重试、多 `400574` 子项选择与桌面三帧稳定，游戏插件与固定路径单文件工作台均已更新并启动（EXE SHA-256 `a40f80b6...`）；新会话诊断仍为 `9`／`11`，问题在客户端信号源，未擅自放宽 NULL 语义或 Secret 门禁。详细证据与修复选项见[奥冲光环层数条件派发异常排查](奥冲光环层数条件派发异常排查_2026-12-23.md)，路线汇总见[技术路线汇总](TECHNICAL_ROUTES.md)。

## 2026-12-23 单文件工作台窗口捕获修复与实机通过

同步远端 4 个提交至 `0c9e7c6`（含 43MB 单文件精简构建、241 实时动作图标页、HUD 紧凑化和蓝灯 15 秒窗口），按新脚本重建并部署游戏端插件（TOC 34 文件校验一致）。首次交付的单文件 EXE 因供应目录把 `windows_capture.pyd` 平铺，PyInstaller 收集为顶层扩展模块并遮蔽 `windows_capture` 包，运行时报 `WgcCaptureError`。`tek_next/prepare_wgc_vendor.py` 改为生成 `windows_capture/` 包目录布局并补回归测试后，Qt 回归 184 passed，EXE 42,261,686 字节、SHA-256 `bedb1d004ebfb19bbe722fcd515831bd3ff0f4147758d7d7cf17b1e9211597eb`。实机日志 `tef-lab-20261223-140723-d2419e69.jsonl` 显示 `format10_quality=OBSERVING / VALID`、`format10_public_state` 45 条、`WgcCaptureError` 0 次，用户确认测试通过。仅修复公开观察捕获链，未改变输入门禁或实机派发语义；完整记录见[单文件工作台 Windows 图形捕获失效修复与实机验证](SINGLE_FILE_WGC_FIX_2026-12-23.md)。

## 2026-12-11 自动攻击图标改为实时主手武器图标

用户指出各职业近战自动攻击图标均为其主手武器图标、每职业不同，要求以实时获取为准。此前工作台 HUD 对 6603 使用清单里的固定法术图标（`spell 6603 → fileDataID 135642`，蓝色拳套），与游戏内实际动作按钮图标不一致。本轮按公开 API 修正：

- 新增 `format10_lab/Format10AutoAttack.lua`：以 `GetInventoryItemID("player",16)` + `C_Item.GetItemIconByID` 读取当前主手武器图标 fileDataID，Secret／接口未知时保持 `UNKNOWN`，空手才回落 6603 默认公开图标；写入 Format 10 零基公开区 `p[1496..1505]`（标记 240）。已加入 TOC 与 `Probe.lua` 采集链。
- `AssetCatalog.lua`：`icon("spell",6603)` 优先采用实时主手图标，使资源清单里的 6603 指向真实图标，桌面“同步缺失图标资源”可缓存对应 PNG；`Format10Assets.lua` 把图标 revision 纳入清单重建判定，换武器后自动重新导出清单。
- 桌面 `format10_observer.py` 解码标记 240 页为 `fields['自动攻击图标']`（PUBLIC／UNKNOWN，不伪造图标）；`assets.py` 新增 `icon_file(fileDataID)` 按实时 fileDataID 直接取缓存图标；`workbench.py` 仅在候选为 6603、公开图标有效且观察帧新鲜时用实时主手图标，未知或过期仍回退清单映射。

验证：实验项目全量离线回归 **2184 passed / 2 skipped / 25 warnings**；构建脚本内 Qt 回归 **120 passed**；新增 Lua 采集／编码、观察者解码、HUD 图标选择测试全部通过。构建信息写入版本 2.5.0，`--smoke-test` 通过。最新候选 `dist/tek-next-qt-workbench/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe` SHA-256 `8a030e15ff33a10feaa6a5af96c89410c34db1f3f336d54b12299ec3d82bbfd7`。

游戏端 5 个文件（含新模块、TOC）已备份后部署到 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`，源／目标 SHA-256 逐文件一致；备份在 `dist/deployment-backups/TEF_Format10_Probe/20261211-autoattack-icon-before`。部署时游戏进程 PID 13624 仍在运行，未执行 `/reload`，因此新图标逻辑尚未在游戏会话加载；需脱战后 `/reload` 并在游戏内重新导出资源清单、于工作台点“同步缺失图标资源”后，才能实机看到主手武器图标。本轮为公开状态观察与图标显示，没有改变输入门禁或新增输入路径；实机图标一致性待用户重载后确认。

## 2026-12-11 高级运行生命周期接入（阶段二／三）

按 `docs/audits/2026-12-11/RUNTIME_LIFECYCLE_IMPLEMENTATION_PLAN.md` 完成阶段二与阶段三：在 `receipt_matcher.py` 新增只读 `interpret_observation()`，`Workbench.tick_priority/tick_sequence` 改为消费统一解释结构，原成功/失败/AMBIGUOUS 判据与各状态推进差异保持不变；`InputProtection.diagnostics()` 增加只读人工按键代次和观察帧新鲜度；诊断面板新增“运行生命周期诊断”，显示物理输入保护、`foreign_cast_observed`、`takeover`/停止宏/尾部窗口未接入及旧行为字段提示。没有新增服务、锁或自动输入路径，`condition_capabilities.py` 门禁未放宽。

离线模型在 `offline_queue.py` 增加 `adopted_cast_interleaving()` 与 `followup_preempt_target_boundary()`，仅由测试消费；产品代码仍不 import `offline_queue.py`。新增用户指引 `docs/audits/2026-12-11/MANUAL_LIFECYCLE_GUIDE.md`。`takeover`/`stopMacroSlot` 原始值仍不保留/不执行，作为单独配置兼容决策项保持现状。

定向离线回归 **1564 passed / 0 failed**（21 个文件，含 14 项新增用例）；实验项目全量离线回归 **2149 passed / 2 skipped / 25 warnings**（现有 Pillow 弃用警告）；构建脚本内 Qt 回归 **117 passed**，PyInstaller `onedir` 构建、构建信息写入与 `--smoke-test` 均通过。[最新Qt候选](../../../dist/tef-next-lifecycle-20261211/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) SHA-256 `401aaa17217e6adba0816c3b1a08da61bce7006abf747d53355459232fffae1a`（292 文件 / 281.9 MiB），未启动、未部署、未替换活动程序。

本轮证据仅为合成状态、原版 Lua 差分、假输入器、Qt offscreen 与启动冒烟，不代表实机施法、真实 SendInput 或游戏端接管验收。

## 2026-12-11 光环类型自动探测回填（配置面板一键）

诊断「当前 QT 为何不派发奥术冲击(1239700)」：审计日志显示优先级方案停在 `没有明确候选；存在状态未知的条目 1,4`，条目1(奥术飞弹 10212)与条目4(奥术冲击 1239700)的光环层数条件均返回 `光环层数未知：来源或质量不符合要求`。根因是奥术冲击观察光环 400573 的四条阈值 filter 混杂（threshold 1=HARMFUL、2/3/4=HELPFUL），`aura_stack_state()` 判同一 spellID 身份冲突→UNKNOWN；按契约 UNKNOWN≠FALSE 且不可跳过，整个方案停等。不是冷却/策略问题，也非远端合并回归（远端只改环境页键兼容）。

按用户选定「配置面板一键探测回填」施工：主线 `format10_lab` 新增 `AuraTypeDetect.lua`（由 TEF_State_Lab 探测模块移植，导出名仍为 `lab.AuraTypeProbe`）：`detect(spellID)` 用公开 `C_UnitAuras.GetPlayerAuraBySpellID().isHelpful` 经 `issecretvalue` 严格校验判定 HELPFUL/HARMFUL，任何受限/缺失/身份不符/不可见一律 UNKNOWN；新增 `unifyFilter(profile,spellID,filter)` 只把同一 spellID 全部阈值 filter 统一为探测值、不改 mode/threshold/unit、经完整 profile 校验。观察配置面板增加「自动探测类型」按钮：探测当前 spellID 成功后把该光环全部阈值 filter 统一到**配置草稿**，仍需用户显式暂存并保存；探测失败保持配置不变。探测值属 PUBLIC，只服务配置录入，不写运行时观察、不改 NATIVE_VISUAL／OBSERVATION_ONLY 标签、不参与资格判定。

新增 `tests/test_format10_aura_type_probe.py`(7项) 与 `tests/test_format10_probe_panel_integration.py`(2项)；全量回归 **2128 passed / 2 skipped**。为规避 `Probe.lua` 子串匹配脆弱点，模块文件名用 `AuraTypeDetect.lua`（导出表名不变）。

主线插件已部署到 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`，33 文件逐文件 SHA-256 一致（含新模块与更新后的 TOC）；部署前备份于 `dist/deployment-backups/TEF_Format10_Probe/20261211-probe-type-before`。[最新Qt候选](../../../dist/tef-next-probe-type-20261211/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) 已构建、写构建信息(2.5.0)、冒烟通过，SHA-256 `EF046365DAAF34CBEA097B69731A910A245EE680852A3AAD3E7385871B2744C2`（294 文件/288.4 MB），已启动 PID 952，旧实验候选已关闭、正式 TEK 未运行。

**实机待办**：客户端仍在运行，未 `/reload`。重载后打开观察配置面板(`/tef10probe obsui`)，在奥冲条目填 ID 400573 并点「自动探测类型」→暂存→保存，即可把四条 filter 统一（若奥冲当前在玩家身上且公开可探测）。探测要求光环此刻在玩家身上；否则返回 UNKNOWN、不改配置。奥术冲击恢复派发仍需实机验证。

## 2026-12-11 合并远端后候选（构建并启动）

拉取并快进合并远端 3 个提交至 `2d529fc`（TEFN 游戏内 UI 重设、Qt 工作台 UI 改造第三至三阶段、Qt 稳定性与 Format10 距离审计）。其中改动了 `strategy_preview.py`、`inline_condition.py`、`workbench.py` 等光环层数相关文件，构建前定向回归 `test_aura_stacks.py`／`test_aura_type_probe.py`／`test_qt_workspace.py` 共 130 项通过，构建脚本内置 Qt 回归 116 项通过，无回归。

[最新Qt候选](../../../dist/tef-next-candidate-20261211/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) 已构建、写入构建信息（版本 2.5.0）并通过启动冒烟，SHA-256 `7CF971CB256D44A3A8E39DB2C3E3D5002E8878AE82C892C49B7A7D60410DBF45`（294 个文件、288.4 MB，含 `tools/CASCConsole`）。已启动为实验候选 PID 20828，仅操作本项目候选，未关闭或修改正式 TEK，也未覆盖其他实验候选。

游戏端主线插件 `TEF_Format10_Probe` 已由源码目录 `format10_lab` 部署到 `C:\Program Files (x86)\World of Warcraft\_forever_\Interface\AddOns\TEF_Format10_Probe`，32 个文件逐文件 SHA-256 一致（覆盖 `ObservationPanel.lua`、`RuntimeControls.lua`、`AssetCatalog.lua`、`Format10Assets.lua`、`TEF_Format10_Probe.toc`，新增 `ConfigCatalog.lua`，其余 26 个本已一致）；部署前旧版备份于 `dist/deployment-backups/TEF_Format10_Probe/20261211-ui-redesign-before`（31 文件）。未触碰旧 `TEF_State_Lab` 及正式插件，只保留一个实验 AP 信号源。部署时游戏客户端仍在运行（PID 29312），未执行 `/reload`，新 UI 与派发行为尚未在游戏会话加载；实机派发与游戏内 UI 仍需用户重载后验证。

## 2026-12-10 通用光环层数候选

按用户「开始施工」落地通用光环层数（详见 [设计稿](UNIVERSAL_AURA_STACKS_DESIGN_2026-12-10.md)）：`auraPresence` 扩 min/max 参数且不限职业；新增 `aura_stack_state()` 把同 spellID 的连续阈值 1..N 聚合为精确层数，前缀真值成立、全灭为 0，缺层／乱序／重复／来源质量不符／过期均保持 UNKNOWN；QT 条件采用双模（填层数走范围、不填走存在性，旧配置兼容）。新增 `test_aura_stacks.py` 15 项。全量回归 `2051 passed / 2 skipped`，无 Lua 改动。

[最新Qt候选](../../../dist/tef-next-aura-stacks-20261210/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) 已构建并通过启动冒烟，SHA-256 `1EC45FAFF1739A06BCD94DE776FCB503383CC78D82E5DCB27567942D35C037A7`（293 个文件、288.4 MB，含 `tools/CASCConsole`）。构建前 Qt 回归 116 项通过；构建时无运行中的 TEK 进程，未覆盖或关闭任何活动实例。层数聚合与 QT 触发已于 2026-12-10 通过日志核对：阈值 1/2/3 全 HELPFUL 的观察呈现 `0→1→2→3→0` 完整递进（含归零回落），技能 `18809` 的光环层数条件在 3 层时触发派发、回落 0 层后停止；`priority_attempt` 只证明输入序列已发出，不代表游戏内施法成功。原临时文档 `ARCANE_STACK_PROBE_TEMP_2026-12-10.md`（标题自带"验证后删除"）的验证方法与结论已并入本条，其文档按用户决定删除，探针代码保留。

## 2026-12-09 有界滚动归档、组从头重来与复核补修

普通技能组某步回执未知时不再丢弃组运行对象：保留每战斗额度与触发记忆，只把步骤游标重置到首步并置 `phase="ARMED"`，不结算父额度；新建运行对象会把额度清零导致超发，因此不做。删除无读取点的 `review_group_runs` 暂存死代码。未确认回执仍不算成功、不推进步骤、不消耗成功额度，也不再隔离同一技能及包含它的技能组。

持久记录与问题库改为有界滚动加独立归档：在线账本只保留最近 64 条未确认记录（普通终态仍 512 条），更早记录追加到同目录 `.reviews.jsonl`；问题库满 1000 类时按「用户已归档优先、其次最旧」滚动到 `.archive.jsonl`，事件身份满 5 万条按最旧裁剪（只影响去重，不删问题）。归档写失败时不腾名额、退回拒绝新记录并保留错误提示，绝不静默丢弃旧诊断。2026-12-09 起列出问题滚动次数、裁剪事件数、归档条数与容量上限。

图标同步四项复核补修：进度窗口先建再触发同步、关闭被拒时清理并写审计、`convert` 结果不再丢弃、图标任务启动失败释放占位、资源索引区分 `missing/mismatch/corrupt` 并在「有映射无哈希」时记录一次诊断。HUD 推荐缓存键改为帧身份标量摘要（原 `repr(fields)` 单帧 463 微秒），调用方声明 `runtime_owned` 时不再重复深拷贝；策略与序列运行器仍复制，因为它们会推进观察与游标。

配置引用图标补齐：探针清单原来只含当前登录角色的法术书、动作栏、CDM 与光环集合，其他职业与方案引用的技能没有条目，界面因此常驻 `?`（实测清单 297 条、去重纹理 94，全部同步成功；Qt 导入配置引用 56 个法术，缺 31 个）。新增 `ConfigCatalog` 来源，只读扫描原版 `TEF_DB` 配置区的 `spellID`／`itemID`（跳过诊断与历史区），并入清单；解析不到图标的条目记为 `UNKNOWN` 且不把清单标为残缺。本机真实 `TEF_DB` 离线验证收集 50 个法术，此前缺失的 30 个中补齐 22 个，其余 8 个在当前 `TEF_DB` 中已不存在。仍需游戏内 `/reload` 重新导出并再次同步才能验证实际覆盖。

策略编辑区改为固定页脚：「使用策略／跳过策略／添加条件／编辑条件／删除」原先排在属性面板滚动内容最末，滚动策略列表后按钮被推到看不见的位置；现移到滚动区之外的面板底部，滚动策略树与内嵌条件区时始终可见，附分隔线。新增回归断言按钮全部在 `strategy_actions` 内且祖先链上不经过 `QScrollArea`。

完整实验回归 `2038 passed`（27 条既有警告）；基线契约、66 份 Lua 5.1 语法及 Python 编译检查通过。以上为源码与离线测量结果，未做游戏实机验证。

[最新Qt程序](../../../dist/tek-next-strategy-footer-20261209/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) 已构建并通过启动冒烟，SHA-256 `e099adfccfffd5038a83c66eee497761f329a8ca3b61d26757818b09b4760784`（292 个文件、283.4 MB，含 `tools/CASCConsole`）。已启动为实验候选 PID 14828，窗口标题“TEK Next Qt · 迁移候选”。旧候选 `tek-next-archive-review-20261209`（PID 9696）托盘使其未随窗口关闭退出，未强制结束；同一工作区不建议同时保存草稿，请从托盘“退出”后只保留新版。滚动归档、组从头重来、配置引用图标与固定页脚仍待实机验收。

[上一候选](../../../dist/tek-next-archive-review-20261209/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) SHA-256 `a2be389ba8a75592ef216ac420a07fe0cdc44b2f587d6d22d703f0ca34d60f85`。
## 2026-12-09 图标同步修复及取消历史技能隔离

按用户最新决定，取消独立未确认历史对同技能及包含它的技能组的隔离，覆盖普通APL、固定列表、技能组、增益维护和末次复核。原始记录、问题计数及真实未知结论保留；未知不算成功、不推进步骤、不消耗成功额度。当前在途、冷却、身份、新鲜度、前台、人工操作、频率、接口异常和持久化故障保护继续生效。无需先人工核查旧记录才能重新参与实时求值。

资源同步每次先刷新本插件公开目录，合并等待中的目录任务；修复失败后任务无法释放、旧Build结果污染及错误提示／进度收口，新增低频资源审计日志并纳入诊断包。本机真实缓存需求154个纹理，73个复用、81个转换、0个失败；五个代表技能在Qt中均能读取图标。详细证据见[图标同步恢复报告](ICON_SYNC_RECOVERY_2026-12-09.md)。

最终未过滤实验回归：2006项通过、1项跳过，27条既有弃用警告。此前同轮正式Python回归262项及23个子测试、原插件模拟393项、unittest的249项及2项通过；基线契约通过。本次不修改游戏端Lua及协议。新增测试补齐目标代次与施法事件身份，未取消这些必要条件来取得候选。

本条对应源码提交，不表示当前活动EXE已经更新。此前图标修复候选尚未包含最后的取消技能隔离修改；当前运行旧程序仍可能显示截图中的隔离提示，须使用包含本次源码的新构建验收。实际游戏派发及长期运行仍待实机验证。

## 2026-12-09 左上键位、后台托盘及芙丽莲图标

键位角标已改至主图标左上，最小模式为模式按钮保留独立空间，滚轮及修饰键缩写不截断。正常Qt程序点X默认隐藏到系统托盘，保留观察、草稿和已有本地运行意图；单击／双击图标或“显示工作台”恢复。真正退出使用文件或托盘菜单“退出TEK Next Qt”，继续执行原保存确认、输入保护和资源清理。托盘不可用时最小化到任务栏，不把窗口隐藏到无法恢复。

窗口、托盘和EXE复用正式TEK的 `tek/assets/tray-frieren.ico/png`，未修改正式版。已核对随包资源与原文件哈希一致，EXE具有图标资源；启动冒烟验证冻结程序能读取图标。

完整实验回归 `2000 passed, 1 skipped`（27条既有警告），专项151项、构建专项112项通过。正式Python回归262项及23个子测试、原插件模拟393项、unittest的249项及2项通过；基线契约、166份Lua 5.1语法及Python编译检查通过。本机Windows真实Qt托盘接口冒烟：托盘可用、图标有效、关闭事件被转为隐藏、后台定时器继续、窗口可恢复；没有连接真实输入器。系统托盘菜单的实际鼠标观感及游戏中的长期后台表现仍待用户验收。

[最新Qt程序](../../../dist/tef-next-tray-20261209/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) 已构建并通过启动冒烟，SHA-256 `55175DB4B2067C3841D7C6C779D3E36C80AFF03D5CC754775C2F8C5A5B07C803`。未替换当前活动程序。新版本及以后更新请通过明确“退出”入口关闭，不再以点X判断进程退出。

按用户要求，本轮将此前留存的全部源码及文档改动统一提交：包括[未确认回执独立收集与普通APL继续](UNCONFIRMED_REVIEW_CONTINUATION_2026-12-09.md)，不再将这些改动描述为未提交候选。未知仍不计成功，未确认历史不隔离同一精确技能及包含它的技能组，其他普通APL条目继续；普通技能组遇未知回执改为组从头重来且不结算父额度；接口及持久化故障保留系统保护。

## 2026-12-09 原版HUD交互与派发视觉迁移

已实现主图标本地启动／暂停、Ctrl组合键、点击／拖动区分、独立模式按钮、紧凑键位角标、240毫秒请求外圈及2逻辑像素下压。位置锁定与鼠标穿透分离，旧配置保留原合并行为；游戏状态圆点与Qt本地意图分别显示。完整键位在Tooltip及软件设置只读诊断保留。

普通请求采用金黄，只有记录明确携带队列标识才采用青蓝；当前实际记录无队列标识，青蓝只完成合成视觉测试。只读监听现有审计结果，不增加输入、门禁控制、APL求值或高频磁盘读取。原版右键单次技能请求不迁移。

当前工作区完整未过滤回归 `1995 passed, 1 skipped`；仅本轮HUD暂存快照独立回归 `1984 passed, 1 skipped`，均有27条既有警告。构建回归112项通过，PyInstaller及启动冒烟通过。正式Python回归262项及23个子测试通过，原插件模拟393项通过，unittest为249项及2项通过；基线契约、166份Lua 5.1语法和Python编译检查通过。受控Markdown英文自然语言启发式检查未发现可疑行。

[独立Qt候选](../../../dist/tef-next-hud074-20261209/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) SHA-256 `C0436851D4352EF6F9B18957FDF0B0B8C111A4B7AAFE6CCB13F0B95A45A9E6D1`；未替换活动程序。候选使用当前工作区，包含上一轮已存在的未提交回执整改，本轮独立提交不包含那些改动。[三模式Qt截图](../../../dist/tef-next-hud074-20261209/hud-three-modes.png)使用实际Qt窗口和明确的合成请求／图标，不是游戏实测证据。

原版依据、能力差异、设置迁移、窗口透明留白及待实机项见[HUD交互与视觉迁移说明](HUD_INTERACTION_PARITY_2026-12-09.md)。游戏前台点击、系统鼠标穿透、实际DPI及真实请求脉冲观感待用户验收。原内容布局尺寸保留，四周另加4逻辑像素留白避免发光裁切。

## 2026-12-09 异常分类与集中问题收集

已实现顶部问题计数、问题列表／详情、独立持久化、历史去重、诊断归档及Codex诊断包导出。明确原生发送前拒绝不再升级为游戏结果未知；无起手身份的终态必须满足人工代次和既有确认时间窗。精确已匹配起手的晚到回执保留处理。真实输入未知、部分发送、记录损坏及持久提交失败仍保留必要保护，问题归档不解锁。

本机136份历史文件中，2485条未确认日志对应26个请求，汇总为15类警告／错误；其中10181的一次请求占2460条日志。发生次数与原始日志条数分开，普通游戏失败记为信息。

实验完整回归 `1940 passed, 1 skipped`（27条既有警告），Qt构建回归 `108 passed`；正式项目Python回归262项及23个子测试通过，原插件模拟393项通过，unittest为249项及2项通过。基线契约、166份Lua 5.1语法及Python编译检查通过。全部260份受控Markdown的英文自然语言启发式检查未发现可疑行，新增文档另作中文检查；此项不是语义翻译证明。

[最新Qt候选](../../../dist/tef-next-issues-20261209/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) 已构建并通过启动冒烟，随附CASCConsole；SHA-256 `010CE4A28AD0FC43F0A02E01F4700521BF2A983EDCAF4AE98FDC58B5473D38B8`。未替换活动程序，实际游戏交错、问题窗口交互及派发仍待用户验收。[离线问题界面截图](../../../dist/tef-next-issues-20261209/issues-offline.png) 使用真实历史日志和无输入临时窗口，不是游戏实机证据；[本地诊断样例](../../../dist/tef-next-issues-20261209/codex-issues-sample.zip) 未上传。

完整依据及验收见[异常分类整改](ISSUE_COLLECTION_AUDIT_2026-12-09.md)、[388项路径索引](LOCK_PAUSE_WAIT_PATHS_2026-12-09.md)和[单槽生命周期分析](SINGLE_SLOT_LIFECYCLE_REVIEW_2026-12-09.md)。多在途隔离及未知后继续发送未实施。

## 2026-12-09 自动攻击状态确认

完整回归 `1925 passed, 1 skipped`，构建回归 `105 passed`，打包及启动冒烟通过；新版已在用户关闭旧窗口后启动，尚未验证实机攻击状态结清。

普通APL的6603新增独立公开攻击状态确认，不伪造施法成功。保留会话、目标、事件连续性、新鲜度和人工操作要求；核查或写入失败不自动解锁。说明、范围和待实机事项见[自动攻击状态整改记录](AUTO_ATTACK_STATE_CONFIRMATION_2026-12-09.md)。

## 2026-12-09 被动属性 UNKNOWN 与法术书目录整改

完整回归 `1921 passed, 1 skipped`，构建回归 `103 passed`，打包及启动冒烟通过。[Qt候选](../../../dist/tef-next-passive-qualification-20261209/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe) SHA-256 `1A5BF270398177E0C9ED316CFE60445180CFCFE4487C86F7D91BFE693027FAEA`；尚未替换当前工作台，新API实机及推荐待验收。

统一仅明确被动否决，未知保留诊断、不单独否决。已确认本机71346客户端与71309快照不匹配；用户重载后PALADIN目录已为71346，2495／20116／20925均为明确非被动。新增分类诊断、冲突保护、会话变化后台重载及公开精确ID属性查询。技术证据及实机边界见[技能资格矩阵](SPELL_ELIGIBILITY_MATRIX.md)。

## 2026-12-09 策略新增入口精简

候选：[策略精简 Qt 工作台](../../../dist/tef-next-strategy-slim-20261209/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe)；SHA-256 `ECE2C5E7FFB9845E7C586056F508FA2CE695A6DB0908137304856A1BFDF7DBAC`。PyInstaller 和启动冒烟检查通过，尚未替换活动程序；界面实测待验收。

新增菜单统一为五类12种战术条件；本技能可用、范围和冷却停止新建，旧条件不删除且保持求值。新增指定技能已学状态要求其他精确ID，增加只读默认资格和旧条件诊断，普通APL隐藏固定列表次数与跳过控件。完整实验回归 `1916 passed, 1 skipped`，末次构建回归 `103 passed`；基线契约与 Lua 5.1 语法检查通过。设计、原版依据和兼容边界见[条件能力注册表](CONDITION_CAPABILITY_REGISTRY.md)。

## 2026-12-09 晚到回执监听修复

未决请求暂停后继续只读监听，不重复超时或重发；空轮询保留最近事件证据。精确晚到终态可按原流程结清，已暂停运行仍需用户继续。完整回归 `1913 passed, 1 skipped`，构建回归 `100 passed`；细节及实机边界见[回执整改记录](RECEIPT_INTERLEAVE_LOCK_REVIEW_2026-12-09.md)。

## 2026-12-09 回执交错与锁定提示整改

其他技能事件不再抢先覆盖本次精确终态；没有本次回执的交错仍保留核查保护。正常等待与停止待核查现分别显示。隔离完整回归 `1911 passed, 1 skipped`；实机尚待验证。证据、用户决定和边界见[回执交错整改记录](RECEIPT_INTERLEAVE_LOCK_REVIEW_2026-12-09.md)。

## 2026-12-09 HUD 独立只读推荐

HUD 不再依赖运行候选报告的 Python 对象身份；独立读取封存运行方案及生命周期副本。实验全量 `1907 passed, 1 skipped`，构建回归 `98 passed`，真实游戏图标连续性待验收。设计、测试边界与验收步骤见[HUD 独立推荐整改记录](HUD_INDEPENDENT_RECOMMENDATION_2026-12-09.md)。

## 2026-12-08 自动攻击维护与项目本地图标缓存

- 最终候选：`dist/tek-next-attack-maintenance-20261208/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA256 `F3A14A9DC1FE2064717AA43069246867464C2F615659A2DC48C9E5154870733B`。构建及正常窗口启动完成。

- APL中存在已启用、非技能组的6603条目时，若公开自动攻击状态为False且当前有存活敌对目标，先评估6603以补开攻击；仍复用原策略、资格、回执、门禁和输入保护。状态True时不重复切换，其他技能照原优先级运行。停用6603不启用该维护；UNKNOWN不触发主动补开。
- Format10使用既有预留字节增加可选扩展：零基2225为标记218，2226为版本1，2227为状态0未知／1已开启／2未开启。游戏端使用公开 `C_Spell.IsCurrentSpell(6603)`，缺接口时回退公开 `IsCurrentSpell`；不改变矩阵尺寸或既有字段位置。旧插件不输出扩展时，新TEK沿用既有回退，不猜测实时状态。
- 本机图标缓存迁入 `local-data/resource-cache`，按产品／Build隔离；独立分发且没有项目目录时回退原工作区缓存。旧缓存首次迁移，PNG按内容摘要复用；技能、物品和CDM映射保存为各Build目录中的 `icon-mappings.json`，各职业映射累积并跨重启恢复。当前清单内的身份冲突仍保留未知，不靠文件名猜技能。
- 本机核查：神圣打击2495、审判20271、愤怒圣印20419、神圣之盾20925、迅捷审判1310994及奉献20116均有精确映射和现存PNG。旧图片存在但没有身份记录的部分不能凭空补映射，须再观察／导出一次对应职业清单。
- 实验完整回归1905项通过（27条既有弃用警告），新增自动攻击维护2项和映射跨重启1项通过；Qt构建专项97项通过。游戏端已部署并核对哈希，新信号的实机读取及自动补开仍待下次游戏 `/reload` 后验收。游戏美术、本地图标缓存和CASC工具不提交GitHub。

## 2026-12-08 最终候选与回归收尾

- HUD仅在魔兽进程位于前台时显示，离开游戏前台时隐藏；100毫秒显示检查只控制窗口可见性。三模式均显示主键位，矩形遮罩改为文字阴影。
- 自动攻击本目标已确认启动、没有其他候选时保留攻击状态图标，不新增发键。此前回执、鼠标绑定、冷却原生染色和诊断选项修改一并保留。
- 完整实验目录最终1902项通过，27条已有pytest／Pillow弃用警告。此前9项失败已按用户授权的未知资格语义更新测试预期，同时确认未知原值保留、明确False继续阻断；没有过滤测试。Qt候选专项97项、HUD专项4项通过。
- 最终候选：`dist/tek-next-hud-foreground-20261208/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA256 `A4624E573B5D769F9FF7587B71E5D31A020A69D0D8D7CBE54DB7886861BBE3E6`。构建、smoke test和正常窗口启动通过，当前PID6936。新HUD前台切换、自动攻击托底显示及跨显示器仍待用户实机验收。
- 游戏美术及CASC二进制只留本地；构建脚本自动复制本地CASC工具及运行依赖。正式TEF／TEK及AP协议没有改动。

## 2026-12-08 三模式图标HUD

标准260×108、简略156×60、最小44×44已迁移至Qt。模式循环、旧mini迁移、缩放、拖动及锁定穿透保持独立显示语义。HUD复用已有只读候选及本地技能／职业图标缓存；AP失效撤下旧推荐，施法只展示可确认区间。构建专项97项、新三模式专项3项通过；完整回归实际为1889通过、9项此前逐技能失控资格语义的旧断言失败，未过滤用例。构建及smoke test通过。截图、源码参照和未实机项目见[三模式HUD迁移记录](HUD_THREE_MODES_2026-12-08.md)。

## 2026-12-08 自动攻击回执修复

- 19:47:10实机日志确认6603通过鼠标上滚（编码21）派发，随后仅收到公开SUCCEEDED，缺少普通START使旧匹配器误判歧义。
- 新匹配器仅对当前请求6603接受基线之后、身份完整且本批唯一的公开成功，保留会话与事件连续性检查；普通法术仍要求起手／终态身份匹配。
- APL当前目标已接受6603成功后不重复推荐切换；沿用现有目标代次变化清理策略成功历史。此为本地启动确认记录，不宣称能实时识别玩家手动关闭攻击。
- 回执定向14项通过；隔离本地数据目录后Qt构建专项97项通过。未把实机待核查锁清除，也未将离线测试当作新版本实机通过。

## 2026-12-08 Qt HUD职业图标回退

- 保持三排布局：派发状态、实际APL推荐图标、问题。运行中按已保存运行方案求候选；不以编辑器当前选中的技能行代替推荐。
- 无候选时复用原版 `H:Refresh()` 的职业图集四列裁切。职业未知或资源尚未加载时显示默认占位图标，删除职业文字徽标。
- 公共名称索引将 `interface/glues/charactercreate/ui-charactercreate-classes.blp` 映射至 FileDataID `131146`；从本地 Forever `wowf/71309` CASC提取并转换成功，使用现有按产品和Build隔离、内容摘要去重的缓存。图集只留本地，不入库或打包。
- 手动“同步缺失图标资源”也包含该图集；HUD通过既有后台图像读取和内存缓存消费，不在绘制时扫描CASC。
- Qt构建专项97项及职业图集裁切／未知身份回退测试1项通过；尚未进行游戏实时HUD视觉验收。未修改APL条件、资格或AP协议。

更新时间：2026-12-08

## 当前状态：技能候选资格及适用性专项（2026-12-08）

- `Custom.Read` 的技能目标属性回退已与新版对照：公开 `GetSpellInfo` 范围、`IsSpellHarmful`、`IsSpellHelpful`、`SpellHasRange` 依次区分自身、敌方、友方；`IsSelfBuff` 只描述玩家效果，不当成施法目标。
- 新增四态单位范围解释 `TRUE/FALSE/UNKNOWN/NOT_APPLICABLE`。自我施法与用户显式 `self/ground` 操作不会把对当前 `target` 的范围颜色解释为真实超距；原始 AP `in_range` 留给显式策略条件，技能目标属性与用户目标操作分别保存。
- 精确动作身份、法术书公开元数据及产品／Build／职业一致性校验已接入；被动状态、逐技能失控资格、实际目标操作、地面落点、AOE 中心分别处理。全局失控探针没有替代原版逐技能 `GetSpellLossOfControlCooldownInfo(id)`。
- 尚缺 Format 10 逐技能失控资格字段，因此依现有未知保护规则，技能候选仍可能因该字段 UNKNOWN 而等待／阻断。地面与玩家中心／目标中心 AOE 无通用公开分类字段；有害地面技能也可能按原版 API 回退归为 enemy，不能视为已确认单位目标。
- 本专项定向差分、公开目录及 Qt 资格回归：`1322 passed, 2 deselected`。TEFN 全量过滤旧 HUD 断言后：`1884 passed, 2 skipped, 2 deselected`；未过滤全量运行则有 2 个与本专项无关的旧 HUD 测试断言失败（`class_name` 字段已随新版 HUD 移除；迷你尺寸断言仍为旧规格）。完整证据和逐项差异见[技能资格与适用性矩阵](SPELL_ELIGIBILITY_MATRIX.md)。
- 仓库基线契约通过；正式 TEF Lua 模拟 `393 passed`；根 pytest `262 passed, 23 subtests passed`；TEK unittest `249 passed`；TEF 验收包装 `2 passed`；Python 编译、`git diff --check` 与 166 个跟踪 Lua 文件的 Lua 5.1 语法检查通过。结果均为离线检查。
- 本专项没有进行游戏实机或真实输入验收，没有修改 AP 线协议，也没有构建／部署候选程序。正式 TEF、TEK 与 TEAP v3 未改。

## 当前状态：默认冷却门禁 Qt 候选已构建并启动（2026-12-08）

- 独立候选：[`TEK-Next-Qt-Workbench.exe`](../../../dist/tef-next-default-cooldown-20261208/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe)。PyInstaller 6.21.0 `onedir` 构建成功；SHA-256：`DB93C93D664BD611D27143A82524115BFE69CA1B9F697B7B740ACDAF9F089688`。
- 候选已启动，PID `25684`，进程路径核对与窗口标题“TEK Next Qt · 迁移候选”读取成功；使用默认 `%LOCALAPPDATA%/TEKNextQtWorkspace` 工作区。构建清单：[`candidate-manifest.json`](../../../dist/tef-next-default-cooldown-20261208/qt-candidate/candidate-manifest.json)。
- 构建过程没有运行自动化测试或 `--smoke-test`；启动后只核对了进程路径和窗口标题。未做游戏内派发验收，正式 TEK 进程未操作，原有 r1/r2 候选文件保留。

## 当前状态：TEK Qt HUD 信息层级优化（2026-12-08）

- 标准版固定三行：游戏模式与 Qt 启停状态、当前施法与当前派发、当前问题。简洁版只显示当前派发；原 `hud/mini` 偏好键保留，旧设置可继续使用。
- 当前派发来源改为持久待处理尝试记录，不再跟随编辑器选中的技能。输入接口已接受时标为等待游戏回执；输入阶段未确认、结果未知或记录不可读时明确显示核查状态。
- 当前施法只读取新鲜 Format 10 状态；普通施法／引导状态来自当前字段，技能名称仅在最新公开施法事件与当前施法类型吻合时显示，否则显示通用状态或未知。
- HUD 问题栏优先呈现待核查锁、输入保护故障、观察未启动／过期及当前运行阻断。固定窗口尺寸、超长文本省略并保留完整 Tooltip；编辑器选中技能不再冒充当前派发。
- PyInstaller 已生成最终独立 `onedir` 候选：[`TEK-Next-Qt-Workbench.exe`](../../../dist/tef-next-qt-hud-layout-20261208-r2/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe)，SHA-256：`5B842511E4542158E2CEF8AC4DA10222C43B4490D9E8D89C8BC53D5894BE8C4A`。候选没有启动；本次没有运行自动化测试或 smoke test。游戏窗口中的实际字号、位置、拖动和长文本显示待用户验收。实现见 [`hud.py`](../tek_next/qt_prototype/hud.py)、[`workbench.py`](../tek_next/qt_prototype/workbench.py) 和 [`software_settings.py`](../tek_next/qt_prototype/software_settings.py)。

## 当前状态：输入保护与异常管理专项（2026-12-08）

- Qt 普通 APL、固定列表／技能组和增益维护已共用调用前持久标记、调用后接口结果分类、回执状态记录及终态结清服务。漏接调用前持久记录回调时输入器不会调用；漏接调用后记录回调时结果标记为持久化故障并要求核查。
- 诊断明确区分未调用、接口原生发送前拒绝、Windows 接口接受但等待游戏回执、部分输入、输入异常、接口失败结果未知、精确公开成功／失败回执和关联歧义。接口接受不代表游戏施法成功。
- 终态审计或 journal 结清失败时不推进 APL 行、触发额度或技能组步骤。只有当前调用栈证明输入器未调用且持久记录可安全结清时，才允许重新评估；其他未知结果不自动重发。
- 输入恢复异常及物理监听停止异常均保持阻断；工作台不能假报停止。程序强制退出后的 `INPUT_CALLING`／`INPUT_UNKNOWN` 继续要求用户核查，不自动解除。
- 实验完整回归：`1867 passed, 2 skipped`，耗时 `34.96s`；失败边界定向回归 `179 passed`。Python `compileall` 与 `git diff --check` 通过。测试使用假输入器、合成公开回执、磁盘写入故障和 Qt 离屏界面；未调用真实 `SendInput`，未连接游戏测试。
- 具体源码证据、原版对照、问题分级、测试覆盖及实机边界见[输入保护与异常管理专项审计](TEFN_INPUT_PROTECTION_EXCEPTION_AUDIT_2026-12-08.md)。

## 当前状态：原版 Runtime 生命周期专项（2026-12-08）

- Qt 运行流程区分新启动、暂停、继续、停止、显式重置、保存、方案／职业切换、AP 状态失效、目标代次变化、异常停止及人工核查。保存／运行身份变化不会悄悄套用旧方案历史。
- AP 会话变化不清除普通 APL 的触发、使用及方案身份；它重置目标代次比较基线并让每战斗额度等待明确脱战基线。目标代次重新绑定时不把会话计数器归零误认作目标切换。
- 同一 AP 会话内只有新鲜、有效的目标代次变化才会清除目标作用域的 APL 历史。存在未决输入时等待精确回执；未知结果继续受持久人工核查锁保护。人工内置 CD 历史单独保留。
- 离线事件回放和 Qt offscreen 操作覆盖暂停／继续、保存、停止、重置、草稿身份、AP 断线恢复、会话重建、目标切换、目标变化期间的未决尝试及人工核查。对照及操作矩阵见[Runtime 生命周期对照与验收记录](TEFN_RUNTIME_LIFECYCLE_MATRIX_2026-12-08.md)。
- Qt 当前无法从 Format 10 独立确认游戏世界代次；AP 会话变化不作为世界变化。目标代次是 `PLAYER_TARGET_CHANGED` 计数而非目标 GUID，不能提供严格每目标语义。
- 实验项目完整回归：`1856 passed, 1 skipped`，27 条 pytest／Pillow 弃用警告；生命周期定向回归 `180 passed`。仓库 README 检查：基线契约通过、TEF Lua 模拟 `393 passed`、根 pytest `262 passed, 23 subtests passed`、TEK unittest `249 passed`、TEF 验收包装 `2 passed`、Python 编译通过，166 个跟踪 Lua 文件通过 Lua 5.1 语法解析，`git diff --check` 通过。
- 以上为离线、原版 Lua 差分、Qt offscreen 或测试桩结果；验收包装没有连接真实游戏输入。未进行真实客户端生命周期验收，未修改正式 TEF、正式 TEK、TEAP v3 或 Format 10 协议。详细步骤及边界见[Runtime 生命周期对照与验收记录](TEFN_RUNTIME_LIFECYCLE_MATRIX_2026-12-08.md)。

## 当前状态：原版技能组生命周期专项（2026-12-08）

- 对照实际原版 `SkillGroups.lua`、`APL/Custom.lua`、`Sequence.lua`、`Runtime.lua`，分别处理父策略额度、组内步骤历史、组轮次、组消费、暂停和取消；没有把技能组当成普通固定列表循环。
- 修正父 `edge/combat` 额度过早在第一个组内技能成功时消费的问题：现仅在完整组结束且至少一次精确成功后结算。全部明确跳过、维持条件退出、目标中断和取消不冒充父策略成功；组内步骤继续使用独立精确成功历史。
- `ListLoopRun` 增加明确终态记录；显式停止／异常退出恢复父行并清除未完成组游标，报告为取消，不推进父额度。Qt 总派发开关暂停则保留匹配方案的组游标和触发状态，重新启动后继续；存在未确认输入结果时仍由持久尝试锁阻止恢复。
- 预览期间活动组使用运行器副本，不推进实际组内游标；目标代次明确变化时清除旧目标消费，活动组按中断终态收口；未知代次不猜测目标身份。
- 原版 Lua 差分、Python 合成状态、Qt 假输入器覆盖多轮成功、全部跳过、组内与维持 UNKNOWN、父策略 FALSE/UNKNOWN 重触发、取消、暂停恢复、重置、目标变化和预览无副作用。详细对照见[原版技能组生命周期对照](ORIGINAL_SKILL_GROUP_PARITY.md)。
- 技能组定向回归：`test_list_loop.py`、`test_priority_preview.py`、`test_original_runtime_lifecycle.py`、`test_qt_workspace.py` 共 `175 passed`；实验目录完整回归 `1839 passed, 2 skipped`，25条现有 Pillow 弃用警告；Python `compileall` 通过。
- 测试为离线／假输入器证据，不证明实机派发、实机目标变化或运行稳定性；Format 10 目标代次也不等于稳定 GUID。
- 仅修改 `experiments/tef-next-mvp`；没有改正式 TEF、正式 TEK、TEAP v3 或 Format 10 协议，没有连接真实游戏输入。

## 当前状态：策略历史与触发额度差分（2026-12-08）

- 已依据原版 `Tactic Echo Forever/APL/Custom.lua`、`SequenceUsage.lua`、`Sequence.lua` 修改并验证实验版历史状态。触发键隔离来源／职业／方案，且同一命名空间贯穿输入前初次、刷新和末次复核；普通 APL 不读取固定列表的重复数及使用额度；只有 `ReceiptMatcher` 接受并由运行态接受的精确成功才写入 `succeeded`。
- 人工公开成功只更新已配置技能的内置 CD时间，不冒充 APL 成功。新启动／重置清除额度、固定列表使用记录及精确成功历史，保留人工内置 CD记录；暂停／恢复保留历史。完成列表后重新启动也会清理运行额度。内置 CD技能目录改为按已保存配置快照和职业缓存，无效旧配置不进入监听列表。
- 边沿条件只在运行期间观察到明确 FALSE 时重新武装；UNKNOWN 保留已有额度。每战斗额度仅用已知战斗状态变化推进。AP未提供可供每目标额度使用的精确目标身份，实际路径保持 UNKNOWN，不以目标代次、名称或存在状态猜测。
- 原版 Lua 与离线模型差分及相关模块定向回归 `1259 passed`；实验完整回归：`1827 passed, 2 skipped`，25条现有 Pillow 弃用警告。基线契约通过；TEF Lua 模拟 `393 passed`（含372个 Lua 策略场景及84项来源／身份检查）；仓库 pytest `262 passed, 23 subtests passed`；TEK unittest `249` 项通过；TEF 验收包装 `2` 项通过；Python compileall 通过；166个受跟踪 Lua 文件通过 Lua 5.1 解析。验收包装使用模拟对象，不是游戏内真实发键。
- 未执行游戏内验证、实机性能测试或输入测试；未改 AP 协议及数据来源，也未修改正式 TEF／TEK／TEAP v3。对照矩阵见[原版 APL 语义对照表](ORIGINAL_APL_PARITY_MATRIX.md)，完整历史模型与限制见[策略历史与触发额度等价记录](ORIGINAL_HISTORY_QUOTA_PARITY.md)。

## 当前状态：普通 APL 策略语义对照与修正（2026-12-08）

- 本次只施工实验版普通优先级 APL 的配置解释、策略／候选预览及原版 Lua 合成差分；没有重构技能组状态机、运行生命周期、AP协议、Qt界面，也没有扩大输入能力。
- 对照并实际执行正式源码 `APL/Custom.lua`、`Conditions.lua`、`PublicConditions.lua`、`Engine.lua`、`State.lua`。已覆盖 `CleanRows`、`CleanStrategies`、`SampleStrategies`、`StrategyCondition`、`CheckStrategies`、`Sample`、`Check`、`Evaluate`、`ConditionView`、`Audit`、`Explain` 和引擎 `Refresh/Evaluate/Ledger/Invalidate` 的职责边界；细节见[原版APL语义对照矩阵](ORIGINAL_APL_PARITY_MATRIX.md)。
- 修正普通 APL 行的缺省启用和无效配置处理、三态未知／假诊断、默认技能资格未知时的顺序回落、无目标但范围状态未知的阻断、原版不接受 `targetType=neutral`，以及优先级入口不把固定列表 `repeatCount/usagePolicy` 当作次数限制。
- 固定列表末次复核显式使用列表模式，原有列表次数与每目标／每战斗门槛继续保留。该次普通 APL 原版差分施工时未加入冷却默认资格；后续 2026-12-08 用户决定已由独立默认冷却门禁覆盖，当前普通 APL 预览和末次派发复核均要求冷却状态明确为就绪。
- 原版Lua直接差分：`tests/test_original_strategy_differential.py` 当前 `1043 passed`，含多使用组／跳过组状态、策略与默认技能资格的729种三态组合、首个真候选及单条策略预览与完整APL预览差异。普通 APL／优先级／列表相关定向回归最终为 `1153 passed`；全实验目录 `py -m pytest tests -q` 最终为 `1812 passed, 2 skipped`，25条 Pillow 弃用警告。测试均为合成离线状态，不证明游戏内 API 值或派发成功。
- 仓库 README 检查：基线契约通过；正式 TEF 模拟 `393 passed`；根 pytest `262 passed, 23 subtests passed`；TEK unittest `249` 项通过；TEF 验收包装 `2` 项通过（输入器为模拟对象）；`compileall` 通过；受版本控制的166个 Lua 文件通过 Lua 5.1 解析。259份受版本控制 Markdown 的自然语言启发式扫描未发现英文段落候选，20项命中均为代码命令；`git diff --check` 通过。
- 尚未等价或受数据来源限制：原版逐技能 `C_Spell.GetSpellLossOfControlCooldownInfo(id)` 与当前格式10全局失控探针的字段粒度不同；AP未提供逐技能公开映射，故不推造结果。指定目标模式、无公开来源的高级状态及真实客户端数据真实性仍不在本任务的已通过范围。
- 没有部署插件／工作台、替换候选程序、连接游戏或进行实机输入测试；没有修改正式 TEF、正式 TEK、TEAP v3 或 Format 10 协议。本轮变更采用独立本地提交，未推送远端。

## 当前状态：原生视觉来源策略纠偏完成（2026-12-07）

- 纠偏起始提交及 GitHub `origin/main`：`703896f75d80d65d1f0ef1e9508cf0114e9e7fcf`；对照前一版本 `f6bf57c718638fb48868633dd2baeda97f2f5fe0`。本次仅改实验项目策略来源、Qt提示、回归及文档；Format 10 线协议、正式 TEF／TEK、TEAP v3 和插件 AP 布局未改。
- `703896` 新增的限制清单：`SingleAttempt.choose()` 对优先级及列表硬设 `allow_native_cdm/aura=False`；APL候选与发送前复核显式传入 `allow_native_visual=False`；优先级条件重触发只观察公开值；Qt列表执行器启动和技能组执行器禁用两类原生来源；Qt提示及测试把“视觉可预览但不能进入实际求值”记录为预期。差异依据是 `f6bf..703896` 的源码与测试差分。
- 已撤销上述入口级一刀切限制。现在来源许可由 `condition_capabilities.py` 按 `public`、`priority`、`list`、`maintenance` 入口统一决定；优先级 APL、列表及技能组可消费符合验证标准的原生 CDM／光环状态。`PUBLIC` 和 `NATIVE_VISUAL` 来源、质量仍分别记录；没有按来源标签直接推断真假。
- 预览与实际候选、发送前复核、列表／技能组及条件重触发使用相同的来源许可和条件求值。已验证的 CDM 活动／非活动、光环存在／不存在均可参与使用与跳过策略。有效条件只形成候选，不取代技能资格、运行意图、游戏门禁、前台、人工输入、输入频率、发送前复核及精确回执。
- UNKNOWN、过期、无效、槽位未启用、分页不完整或代次不一致、身份重复／冲突、颜色不稳定、AP 原因码不符等情况仍不推断为真或假。增益维护继续按其既有能力边界只消费公开 CDM；普通 `public` 预览不消费 `NATIVE_VISUAL`。这两项不是新增限制。
- 保留上一轮已完成的草稿／已保存方案分离、触发状态共享、技能组父额度在整组成功后结算、未确认回执及持久记录保护、前台保护、人工操作保护、输入频率保护和原版 APL 差分测试；本轮没有触碰 Format 10。
- 回归：实验项目完整 pytest `994 passed`，25条 Pillow 弃用警告；Qt候选构建专项 `86 passed`。PyInstaller `onedir` 构建及 `--smoke-test` 通过。均为离线／构建证据，不代表游戏实机输入或施法验证。
- 仓库级检查：基线契约通过；TEF模拟 `393 passed`（其中Lua策略用例372项，来源／身份规则检查84项）；根 pytest `262 passed`、23个子测试通过；TEK unittest `249 passed`；TEF验收包装 `2 passed`；Python `compileall` 通过；跟踪的166个Lua文件均通过Lua 5.1语法加载。验收包装未连接游戏进程，不构成真实发键证据。
- 最新候选：[`TEK-Next-Qt-Workbench.exe`](../../../dist/tef-next-native-visual-correction-20261207-r1/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe)，SHA-256：`7707A10A2B557F72DB6C464F9860A7027BCA9B4BC490C386F084B5F8F74BC040`。独立候选构建，没有替换活动程序；未部署或重载游戏插件。
- 尚待实机确认：分别切换 CDM 活动／非活动和光环存在／不存在，对比使用、跳过、技能组及边沿重触发；确认 Qt 预览与候选一致，再单独记录派发门禁、输入调用和精确游戏回执。步骤见[验收计划](TEST_PLAN.md)。
- 设计契约与施工约束见[原生视觉信号使用契约](NATIVE_VISUAL_POLICY.md)和[实验项目约束](../AGENTS.md)。

## 历史记录：原版 Studio APL 对照整改（2026-12-07，纠偏前）

- Git基线：`HEAD` 与 `origin/main` 均为 `f6bf57c718638fb48868633dd2baeda97f2f5fe0`。以下为该基线之上的未提交工作区修改；没有提交、推送或改动正式版 TEF、正式 TEK、TEAP v3、Format 10 协议。
- 已新增[原版 APL 语义对照矩阵](ORIGINAL_APL_PARITY_MATRIX.md)，以正式版 Lua 函数和仓库内原版差分测试为依据，区分配置、策略条件、生命周期、输入门禁和未迁移项目。
- 当前实验目录全量回归：项目 Qt 虚拟环境下 `989 passed`、25条 Pillow 弃用警告；原版 Lua 源码直接对照的五组策略／生命周期／列表／队列／维护差分共 `346 passed`，其中策略条件差分223项。Qt候选专属回归 `86 passed`，独立 PyInstaller 构建及 `--smoke-test` 通过。
- Qt APL 重评节奏：成功后至少等待50毫秒、明确失败后至少等待150毫秒；实际重评由工作台 `QTimer` 驱动，默认200毫秒，可选100/200/300/500毫秒，并要求新鲜观察帧。这不是原版固定50毫秒采样周期；界面及对照矩阵已按实际调度修正。
- 实验候选：[`TEK-Next-Qt-Workbench.exe`](../../../dist/tef-next-apl-parity-20261207/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe)，SHA-256：`7CA0F31B05E12858167666F0C9BE846F9FA25AE7AEBDA5F5D4542C5482931A3A`。2026-12-07 23:02 在独立目录重建，Qt专项86项和 `--smoke-test` 通过；没有覆盖或启动正式 TEK。
- README 仓库检查：基线契约通过；TEF 模拟 `393 passed`；根 pytest `262 passed, 23 subtests passed`；TEK unittest `249 passed`；TEF 验收包装 `2 passed`；Python `compileall` 通过；仓库166个跟踪 Lua 文件全部通过 Lua 5.1 语法编译。
- 本轮修复活动方案比较不再依赖工作台当前浏览选择和无关未保存草稿；观察身份刷新保留正在编辑的策略草稿；技能组父触发只在整组完成时结算；UNKNOWN/AMBIGUOUS 仍禁止重发并保留待核查记录；过期帧重试分支已改为等待新帧。
- 当前明确差异包括目标触发/目标身份、抢占与紧急退出、暂停与重置分离、宏物品输入类型、复杂目标模式及部分技能组/维护生命周期。完整原因、对照依据及验收条件见[原版 APL 语义对照矩阵](ORIGINAL_APL_PARITY_MATRIX.md)。
- 未进行游戏内 APL 输入、真实施法成功或30分钟性能验收；构建和离线测试不代表实机派发通过。

## 历史记录：光环策略新增限制解除（纠偏前记录）

- Qt 条件编辑现在允许输入任意有效正整数光环 `SpellID`，不再限定为 `10157`、`22783`。
- 新建策略后，仍须在 TEFN 光环观察配置中添加并启用相同的精确身份。只有唯一、有效且新鲜的自身 `HELPFUL` 存在观察，才可供 APL 优先级／列表路径求值；其来源仍为 `NATIVE_VISUAL / OBSERVATION_ONLY`。
- 未配置观察槽、重复身份、配置或颜色不稳定、采集过期时继续返回 `UNKNOWN`。本次没有将原生视觉状态扩展到增益维护、普通公开预览、目标光环、减益或阈值条件。
- 光环策略、条件注册和观察端此前离线回归为 `974 passed`、Qt 构建专项为 `80 passed`；候选 `--smoke-test` 通过。后续加入的 APL 1.5 秒重评曾通过 `975/81` 和构建检查，但该节奏与正式版规则不一致，已在源码中撤销；这些结果不能作为当前修正的回归证据。
- 历史候选记录：当时构建并启动的候选 PID `21064`，SHA-256：`FFF379AD0498304A5DA429A421981CCEC3285D21304969DC75B7D919E6813E28`。该次只完成 PyInstaller 打包和窗口启动检查；未运行自动化回归或 `--smoke-test`，APL 游戏实测待进行。未修改或重部署 Format 10 插件。当前候选以本文件顶部的对照整改记录为准。

## APL派发节奏与正式版规则对照

- 正式版 `APL/Engine.lua` 按 `ConditionSampleInterval = 0.05` 重新采样。精确成功事件使回执序号变化并解除候选锁，下一采样重新从最高优先级求值；正式 `Runtime.lua` 的失败重试使用配置 `retryDelay`，缺省 `0.15` 秒、上限 `0.5` 秒。正式 TEK 的 `DispatchRateLimiter` 限制最多每秒10次，负责输入速率保护，而非在每次成功后固定等待1.5秒。
- Next 先前在每个 APL 成功／失败终态后加入固定1.5秒等待，与正式成功接续规则冲突，已从源码撤销。当前成功后的50毫秒和明确失败后的150毫秒仅是最早重评门槛；工作台 `QTimer` 默认200毫秒（可选100/200/300/500毫秒），故实际还要等下一轮工作台轮询及新鲜帧。失败不跳过该行；从最高优先级重新评估；技能组失败保留当前步骤。策略选择原则与正式版“等待后重评 APL”一致，但采样节奏不等价。完整对照见[原版 APL 语义对照矩阵](ORIGINAL_APL_PARITY_MATRIX.md)。
- PALADIN 日志中 `25780` 在19:10:55.512有精确成功回执；随后约200毫秒请求 `20925`，再约400毫秒请求 `5614`，均收到失败回执，但日志不含游戏侧拒绝原因。另一次 `680` 回执因为人工输入状态连续性未知而变为 `AMBIGUOUS`，按输入保护规则停止；它不是APL条件不满足证据。
- **历史候选记录：**当时曾打包并启动 PID `21064`，但没有运行自动化回归或 `--smoke-test`；启动响应不等于 APL 派发实测。此记录不代表当前候选，当前构建和回归结果见本文顶部，游戏内接续仍待验收。

## 策略配置能力一致性

- 新增统一条件能力注册表 [`condition_capabilities.py`](../tek_next/condition_capabilities.py) 和[能力说明](CONDITION_CAPABILITY_REGISTRY.md)，供校验、Qt 条件编辑、预览与运行求值共用。标明参数、来源、实现状态、职业和模式范围。
- Qt 编辑器不允许新建尚未实现或当前模式不消费的条件；旧条件仍保留。附近敌人数的 40 码旧值会显示“无观察数据”并求值为 `UNKNOWN`；支持新建的半径为 5、10、20、25、30、35 码。
- 奥冲层数、连击点及 CDM 层数没有当前公开 AP 映射，保持 `UNKNOWN`；注入同名数值不会绕过限制。光环策略可填写任意有效正整数身份，但必须对应 TEFN 中唯一启用的精确观察槽；缺少观察或证据无效仍为 UNKNOWN。CDM 条件须对应有效、完整且明确启用的 TEFN 观察配置；完全重复身份不会被去重掩盖。

> 2026-12-25 更新：连击点已按原版 1.1.11／1.1.12 技术文档接入公开观察页，仅潜行者可用；奥冲层数与 CDM 层数仍无公开数值映射，离线注入同名值仍保持 UNKNOWN。
- 增益维护对全部职业开放，支持法术、宏与物品条目，并允许在非战斗状态补增益／使用物品：脱战时不依赖游戏端自动模式运行意图与门禁，仍受魔兽前台、输入保护、动作身份、按键唯一性与频率等门禁约束；普通优先级与列表循环的脱战限制不变。物品只复核公开可用性／资源／冷却，没有公开施法回执，接口接受后按游戏结果未知独立留证并等待约 750 毫秒再按实时状态评估。
- 新增可选“增益优先于APL”全局调度（顶部复选框，默认关闭，持久化为 `app-settings.json` 的 `maintenance_priority_over_apl`）：对优先级 APL 与列表循环生效。仅在 APL／列表空闲且增益维护存在明确可派发候选时先插入一次增益尝试；增益 UNKNOWN、无候选或无需维护时继续 APL／列表；APL／列表在途尝试必须等回执或未知留证结清后才插入，不中途打断。增益尝试结清后回到 APL／列表，增益自身 750 毫秒重评等待不阻塞 APL／列表；增益硬锁定会强制停止整条组合运行。自动模式组合运行时脱战保持活跃，让增益可在脱战补增益／用物品，APL／列表自身仍遵守脱战限制。同步修复列表循环新候选启动处引用了未定义变量 `expected[0]` 的既有缺陷（改用 `class_token`）。未接入的高级目标、触发、抢占与紧急属性在面板中说明，历史配置保留且不会形成可运行候选。旧 `rangedEnemies` 条件在实际求值前规范化，保留原有半径默认值及兼容语义。
- 同一合成配置跨单行预览、APL 优先级、列表循环和维护诊断进行差分核对，覆盖公开 CDM、光环条件、来源模式边界、TEFN 依赖、重复身份阻断、旧别名规范化及共享人工内置 CD 历史。本轮更新后实验全量离线回归 `974 passed`，其中 25 条 Pillow 弃用警告。没有实机、性能或派发结论。

## Format 10 AP观察契约专项复核

- 已核准当前运行入口为 `bridge.Observer.run_format10 → Format10Observer.read → format10_wire.decode_frame`；历史 `decode_arcane_probe` 用例没有覆盖当前解码器。
- 修复桌面 CDM 原生视觉颜色表不匹配：`Format10CDM.lua` 输出绿／红，桌面先前复用光环绿／黄，导致不活动红色成为 `UNKNOWN`。现在使用独立 `CDM_VISUAL`／`cdm_visual_state`。公开 CDM 仍由 `status=1/2, reason=0` 字节形成 `PUBLIC / PUBLIC`；CDM 原生颜色稳定后为 `NATIVE_VISUAL / OBSERVATION_ONLY`。
- 光环普通存在仍使用绿／黄；原因码 `9` 和就绪标记、三个不同 AP 序号、身份及颜色确认是输出视觉值的必要条件。阈值只表示达到门槛，不提供精确层数。坏色、配置变化、缺失和过期均回到未知。
- AP观察帧超时为 1.5 秒；策略预览仍独立使用 0.5 秒字段年龄门限。本轮未改门限或策略派发求值链。
- 端到端离线测试执行游戏端 Lua 写入与 `Format10Codec.encode`，再经当前 Format 10 线解码器及 `Format10Observer`。Format 10 定向回归为 `88 passed`；没有使用旧颜色辅助测试替代。
- 离线 API 桩和颜色矩阵不能证明 WoW 原生 `AuraContainer`／CDM 实际合成像素、Qt 实时接收或当前客户端实机结果。本轮未部署插件、未重载游戏、未替换候选。实机只读步骤见[验收计划](TEST_PLAN.md)，路线及边界见[技术路线汇总](TECHNICAL_ROUTES.md)和[观察契约专项审计](FORMAT10_OBSERVATION_CONTRACT_AUDIT_2026-12-07.md)。

## 2026-12-07 Qt人工内置 CD 保存修复

- 用户确认本次游戏内派发成功，并报告 Qt 工作台的“人工内置 CD”在保存后被清零。派发成功为用户反馈；本轮没有读取对应审计日志，不补充次数或技能身份。
- 根因是 `Workbench.commit_cd()` 只有在输入框 `isModified()` 为真时才写入草稿；旋钮箭头可改变数值但不一定设置该标记。同时保存入口未主动收尾该控件，导致界面值与工作区数据不一致。
- 编辑结束和保存工作区时现均解释控件文本并提交当前数值；新增回归用例模拟“数值已变、文本修改标记为假”，保存并重新加载后断言 `internalCooldown.threshold` 保持为 `45.0`。
- Qt 构建专项 `75 passed`；独立 `onedir` PyInstaller 构建及 `--smoke-test` 通过。候选路径：`dist/tef-next-internal-cd-save-20261207-r1/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`C35AC5674981539A324CD660630EEEF31801A531212E103E7806B56E4B513212`。已确认旧进程工作区显示“已保存”，正常关闭旧实验候选并启动新候选 PID `27712`；正式 TEK 未操作。
- 用户已反馈人工内置 CD 的非零值保存验证通过。将其主动设为 `0` 后保存并重启的删除语义仍待验收。

实现和验收步骤见[技术路线汇总](TECHNICAL_ROUTES.md)与[验收计划](TEST_PLAN.md)。

## 2026-12-07 TEFN与Qt统一CDM提示框SpellID配置

- 用户 `/reload` 后的截图确认 TEFN 已保存正义之怒条目：提示框 `SpellID 25780` 对应“增益图标／冷却 ID 200289”；行内仍显示“未知 · CDM 状态非公开”。截图证明配置与重载已生效，不证明颜色信号已被 Qt 解码或可用于策略。
- TEFN 的新增／编辑栏只要求游戏 CDM 提示框里的 `SpellID`，或从公开目录选择；不要求手填类别编号或冷却 ID。解析要求公开、完整且唯一；无匹配、多义或目录不完整时不猜测。已有配置只有在用户显式暂存并保存后才会改变。
- Qt 条件编辑器现采用相同用户输入：选“CDM 增益”后输入 `25780`，或从当前 AP 的 CDM 项列表选正义之怒。工作台会用 AP 中的 CDM 元数据映射精确类别与冷却 ID，并在策略内部记录关联 SpellID 与精确身份；界面不要求用户知道 `200289`。若当前没有映射，保留提示框 SpellID 并在观察时唯一匹配；多个身份或缺少映射时策略保持 UNKNOWN。
- 正义之怒属于“增益图标”，Qt 条件应选“CDM 增益”；当图标不存在时选“否／非活动”。对应映射是内部类别 `2`、冷却 ID `200289`。这与该 APL 行派发哪个技能无关。冷却观察另选“CDM 冷却”。
- 游戏插件 `ObservationPanel.lua` 与 `CDMCatalog.lua` 已部署到 Forever 实验插件目录；源／目标 SHA-256 一致，部署前备份位于 `experiments/tef-next-mvp/dist/deployment-backups/TEF_Format10_Probe/cdm-spellid-editor-20261207/`。部署哈希见本记录上一版本留存的清单。
- Qt 回归：构建脚本覆盖的 `test_qt_workspace.py`、`test_qt_prototype.py`、软件服务及 WGC矩阵测试共 `74 passed`；另一次工作台专项 `64 passed`，提示框 SpellID 策略映射定向 `2 passed`，Python `compileall` 与 `git diff --check` 通过。`test_maintenance_preview.py` 全文件运行仍有3项既有失败：缺少身份时旧断言、旧光环状态断言，以及未给 CDM 条件指定身份却期待按派发技能猜测；最后一种行为本来就应保持 UNKNOWN。
- 新 Qt 候选已构建并通过构建脚本内的启动冒烟检查：`experiments/tef-next-mvp/dist/tef-next-cdm-tooltip-spellid-strategy-20261207-r1/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 `348A6FF07F727EDCB7109B29808C418EDBD3682068C1F9109813BB09DD1E6A65`。已正常关闭旧实验候选并启动新候选，PID `2300`；正式 TEK 未操作。
- 实机尚未验证 Qt 条件预览能否从当前 AP 收到稳定的 `NATIVE_VISUAL` 正／反状态，也未进行派发测试。Format 10 协议未改变。步骤见[验收计划](TEST_PLAN.md)，实现边界见[技术路线汇总](TECHNICAL_ROUTES.md)。

本节记录本次源码与部署状态；步骤见[验收计划](TEST_PLAN.md)，技术边界见[技术路线汇总](TECHNICAL_ROUTES.md)。

## 2026-12-07 APL派发与AP信号日志核查

- 三份最新优先级审计共记录6次输入调用：APL第2行 `SpellID 20163` 有3次与同一 `castGUID` 精确匹配的 `OBSERVED_SUCCEEDED`，2次 `OBSERVED_FAILED`；另1次回执未知并于12:26:44由用户人工核查解锁。第1行 `SpellID 25780` 没有输入调用。若“没成功”指目标技能25780，日志支持；若指本轮没有任何成功施法，则日志显示20163实际成功3次。
- 根因已在工作区配置和 AP 信号中闭合：PALADIN第1行动作 `25780` 的 `cdmBuff=false` 条件仍为分类2／冷却 ID `25780`；当前四个 CDM 观察槽均为 UNKNOWN／原因码6。目录中该 SpellID 对应分类2／冷却 ID `200289`，APL条件和TEFN观察槽都需要改用精确目录 ID。AP观察分页本身为 VALID；不是 Qt 把未知读成不存在。详见[派发与AP信号核查](APL派发与AP信号核查_2026-12-07.md)。
- WGC日志显示目标是正确的 Forever `Wow.exe`，但本会话也有间歇 `INVALID` 和 `STALE`；质量日志事件计数不等同于帧数。有效帧上同样能看到 CDM 原因码6，因此目标行不派发的直接原因仍是身份不匹配。
- 候选标号说明：先前全局候选 r7 的 EXE 时间为10:29:35；后续工作区的 CDM候选输出目录 r5 于12:20:43重新构建。r5 是独立输出目录系列的后缀，不能当作全局程序版本号；我将新产物标成 r5 是命名错误。当前 PID `28048` 对应该12:20候选，工作台进程仍运行，最后一段优先级会话已按开关停止。

## 2026-12-07 Qt候选启动修复及光环链路核对

- 用户报告候选弹窗 `No module named 'tek'`。根因为 PyInstaller 搜索路径漏了仓库根目录，工作台实际导入 `tek.src.*`；已在构建命令加入根目录路径，并扩展 `--smoke-test` 使其先导入真实 Workbench 依赖。r5候选重新构建，Qt专项70项通过，完整工作台导入与Qt事件循环冒烟通过，进程 PID `28048` 正在运行；SHA-256 `E33F592C05BC7F73343E0E125061BFD0B380121E16B1FB106040C49E2793AC21`。
- 光环采用与 CDM 不同但已匹配解码器的颜色：存在为绿 `(72,182,85)`，不存在为黄 `(188,204,76)`；AP要求光环容器就绪、槽原因码 `9` 和精确 SpellID，桌面输出 `NATIVE_VISUAL / OBSERVATION_ONLY`，支持 Gamma 1.0／1.2。新增 Lua实发颜色→Gamma→Format 10 AP→桌面解码的双向离线用例；Aura、Observer、策略相关46项测试通过。坏色仍为UNKNOWN。
- 本段描述此前 r5 候选：当时 `auraPresence` 尚未接入 APL。后续源码已允许验证映射中的自身有益存在条件进入显式 APL 优先级／列表路径，仍保留 `NATIVE_VISUAL / OBSERVATION_ONLY`；新改动尚未构建或实机验证。详见[专项复核记录](CDM原生染色与APL复核_2026-12-07.md)。

## 2026-12-07 CDM 原生染色接入 APL 策略

- 历史成功链路见[配置观察接线记录](CONFIGURED_OBSERVATION_2026-12-04.md)：以精确分类、CDM冷却ID和唯一子控件找到条目，将受限 `isActive` 直接交给原生 `C_CurveUtil.EvaluateColorFromBoolean` 染成绿／红，再由桌面按颜色解布尔并保留 `NATIVE_VISUAL` 来源。已确认样例为分类 `2`、冷却 ID `199349`、SpellID `10157`；它不是其他 CDM 项的替代ID。
- 历史记录曾因 `decode_arcane_probe` 使用绿／红色而认定当前 CDM 颜色链路已对齐；该辅助入口并非工作台实用的解码器。当前入口专项复核发现 `Format10Observer` 曾将 CDM 原生红／绿像素套用光环绿／黄解码，现已修复为独立 `CDM_VISUAL`。APL 内部对 `OBSERVATION_ONLY` 的显式来源接线仍只在授权条件路径生效；AP 原始质量不转为 `PUBLIC`。原因码 `6`、不完整分页、身份冲突、未稳定、过期或非布尔值继续为 UNKNOWN。普通公开状态与增益维护来源不接收本次修复的 CDM 视觉值；详见本文件顶部专项复核。
- 当前圣骑士角色的旧观察记录把 SpellID 当成了 `cooldownID`，导致 Format 10 返回原因码 `6`。本机公开 CDM 目录给出的对应关系是：SpellID `25780`→分类 `2`／冷却 ID `200289`；`20217`→分类 `2`／`200273`；`19836`→分类 `2`／`200215`；`19850`→分类 `2`／`200299`。配置文件里后两项还误填分类 `0`。请从游戏内 CDM 目录选择精确条目；`25780` 是条目关联 SpellID，不是本项 CDM 冷却 ID。APL 条件按分类和冷却 ID匹配 CDM 状态，与要派发的技能 SpellID 分离。
- 定向回归 `84 passed`；Qt 构建专项 `70 passed`；候选 EXE 已通过 Qt 启动冒烟检查，SHA-256 为 `4142BE464E3DE0D76C9E6291E60618ECF6FC8C41BC994CA0769972DF4D8DC09C`。更新后的两个 Lua 文件已部署到实验插件目录，源／目标哈希分别一致（详见[专项记录](CDM原生染色与APL复核_2026-12-07.md)）。旧运行日志仍是修复前数据；游戏尚未重载，因而新颜色、AP reason 8、APL条件命中和真实派发都没有本轮实机验收。

## 2026-12-07 10:57 实机连续派发回执核对

- 优先级审计文件：`C:\Users\CZW\AppData\Local\TEKNextQtWorkspace\priority-audit\tef-lab-20261207-105714-a9d57a44.jsonl`。本会话记录8次 `input_sent=true` 的输入尝试，其中4次得到公开精确 `SUCCEEDED`，4次得到公开精确 `FAILED`。
- 第1行 `SpellID 25780` 有1次成功；之后该行每次出现同 SpellID、无起手的公开类型9失败终态，都被记为 `FAILED`，且 `failed_rows` 指向第1行。每次随后都转到第2行 `SpellID 20163`，并有3次成功回执。
- 这3次第2行成功分别匹配公开类型3起手与类型8成功终态，`SpellID` 和 `castToken` 一致（令牌7、9、11）；因此日志证明输入不仅被调用，游戏公开事件也确认了施法成功，并证明失败行回落已连续工作多轮。
- 最后一次第1行失败结清于本地时间10:57:20.182。后续观察先后出现 `manual_input_held`、`manual_wait_freshness`、`window_process_mismatch`；10:57:23.148 的 `priority_stopped` 原因是“从工作台开关停止”。因此本次是窗口／人工输入保护等待后由工作台手动停止，不是 APL 成功后自动停发。未据此宣称长时间持续运行验收通过。
- 此前请求 `32ee20c02d0545989467928c5020c8e9` 的人工解锁记录在10:57:13.299写入；本会话末次请求 `713801a35c2a4e44984acff26aabb1f9` 已以 `FAILED` 结清，阶段为 `RESOLVED`，没有未确认输入锁。该末次失败不是成功回执，也没有推进成功计数。
- 候选 r7 仍在运行，PID `29056`，路径为 `dist/tef-next-wgc-ap-20261207-r7/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 `73F3EAD35DA162866CE2C823E99AE0E9240EEB0BAB10E2906B7ACEB9BDE13105`。

该次旧候选日志核对记录了优先级失败行暂时跳过及后续行精确成功回执；这是当时的历史行为，不代表当前源码。当前已改为失败行不跳过、继续从首项重评，且只有精确成功才推进。长时间不间断运行和其它 APL 条件组合仍未实机验证。详细历史记录见[WGC/AP接线与APL中断复核记录](TEKN_WGC_AP接线与APL中断复核_2026-12-07.md)和[技术路线汇总](TECHNICAL_ROUTES.md)。

## 2026-12-07 WGC/AP接线与APL中断复核

- 实际运行配置曾为 Pillow 桌面截图，观察日志也记录了 GDI 后端；此前的 WGC 程序只是独立预览，没有把帧送入 AP 解码器。因此遮挡或后台观察失效与“AP主链未使用WGC”相符。
- 本轮已将 WGC 窗口帧接入 Format 10/AP 既有解码链：按游戏 HWND 捕获，校验帧尺寸和客户区几何，裁切矩阵后交给原 `Format10Observer`。修复了 `windows-capture==2.0.1` 回调必须使用 `on_frame_arrived` 和 `on_closed` 命名函数的问题；不再把匿名回调传给该库。WGC无新帧时返回过期状态，不复用旧帧，也不回退为桌面截图。
- 新版工作台设置中选择“Windows Graphics Capture（WGC）”并停止后重新开始观察，才能实际使用该后端。WGC只影响只读观察；派发仍要求游戏窗口在前台。窗口最小化时游戏可能不再产生新帧，程序应显示过期／未知，不承诺最小化仍可用。
- 已对当前运行中的游戏做只读窗口枚举：唯一可见主窗口来自 Forever 安装目录的 `Wow.exe`，标题“魔兽世界”、窗口类 `waApplication Window`、客户区 `1920×1080`。Qt候选置前、游戏在后台时，WGC `capture_target` 记录了对应进程路径、HWND、窗口类和边界；Format 10 会话 `948393332` 的序号从 `2491` 持续增加至 `2977`，状态为 `VALID`。候选继续运行并观察后，日志中的状态快照数量保持不变，心跳约每5秒一次。这是本机短时后台捕获通过，不代表完全遮挡、最小化或长时稳定已通过。
- 初次后台实测发现逐帧写完整状态导致约两分钟内生成5个约2 MiB分段（约10.3 MiB）。已递归排除帧身份及各层 `observed_at` 后比较状态，只在实际公开值变化时写快照，并每5秒写轻量帧心跳。旧日志保留作证据；修复后约两分钟日志约1.32 MiB，随后10秒只增加约3 KiB心跳记录。
- 2026-12-07约08:54的优先级日志记录：SpellID `10181` 的输入函数已调用（`input_sent=true`），随后精确回执变为 `AMBIGUOUS`，没有匹配施法终态。程序按现有保护停止且不重发；持久记录仍为 `PENDING / INPUT_CALLING`，必须人工核查。此证据不表示游戏确实接收了按键或完成施法。
- 修复未知回执后每个界面时钟周期重复写审计日志的问题；未知时停用本地运行标记，但保留持久锁，不能据此再次派发。
- 本轮最终离线实验回归：`933 passed, 2 skipped`，含25条现有 Pillow 弃用警告。Qt构建专项：`67 passed`；独立 Qt `onedir` 构建及 `--smoke-test` 通过。候选位置为 `dist/tef-next-wgc-ap-20261207-r4/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`1054963239B0C186AD2847C46F429DCFB04A3E29A6282BFEDED357BEED046504`。WGC依赖已随包包含。本轮候选仍运行，软件设置当前选用 `wgc`；之前的设置备份为本机 `app-settings.before-wgc-20261207.json`。
- 实机已验证游戏处于后台时可持续捕获公开 AP 状态；完全遮挡、最小化及长时稳定仍待用户验证。输入结果未知的持久锁未解除，工作台显示“待核查输入已锁定”，本轮没有进行派发或发送按键。

施工及验收细节见[WGC/AP接线与APL中断复核记录](TEKN_WGC_AP接线与APL中断复核_2026-12-07.md)和[技术路线汇总](TECHNICAL_ROUTES.md)。

## 2026-12-07 APL精确回执诊断补全

- 复核 `08:54:43` 的历史审计记录，确认 `SpellID 10181` 输入函数返回已调用，AP施法事件序号从基线25变为26，随后进入 `AMBIGUOUS`。原日志只保存最终状态和匹配结果，没有保存该事件的类型、SpellID和公开身份令牌；对应 Format 10 事件快照也未找到，因此无法追溯该事件是无起手终态、身份不一致还是其他情况。根因仍未确认。
- `ReceiptMatcher` 现在分别标记 `TERMINAL_WITHOUT_MATCHED_START`、`TERMINAL_CAST_GUID_MISMATCH`、`TERMINAL_SPELL_ID_MISMATCH`、事件环缺失、其他施法起手及输入状态未知等原因。精确回执变化时审计最多记录8条公开事件的序号、类型、SpellID和数值化令牌；不记录原始 `castGUID`、按键内容或受限状态。
- 输入结果未知时仍立即停止、不重发，仍保留 `PENDING / INPUT_CALLING` 持久锁；工作台中止提示增加具体原因。没有解除当前锁、没有调用真实输入，也没有证明派发已修复。
- 回归结果：实验全套 `932 passed, 3 skipped`，25条既有 Pillow 弃用警告；新增匹配器、Qt日志和待核查锁入口用例通过。修改的 Python 文件 `compileall` 和 `git diff --check` 通过。Qt构建专项 `69 passed`，独立 `onedir` 候选和 `--smoke-test` 通过。
- 锁定入口此前只在“文件”菜单中，诊断停靠栏默认收起，因此锁定时不易找到。本轮新增主工作台顶部的醒目锁定提示和“核查并解除旧锁定…”按钮；与“文件”菜单共用既有人工确认、按键恢复检查及审计流程，不会自动清锁或认定旧施法成功。
- 最新候选位于 `dist/tef-next-wgc-ap-20261207-r6/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`F3A46445B53236163A4C07F88B792E4CFABD23585A8C975C027296CDD32C959C`。已启动并核对进程路径：PID `4088`，窗口标题“TEK Next Qt · 迁移候选”。本轮没有修改或部署游戏插件，只更新了桌面 Qt 工作台。
- 活动持久记录仍为 `PENDING / INPUT_CALLING`，请求号 `5bd4ee922b3e4b21a333e61c7438f0bb`，SpellID `10181`，会话 `567621638`、事件基线25。未清锁、未重发；需先核查游戏和按键状态，再由用户通过工作台人工解除流程处理。

下一次人工验收应使用新候选，在确认旧输入结果并按工作台流程人工解除锁后，单独观察 `priority_receipt_state`／`priority_attempt_unconfirmed` 的 `receipt_failure_code` 与 `receipt_observed_events`。不得把旧尝试直接重放或自动清锁。施工说明见[WGC/AP接线与APL中断复核记录](TEKN_WGC_AP接线与APL中断复核_2026-12-07.md)。

## 2026-12-07 连续派发停在第二次尝试：失败回执与APL回落

- 用户确认已经实际派发一次，随后又停止。日志核对显示，Paladin 会话 `1180061022` 中第1行 `SpellID 20163` 和另一轮第1行 `SpellID 25780` 都先有 `input_sent=true`，再各自收到同 `castToken` 的公开 `SUCCEEDED`；随后工作台再次选择同一第1行，第二次尝试只收到类型9、同 SpellID、带令牌的 `UNIT_SPELLCAST_FAILED`，未观察到起手，旧实现因此转 `AMBIGUOUS` 并保留锁。实际文件分别为 `priority-audit/tef-lab-20261207-101136-667f6ffa.jsonl` 与 `priority-audit/tef-lab-20261207-101154-27e7df53.jsonl`。
- 已检查本机 `workspace.json`：Paladin `single` 当前只有两行（`25780`、`20163`），两行均无 `strategies` 条件；相邻AP状态快照中两项公开 `usable` 与 `cooldown_ready` 均为真。因此每次成功后第1行仍满足当前APL，重新从首行选中它符合现有优先级语义。若期望成功后转至其它行，需要策略条件使已完成的高优先级条目不再满足；优先级APL不会像固定序列一样自动按行推进。
- 已修改 `ReceiptMatcher`：唯一、连续、同请求 SpellID 的类型9／11公开失败终态在会话、输入代次及事件连续性检查通过后，可以作为 `FAILED` 结清；它不构成成功、不推进技能组／序列或成功计数。成功和带起手的失败仍要求精确 castGUID 匹配；其他事件组合继续锁定并要求人工核查。
- **历史行为，已被后续实现取代，不代表当前源码：**当时曾令确认失败的普通优先级行在本轮暂时让位给后续行；后续行均不满足后再清除失败状态。当前实现不跳过失败行，而是在明确失败后保留该行并从第一优先级重新评估；仅精确成功才推进相应生命周期。旧版日志与测试记录仍保留其历史含义。
- 截至该次 r6 日志，真实持久记录请求号 `32ee20c02d0545989467928c5020c8e9`、SpellID `25780`、会话 `1180061022`、事件基线5，状态为 `PENDING / INPUT_CALLING`；其后已在10:57:13.299记录人工核查解锁，当前状态以本文件顶部的10:57实测记录为准。
- 本轮新增回执及优先级回落测试后，实验全量回归为 `936 passed, 3 skipped`，25条既有 Pillow 弃用警告；`compileall` 与 `git diff --check` 通过。Qt候选构建专项 `70 passed`，PyInstaller `onedir` 构建及 `--smoke-test` 均通过。
- 按根目录 README 执行的基线契约、TEF Lua模拟 `393` 项、根 pytest `262 passed`／23 个子测试、TEF unittest `2 passed`、TEK unittest `249 passed` 和正式 Python 编译检查均通过；Lupa Lua 5.1 解析了166个受版本控制的 Lua 文件。TEK unittest 曾在和长测试并行时出现一次异步状态断言失败，停止并行负载后单独重跑为全通过，说明该测试对调度时序敏感。
- 新候选已启动：`dist/tef-next-wgc-ap-20261207-r7/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，PID `29056`，SHA-256 `73F3EAD35DA162866CE2C823E99AE0E9240EEB0BAB10E2906B7ACEB9BDE13105`。已仅按精确路径关闭旧实验 r6（PID `4088`）；未操作正式 TEK。
- 截至这段历史施工记录，当时活动记录仍为 `PENDING / INPUT_CALLING`（SpellID `25780`），r7 尚未实机复测；其后人工解除旧记录并完成的实机结果见本文件顶部最新记录。

## 2026-12-07 审计意见首轮施工

- 已从远端快进至 `d2a02e6`，本地 `main` 与 `origin/main` 基线一致；工作区中的本轮改动尚未提交，也未推送。
- 按审计报告的首轮建议完成普通 APL 次数语义和输入生命周期整改：普通 `always` APL 不再被固定序列 `repeatCount` 耗尽；APL 与增益维护共用完整保护预检、两次发送前复核、窗口目标复核和既有频率限制。输入调用结果未知时不自动重发；持久记录明确区分 `PREPARED`、`INPUT_CALLING`、精确终态和损坏状态。
- 完成 Qt 软件设置和诊断入口：工作区刷新、截图后端、日志保留、输入保护只读状态、运行状态、资源和 HUD 等设置集中在一个对话框。日志支持滚动和保留期管理；诊断包排除工作区策略、截图、游戏 SavedVariables、宏正文及按键绑定。
- 新增独立 WGC 游戏窗口只读预览概念验证。它尚未接入 Format 10/AP 链路，未保存截图，也不含策略或输入代码。当前证据仅为依赖导入和 Qt 启停冒烟检查；后台、遮挡及最小化实机行为待验收。
- 最终实验离线回归：`928 passed, 2 skipped`，25条现有 Pillow 弃用警告；正式项目基线契约通过；原 TEF 模拟回归 `393 passed`；正式 TEK `249 passed`；根目录 pytest `262 passed, 23 subtests passed`；插件验收包装 `2 passed`；346个 Lua 文件经 Lua 5.1 语法编译，0错误。
- Qt 候选实际构建与 `--smoke-test` 通过；Qt 专项 `62 passed`。候选位置为 `dist/tef-next-audit-remediation-20261207-r2/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256 为 `58A3190C695B448EFF320EC2A874D61C74C7DB0EC6766F7CE85C6457A38F7CBC`。该候选未替换或关闭任何活动程序。
- 本轮没有进行实机派发、真实 WGC 捕获、职业策略验收或30分钟性能测试。审计报告中“此前曾有一次真实 Format 10 单次派发成功”保留为历史事实；不视为本轮代码或新候选的重新验收。
- 施工详情见[运行语义与输入恢复记录](TEKN运行语义与输入恢复施工记录_2026-12-07.md)、[软件设置与诊断记录](TEKN软件设置与诊断施工记录_2026-12-07.md)和[WGC只读预览记录](WGC只读窗口预览概念验证_2026-12-07.md)。

本文件是实验项目唯一当前状态入口。Stage41 状态已归档至 [Stage41 历史交接](archive/2026-12-05/CURRENT_STATUS_STAGE41_2026-12-05.md)。本轮完成的是首轮整改，不代表审计报告所列全部后续工作或实机验收完成。

本文件是实验项目唯一的当前状态入口。Stage41 状态已归档至 [Stage41 历史交接](archive/2026-12-05/CURRENT_STATUS_STAGE41_2026-12-05.md)。本轮产品化实现尚待用户进行职业技能、图标语义和30分钟性能实机验收；没有把离线或构建结果写成实机通过。

## 2026-12-06 专项代码审计整改

- 施工基线为 `01e5c5c347be35298ed416282ccfe4ff6ef0e3ae`；只修改 `experiments/tef-next-mvp` 下的 Format 10 光环观察、TEK Next 策略预览/Qt 条件编辑和相应测试，没有改正式 TEF、正式 TEK、TEAP v3 或 Format 10 线协议。
- Format 10 普通光环不再依赖 `SetApplicationBar`；阈值光环才创建应用数状态条。阈值模式用未匹配底色，普通存在模式使用匹配色；同槽切换模式时同步更新阈值和覆盖层。容器固定槽重配 API、初始化时机和真实游戏生命周期仍待实测。
- 单条策略预览现在和完整优先级预览一样保留公开 CDM 精确 `(分类, CooldownID)` 身份及关联 SpellID。新增同状态差分用例。
- 截至本节记录的 2026-12-06 代码，原生视觉 `auraPresence` 固定 UNKNOWN，Qt 不允许新建；这是当时的状态。2026-12-07 后续源码已开放经验证的自身有益光环存在条件，详见本文件顶部；没有将光环颜色伪装为公开状态。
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
- 历史实现记录（已由本文件顶部的专项审计修订）：2026-12-06 时 `auraPresence` 固定返回 UNKNOWN；2026-12-07 后续源码改为仅让验证映射中的自身有益存在条件进入显式 APL 优先级／列表路径，并保留 `NATIVE_VISUAL / OBSERVATION_ONLY`。截至2026-12-06，`cdmBuff`／`cdmCooldown` 仅消费完整公开 CDM 分页；后续源码允许显式 APL 路径读取经过稳定确认且身份匹配的 `NATIVE_VISUAL` CDM，增益维护及普通公开状态路径仍保持原要求。
- 光环和 CDM 的数据来源与身份继续分开；原记录中的 AND 组合规则仅适用于其有效的策略条件，未知状态不得被视觉“光环不存在”覆盖。
- 每次输入仍需 `castGUID` 事件基线、持久身份封存、人工输入代次未变、前台和输入保护复核。只有匹配成功／失败终态才重新评估；状态未知、日志失败或回执歧义保留持久锁并停止后续输入。手动停止不删除在途锁。
- 本次改动及离线回归不证明游戏内实际派发；用户尚未手动验收。工作台和游戏的真实前台、门禁及输入状态仍须在当前客户端逐项检查。
- 本轮定向回归118项通过（增益求值、来源区分、优先级诊断、Qt持续维护、方案模型及分享码）；Qt 构建脚本中的界面回归54项通过；PyInstaller 独立目录构建及 `--smoke-test` 成功。随后复跑包含最新原生视觉端到端假输入器场景的相关集合101项通过，另17项方案模型／分享码测试通过。新候选为 `dist/tef-next-continuous-maintenance-20261206/qt-candidate/TEK-Next-Qt-Workbench/TEK-Next-Qt-Workbench.exe`，SHA-256：`3A25304FBC87ED1D46ED93634D219E7FDDEF2F8BD05DF764867D2861C5E22883`。以上均为离线证据，不代表游戏实机派发通过。
- 用户 13:24（北京时间）持续维护日志记录：工作台已启动 1 条增益条目，随后等待原因是 `公开状态未知：cdmBuff`；该日志没有 `maintenance_attempt_sealed` 或 `input_sent`，本次没有进入实际输入调用。尝试选择器会先验证 AP 帧新鲜度、职业／存活和游戏控制门禁，再求值策略，因此当时阻断发生于 CDM 条件求值。此处关于不以光环视觉代替公开 CDM 的结论仅描述当时路径；2026-12-07 后续实验 APL 可在显式条件下读取已接入的 `NATIVE_VISUAL / OBSERVATION_ONLY` 光环／CDM，具体映射和质量边界见本文件顶部。原始观察日志已到 2 MiB 上限，无法复原该次阻断帧的完整字段。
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

## 2026-12-08 技能资格未知放行

- 按用户要求，独立实验中 `in_range`、`usable`、`power_ok` 的 UNKNOWN 不再否决技能候选；显式 `usable`／`range` 条件里的这两项未知也作为无否决项。状态仍保留 UNKNOWN，日志与候选说明会标记按约束放行。
- 目标方式／目标关系未知不再单独拦截；已知敌友关系冲突仍阻断。普通优先级 APL 和固定列表接受配置目标模式，但执行器只发送已绑定动作按键，不主动切目标或点击地面；增益维护仍只接受 `auto`／`self`。学习状态、冷却要求、失控条件、其他策略条件、精确动作身份、全局运行门禁和输入保护仍遵循原规则。
- 修改尚未运行自动化测试、启动测试或游戏实机派发；源码通过情况不能替代派发验证。详细约束见 [TEFN／TEK Next 实验项目约束](../AGENTS.md) 和 [技术路线汇总](TECHNICAL_ROUTES.md)。

## 2026-12-08 默认禁止冷却中技能

- 普通优先级 APL 候选现默认要求公开冷却状态明确为未在冷却；冷却中跳过该行并继续检查后续优先级，冷却状态 UNKNOWN 时该行不成为候选。派发末次复核重复执行该门禁。
- 固定列表／技能组及增益维护原已有冷却检查；统一要求冷却明确就绪，冷却中或 UNKNOWN 都不派发。`requireReady` 仅作为旧配置兼容字段保留，不再负责打开默认冷却检查。
- 同一工作中补齐列表／技能组未知目标方式透传、增益维护只读诊断的资格拆分，以及 Qt 提示；`usable`、资源、范围和目标关系 UNKNOWN 按用户约束放行但保持未知诊断。有效目标模式不触发自动选目标或地面点击。
- 本轮未运行测试、未构建、未部署、未启动候选程序，未进行游戏内派发验证；以上是源码实现状态，不代表运行验证通过。
