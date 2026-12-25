# TEFN 实验插件 UI 改版 · 前端交接文档

日期：2026-12-10
交接对象：前端开发（游戏内 Lua 界面）
配套产物：
- 设计稿（可预览）：`docs/TEFN_UI_REDESIGN_2026-12-10.html`
- 审查依据：`docs/TEFN_UI_UX_REVIEW_2026-12-10.md`

> 范围：**仅 `experiments/tef-next-mvp` 实验项目的游戏内插件界面**（`TEF_State_Lab` 与 `format10_lab`）。不含正式 TEF、不含桌面 Qt 工作台。
> 红线：只改呈现、布局、文案、token；不改来源质量判定、Secret 规范化、观察配置草稿语义、运行门禁与派发路径，也不改 HUD 交互契约。

---

## 一、交付目标与优先级

| 批次 | 优先级 | 目标 | 验收门槛 |
| :--- | :--- | :--- | :--- |
| 批次一 | P0/P1 | 两套七页工作台收敛为单一入口；静态文本页改结构化状态行 | 用户可判断当前入口；七页名统一 |
| 批次二 | P1/P2 | 统一暖棕 `UITheme`；补四态；分页 4→6–8 | 四态可见；无主题混用 |
| 批次三 | P2 | 文案分层；token 文档化；实机验收矩阵 | 分辨率/缩放/明暗场景无重叠截断 |

建议顺序：批次一 → 批次二 → 批次三，逐批提交、逐批验收，不要跨批堆改动。

---

## 二、源码映射（改动落点）

| 设计主题 | 主要文件 | 关键函数 / 位置 | 改动性质 |
| :--- | :--- | :--- | :--- |
| 双入口收敛 | `TEF_State_Lab/UI/Workspace.lua` | `pages`（第 4 行）、`refresh()`（第 273 行起） | 降级为只读诊断：隐藏配置类控件，标题栏加用途说明 |
| 双入口收敛 | `format10_lab/ObservationPanel.lua` | `pageOrder`/`pageNames`（第 12–14 行） | 设为唯一入口；并入「动作目录」内容 |
| 结构化状态行 | `format10_lab/ObservationPanel.lua` | `refreshWorkspacePage()`（第 179 行起，`lines={...}` 与 `table.concat(lines,"\n")` 第 263 行） | 把 `lines` 数组改为行数据模型 + 逐行渲染 |
| 结构化状态行 | `TEF_State_Lab/UI/Workspace.lua` | `refresh()` 中 page1/5/7 的 `details` 字符串拼接 | 同上；静态说明与动态值分离 |
| 统一主题 | `format10_lab/ObservationPanel.lua` | `makeButton`（第 71 行，`UIPanelButtonTemplate`）、`makeInput`（第 76 行，`InputBoxTemplate`） | 改用 `lab.UITheme.button/input` |
| 控件四态 | `TEF_State_Lab/UI/Theme.lua` | `paint()`（第 16 行）、`T.button`（第 22 行）、`T.input`（第 38 行） | 增加 `disabled/focus/readonly` 绘制分支 |
| 分页容量 | `format10_lab/ObservationPanel.lua` | `PAGE_SIZE=4`（第 3 行） | 提至 6–8，保留搜索与翻页逻辑 |
| 分页容量 | `TEF_State_Lab/UI/Workspace.lua` | `math.ceil(#filtered/5)`（第 378–379 行，目录/已选各 5 行） | 与 Format10 保持同一档位 |
| 文案分层 | 两插件状态页 | `publicStatus()`（format10 第 108 行）、`textQuality()`（Workspace 第 69 行） | 拆徽标/短因/Tooltip，原文进 Tooltip 不改字 |
| token 文档化 | `TEF_State_Lab/UI/Theme.lua` | `colors`（第 4–9 行） | 在实验 docs 建 token 表，供跨模块复用 |

> 只读诊断窗口实现提示：`Workspace` 的 `refresh()` 已按 `page==3 or page==4` 判断 `observing` 并统一 Show/Hide 控件（第 355–359 行）。降级时复用这一机制扩展为「配置只读」，不要新开输入链。

---

## 三、设计 token（真实值 + 新增项）

现有真实 token（`Theme.lua`，落地以 RGBA 为准，hex 仅供核对）：

| token | RGBA | hex | 用途 |
| :--- | :--- | :--- | :--- |
| panel | .069,.058,.047,.98 | #120F0C | 面板底 |
| border | .48,.42,.37,1 | #7A6B5E | 描边 |
| button | .12,.105,.09,1 | #1F1B17 | 按钮常态 |
| hover | .20,.17,.14,1 | #332B24 | 按钮悬停 |
| selected | .30,.23,.17,1 | #4D3B2B | 选中 |
| accent | .86,.65,.50,1 | #DBA680 | 强调/焦点 |
| input | .055,.048,.042,1 | #0E0C0B | 输入框底 |
| text | .93,.91,.88,1 | #EDE8E0 | 主文字 |

新增语义 token（需确认后写入 `T.colors`）：`text-secondary`、六个 `status-*`（public/visual/unknown/stale/simulated/unconfigured）、`row-height=24`、`space-grid=8`。
来源质量徽标必须「文字 + 形状」双编码（●/○/◆/✕/▲/▬），颜色仅辅助，灰度下仍可辨。

---

## 四、组件规格

- **面板**：主窗口 880×560；内容区 642×680，滚动视口 668×366（现状值，改内部排布不改定位与持久化）。
- **导航按钮**：七页，142×28；状态 default/hover/selected + 新增 focus/disabled。
- **输入框**：26–28 高，内边距 8；状态 default/focus + 新增 readonly/disabled。
- **状态行**：行高 24；三列 = 质量徽标 96px + 字段标签 130px + 值/短因弹性；长原因进 Tooltip。
- **观察行**：目录项/已选项双列，行距 32，宽约 288；选中沿用 `UITheme.select`。
- **滚动区**：垂直滚动；分页容量建议 8（区间 6–8，需确认）。

---

## 五、交互与状态

1. **草稿**：切页不自动保存，字段变更标记 pending 并提示「字段有未暂存修改；请暂存条目后再切换。」（已实现，不改逻辑）；本改版只为该状态补 disabled 视觉与原因。
2. **Tooltip**：目录/已选行悬停显示完整条目名，`OnLeave` 按 owner 清理（已实现，不改）。
3. **拖动/持久化**：Workspace 主窗拖动存位经 `issecretvalue` 校验写 `TEF_StateLabDB.workspaceWindow`（已实现，不改）。
4. **质量呈现**：UNKNOWN/受限/过期一律如实标注，Secret 经 `publicValue`/`issecretvalue` 规范化（红线，不改）。
5. **动效**：不新增动画；状态变化用稳定文本，不靠闪烁表达「恢复中」。

---

## 六、验收清单（实机才可判定）

- [ ] 单一入口明确，用户可判断当前使用哪个窗口。
- [ ] 七页名称与顺序统一；切页不自动保存草稿、无旧页覆盖。
- [ ] 1920×1080 / 1280×720 与低/中/高 UI Scale：状态行、导航、输入框无重叠/越界/文字截断。
- [ ] 来源质量文案逐页准确，UNKNOWN 不伪装真值（红线）。
- [ ] 结构化状态行标签-值对齐，长原因进 Tooltip 不挤压。
- [ ] 按钮/输入框四态可见，disabled 有原因。
- [ ] 分页容量调整后，增删/排序/暂存/保存流程不回归。
- [ ] 暖棕主题在明/暗游戏场景下文字与描边对比度达标。
- [ ] 所有改动未触碰来源质量判定、Secret 规范化、草稿语义与派发门禁（契约）。

## 七、未决项（施工前需拍板）

1. 是否确认以 `format10_lab` 工作台为唯一配置入口、`Workspace` 降级为只读诊断（P0 前提）。
2. `Workspace` 的「动作目录」页并入 Format10「基础观察」还是保留独立只读页。
3. 分页容量档位：6 / 7 / 8 取哪个（需兼顾低窗口高度可达性）。
4. 是否将 `format10_lab` 全面替换为暖棕 `UITheme`（替换原生模板）。
5. 实机环境：目标客户端 `wowf` 1.60.1 是否已部署实验插件、当前角色是否只启用一个 AP 信号源。

## 八、边界说明

设计稿为静态 HTML 高保真预览，用于交互与视觉意图交接，不是可直接编译的插件代码；所有 hex 与尺寸取自源码或审查报告，未臆测实机数据。仓库内无游戏前台实机截图，凡「无重叠/可读/对比度达标」均为待验收项，不写「已通过」。本稿未修改任何源码、配置或运行契约。
