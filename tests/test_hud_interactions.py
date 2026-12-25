"""HUD交互、展示身份和视觉效果；全部使用合成事件，不连接游戏输入。"""
import sys,time
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'tactic_echo_console'),str(Path(__file__).resolve().parents[1]/'tek_lab')]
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
@pytest.mark.parametrize('button,modifier,command',[(Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,'left_advance'),(Qt.MouseButton.RightButton,Qt.KeyboardModifier.NoModifier,'hard_stop'),(Qt.MouseButton.LeftButton,Qt.KeyboardModifier.ControlModifier,'toggle'),(Qt.MouseButton.RightButton,Qt.KeyboardModifier.ControlModifier,'front')])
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
    assert hud.pos()==before and events==['left_advance']
    hud.set_mouse_passthrough(True);QTest.mouseClick(hud,Qt.MouseButton.LeftButton,pos=point)
    assert events==['left_advance'] and hud.windowFlags()&Qt.WindowType.WindowTransparentForInput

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
    assert hud.keycap_font().pointSize()==hud.KEYCAP_FONT_SIZE==11 and rect.height()==hud.KEYCAP_HEIGHT
    assert hud.KEYCAP_SHADOW_OFFSET==2 and hud.KEYCAP_SHADOW_ALPHA==235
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
    w.hud_left_advance=lambda:calls.append(('left_advance',None));w.hud_hard_stop=lambda:calls.append(('hard_stop',None))
    w.hud_controller.command('left_advance');w.hud_controller.command('hard_stop');w.priority_active=True;w.hud_controller.command('toggle');w.hud_controller.command('front')
    assert calls==[('left_advance',None),('hard_stop',None),('hud_toggle',None),('front',None)]
    w.priority_active=False;w.close()


def test_hud_left_advance_red_to_blue_to_green_and_green_idempotent(tmp_path):
    """左键递进启停：红→蓝（待命）、蓝→绿（立即派发）、绿保持且幂等。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w._dispatch_start_readiness=lambda journal_exists=None:(True,'')
    arms=[]
    w.arm_priority_once=lambda:arms.append('arm') or setattr(w,'priority_active',True)
    w.hud_run_intent=False; w.hud_intent_stopped=False
    w.hud_controller.command('left_advance')
    assert w.hud_run_intent is True and w.priority_active is False and arms==[]
    assert w.hud_gate_round is None and w.hud_gate_standby is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='standby'
    w.hud_controller.command('left_advance')
    assert w.priority_active is True and arms==['arm'] and w.hud_run_intent is True
    assert w.hud_gate_round is not None and w.hud_gate_round['state']=='opened'
    assert w._hud_pull_window_open() is True and w.hud_gate_standby is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='dispatch'
    w.hud_controller.command('left_advance')
    assert w.priority_active is True and arms==['arm'] and w.hud_run_intent is True
    w.close()


def test_hud_left_advance_15s_pull_window_timeout_returns_blue(tmp_path):
    """对齐原版 GatePullWindow：蓝灯左键开 15 秒窗口立即派发，未进战超时回蓝不回红。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.dispatch_mode='auto'; w.selected=('优先级推荐','MAGE:single','single',{})
    arms=[]; pauses=[]
    w.arm_priority_once=lambda:arms.append('arm') or setattr(w,'priority_active',True)
    w.pause_priority=lambda reason='手动暂停':(pauses.append(reason),setattr(w,'priority_active',False))
    w.hud_run_intent=False; w.hud_intent_stopped=False; w.auto_last_combat=0
    w.hud_controller.command('left_advance')  # 红→蓝
    assert w.hud_gate_round is None and w.priority_active is False
    w.hud_controller.command('left_advance')  # 蓝→绿并开 15 秒窗口
    assert arms==['arm'] and w.priority_active is True and w._hud_pull_window_open() is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='dispatch'
    # 窗口内脱战：自动模式不得立刻把绿灯打回蓝。
    w._drive_hud_gate_round({'战斗':0}); w._drive_auto_mode({'战斗':0})
    assert w.priority_active is True and w._hud_pull_window_open() is True and pauses==[]
    w.hud_controller.sync({},True); assert w.hud.lamp=='dispatch'
    # 15 秒未进战：关轮次、关派发、回蓝灯待命（非红灯）。
    w.hud_gate_round['started']=time.monotonic()-w.HUD_GATE_PULL_WINDOW-1
    w._drive_hud_gate_round({'战斗':0})
    assert w.hud_gate_round is None and w.priority_active is False and pauses
    assert w._hud_pull_window_open() is False
    assert w.hud_intent_stopped is False and w.hud_run_intent is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='standby'
    w.close()


def test_hud_pull_window_combat_then_exit_returns_blue(tmp_path):
    """15 秒窗口内进战保持派发，随后脱战关轮次回蓝灯待命。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.dispatch_mode='auto'; w.selected=('优先级推荐','MAGE:single','single',{})
    arms=[]; pauses=[]
    w.arm_priority_once=lambda:arms.append('arm') or setattr(w,'priority_active',True)
    w.pause_priority=lambda reason='手动暂停':(pauses.append(reason),setattr(w,'priority_active',False))
    w.hud_run_intent=True; w.hud_intent_stopped=False
    w.hud_left_advance()
    assert arms==['arm'] and w.hud_gate_round['state']=='opened'
    w._drive_hud_gate_round({'战斗':1})
    assert w.hud_gate_round['state']=='combat' and arms==['arm'] and w.priority_active is True
    assert w._hud_pull_window_open() is False
    w._drive_hud_gate_round({'战斗':0})
    assert w.hud_gate_round is None and w.priority_active is False and pauses
    w.hud_controller.sync({},True); assert w.hud.lamp=='standby'
    w.close()


def test_hud_left_advance_to_green_uses_workbench_start_chain(tmp_path):
    """蓝→绿直接走工作台启动链，不被就绪预判吞掉；模式门禁与实际发键门禁仍生效。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w._dispatch_start_readiness=lambda journal_exists=None:(False,'未就绪')
    arms=[]
    w.arm_priority_once=lambda:arms.append('arm') or setattr(w,'priority_active',True)
    assert w.hud_toggle_dispatch() is True
    w.hud_left_advance()
    assert arms==['arm'] and w.priority_active is True and w.hud_run_intent is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='dispatch'
    # stop 模式不允许立即派发，左键仍保持蓝灯。
    w.priority_active=False; w.dispatch_mode='stop'
    w.hud_left_advance()
    assert arms==['arm'] and w.priority_active is False and w.hud_run_intent is True
    w.close()


def test_hud_ctrl_left_only_toggles_intent_without_opening_gate(tmp_path):
    """Ctrl+左键切换键：红→蓝纯 intent 开关，不建轮次、不派发。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.arm_priority_once=lambda:setattr(w,'priority_active',True)
    assert w.hud_toggle_dispatch() is True
    assert w.hud_gate_round is None and w.priority_active is False
    assert w.hud_run_intent is True and w.hud_gate_standby is True
    w.close()


@pytest.mark.parametrize('lamp',('off','standby','dispatch'))
def test_hud_right_click_hard_stops_from_any_lamp(tmp_path,lamp):
    """右键停止键：任意灯一律转红并锁住自动重启，不单发也不回蓝。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False);calls=[]
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.dispatch_mode='auto'
    w.stop_current_dispatch=lambda:(calls.append('stop'),setattr(w,'priority_active',False))
    w.arm_priority_once=lambda:calls.append('arm')
    if lamp=='standby':
        w.hud_run_intent=True; w.hud_gate_standby=True
    elif lamp=='dispatch':
        w.hud_run_intent=True; w.priority_active=True
    w.hud_controller.command('hard_stop')
    assert calls==['stop'] and w.hud_intent_stopped is True and w.hud_run_intent is False
    assert w.priority_active is False and w.hud_single_shot is False and w.hud_gate_round is None
    assert w.auto_paused is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='off'
    w._drive_hud_standby({'战斗':1}); w._drive_auto_mode({'战斗':1})
    assert calls==['stop']
    w.close()


@pytest.mark.parametrize('mode',('manual','auto'))
def test_hud_standby_auto_advances_to_green_on_combat_in_manual_and_auto_modes(tmp_path,mode):
    """蓝灯待命：进战且门禁允许时自动转绿派发，手动与自动模式均适用；红灯不派发。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.dispatch_mode=mode
    w.selected=('优先级推荐','MAGE:single','single',{})
    w._dispatch_start_readiness=lambda journal_exists=None:(True,'')
    arms=[]
    w.arm_priority_once=lambda:arms.append('arm') or setattr(w,'priority_active',True)
    w.hud_run_intent=False; w.hud_intent_stopped=True; w.auto_last_combat=0
    w._drive_hud_standby({'战斗':1})
    assert arms==[] and w.hud_intent_stopped is True
    assert w.hud_toggle_dispatch() is True
    w._drive_hud_standby({'战斗':0})
    assert arms==[] and w.priority_active is False
    w._drive_hud_standby({'战斗':1})
    assert arms==['arm'] and w.priority_active is True and w.hud_run_intent is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='dispatch'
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
    move=QMouseEvent(QEvent.Type.MouseMove,QPointF(point),QPointF(hud.mapToGlobal(point)),Qt.MouseButton.NoButton,Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(hud,move);assert hud.hover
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


def test_hud_left_advance_from_red_only_enters_standby_without_gate_round(tmp_path):
    """红灯首次左键只进蓝灯待命，不建临时开门轮次、不派发。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False);calls=[]
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.arm_priority_once=lambda:(calls.append('arm'),setattr(w,'priority_active',True))
    w._clear_hud_gate_round=lambda reason=None:None
    w.hud_run_intent=False; w.hud_intent_stopped=True
    w.hud_left_advance()
    assert w.hud_gate_round is None and w.priority_active is False and calls==[]
    assert w.hud_run_intent is True and w.hud_intent_stopped is False and w.hud_gate_standby is True
    w.hud_controller.sync({},True); assert w.hud.lamp=='standby'
    w.close()


def test_hud_right_click_always_returns_to_red(tmp_path):
    """绿灯右键硬停止回红，不回蓝待命，也不单发。"""
    app=QApplication.instance() or QApplication([])
    w=Workbench(tmp_path,observe=False)
    w.selected=('优先级推荐','MAGE:single','single',{})
    w.priority_active=True; w.hud_run_intent=True; w.hud_intent_stopped=False
    w.hud_hard_stop()
    assert w.priority_active is False and w.hud_intent_stopped is True and w.hud_run_intent is False
    w.hud_controller.sync({},True)
    assert w.hud.lamp=='off'
    w.close()


def test_hud_tooltip_documents_new_key_map(hud):
    """悬停说明与当前按键矩阵一致。"""
    tip=hud.toolTip()
    assert '蓝→绿（开 15 秒开放窗口并立即派发，未进战超时回蓝）' in tip
    assert '右键：任意灯→红（硬停止，始终不派发）' in tip
    assert 'Ctrl+左键：红→蓝、蓝／绿→红' in tip
    assert 'Ctrl+右键：唤起工作台至前台' in tip


def test_hud_lamp_state_pure_matrix():
    """三档纯函数：停止优先红，派发绿，意图开待命蓝，无意图红。"""
    from hud_visual_state import hud_lamp_state
    assert hud_lamp_state(True,True,True)=='off'
    assert hud_lamp_state(True,False,False)=='off'
    assert hud_lamp_state(False,True,False)=='dispatch'
    assert hud_lamp_state(False,False,True)=='standby'
    assert hud_lamp_state(False,False,False)=='off'
