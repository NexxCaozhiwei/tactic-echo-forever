"""实验工作台的浅色主题（视觉令牌集中处）。

本文件只定义 Qt 样式表字符串与间距常量，不含任何业务逻辑。
状态语义色仅用于呈现；来源质量、门禁与派发判定仍在各自模块中完成。
"""
# 间距令牌（4px 网格）
SPACE_XS = 4
SPACE_SM = 8
SPACE_MD = 12
SPACE_LG = 16

# 语义色（颜色 + 文字 + 形状三通道表达，颜色不单独承载状态）
PRIMARY = "#3578ca"
PRIMARY_DARK = "#245aab"
PRIMARY_LIGHT = "#e9f1fe"
TEXT = "#202b3a"
TEXT_SUB = "#37475b"
TEXT_MUTED = "#728094"
TEXT_DISABLED = "#a3adba"
BORDER = "#d6dce4"
BORDER_STRONG = "#c8d1dd"
SUCCESS = "#16845a"
SUCCESS_LIGHT = "#e6f4ed"
WARNING = "#b07d15"
WARNING_LIGHT = "#fff5d9"
WARNING_BORDER = "#c79b3b"
DANGER = "#c0392b"
DANGER_LIGHT = "#fdeceb"
UNKNOWN = "#8a95a3"
UNKNOWN_LIGHT = "#eef1f5"

STYLE = f"""
/* 基础：正文 9pt，标题/分组/辅助分层；字体不变，不引入新依赖 */
QMainWindow, QWidget {{ background: #f3f4f6; color: {TEXT}; font-family: 'Microsoft YaHei UI'; font-size: 9pt; }}
QLabel {{ background: transparent; }}
QFrame#panel, QGroupBox {{ background: #ffffff; border: 1px solid {BORDER}; border-radius: 6px; }}
QLabel#heading {{ font-size: 14pt; font-weight: 700; }}
QLabel#section {{ font-size: 10pt; font-weight: 600; color: {TEXT_SUB}; }}
QLabel#muted {{ font-size: 8pt; color: {TEXT_MUTED}; }}
QLabel#badge {{ background: {PRIMARY_LIGHT}; color: {PRIMARY_DARK}; border-radius: 9px; padding: 2px 9px; }}

/* 控件四态：统一 24px 最小高度，hover/focus/disabled 走同一套令牌 */
QPushButton, QToolButton {{ background: #ffffff; border: 1px solid {BORDER_STRONG}; border-radius: 4px; padding: 4px 10px; min-height: 24px; }}
QPushButton:hover, QToolButton:hover {{ border-color: {PRIMARY}; background: {PRIMARY_LIGHT}; }}
QPushButton:focus, QToolButton:focus {{ border-color: {PRIMARY}; }}
QPushButton:pressed {{ background: {PRIMARY_LIGHT}; }}
QToolButton:checked, QPushButton#foldToggle:checked {{ background: {PRIMARY_LIGHT}; border-color: {PRIMARY}; color: {PRIMARY_DARK}; font-weight: 600; }}
/* 折叠按钮与其它工具按钮同宽：按文字自然宽度，不额外撑宽。
   曾设 min-width:96px 导致「高级设置/探测预览」比同行按钮宽一大截，视觉参差。 */
QPushButton:disabled {{ color: {TEXT_DISABLED}; background: #f5f6f8; border-color: {BORDER}; }}
QPushButton#primary {{ background: {PRIMARY}; border-color: {PRIMARY}; color: white; }}
QPushButton#secondary {{ background: #ffffff; border-color: {BORDER_STRONG}; color: {TEXT_SUB}; }}
/* 策略区撤销／保存的小尺寸按钮：比常规工具按钮矮，避免抢占条件编辑空间 */
QPushButton#compact {{ min-height: 18px; padding: 2px 8px; font-size: 8pt; }}
QPushButton#danger {{ background: transparent; border-color: transparent; color: {DANGER}; }}
QPushButton#danger:hover {{ background: {DANGER_LIGHT}; border-color: {DANGER}; }}
/* 危险操作的描边变体：用于工具条中与描边按钮并排的清空/删除，保持对齐与一致边界 */
QPushButton#danger-outline {{ background: #ffffff; border: 1px solid {DANGER}; color: {DANGER}; }}
QPushButton#danger-outline:hover {{ background: {DANGER_LIGHT}; border-color: {DANGER}; }}
/* 派发按钮三态色块：蓝=派发待命（可点启动）、绿=正在派发（checked，可点暂停）、
   琥珀=派发暂停（未就绪）。颜色与文字/图标共同表达，颜色不单独承载状态。 */
QPushButton#dispatchToggle {{ background: {PRIMARY}; border-color: {PRIMARY}; color: white; font-weight: 700; min-width: 150px; min-height: 24px; }}
QPushButton#dispatchToggle[dispatchState="paused"] {{ background: {WARNING}; border-color: {WARNING}; color: white; }}
QPushButton#dispatchToggle:checked {{ background: {SUCCESS}; border-color: {SUCCESS}; color: white; }}
QPushButton#dispatchToggle:disabled {{ background: #edf0f4; border-color: {BORDER}; color: {UNKNOWN}; }}
/* 未就绪的“派发暂停”态仍禁用（门禁不放宽），但保留琥珀色区别于 stop 模式的中性灰；
   原因在 tooltip 与状态行给出，颜色不单独承载状态。 */
QPushButton#dispatchToggle[dispatchState="paused"]:disabled {{ background: {WARNING}; border-color: {WARNING_BORDER}; color: white; }}

/* 输入与列表：焦点用主色描边，取代系统默认焦点框 */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTreeView, QListView, QTableView {{ background: #ffffff; border: 1px solid {BORDER}; border-radius: 4px; padding: 4px; min-height: 24px; selection-background-color: {PRIMARY_LIGHT}; selection-color: {PRIMARY_DARK}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {PRIMARY}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{ color: {TEXT_DISABLED}; background: #f5f6f8; }}
QHeaderView::section {{ background: #f6f8fb; color: {TEXT_SUB}; border: none; border-bottom: 1px solid {BORDER}; padding: 5px 4px; }}
QTreeView::item {{ min-height: 24px; }} QTreeView::item:selected {{ background: {PRIMARY_LIGHT}; color: {PRIMARY_DARK}; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background: white; }}
QTabBar::tab {{ background: #eef1f5; border: 1px solid {BORDER}; padding: 6px 13px; }}
QTabBar::tab:selected {{ background: #ffffff; color: {PRIMARY_DARK}; border-bottom-color: #ffffff; }}
QSplitter::handle {{ background: #e6eaf0; width: 5px; }}
QStatusBar {{ background: #ffffff; border-top: 1px solid {BORDER}; }}
QDockWidget::title {{ background: #eef1f5; padding: 6px; }}

/* 菜单：此前完全无样式，走系统默认字体/配色，与主窗口割裂 */
QMenuBar {{ background: #f8f9fb; border-bottom: 1px solid {BORDER}; padding: 2px 6px; }}
QMenuBar::item {{ background: transparent; padding: 4px 10px; border-radius: 4px; }}
QMenuBar::item:selected {{ background: {PRIMARY_LIGHT}; color: {PRIMARY_DARK}; }}
QMenuBar::item:disabled {{ color: {TEXT_DISABLED}; }}
QMenu {{ background: #ffffff; border: 1px solid {BORDER}; border-radius: 6px; padding: 5px 0; }}
QMenu::item {{ padding: 5px 26px; }}
QMenu::item:selected {{ background: {PRIMARY_LIGHT}; color: {PRIMARY_DARK}; }}
QMenu::item:disabled {{ color: {TEXT_DISABLED}; }}
QMenu::item:checked {{ font-weight: 600; color: {PRIMARY_DARK}; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 4px 8px; }}
QMenu::indicator {{ width: 12px; height: 12px; }}

/* 状态胶囊：颜色 + 文字 + 形状，颜色不单独承载语义 */
QLabel#stateChip {{ border-radius: 11px; padding: 3px 10px; border: 1px solid {BORDER}; background: {UNKNOWN_LIGHT}; color: {TEXT_MUTED}; }}
QLabel#stateChipOk {{ border-radius: 11px; padding: 3px 10px; border: 1px solid #bfe0d0; background: {SUCCESS_LIGHT}; color: {SUCCESS}; }}
QLabel#stateChipWarn {{ border-radius: 11px; padding: 3px 10px; border: 1px solid {WARNING_BORDER}; background: {WARNING_LIGHT}; color: {WARNING}; }}
QLabel#stateChipBlock {{ border-radius: 11px; padding: 3px 10px; border: 1px solid #f3c3bf; background: {DANGER_LIGHT}; color: {DANGER}; }}

/* 顶部门禁条与待核查横幅：此前为内联硬编码，统一收归主题 */
QLabel#dispatchReadiness {{ padding: 4px 8px; border: 1px solid {BORDER}; background: #edf1f5; color: {TEXT}; border-radius: 4px; }}
QWidget#pendingLockBanner {{ border: 1px solid {WARNING_BORDER}; background: {WARNING_LIGHT}; border-radius: 4px; }}

/* 表单空选中占位：与禁用态区分，避免“禁用但仍显默认值” */
QLabel#formPlaceholder {{ color: {TEXT_MUTED}; background: #fafbfc; border: 1px dashed {BORDER_STRONG}; border-radius: 4px; padding: 16px 10px; }}

/* 底部诊断分组 */
QGroupBox#diagGroup {{ background: #ffffff; border: 1px solid {BORDER}; border-radius: 4px; margin-top: 8px; }}
QGroupBox#diagGroup::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; color: {TEXT_SUB}; }}
QLabel#diagStatus {{ padding: 4px 6px; background: {UNKNOWN_LIGHT}; border-radius: 3px; color: {TEXT_MUTED}; }}
"""
