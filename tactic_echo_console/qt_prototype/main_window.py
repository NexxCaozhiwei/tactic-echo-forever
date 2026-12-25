"""Q0/Q1 模拟数据界面，所有方案和技能均为示例。"""
from PySide6.QtCore import Qt, QSettings, QSortFilterProxyModel
from PySide6.QtGui import QStandardItem, QStandardItemModel, QAction
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDockWidget, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QPushButton, QSplitter, QTabWidget, QTreeView,
    QVBoxLayout, QWidget, QHeaderView)
from .theme import STYLE

def label(text, role=None):
    obj=QLabel(text)
    if role: obj.setObjectName(role)
    return obj

def panel():
    obj=QFrame(); obj.setObjectName('panel'); return obj

class MainWindow(QMainWindow):
    def __init__(self, settings_path):
        super().__init__(); self.settings=QSettings(str(settings_path), QSettings.Format.IniFormat)
        self.setWindowTitle('TEK Next · Qt 界面原型'); self.resize(1280,800); self.setMinimumSize(980,620); self.setStyleSheet(STYLE)
        self._menu(); self._build(); self._restore()

    def _menu(self):
        menu=self.menuBar().addMenu('视图'); self.diag_action=QAction('显示诊断',self); self.diag_action.setCheckable(True); menu.addAction(self.diag_action)
        help_menu=self.menuBar().addMenu('帮助'); info=QAction('界面原型：使用模拟数据',self); info.setEnabled(False); help_menu.addAction(info)

    def _build(self):
        central=QWidget(); outer=QVBoxLayout(central); outer.setContentsMargins(16,12,16,12); outer.setSpacing(10)
        top=QHBoxLayout(); top.addWidget(label('TEK Next','heading')); top.addSpacing(8); top.addWidget(label('Qt 原型 · 模拟数据','badge')); top.addStretch()
        top.addWidget(label('当前职业：法师（示例）','muted')); top.addSpacing(12); top.addWidget(label('● 未连接','muted'))
        for text in ('撤销','重做','保存'):
            b=QPushButton(text); b.setEnabled(False); top.addWidget(b)
        outer.addLayout(top)
        self.splitter=QSplitter(Qt.Orientation.Horizontal); outer.addWidget(self.splitter,1)
        self._left(); self._middle(); self._right(); self.splitter.setSizes([235,590,420]); self.setCentralWidget(central)
        self.diag=QDockWidget('诊断（模拟）',self); self.diag.setObjectName('prototypeDiagnostics'); self.diag.setWidget(label('当前为界面原型，未连接 AP、配置服务或输入链路。'))
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea,self.diag); self.diag.hide()
        self.diag_action.toggled.connect(self.diag.setVisible); self.diag.visibilityChanged.connect(self.diag_action.setChecked)
        self.statusBar().showMessage('模拟数据  ·  不读取游戏配置  ·  未启用派发')

    def _left(self):
        box=panel(); v=QVBoxLayout(box); v.setContentsMargins(12,12,12,12); v.addWidget(label('职业工作区','section'))
        combo=QComboBox(); combo.addItems(['法师（示例）','圣骑士（示例）']); v.addWidget(combo)
        v.addSpacing(10); v.addWidget(label('已保存方案','section'))
        for name in ('●  常用方案','○  单体方案','○  测试方案'):
            item=label(name,'muted'); item.setContentsMargins(5,5,0,5); v.addWidget(item)
        v.addSpacing(10); v.addWidget(label('技能库','section'))
        search=QLineEdit(); search.setPlaceholderText('搜索技能名称或 ID'); v.addWidget(search)
        self.library_model=QStandardItemModel(self)
        for text in ('奥术冲击   ·   1239700','奥术飞弹   ·   10212','奥术智慧   ·   10157','冰甲术   ·   10220','魔甲术   ·   22783','魔法晶水   ·   8079'):
            self.library_model.appendRow(QStandardItem(text))
        proxy=QSortFilterProxyModel(self); proxy.setSourceModel(self.library_model); proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive); search.textChanged.connect(proxy.setFilterFixedString)
        tree=QTreeView(); tree.setModel(proxy); tree.setHeaderHidden(True); tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); v.addWidget(tree,1)
        v.addWidget(label('示例列表 · 图标资源待接入','muted')); self.splitter.addWidget(box)

    def _middle(self):
        box=panel(); v=QVBoxLayout(box); v.setContentsMargins(12,12,12,12)
        header=QHBoxLayout(); header.addWidget(label('方案内容','section')); header.addStretch(); header.addWidget(label('示例方案  ·  未保存','muted')); v.addLayout(header)
        tabs=QTabWidget(); self.tabs=tabs
        for name in ('优先级推荐','列表循环','增益与紧急'):
            page=QWidget(); layout=QVBoxLayout(page); layout.setContentsMargins(10,10,10,10)
            bar=QHBoxLayout(); bar.addWidget(label('方案一','section')); bar.addStretch()
            for text in ('＋ 技能','＋ 技能组'):
                b=QPushButton(text); b.setEnabled(False); bar.addWidget(b)
            layout.addLayout(bar)
            model=QStandardItemModel(self); model.setHorizontalHeaderLabels(['技能 / 技能组','按键','状态','策略摘要'])
            if name=='增益与紧急': rows=[('奥术智慧','F2','启用','增益不存在时使用'),('冰甲术','F3','启用','增益不存在时使用')]
            else: rows=[('奥术冲击','2','启用','满足条件时使用'),('奥术飞弹组','—','启用','技能组 · 2 步'),('寒冰箭','E','启用','默认使用')]
            for row in rows:
                items=[QStandardItem(s) for s in row]; model.appendRow(items)
                if row[0]=='奥术飞弹组':
                    for child in ('奥术冲击','奥术飞弹'):
                        items[0].appendRow([QStandardItem(child),QStandardItem('—'),QStandardItem('启用'),QStandardItem('默认使用')])
            tree=QTreeView(); tree.setModel(model); tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); tree.setRootIsDecorated(True)
            tree.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch); tree.header().setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch)
            tree.expandAll(); layout.addWidget(tree); tabs.addTab(page,name)
        v.addWidget(tabs,1); v.addWidget(label('示例内容仅用于布局评审；操作和配置不会保存。','muted')); self.splitter.addWidget(box)

    def _right(self):
        box=panel(); v=QVBoxLayout(box); v.setContentsMargins(14,12,14,12)
        v.addWidget(label('策略属性','section')); v.addWidget(label('奥术冲击  ·  ID 1239700','muted')); v.addSpacing(10)
        for title,detail in (('基本属性','启用状态      使用次数      人工内置 CD'),('使用策略','任一使用策略组满足时，允许使用'),('跳过策略','任一跳过策略满足时，跳过该条目'),('目标与触发','目标方式      触发方式      使用额度'),('高级设置','技能组属性与低频选项')):
            card=panel(); lay=QVBoxLayout(card); lay.setContentsMargins(10,8,10,8); lay.addWidget(label(title,'section')); description=label(detail,'muted'); description.setWordWrap(True); lay.addWidget(description); v.addWidget(card)
        v.addStretch(); v.addWidget(label('属性面板为静态示例，编辑功能将在后续阶段迁移。','muted')); self.splitter.addWidget(box)

    def _restore(self):
        geometry=self.settings.value('window/geometry'); state=self.settings.value('window/state'); splitter=self.settings.value('window/splitter')
        if geometry: self.restoreGeometry(geometry)
        if state: self.restoreState(state)
        if splitter: self.splitter.restoreState(splitter)

    def closeEvent(self,event):
        self.settings.setValue('window/geometry',self.saveGeometry()); self.settings.setValue('window/state',self.saveState()); self.settings.setValue('window/splitter',self.splitter.saveState()); self.settings.sync(); super().closeEvent(event)
