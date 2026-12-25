import sys
import os
import pytest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from input_protection import InputProtection
from tek_io.physical_input import PhysicalInputPause

class Monitor:
    def __init__(self): self.error=None; self.held={}; self.stopped=False; self.semi_auto_trigger=None
    def start(self): return True
    def wait_until_ready(self,**kwargs): return self.error is None
    def health_reason(self): return self.error
    def is_key_physically_down(self,key): return self.held.get(key,False)
    def stop(self): self.stopped=True; return True
    def configure_semi_auto(self,key):
        if key is None: self.semi_auto_trigger=None
        elif self.semi_auto_trigger is None or self.semi_auto_trigger.key!=key: self.semi_auto_trigger=Trigger(key)
        return self.semi_auto_trigger
class Trigger:
    def __init__(self,key): self.key=key; self.sessions=[]; self.cancelled=0
    def observe_session(self,session): self.sessions.append(session)
    def cancel(self): self.cancelled+=1
class Foreground:
    def __init__(self): self.ok=True; self.changed=False
    def snapshot(self): return SimpleNamespace(ok=self.ok,reason='not_game',hwnd=1,process_id=2)
    def light_snapshot(self,expected): return SimpleNamespace(ok=not self.changed,reason='changed')
class Dispatcher:
    def __init__(self): self.pending=False; self.checker=None; self.calls=0
    def recovery_pending(self): return self.pending
    def release_modifiers(self):
        self.calls+=1
        if self.checker() is False: self.pending=False; return SimpleNamespace(sent=True,reason='released')
        return SimpleNamespace(sent=False,reason='physical_held')

def setup():
    now=[1.0]; monitor=Monitor(); foreground=Foreground(); dispatcher=Dispatcher()
    guard=PhysicalInputPause(profile='balanced',clock=lambda:now[0])
    p=InputProtection(clock=lambda:now[0],guard=guard,monitor=monitor,foreground=foreground,dispatcher=dispatcher,physical_query=lambda key:False,window_bounds=lambda hwnd:(0,0,100,100))
    assert p.start(); assert not p.observe_frame(1,254,True,source_bounds=(0,0,100,100)); now[0]+=.05; assert p.observe_frame(1,255,True,source_bounds=(0,0,100,100))
    return p,now,monitor,foreground,dispatcher

def test_diagnostics_expose_read_only_manual_epoch_and_frame_freshness():
    p,now,_,_,_=setup()
    snap=p.diagnostics()
    assert snap['manual_epoch']==p.guard.epoch()
    assert snap['frame_fresh'] is True
    assert snap['frame_session']==1
    now[0]+=1
    assert p.diagnostics()['frame_fresh'] is False
    assert p.guard.epoch()==snap['manual_epoch']  # 诊断本身不改变人工输入状态


def test_foreground_manual_input_freshness_and_pre_dispatch_recheck():
    p,now,monitor,foreground,_=setup(); permit,_=p.preflight('ALT+1'); assert permit
    foreground.changed=True; assert not p.recheck(permit)[0]; foreground.changed=False
    p.guard.begin_manual_hold('E',now=now[0]); assert not p.recheck(permit)[0]
    p.guard.end_manual_hold('E',now=now[0]); now[0]+=.04
    assert not p.preflight('ALT+1')[0]
    p.observe_frame(1,256,True,source_bounds=(0,0,100,100)); p.observe_frame(1,257,True,source_bounds=(0,0,100,100)); p.observe_frame(1,258,True,source_bounds=(0,0,100,100))
    assert p.preflight('ALT+1')[0]
    now[0]+=1; assert not p.preflight('ALT+1')[0]

def test_unknown_physical_state_and_pending_recovery_block():
    p,_,monitor,_,dispatcher=setup(); monitor.held['ALT']=True
    assert not p.preflight('ALT+1')[0]; monitor.held.clear()
    p.physical_query=lambda key:None; assert not p.preflight('ALT+1')[0]
    dispatcher.pending=True; dispatcher.checker=lambda:None
    assert not p.stop()[0] and not monitor.stopped
    dispatcher.checker=lambda:False
    assert p.stop()[0] and monitor.stopped

def test_modifier_release_exception_keeps_monitor_and_recovery_blocked():
    p,_,monitor,_,dispatcher=setup()
    dispatcher.pending=True
    def raise_release(): raise OSError('模拟按键释放异常')
    dispatcher.release_modifiers=raise_release
    assert not p.recover()[0]
    ok,reason=p.stop()
    assert not ok and '按键释放异常' in reason
    assert p.started and not monitor.stopped and dispatcher.pending
    assert not p.preflight('1')[0]

def test_monitor_stop_exception_retains_started_state():
    p,_,monitor,_,_=setup()
    def raise_stop(): raise OSError('模拟钩子停止异常')
    monitor.stop=raise_stop
    ok,reason=p.stop()
    assert not ok and '监控停止异常' in reason
    assert p.started and not monitor.stopped

def test_hook_failure_and_session_change_fail_closed():
    p,now,monitor,_,_=setup(); permit,_=p.preflight('1'); monitor.error='hook_failed'
    assert not p.recheck(permit)[0]; monitor.error=None
    assert not p.observe_frame(2,0,True,source_bounds=(0,0,100,100)); now[0]+=.05; assert p.observe_frame(2,1,True,source_bounds=(0,0,100,100))
    assert not p.recheck(permit)[0]

def test_frame_timestamp_and_window_identity_fail_closed():
    p,now,_,_,_=setup(); permit,_=p.preflight('1'); assert permit
    p.window_bounds=lambda hwnd:(5,0,105,100)
    assert not p.recheck(permit)[0] and not p.preflight('1')[0]

def test_32_bit_frame_sequence_wraps_only_at_uint32_boundary():
    p,now,_,_,_=setup()
    assert p.observe_frame(2,0xFFFFFFFF,True,source_bounds=(0,0,100,100)) is False
    assert p.observe_frame(2,0,True,source_bounds=(0,0,100,100)) is True
    assert p.tick==0
    p.window_bounds=lambda hwnd:(0,0,100,100)
    assert not p.observe_frame(1,0,True,observed_at=now[0]-1,source_bounds=(0,0,100,100))
    assert not p.preflight('1')[0]

def test_format10_32bit_frame_identity_is_supported_without_truncation():
    p,now,_,_,_=setup()
    assert not p.observe_frame(0x12345678,0x10000,True,source_bounds=(0,0,100,100))
    now[0]+=.05
    assert p.observe_frame(0x12345678,0x10001,True,source_bounds=(0,0,100,100))
    assert p.session==0x12345678 and p.tick==0x10001

def test_semi_auto_trigger_follows_frame_session_and_cancels_on_invalid_frame():
    p,now,monitor,_,_=setup()
    trigger=p.configure_semi_auto('E')
    assert trigger is monitor.semi_auto_trigger and trigger.key=='E'
    assert not p.observe_frame(2,1,True,source_bounds=(0,0,100,100))
    assert trigger.sessions==[2]
    assert not p.observe_frame(None,None,False)
    assert trigger.cancelled==1
    assert p.configure_semi_auto('CTRL-E') is None


def test_dispatch_rate_limit_reserves_rolls_back_and_enforces_min_interval():
    from tek_io.input_planner import plan_binding
    p,now,_,_,_=setup(); plan=plan_binding('1')
    reservation,reason=p.reserve_dispatch(plan)
    assert reservation is not None and reason=='dispatch_rate_ok'
    assert p.rollback_dispatch(reservation)
    snapshot=p.rate_limiter.snapshot()
    assert snapshot['used_global']==0 and snapshot['semantics']=='min_interval'
    assert snapshot['min_interval_ms']==100 and snapshot['max_per_second']==10

    # 同一时刻第二次预留必须被拒（最小间隔 100ms），间隔到达后可再次预留。
    reservation,reason=p.reserve_dispatch(plan)
    assert reservation is not None and p.commit_dispatch(reservation)
    reservation,reason=p.reserve_dispatch(plan)
    assert reservation is None and reason=='dispatch_rate_limited:global:min_interval_100ms'
    now[0]+=0.099
    assert p.reserve_dispatch(plan)[0] is None
    now[0]+=0.001
    reservation,reason=p.reserve_dispatch(plan)
    assert reservation is not None and reason=='dispatch_rate_ok'


def test_dispatch_rate_limit_wheel_min_interval_is_100ms():
    from tek_io.input_planner import plan_binding
    p,now,_,_,_=setup(); wheel=plan_binding('MOUSEWHEELUP')
    reservation,reason=p.reserve_dispatch(wheel)
    assert reservation is not None and reason=='dispatch_rate_ok'
    assert p.rate_limiter.snapshot()['min_interval_ms']==100
    assert p.rate_limiter.snapshot()['wheel_min_interval_ms']==100
    # 滚轮是全局子集：全局 100ms 先命中；两次滚轮间隔不会小于全局间隔。
    assert p.reserve_dispatch(wheel)[1]=='dispatch_rate_limited:global:min_interval_100ms'
    now[0]+=0.1
    reservation,reason=p.reserve_dispatch(wheel)
    assert reservation is not None and reason=='dispatch_rate_ok'


def test_repeated_sendinput_failures_recorded_but_never_pause_dispatch():
    """全部豁免口径：连续异常仍如实记录（error_locked / 计数供诊断），
    但不再作为发键门禁——preflight / reserve_dispatch 照常放行；任何问题都不暂停派发。"""
    from tek_io.input_planner import plan_binding
    p,_,_,_,_=setup()
    for _ in range(2):
        state=p.record_dispatch_result(SimpleNamespace(sent=False,reason='sendinput_partial:1:2'))
        assert not p.error_locked and state['recent_failures']<3
    state=p.record_dispatch_result(SimpleNamespace(sent=False,reason='sendinput_exception:OSError'))
    assert p.error_locked and state['recent_failures']==3
    # 异常锁定只记录，不再拒绝发键门禁。
    permit,reason=p.preflight('1')
    assert permit is not None and '异常已锁定' not in reason
    assert p.reserve_dispatch(plan_binding('1'))[0] is not None
    # 诊断快照仍可见锁定状态与失败计数。
    assert p.diagnostics()['error_locked'] is True
    assert p.stop()[0] and p.error_locked
    assert p.recover_dispatch_error()[0] and not p.error_locked

@pytest.mark.skipif(os.name!='nt',reason='需要 Windows 键盘钩子')
def test_real_hook_can_start_and_stop_without_input():
    protection=InputProtection()
    try:
        assert protection.start()
        assert protection.monitor.health_reason() is None
    finally:
        assert protection.stop()[0]


def test_mapping_rejection_does_not_consume_system_failure_budget():
    p,_,_,_,_=setup()
    for _ in range(8):p.record_dispatch_result(SimpleNamespace(sent=False,reason='unsupported_key:TEST'))
    assert not p.error_locked and p.failure_tracker.snapshot()['recent_failures']==0
