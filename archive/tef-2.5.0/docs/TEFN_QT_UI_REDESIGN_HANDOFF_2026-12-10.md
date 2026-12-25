# TEK Next Qt 工作台 UI 改版·前端交接规格（2026-12-10）

## 一、交付物与状态

| 产物 | 路径 | 状态 |
| :--- | :--- | :--- |
| 六维评估报告 | `docs/TEFN_QT_UI_UX_REVIEW_2026-12-10.md` | 已交付 |
| 高保真对照设计稿 | `docs/TEFN_QT_UI_REDESIGN_2026-12-10.html` | 已交付，待确认 |
| 本交接规格 | `docs/TEFN_QT_UI_REDESIGN_HANDOFF_2026-12-10.md` | 已交付，待确认 |

**当前状态：设计稿阶段，尚未动任何 Qt 源码。** 需用户确认本文第六节的 6 项后施工。

## 二、源码映射表

所有行号来自 2026-12-10 当前工作区，施工前请复核。

| 目标 | 文件与行号 | 现状 | 改动要点 |
| :--- | :--- | :--- | :--- |
| 全局字号 | `tek_next/qt_prototype/theme.py:3` | 正文 11pt，`Microsoft YaHei UI` | 正文 → 9pt；字体不变 |
| 标题层级 | `theme.py:6-8` | 标题 15pt、分组 11pt、muted 仅改色 | 标题 14pt、分组 10pt/600、muted 8pt |
| 树行高 | `theme.py:19` | `min-height:28px` | → 24px |
| 按钮样式 | `theme.py:10-16` | `padding:5px 10px`，无 `min-height`；无危险态 | 加 `min-height:24px`、`#danger`、`#secondary`、焦点态 |
| 状态色 | `theme.py:13-22` | 5 种蓝近似色、无语义色 | 归一为 `--primary/-dark/-light` + success/warning/danger/unknown |
| 间距令牌 | `theme.py` 全文 | 无 spacing 常量，散落于 `workbench.py:795/834/893/907` | 新增 `SPACE_XS=4/SM=8/MD=12/LG=16`，统一引用 |
| 菜单样式 | `theme.py` 全文 | **完全无** `QMenuBar`/`QMenu` 规则 | 新增栏/项/悬停/禁用/勾选/分隔线样式，字体继承正文 |
| 菜单结构 | `workbench.py:771-794` | 文件/本地资源/编辑/观察 HUD；文件菜单约 17 项仅 1 分隔符 | 重组为文件/编辑/视图/工具/帮助；文件菜单分五组 |
| 菜单死项 | `workbench.py:786` | `mini.setVisible(False)` 永久隐藏 | 移除该项 |
| 快捷键 | `workbench.py:781-782` | 仅 Ctrl+S/Z/Y | 补 Ctrl+Return / Ctrl+, / F9 |
| 早期原型菜单 | `main_window.py:24-25` | 视图/帮助，与工作台不一致 | 帮助入口并入工作台统一体系 |
| 顶部状态条 | `workbench.py:819-831` | 单行 9 控件；问题按钮 `setFixedWidth(120)`；状态 `setMaximumWidth(300)` | 拆两行；三个语义胶囊；去掉固定宽度 |
| 硬编码样式 1 | `workbench.py:830` | `dispatch_readiness` 内联 `#c5ccd4/#edf1f5/#263442` | 迁入 theme，改用语义色 |
| 硬编码样式 2 | `workbench.py:833` | `pending_lock_banner` 内联 `#c79b3b/#fff5d9` | 迁入 theme，警告令牌 + 文字冗余 |
| 底部诊断 | `workbench.py:795-813` | 四组手写控制条，状态标签窄 | 四个带标题小面板，状态独占一行 |
| 临时探针 | `workbench.py:814-816` | 奥冲四格观察行 | **保留**，验证完成前不删 |
| 三栏分割 | `workbench.py:915` | `setSizes([230,540,390])`，可拖动初始比例 | 微调初始比例（建议 `[220,560,400]`），右栏标签定宽 96px |
| 表单空选中 | `workbench.py:871-891`、`:917` | `enable_editor(False)` 仅禁用，仍显默认值 | 隐藏表单与页脚，显示占位提示；选中恢复旧值 |
| 方案树标记 | `workbench.py:843-844` | 项文本只有「类型 · 名称 (数量)」 | 加 `● 使用中/○ 已启用/× 停用`，切换后立即刷新 |
| 焦点态 | `theme.py:17` | `QLineEdit` 无 focus 规则 | 加 focus 主色描边 + 浅色光晕 |
| 测试 | `tests/test_qt_workspace.py` | 现有断言锁死部分文案/几何 | 新增方案标记、胶囊更新、空选中、无横向滚动断言；不删旧断言 |

## 三、推荐令牌表（写入 `theme.py`）

```python
# 字号
FONT_BODY = '9pt'        # QMainWindow, QWidget
FONT_HEADING = '14pt'    # QLabel#heading
FONT_SECTION = '10pt'    # QLabel#section, 600
FONT_MUTED = '8pt'       # QLabel#muted
ROW_MIN_HEIGHT = 24      # QTreeView::item
CTRL_MIN_HEIGHT = 24     # QPushButton/QComboBox/QSpinBox/QLineEdit

# 间距（4px 网格）
SPACE_XS, SPACE_SM, SPACE_MD, SPACE_LG = 4, 8, 12, 16

# 主色（合并 5 种蓝）
PRIMARY = '#3578ca'
PRIMARY_DARK = '#245aab'     # 合并 #1e518c/#286ab6/#164982
PRIMARY_LIGHT = '#e9f1fe'    # 合并 #e5f0ff/#dcecff

# 文字（合并灰阶）
TEXT = '#202b3a'             # 合并 #263442
TEXT_SUB = '#37475b'         # 合并 #657286
TEXT_MUTED = '#728094'
TEXT_DISABLED = '#a3adba'

# 边框
BORDER = '#d6dce4'           # 合并 #c5ccd4
BORDER_STRONG = '#c8d1dd'    # 合并 #dfe4e9

# 语义色（状态必须颜色+文字+形状三通道）
SUCCESS, SUCCESS_LIGHT = '#16845a', '#e6f4ed'
WARNING, WARNING_LIGHT = '#b07d15', '#fff5d9'
DANGER, DANGER_LIGHT = '#c0392b', '#fdeceb'
UNKNOWN, UNKNOWN_LIGHT = '#8a95a3', '#eef1f5'
```

## 四、菜单重组清单

| 现菜单 | 现项 | 新归属 |
| :--- | :--- | :--- |
| 文件 | 保存 Qt 工作区（Ctrl+S）、放弃未保存修改 | 文件 → 工作区组（提到首组） |
| 文件 | 导入 Tk 工作区、从游戏目录导入 TEF_DB、导入原版 TEF 配置、设置游戏目录、导入方案包、导入分享码 | 文件 → 导入组（加分隔符） |
| 文件 | 导出诊断包、导出全部方案、导出当前方案、导出当前方案/策略/职业分享码 | 文件 → 导出与分享组 |
| 文件 | 打开日志目录、清理过期日志、核查并解除旧锁定、软件设置、退出 | 文件 → 诊断与维护组 / 会话组 |
| 本地资源 | 全部 7 项 | 工具菜单（或保留「本地资源」作为工具子菜单，待确认） |
| 编辑 | 撤销/重做 | 编辑（不变） |
| 观察 HUD | 启用/隐藏、启动观察、三种 HUD、锁定、缩放、连接诊断 | 视图 → 观察 HUD 子菜单 |
| 观察 HUD | 简洁版（永久隐藏项） | 删除 |
| （新增） | 界面说明、来源质量说明 | 帮助 |

## 五、不改动清单（红线）

1. 策略求值、资格诊断、冷却门禁、来源质量（PUBLIC/VISUAL/UNKNOWN/STALE/SIMULATED 等）判定与文案。
2. 派发门禁、输入保护、锁定核查、`castGUID` 回执、心跳与重试语义。
3. Format 10 解码、观察帧新鲜度、AP 信号与身份墓碑。
4. 保存/加载、草稿语义、方案导入导出与分享码格式。
5. 临时奥冲四格探针（`workbench.py:814-816`）——验证完成前保留。
6. 不改 `main_window.py` 早期原型的运行逻辑，仅对齐菜单命名。

## 六、验收清单

- 1920×1080 与 1280×720 下无文字裁切、无横向滚动条、无控件重叠；菜单样式与主窗口一致。
- 切换「设为选用方案」后，方案树对应项立刻出现使用中标记（文字+形状）。
- 观察帧到达后，三个状态胶囊的会话/序号/代次逐帧更新；门禁原因完整可见（Tooltip 保留全文）。
- 未选中条目时表单与页脚隐藏；选中后恢复且旧值不丢失。
- 硬编码样式两处已迁入主题，grep `setStyleSheet` 仅剩 `workbench.py:97` 的主题入口与必要的动态样式。
- Qt 全量回归通过；与本次改造无关的断言保持；来源质量/派发/门禁/保存逻辑无改动。
- 以上为离线与截图验收目标；实机点击、字体渲染与不同 DPI 缩放仍需用户确认，不写成已通过。

## 七、待确认事项（确认后才动工）

1. **正文 9pt 是否接受**：建议 9pt；若偏小可改 10pt，布局仍按 8px 网格，但顶部两行更占高度。
2. **文件菜单是否按五组重构**：建议分「工作区/导入/导出与分享/诊断与维护/会话」并把保存提到首组；会移动多项菜单位置，功能不变。
3. **是否统一五菜单体系**：建议「文件/编辑/视图/工具/帮助」，新增帮助、工具吸收本地资源、视图吸收观察 HUD。
4. **底部诊断改四分组面板**：信息更清楚，占用高度略增；诊断区默认隐藏，展开时才体现。
5. **方案树标记方式**：建议文字+形状双编码（色觉友好）；可改为仅文字。
6. **空选中隐藏表单**：建议隐藏并显示占位提示；也可保留禁用态但清空显示值。

## 八、与旧审计稿的差异（供交叉核对）

- 旧稿 `QT_UI_WORKBUDDY_REDESIGN_2026-12-10.md` 引用的截图 `artifacts/qt-ui-audit-window-20261210.png` 在仓库中不存在；本报告不采信截图证据，全部以源码为准。
- 旧稿称「右栏固定 390px」，实为 `QSplitter.setSizes([230,540,390])` 的可拖动初始比例，非固定宽度；问题实质是初始比例 + 表单标签无定宽。
- 旧稿未覆盖菜单与颜色搭配两维；本次新增（菜单 3/10、颜色 5/10），并给出菜单重组与配色归一方案。
- 旧稿顶部记「7 控件」，源码实为 9 控件（含派发按钮、结束、重置、问题、状态、保存等）。
