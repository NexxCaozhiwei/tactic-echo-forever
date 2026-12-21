"""HUD交互、展示身份和视觉效果；全部使用合成事件，不连接游戏输入。"""
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'tek_next'),str(Path(__file__).resolve().parents[1]/'tek_lab')]
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt,QPoint,QPointF,QEvent
from PySide6.QtGui import QPainter,QPixmap,QIcon,QColor,QMouseEvent
from PySide6.QtTest import QTest
from qt_prototype.hud import ObservationHud
from qt_prototype.workbench import Workbench
from hud_binding_formatter import format_hud_binding
from hud_visual_state import HudVisualState,HudEventLog,game_dot_state,hud_dot_state,COLORS

@pytest.fixture
def hud():
    app=QApplication.instance() or QApplication([])
    h=ObservationHud();h.show();app.processEvents()
    yield h
    h.close()

@pytest.mark.parametrize('binding,expected',[('CTRL+F2','C-F2'),('SHIFT+Q','S-Q'),('CTRL+MOUSEWHEELUP','C-MwU'),('SHIFT-MOUSEWHEELDOWN','S-MwD'),('ALT-BUTTON3','A-M3'),('CTRL-SHIFT+ALT-BUTTON4','C-S-A-M4'),('BUTTON5','M5'),('CTRL+-','C--'),('', ''),('未解析','')])
def test_display_binding_keeps_modifiers_without_changing_identity(binding,expected):
    original=binding
    assert format_hud_binding(binding)==expected and original==binding

@pytest.mark.parametrize('mode',list(ObservationHud.SIZES))
@pytest.mark.parametrize('button,modifier,command',[(Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,'gate'),(Qt.MouseButton.RightButton,Qt.KeyboardModifier.NoModifier,'close_or_single'),(Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ControlModifier,'toggle'),(Qt.MouseButton.RightButton,Qt.KeyboardModifier.ControlModifier,'front')])
def test_primary_clicks_are_independent_of_mode_button(hud,mode,button,modifier,command):
    hud.set_mode(mode);events=[];hud.control_requested.connect(events.append)
    point=(hud.primary_rect().center()+QPointF(hud.MARGIN,hud.MARGIN)).toPoint()
    QTest.mouseClick(hud,button,modifier,point)
    assert events==[command] and hud.display_mode==mode

@pytest.mark.parametrize('mode',list(ObservationHud.SIZES))
def test_drag_never_dispatches_and_position_lock_keeps_clicks(hud,mode):
    hud.set_mode(mode);hud.move(200,200);events=[];hud.control_requested.connect(events.append)
    point=(hud.primary_rect().center()+QPointF(hud.MARGIN,hud.MARGIN)).toPoint();before=hud.pos()
    QTest.mousePress(hud,Qt.MouseButton.LeftButton,pos=point)
    global_point=QPointF(hud.mapToGlobal(point)+QPoint(35,24))
    move=QMouseEvent(QEvent.Type.MouseMove,QPointF(point+QPoint(35,24)),global_point,Qt.MouseButton.NoButton,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(hud,move);QTest.mouseRelease(hud,Qt.MouseButton.LeftButton,pos=point)
    assert hud.pos()!=before and events==[]
    hud.set_locked(True);before=hud.pos()
    QTest.mouseClick(hud,Qt.MouseButton.LeftButton,pos=point)
    assert hud.pos()==before and events==['gate']
    hud.set_mouse_passthrough(True);QTest.mouseClick(hud,Qt.MouseButton.LeftButton,pos=point)
    assert events==['gate'] and hud.windowFlags()&Qt.WindowType.WindowTransparentForInput

@pytest.mark.parametrize('kind',('ordinary','queue'))
def test_pulse_deduplicates_requests_and_restores_at_240ms(kind):
    now=[10.];v=HudVisualState(lambda:now[0]);e={'event':'priority_input_outcome','request_id':'r','input_outcome':'INTERFACE_ACCEPTED_GAME_PENDING'}
    if kind=='queue':e['cast_queue']=True
    assert v.observe(e) and v.active and v.kind==kind
    now[0]=10.239;assert v.active and not v.observe(e)
    now[0]=10.240;assert not v.active and not v.observe(e)
    for name in ('priority_waiting','priority_attempt_sealed','recommendation_changed'):
        assert not v.observe(dict(e,event=name,request_id='another'))
    assert not v.observe(dict(e,request_id='bad',input_outcome='INTERFACE_PARTIAL_RESULT_UNKNOWN'))

@pytest.mark.parametrize('mode',list(ObservationHud.SIZES))
def test_pulse_pixels_keycap_and_preview_are_display_only(hud,mode):
    now=[20.];hud.visual.clock=lambda:now[0];hud.set_mode(mode)
    pix=QPixmap(44,44);pix.fill(QColor('#244d9c'));p=QPainter(pix);p.fillRect(0,0,44,20,QColor('#54bde8'));p.end()
    hud.set_recommendation(QIcon(pix),'测试技能');hud.set_details(binding='CTRL+MOUSEWHEELUP',previews=[QIcon(pix)])
    baseline=hud.grab().toImage();old=(hud.binding,hud.recommendation_icon.cacheKey(),tuple(i.cacheKey() for i in hud.previews))
    hud.dispatch_event({'event':'priority_input_outcome','request_id':'r','input_outcome':'INTERFACE_ACCEPTED_GAME_PENDING'})
    during=hud.grab().toImage();assert during!=baseline
    assert hud.visual_style()['color']==COLORS['ordinary'] and hud.visual_style()['offset']==2
    p=QPainter();short,rect=hud.keycap(p);assert short=='C-MwU' and rect.width()<=40
    assert 'CTRL+MOUSEWHEELUP' in hud.toolTip() and hud.binding=='CTRL+MOUSEWHEELUP'
    hud.set_visual_options(glow=False);assert hud.visual_style()['color'] is None and hud.visual_style()['offset']==2
    hud.set_visual_options(glow=True,press=False);assert hud.visual_style()['color'] and hud.visual_style()['offset']==0
    hud.set_visual_options(press=True);now[0]=20.241
    assert not hud.visual_style()['active'] and hud.grab().toImage()==baseline
    assert old==(hud.binding,hud.recommendation_icon.cacheKey(),tuple(i.cacheKey() for i in hud.previews))
    hud.set_visual_options(binding=False);assert hud.keycap(p) is None

@pytest.mark.parametrize('control,fresh,expected',[({'quality':'VALID','intent':False},True,'off'),({'quality':'VALID','intent':True,'permission':True,'signal':True,'gate':0},True,'waiting'),({'quality':'VALID','intent':True,'permission':True,'signal':True,'gate':1},True,'open'),({'quality':'VALID','intent':True,'permission':True,'signal':True,'gate':True},True,'unknown'),({'quality':'VALID','intent':True,'permission':True,'signal':True,'gate':1},False,'unknown'),({},True,'unknown')])
def test_dot_uses_actual_game_values_and_staleness(control,fresh,expected):
    assert game_dot_state(control,fresh)==expected

def test_log_adapter_never_changes_audit_outcome_or_calls_input():
    calls=[];log=SimpleNamespace(write=lambda *a,**kw:True,error=None)
    adapted=HudEventLog(log,calls.append)
    assert adapted.write('priority_input_outcome',request_id='r',input_outcome='INTERFACE_ACCEPTED_GAME_PENDING') is True
    assert calls[0]['request_id']=='r'
    adapted.callback=lambda e:(_ for _ in ()).throw(RuntimeError('模拟绘制失败'))
    assert adapted.write('priority_input_outcome') is True and adapted.display_error=='RuntimeError'
    log.write=lambda *a,**kw:False
    assert adapted.write('priority_input_outcome') is False

def test_workbench_hud_controls_use_only_existing_local_handlers(tmp_path):
    app=QApplication.instance() or QApplication([]);w=Workbench(tmp_path,observe=False);calls=[]
    w.hud_toggle_dispatch=lambda:calls.append(('hud_toggle',None));w.bring_to_front=lambda:calls.append(('front',None))
    w.open_hud_gate_round=lambda:calls.append(('gate',None));w.close_or_single_hud=lambda:calls.append(('close_or_single',None))
    w.hud_controller.command('gate');w.hud_controller.command('close_or_single');w.priority_active=True;w.hud_controller.command('toggle');w.hud_controller.command('front')
    assert calls==[('gate',None),('close_or_single',None),('hud_toggle',None),('front',None)]
    w.priority_active=False;w.close()


def test_hud_left_click_opens_temporary_gate_until_combat_exit(tmp_path):
    """左键对齐原版临时开门：不立即派发，进战自动转绿，脱战回蓝待命。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False);calls=[]
    w.selected=('优先级推荐','MAGE:single','single',{})
    def toggle(enabled):
        # 模拟真实 toggle_dispatch：首行会先清掉本地开门轮次。
        calls.append(enabled)
        w._clear_hud_gate_round('工作台显式启动' if enabled else '本地派发关闭')
        w.priority_active=enabled
    w.toggle_dispatch=toggle
    w.open_hud_gate_round()
    assert w.hud_gate_round is not None and w.hud_gate_round['state']=='opened'
    assert w.hud_gate_round['hud'] is True and w.hud_gate_standby is True and calls==[]
    assert w.hud_run_intent is True
    w._drive_hud_gate_round({'战斗':1})
    assert calls==[True] and w.hud_gate_round['state']=='combat'
    w._drive_hud_gate_round({'战斗':0})
    assert calls==[True,False] and w.hud_gate_round is None and w.hud_gate_standby is True
    w.close()


def test_hud_ctrl_left_only_toggles_intent_without_opening_gate(tmp_path):
    """Ctrl+左键对齐原版 ToggleIntent：纯 intent 开关，不建轮次、不派发。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.arm_priority_once=lambda:setattr(w,'priority_active',True)
    assert w.hud_toggle_dispatch() is True
    assert w.hud_gate_round is None and w.priority_active is False
    assert w.hud_run_intent is True and w.hud_gate_standby is True
    w.close()


def test_hud_right_click_closes_active_round_or_dispatches_single(tmp_path):
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False);calls=[]
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.toggle_dispatch=lambda enabled:(calls.append(enabled),setattr(w,'priority_active',enabled))
    w.priority_active=True; w.hud_gate_round={'state':'combat','started':0}
    w.close_or_single_hud()
    assert calls==[False] and w.hud_gate_round is None and w.hud_single_shot is False
    w._dispatch_start_readiness=lambda journal_exists=None:(True,'')
    w.arm_priority_once=lambda:setattr(w,'priority_active',True)
    w.close_or_single_hud()
    assert w.hud_single_shot is True and w.priority_active is True and calls==[False]
    w.close()

def test_legacy_combined_lock_migrates_and_new_controls_persist(tmp_path):
    from PySide6.QtCore import QSettings
    app=QApplication.instance() or QApplication([])
    settings=QSettings(str(tmp_path/'layout.ini'),QSettings.Format.IniFormat);settings.setValue('hud/locked',True);settings.sync()
    w=Workbench(tmp_path,observe=False);assert w.hud.locked and w.hud.passthrough
    w.hud.set_mouse_passthrough(False);w.hud.set_visual_options(glow=False,press=True,binding=False);w.close()
    w=Workbench(tmp_path,observe=False)
    assert w.hud.locked and not w.hud.passthrough and not w.hud.command_glow and w.hud.command_press and not w.hud.show_binding
    w.close()


def test_hover_press_leave_and_dragging_mode_button_do_not_activate(hud):
    point=(hud.primary_rect().center()+QPointF(hud.MARGIN,hud.MARGIN)).toPoint()
    QTest.mouseMove(hud,point);assert hud.hover
    QTest.mousePress(hud,Qt.MouseButton.LeftButton,pos=point);assert hud.pressed and hud.visual_style()['overlay']==.22
    QApplication.sendEvent(hud,QEvent(QEvent.Type.Leave));assert not hud.hover and not hud.pressed
    QTest.mouseRelease(hud,Qt.MouseButton.LeftButton,pos=QPoint(hud.width()-1,hud.height()-1))
    events=[];hud.control_requested.connect(events.append);mode=hud.display_mode
    point=(hud.mode_rect().center()+QPointF(hud.MARGIN,hud.MARGIN)).toPoint()
    QTest.mousePress(hud,Qt.MouseButton.LeftButton,pos=point)
    move=QMouseEvent(QEvent.Type.MouseMove,QPointF(point+QPoint(30,0)),QPointF(hud.mapToGlobal(point+QPoint(30,0))),Qt.MouseButton.NoButton,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(hud,move);QTest.mouseRelease(hud,Qt.MouseButton.LeftButton,pos=point)
    assert hud.display_mode==mode and events==[]


def test_visual_heartbeat_only_requests_repaint(hud,monkeypatch):
    calls=[];monkeypatch.setattr(hud,'update',lambda:calls.append('paint'))
    hud.dispatch_event({'event':'list_input_outcome','request_id':'r','input_outcome':'INTERFACE_ACCEPTED_GAME_PENDING'})
    hud.visual_timer.timeout.connect(lambda:calls.append('timeout'))
    QTest.qWait(300)
    assert 'timeout' in calls and not hud.visual_timer.isActive()
    assert not hud.visual.active


@pytest.mark.parametrize('source',('priority','list','maintenance'))
def test_actual_audit_adapter_drives_hud_once_without_input(tmp_path,source):
    app=QApplication.instance() or QApplication([]);w=Workbench(tmp_path,observe=False)
    log=w._session_log(tmp_path/'priority-audit')
    assert log.write(source+'_input_outcome',request_id='r',input_outcome='INTERFACE_ACCEPTED_GAME_PENDING')
    until=w.hud.visual.until
    assert w.hud.visual.active and log.write(source+'_input_outcome',request_id='r',input_outcome='INTERFACE_ACCEPTED_GAME_PENDING')
    assert w.hud.visual.until==until
    w.hud.set_details(binding='SHIFT+MOUSEWHEELDOWN')
    assert w.hud.diagnostic_state()['完整键位']=='SHIFT+MOUSEWHEELDOWN'
    assert w.hud.diagnostic_state()['显示缩写']=='S-MwD'
    assert not w.priority_run.attempted and not w.maintenance_run.attempted
    w.close()


@pytest.mark.parametrize('local_active,game,expected',[(False,'open','off'),(False,'waiting','off'),(False,'unknown','off'),(False,'off','off'),
    (True,'open','open'),(True,'waiting','waiting'),(True,'unknown','unknown'),(True,'off','waiting'),(True,None,'unknown'),(True,'bogus','unknown')])
def test_hud_single_dot_merges_local_intent_and_game_gate(local_active,game,expected):
    # 对齐原版三态：意图关闭=红；意图开启而门禁未开（含游戏端 intent=false 的 off）=蓝；
    # 门禁放行=绿；仅数据过期或无效=灰。
    assert hud_dot_state(local_active,game)==expected


def test_hud_toggle_stop_uses_stop_semantics_and_blocks_auto_restart(tmp_path):
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False);calls=[]
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.stop_current_dispatch=lambda:(calls.append(('stop',None)),setattr(w,'priority_active',False))
    w.toggle_dispatch=lambda enabled:calls.append(('toggle',enabled))
    w.priority_active=True; w.dispatch_mode='auto'
    # 运行中点击：必须走 stop（清空进度），并置停止锁与待机，而不是 pause 分支。
    assert w.hud_toggle_dispatch() is False
    assert calls==[('stop',None)] and w.hud_intent_stopped is True and w.hud_gate_standby is True and w.auto_paused is True
    # auto 停止锁生效：即使战斗状态在战斗中，自动编排也不得重启。
    w.arm_priority_once=lambda:calls.append(('arm',None))
    w._drive_auto_mode({'战斗':1})
    assert ('arm',None) not in calls
    # 再次点击：解除停止锁，恢复待命（红→蓝，不建轮次、不直接派发）。
    assert w.hud_toggle_dispatch() is True
    assert w.hud_intent_stopped is False and w.hud_gate_standby is True
    assert w.hud_run_intent is True and w.priority_active is False and w.hud_gate_round is None
    w.close()


def test_hud_lamp_three_states_driven_by_local_state_not_game_gate(tmp_path):
    """红灯=停止/未派发、蓝灯=待命、绿灯=派发中；点色只由本地状态决定，游戏门禁仅作诊断。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    # 游戏端门禁始终放行且有效；即使如此，本地三档仍独立决定点色。
    game_open={'游戏派发控制':{'quality':'VALID','intent':True,'permission':True,'signal':True,'gate':1}}
    game_stale={'游戏派发控制':{'quality':'VALID','intent':True,'permission':True,'signal':True,'gate':1}}
    # 停止态：即使游戏门禁开放也是红灯。
    w.hud_run_intent=False; w.hud_intent_stopped=False
    w.hud_controller.sync(game_open,True)
    assert w.hud.lamp=='off' and w.hud.diagnostic_state()['单点状态']=='off'
    # Ctrl+左键红→蓝待命：不派发即蓝灯，且游戏数据无效也不吞掉蓝灯。
    w.selected=('优先级推荐','MAGE:single','single',{})
    assert w.hud_toggle_dispatch() is True
    w.hud_controller.sync(game_stale,False)
    assert w.hud_run_intent is True and w.priority_active is False and w.hud.lamp=='standby'
    # 派发中：绿灯（本地 active），不依赖门禁 gate。
    w.priority_active=True
    w.hud_controller.sync({'游戏派发控制':{}},True)
    assert w.hud.lamp=='dispatch'
    # 待机（关门但意图仍在）：派发关闭后回蓝。
    w.priority_active=False; w.hud_gate_standby=True
    w.hud_controller.sync(game_open,True)
    assert w.hud.lamp=='standby'
    # Stop：回红并锁住。
    w.hud_intent_stopped=True
    w.hud_controller.sync(game_open,True)
    assert w.hud.lamp=='off'
    w.close()


def test_workbench_stop_clears_latched_intent_while_pause_keeps_it(tmp_path):
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.arm_priority_once=lambda:setattr(w,'priority_active',True)
    w._clear_hud_gate_round=lambda reason=None:None
    # 启动置位意图；暂停（toggle_dispatch(False)）保留意图为蓝灯待机。
    w.toggle_dispatch(True);assert w.hud_run_intent is True
    w.priority_active=True
    w.toggle_dispatch(False);assert w.hud_run_intent is True
    # Stop 语义清零意图回红灯。
    w.stop_current_dispatch();assert w.hud_run_intent is False
    # Ctrl+左键从停止态恢复重新置位。
    w.hud_toggle_dispatch();assert w.hud_run_intent is True
    w.close()


def test_hud_toggle_from_idle_enters_standby_and_workbench_start_clears_stop_lock(tmp_path):
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.arm_priority_once=lambda:setattr(w,'priority_active',True)
    w._clear_hud_gate_round=lambda reason=None:None
    # 空闲态 Ctrl+左键：红→蓝待命，不直接派发（进战或左键才派发）。
    assert w.hud_toggle_dispatch() is True
    assert w.hud_run_intent is True and w.priority_active is False
    # 模拟 HUD 停止留下的锁；工作台显式启动走真实 toggle_dispatch 必须清除它。
    w.hud_intent_stopped=True; w.hud_gate_standby=True; w.priority_active=False
    w.toggle_dispatch(True)
    assert w.hud_intent_stopped is False and w.hud_gate_standby is False
    w.close()


def test_hud_left_click_opens_temporary_gate_without_immediate_dispatch(tmp_path):
    """左键对齐原版临时开门：只开门等进战，不立即派发；重复点击不重开。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False);calls=[]
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.arm_priority_once=lambda:(calls.append('arm'),setattr(w,'priority_active',True))
    w._clear_hud_gate_round=lambda reason=None:None
    # 空闲 → 左键临时开门：蓝灯待命，不启动派发。
    w.open_hud_gate_round()
    assert w.hud_gate_round['state']=='opened' and w.priority_active is False and calls==[]
    assert w.hud_run_intent is True and w.hud_gate_standby is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='standby'
    # 已开门再点左键：仅保留 HUD 标记，不重开、不派发。
    w.open_hud_gate_round()
    assert w.priority_active is False and calls==[] and w.hud_gate_round['hud'] is True
    w.close()


def test_hud_right_click_closes_to_blue_not_red(tmp_path):
    """右键关门只回蓝待命，不置硬停止（红由 Ctrl+左键负责）。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.priority_active=True; w.hud_run_intent=True
    w.close_or_single_hud()
    assert w.priority_active is False and w.hud_intent_stopped is False and w.hud_run_intent is True
    w.hud_controller.sync({},True)
    assert w.hud.lamp=='standby'
    w.close()


def test_hud_lamp_state_pure_matrix():
    """三档纯函数：停止优先红，派发绿，意图开待命蓝，无意图红。"""
    from hud_visual_state import hud_lamp_state
    assert hud_lamp_state(True,True,True)=='off'
    assert hud_lamp_state(True,False,False)=='off'
    assert hud_lamp_state(False,True,False)=='dispatch'
    assert hud_lamp_state(False,False,True)=='standby'
    assert hud_lamp_state(False,False,False)=='off'
