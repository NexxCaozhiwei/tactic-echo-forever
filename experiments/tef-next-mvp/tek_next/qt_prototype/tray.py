"""实验Qt托盘生命周期；隐藏界面不停止观察或改变运行意图。"""
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication,QMenu,QSystemTrayIcon
from .application_icon import application_icon

class WorkbenchTray(QObject):
    def __init__(self,window,*,factory=QSystemTrayIcon,available=None):
        super().__init__(window);self.window=window
        self.available=QSystemTrayIcon.isSystemTrayAvailable() if available is None else bool(available)
        self.icon=factory(application_icon(),window)
        self.icon.setToolTip('TEK Next Qt · 双击恢复工作台')
        self.menu=QMenu(window)
        self.restore_action=self.menu.addAction('显示工作台',self.restore)
        self.settings_action=self.menu.addAction('软件设置',self.open_settings)
        self.menu.addSeparator();self.exit_action=self.menu.addAction('退出TEK Next Qt',window.request_exit)
        self.icon.setContextMenu(self.menu);self.icon.activated.connect(self.activated)
        app=QApplication.instance()
        if app:app.setQuitOnLastWindowClosed(False)
        if self.available:self.icon.show()
    def restore(self):
        w=self.window;w.showNormal();w.raise_();w.activateWindow()
    def activated(self,reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,QSystemTrayIcon.ActivationReason.DoubleClick):self.restore()
    def open_settings(self):self.restore();self.window.show_software_settings()
    def hide_window(self):
        if self.available:self.icon.show();self.window.hide()
        else:
            # 托盘服务不可用时保留任务栏恢复入口，避免丢失窗口。
            self.window.showMinimized()
            self.window.statusBar().showMessage('系统托盘不可用，工作台已最小化到任务栏',8000)
    def close(self):self.icon.hide()
