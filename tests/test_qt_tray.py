"""后台托盘、草稿保留、退出和正式图标复用的离线Qt测试。"""
import sys
from pathlib import Path
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'tactic_echo_console'),str(Path(__file__).resolve().parents[1]/'tek_lab')]
from PySide6.QtCore import QObject,Signal,QPointF
from PySide6.QtGui import QPainter,QPixmap
from PySide6.QtWidgets import QApplication,QSystemTrayIcon
from qt_prototype.workbench import Workbench
from qt_prototype.tray import WorkbenchTray
from qt_prototype.application_icon import application_icon

class FakeTray(QObject):
    activated=Signal(object)
    def __init__(self,icon,parent):super().__init__(parent);self.visible=False;self.app_icon=icon
    def setToolTip(self,value):self.tooltip=value
    def setContextMenu(self,menu):self.menu=menu
    def show(self):self.visible=True
    def hide(self):self.visible=False

@pytest.fixture
def window(tmp_path):
    app=QApplication.instance() or QApplication([]);w=Workbench(tmp_path,observe=False)
    yield w
    w.tray_controller=None;w.priority_active=False;w.maintenance_active=False
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data);w.close()

def test_x_keeps_draft_observation_and_intent_in_background(window,monkeypatch):
    w=window;w.show();w.tray_controller=WorkbenchTray(w,factory=FakeTray,available=True)
    w.priority_active=True;w.workspace.data['unsaved_test']='未保存草稿'
    monkeypatch.setattr(w,'guard',lambda:(_ for _ in ()).throw(AssertionError('最小化到任务栏不应触发退出保存')))
    timer_running=w.timer.isActive()
    # 默认留在任务栏（最小化窗口），不缩进托盘隐藏区；后台观察和草稿继续保留。
    assert not w.close() and w.isMinimized() and w.tray_controller.icon.visible
    assert w.priority_active and w.timer.isActive()==timer_running and w.workspace.data['unsaved_test']=='未保存草稿'
    w.tray_controller.icon.activated.emit(QSystemTrayIcon.ActivationReason.DoubleClick)
    assert w.isVisible() and not w.isMinimized()

def test_missing_system_tray_keeps_taskbar_recovery(window):
    w=window;w.show();w.tray_controller=WorkbenchTray(w,factory=FakeTray,available=False)
    assert not w.close() and w.isMinimized() and not w.tray_controller.icon.visible

def test_explicit_exit_uses_cleanup_and_cancel_preserves_tray(window,monkeypatch):
    w=window;tray=WorkbenchTray(w,factory=FakeTray,available=True);w.tray_controller=tray;w.show()
    monkeypatch.setattr(w,'guard',lambda:False)
    assert w.request_exit() is False and not w._exit_requested and tray.icon.visible
    monkeypatch.setattr(w,'guard',lambda:True)
    app=QApplication.instance();called=[];monkeypatch.setattr(app,'quit',lambda:called.append('quit'))
    assert w.request_exit() is True and not tray.icon.visible and not w.timer.isActive() and called==['quit']

def test_formal_frieren_icon_is_available_in_window_and_tray(window):
    assert not application_icon().isNull() and not window.windowIcon().isNull()
    tray=WorkbenchTray(window,factory=FakeTray,available=True)
    assert not tray.icon.app_icon.isNull();tray.close()

def test_keycap_is_top_left_and_does_not_cover_minimal_mode_button(window):
    h=window.hud;h.set_details(binding='CTRL+MOUSEWHEELUP')
    pix=QPixmap(100,100);p=QPainter(pix)
    for mode in h.SIZES:
        h.set_mode(mode);short,rect=h.keycap(p);r=h.primary_rect()
        assert rect.topLeft()==r.topLeft()+QPointF(2,2) and short=='C-MwU'
        assert not rect.intersects(h.mode_rect())
    p.end()
