# TEFN UI 架构审计与学习清单

- 日期：2026-12-12
- 触发：用户截图反馈「只改了几个按钮么」——右上页签已变冷蓝，但「运行控制」页一整片按钮仍是暴雪红金；审计后确认为只改了 `ObservationPanel.lua`，没有触及绘制这些按钮的 `RuntimeControls.lua`。
- 性质：本报告只做审计与学习规划，**不在本次施工**。区分「规范目标 / 已实现行为 / 实机验证」：下述均为源码审计结论，未做的重构不代表已实现。

## 一、结论先行

1. **原版 TEF 的 UI 是一套完整的分层框架**，不是一堆零散窗口：`UI.lua`（安全绘制与布局引擎）→ `UIComponents.lua`（主题 + 控件工厂）→ `Studio*.lua` / 各 Editor（页面）→ `HUD.lua`（独立绘制系统）。
2. **TEFN 没有这套框架层**：没有 `Paint/Call/Invoke` 安全绘制封装，按钮/输入框各文件自己用暴雪模板重复造轮子。
3. **有工厂却不用**：`TEF_State_Lab/UI/Theme.lua` 已提供 `T.button/T.input/T.panel/T.select` 控件工厂，且 `TEF_State_Lab/Observation/ObservationPanel.lua`（200 行）是正确使用它的范例；但实际运行的 Format10 插件 (`format10_lab`) 的 TOC **根本没有加载 Theme.lua**，而是用两个各自独立的巨型单体文件画 UI。
4. **本次「只改几个按钮」的根因**：截图里的红金按钮全部由 `format10_lab/RuntimeControls.lua:buildInline()` 用 `UIPanelButtonTemplate` 创建（第 446–473 行），与上次改的 `ObservationPanel.lua` 是两套绘制代码。改色表 ≠ 改外观，暴雪模板贴图无法用 `SetTextColor` 覆盖。

## 二、原版 TEF UI 文件清单（按依赖顺序）

| 顺序 | 文件 | 行数 | 职责 |
|---|---|---|---|
| 1 | `Tactic Echo Forever/UI.lua` | 583 | UI 引擎核心：`Invoke/Call/Paint` 安全绘制封装、`Frame/Text/Button/Backdrop` 基础构造器、`ShowPage/RefreshPage` 页面调度、`CreateSettings` 主窗骨架、`Layout/Refresh` 总入口 |
| 2 | `Tactic Echo Forever/UIComponents.lua` | 602 | 主题表 `U.theme` + 控件工厂：`CreateActionButton`、`StyleInput`、`CreateSectionCard`、`CreateToggleRow`、`CreateSegmentedControl`、`CreateSelectRow`、`CreateSliderRow`、`CreateStatusBadge`、`CreateHotkeyRow`、`Footer`、Tooltip、撤销删除、确认浮层、控件池 |
| 3 | `Tactic Echo Forever/Studio.lua` | 254 | Studio 行编辑：规则行、技能启用控件、拖放排序、插入目标 |
| 4 | `Tactic Echo Forever/StudioWorkbench.lua` | 507 | Studio 工作台：工具栏、主面板、详情窗、方案浮层、`LayoutStudioSettings` 响应式布局、`StudioAnchor` 重锚、`LayoutStudioRow` |
| 5 | `Tactic Echo Forever/StudioTools.lua` | 420 | 条件库、CDM 目录、实时探针、底部工具区 |
| 6 | `Tactic Echo Forever/SequenceEditor.lua` | 251 | 列表循环编辑器、次数策略、拖放接收 |
| 7 | `Tactic Echo Forever/CustomAPLEditor.lua` | 604 | 自定义优先级推荐编辑器、策略表单、规则拖拽 |
| 8 | `Tactic Echo Forever/SkillGroupEditor.lua` | 203 | 技能组编辑、组内步骤、拖放 |
| 9 | `Tactic Echo Forever/PlanShareUI.lua` | 278 | 方案/策略/捆绑包的导入导出界面 |
| 10 | `Tactic Echo Forever/HUD.lua` | 732 | 游戏内 HUD：九宫格圆角贴图 `RoundSurface`、图标遮罩、快捷方案、三态视觉、状态机与刷新 |
| 11 | `Tactic Echo Forever/HudStyles.lua` | 103 | HUD 样式清洗与应用（尺寸、透明度） |
| 12 | `Tactic Echo Forever/Presentation.lua` | 73 | HUD 只读呈现：距离/光环等视觉状态绘制，不参与输入 |

> 主窗 TOC 加载顺序：`UI.lua → UIComponents.lua → Studio*.lua → 各 Editor → HUD.lua → ...`。框架先于页面，页面先于 HUD。

## 三、原版架构与框架要点（学习重点）

### 3.1 安全绘制层 `UI.lua`（最该先学）
- `UI:Invoke/Call(object, method, ...)`：所有对控件的调用都经 `pcall`，失败不崩、记日志。
- `UI:Paint`：调用失败时触发 `UI:Error()` 记录 `UI_CALL_FAILED`，并在特定显隐操作后自动重排布局。
- `UI:WithUpdateFlag(flag, cb, ...)`：刷新重入保护，异常时释放标记并丢弃半成品布局缓存。
- `UI:Frame/Text/Button`：统一构造器，自动套用控件字体、回调保护、刷新。
- 核心原则：**呈现层持有零输入权限**（`HUD.lua:110` 明确注释 `Visual-only, unprotected frames`）。

### 3.2 主题与控件工厂 `UIComponents.lua`
- 主题表（`UIComponents.lua:5`）：
  - 字体层级 `fontBody=14 / fontHint=12 / fontSection=16 / fontPage=18 / fontTitle=20`，控件高 28，间距 8/24。
  - 配色：面板 `.055,.075,.105`、边框 `.24,.30,.39`、文字 `.94,.96,1`、次级 `.70,.76,.84`、焦点青绿 `.25,.90,.80`。
  - 状态色：就绪绿 / 未知琥珀 / 阻断红 / 禁用灰。
- 按钮工厂 `CreateActionButton`（第 298 行）：`BackdropTemplate` + `WHITE8X8` 纯色背景 `.07,.10,.15`、边框 `.34,.44,.58`；悬停 `.12,.20,.28`、按下 `.18,.28,.38`、主操作蓝 `.10,.32,.64/.35,.64,.97`、选中绿 `.08,.23,.20/.25,.85,.65`；禁用态自动变灰。
- 复合控件：`CreateSectionCard`（卡片 + 四边框 + 标题）、`CreateToggleRow`（开关行）、`CreateSegmentedControl`（分段选择，选项过多时降级为下拉菜单）、`CreateSliderRow`（滑块 + 可编辑输入框 + 校验）、`CreateHotkeyRow`（安全按键捕获）。
- 统一同步机制：`AddControlSync(sync, control)` + `RefreshControls()`，所有控件的显示态由 getter 集中刷新。
- 响应式：`RegisterPageWidth(parent, layout)` 登记宽度回调，`LayoutSettings` 变化时统一重排。

### 3.3 布局体系 `StudioWorkbench.lua:LayoutStudioSettingsContent`
- 以容器宽高计算 `scale`（最低 .85）与内容尺寸 `w/h`，页宽、活动区、工作区、底部栏都由 `w/h` 推导。
- `settingsLayoutSignature`：几何签名不变就跳过重排，只同步可见性，避免无谓重绘。
- `StudioAnchor(object, parent, x, y, w, h)`：所有控件统一重锚，缩放/ docking 时一致。
- 侧栏空间不足时改为覆盖式 inspector + 遮罩拦截底层点击，而不是无限缩小文字。

### 3.4 HUD 绘制 `HUD.lua`
- `RoundSurface`：九宫格圆角贴图（fill/border 两层 + 3×3 切片），配 `HUDIconMask.tga` 做圆形图标遮罩。
- `SurfaceColor` / `ApplyOpacity`：只改 HUD 外壳贴图颜色，不用父级透明度（避免影响技能图标与文字）。
- `StatusText`：把运行态（ready/blocked/standby/运行中）映射成中文标签 + 说明，`BlockCategory` 归类受阻原因。

## 四、TEFN UI 现状与差距

### 4.1 现有 UI 文件（分裂为两个插件）
| 文件 | 规模 | 现状 |
|---|---|---|
| `TEF_State_Lab/UI/Theme.lua` | 2.9 KB | 已有色表 + `T.button/T.input/T.panel/T.select` 工厂，**形同虚设**：仅被 `TEF_State_Lab` 插件使用 |
| `TEF_State_Lab/Observation/ObservationPanel.lua` | 200 行 | **正确使用 Theme 工厂的范例**（`UITheme.button/input/panel`） |
| `TEF_State_Lab/UI/Workspace.lua` | 27.8 KB | 只读诊断工作台，单体文件 |
| `format10_lab/ObservationPanel.lua` | 56 KB / 973 行 | 用户实机看到的配置主窗；自带一套 UI token，**不加载 Theme.lua**，自己画按钮/输入框/布局 |
| `format10_lab/RuntimeControls.lua` | 35 KB / 662 行 | HUD + 运行控制页；`buildInline()` 自己用 `UIPanelButtonTemplate` 画所有红金按钮 |

### 4.2 关键差距（按严重程度）
1. **框架层缺失**：原版有 `UI.lua` 的 `Paint/Call/Invoke/WithUpdateFlag`，TEFN 完全没有；控件调用失败会直接报错，没有统一降级。
2. **控件工厂没有被复用**：Theme.lua 有工厂，但 Format10 TOC 不加载它；`ObservationPanel` 与 `RuntimeControls` 各自用局部 `makeButton/button` 重复实现，样式不一致（这也是本次事故的直接原因）。
3. **两套并行面板**：`TEF_State_Lab/Observation/ObservationPanel.lua`（200 行，用工厂）与 `format10_lab/ObservationPanel.lua`（973 行，不用工厂）并存，职责重叠、易改错文件。
4. **主题落地方式错误**：上次只改 `Theme.lua` 色表，`format10_lab` 根本不读它；暴雪 `UIPanelButtonTemplate` 的红金贴图无法用文字色覆盖，必须换 `BackdropTemplate` + `SetBackdropColor`。
5. **无响应式布局框架**：原版有 `settingsLayoutSignature + StudioAnchor` 统一重排；TEFN 用硬编码坐标，改一处易错位。
6. **控件同步分散**：原版 `AddControlSync/RefreshControls` 集中刷新显示态；TEFN 各页面自己 `refresh`，易遗漏。

## 五、学习清单（建议顺序）

### 第 1 阶段：框架思想（先读，不动手）
1. `UI.lua` 第 1–108 行：`Invoke/Call/Paint/WithUpdateFlag/Frame/Text/Button/Backdrop` —— 理解「所有控件调用都经安全封装」。
2. `UI.lua` 第 146–285 行：`OpenSettings/CloseSettings/ShowPage/RefreshPageContent/CreateSettings` —— 理解页面调度与主窗骨架。
3. `UIComponents.lua` 第 1–69 行：主题表 + `ApplyControlFont/StyleText/StyleInput` —— 理解字体与配色如何统一注入。

### 第 2 阶段：控件工厂（要能照着写）
4. `UIComponents.lua` 第 290–344 行：`CreateActionButton/SetControlEnabled/StyleListRow` —— 按钮三态与列表行的标准画法。
5. `UIComponents.lua` 第 350–455 行：`CreateSectionCard/CreateToggleRow/CreateSegmentedControl` —— 复合控件的构造与响应式登记。
6. `UIComponents.lua` 第 459–594 行：`CreateSliderRow/CreateStatusBadge/CreateHotkeyRow/RefreshControls` —— 输入校验与集中同步。

### 第 3 阶段：布局与页面
7. `StudioWorkbench.lua` 第 360–479 行：`LayoutStudioSettingsContent/StudioAnchor/LayoutStudioRow` —— 响应式布局与签名缓存。
8. `UI.lua` 第 279–405 行 + `CustomAPLEditor.lua`：主窗如何组装各编辑器。

### 第 4 阶段：HUD 绘制（独立子系统）
9. `HUD.lua` 第 100–169 行：`RoundSurface/SurfaceColor/ApplyOpacity/mask` —— 圆角、遮罩、透明度分离。
10. `HUD.lua` 第 500–732 行：`Layout/Create/Refresh/RefreshState/VisualTick` —— HUD 布局与状态刷新。
11. `HudStyles.lua` + `Presentation.lua`：样式清洗与只读呈现。

### 第 5 阶段：对照 TEFN 找差距
12. 对照阅读 `TEF_State_Lab/Observation/ObservationPanel.lua`（正确使用工厂的 200 行范例）。
13. 再读 `format10_lab/ObservationPanel.lua` 与 `RuntimeControls.lua`，逐处标记「这里本应复用工厂」。

## 六、后续系统性改造建议（不在本次施工，需用户确认后立项）

> 原则：对齐原版架构，但不照搬运行契约；只重构呈现层，不碰来源质量判定、Secret 规范化、门禁与派发路径；分阶段、每阶段可回归。

1. **统一主题入口**：让 `format10_lab` 的 TOC 加载 `Theme.lua`，把 ObservationPanel 的私有 UI token 收敛为 `UITheme` 的引用，消除两套色表。
2. **提取共享控件层**：把 `Theme.lua` 升级为 TEFN 的 `UIComponents`——统一 `button/input/checkbox/sectionCard/segmented/statusBadge`，`ObservationPanel` 与 `RuntimeControls` 都改用它，杜绝各画各的。
3. **补最小安全绘制封装**：借鉴 `InvoKe/Call/Paint`，给工厂加 `pcall` 包裹与失败记录，避免单控件异常拖垮整个面板。
4. **统一运行控制页**：把 `RuntimeControls.buildInline` 的局部 `button/checkbox` 替换为共享工厂，一次性解决截图中整片红金按钮。
5. **合并/厘清两套面板**：明确 `TEF_State_Lab/Observation/ObservationPanel.lua` 与 `format10_lab/ObservationPanel.lua` 的定位，避免改错文件。
6. **响应式布局**：中后期引入 `layout signature + anchor` 思路，替代硬编码坐标，降低 DPI/缩放错位风险。

## 七、本次审计边界

- 本报告基于源码静态审计；原版截图观感、TEFN 实机配色/DPI 表现均未实机验证。
- 上次已部署的冷蓝改动只覆盖 `format10_lab/ObservationPanel.lua`，`RuntimeControls.lua` 的红金按钮仍未改——这是下一阶段改造的第一优先级。
- 未修改任何代码；未提交 git；未部署。
