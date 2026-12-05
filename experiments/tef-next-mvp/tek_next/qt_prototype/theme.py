"""实验工作台的浅色主题。"""
STYLE = """
QMainWindow, QWidget { background: #f3f4f6; color: #202b3a; font-family: 'Microsoft YaHei UI'; font-size: 11pt; }
QLabel { background: transparent; }
QFrame#panel, QGroupBox { background: #ffffff; border: 1px solid #d6dce4; border-radius: 5px; }
QLabel#heading { font-size: 15pt; font-weight: 700; }
QLabel#section { font-size: 11pt; font-weight: 700; color: #37475b; }
QLabel#muted { color: #728094; }
QLabel#badge { background: #e9f1fe; color: #245aab; border-radius: 9px; padding: 3px 9px; }
QPushButton, QToolButton { background: #ffffff; border: 1px solid #c8d1dd; border-radius: 4px; padding: 5px 10px; }
QPushButton:hover, QToolButton:hover { border-color: #5489d4; background: #f2f7ff; }
QPushButton:disabled { color: #a3adba; background: #f5f6f8; border-color: #dfe4e9; }
QPushButton#primary { background: #3578ca; border-color: #3578ca; color: white; }
QPushButton#dispatchToggle { background: #3578ca; border-color: #3578ca; color: white; font-weight: 700; min-width: 150px; }
QPushButton#dispatchToggle:checked { background: #16845a; border-color: #126d4a; color: white; }
QPushButton#dispatchToggle:disabled { background: #edf0f4; border-color: #d6dce4; color: #8a95a3; }
QLineEdit, QComboBox, QTreeView, QListView, QTableView { background: #ffffff; border: 1px solid #d6dce4; border-radius: 4px; padding: 4px; selection-background-color: #dcecff; selection-color: #1e518c; }
QHeaderView::section { background: #f6f8fb; color: #657286; border: none; border-bottom: 1px solid #d6dce4; padding: 7px 4px; }
QTreeView::item { min-height: 28px; } QTreeView::item:selected { background: #e5f0ff; color: #164982; }
QTabWidget::pane { border: 1px solid #d6dce4; background: white; }
QTabBar::tab { background: #eef1f5; border: 1px solid #d6dce4; padding: 7px 15px; }
QTabBar::tab:selected { background: #ffffff; color: #286ab6; border-bottom-color: #ffffff; }
QSplitter::handle { background: #e6eaf0; width: 5px; }
QStatusBar { background: #ffffff; border-top: 1px solid #d6dce4; }
QDockWidget::title { background: #eef1f5; padding: 6px; }
"""
