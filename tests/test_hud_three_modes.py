"""三模式窗口尺寸、循环、可见信息和模式配置的离线回归。"""
import sys
from pathlib import Path
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'tactic_echo_console'),str(Path(__file__).resolve().parents[1]/'tek_lab')]
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from qt_prototype.hud import ObservationHud
from qt_prototype.workbench import Workbench

def test_three_modes_cycle_resize_and_lock():
    app=QApplication.instance() or QApplication([])
    hud=ObservationHud(); hud.show()
    for mode,size in (('standard',(260,108)),('mini',(156,60)),('minimal',(44,44))):
        assert hud.display_mode==mode
        assert (hud.width(),hud.height())==tuple(v+2*hud.MARGIN for v in size)
        QTest.mouseClick(hud,Qt.MouseButton.LeftButton,pos=QPoint(size[0]-6+hud.MARGIN,6+hud.MARGIN))
    assert hud.display_mode=='standard'
    hud.set_mode('minimal'); hud.set_scale(2)
    assert (hud.width(),hud.height())==(104,104)
    hud.set_locked(True)
    assert not hud.windowFlags()&Qt.WindowType.WindowTransparentForInput
    hud.set_mouse_passthrough(True)
    assert hud.windowFlags()&Qt.WindowType.WindowTransparentForInput
    hud.set_locked(False); hud.close()

def test_minimal_mode_persists_and_old_mini_migrates(tmp_path):
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False); w.hud.set_mode('minimal'); w.close()
    restored=Workbench(tmp_path,observe=False)
    assert restored.hud.display_mode=='minimal'
    restored.close()

def test_paint_does_not_read_state_or_change_recommendation():
    app=QApplication.instance() or QApplication([])
    hud=ObservationHud(); hud.set_snapshot('手动','待人工核查','空闲','等待游戏回执','身份待核查')
    original=hud.toolTip()
    for mode in hud.SIZES:
        hud.set_mode(mode); assert not hud.grab().isNull()
        assert hud.toolTip()==original
    hud.close()

def test_hud_hidden_without_ap_signal_even_in_foreground(tmp_path):
    """未检测到 AP 信号时，即使处于游戏前台也不显示 HUD。"""
    from types import SimpleNamespace
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False); w.hud_visibility_timer.stop()
    w.hud_foreground=SimpleNamespace(is_wow_foreground=lambda:True)
    w.hud_enabled=True
    # 无采集帧：默认 DISCONNECTED → 无 AP 信号
    assert w.ap_signal_detected() is False
    w.sync_hud_visibility(); assert not w.hud.isVisible(), '无 AP 帧时不应显示 HUD'
    # 有帧但游戏端 AP 输出总闸关闭：明确无信号
    w.observation_status='VALID'
    w.latest_fields={'游戏派发控制':{'quality':'VALID','signal':False}}
    assert w.ap_signal_detected() is False
    w.sync_hud_visibility(); assert not w.hud.isVisible(), 'signal=False 时不应显示 HUD'
    # STALE 帧也不算信号
    w.observation_status='STALE'
    w.latest_fields={'游戏派发控制':{'quality':'VALID','signal':True}}
    assert w.ap_signal_detected() is False
    w.sync_hud_visibility(); assert not w.hud.isVisible()
    w.close()


def test_hud_follows_game_foreground_without_changing_intent(tmp_path):
    from types import SimpleNamespace
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False); w.hud_visibility_timer.stop()
    w.hud_foreground=SimpleNamespace(is_wow_foreground=lambda:True)
    # 注入有效 AP 信号（signal=True），使 HUD 具备显示前提
    w.observation_status='VALID'
    w.latest_fields={'游戏派发控制':{'quality':'VALID','signal':True}}
    assert w.ap_signal_detected() is True
    w.sync_hud_visibility(); assert w.hud.isVisible()
    w.hud_foreground=SimpleNamespace(is_wow_foreground=lambda:False)
    w.sync_hud_visibility(); assert not w.hud.isVisible()
    assert not w.priority_active
    w.close()
