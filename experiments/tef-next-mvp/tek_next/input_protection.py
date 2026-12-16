"""TEK Next 独立输入保护；复用原 TEK 基础组件，不连接正式派发链。"""
from dataclasses import dataclass
import math
import time
import ctypes
import win32gui
from min_interval_rate_limiter import MinIntervalRateLimiter
from tek.src.dispatch_failure_tracker import DispatchFailureTracker
from tek.src.physical_input import PhysicalInputPause, WindowsPhysicalInputMonitor, SemiAutoTrigger
from tek.src.windows_foreground import WindowsForegroundDetector
from tek.src.windows_sendinput import WindowsSendInputDispatcher, VIRTUAL_KEYS
from tek.src.input_planner import plan_binding
from dispatch_outcome import (INPUT_NOT_CALLED, classify_dispatch_result)

@dataclass(frozen=True)
class Permit:
    foreground: object
    manual_epoch: int
    session: int
    tick: int
    binding: str
    source_bounds: tuple

@dataclass(frozen=True)
class DestinationPermit:
    foreground: object
    source_bounds: tuple

class InputProtection:
    """校验观察帧、前台、物理输入所有权并保护单次实验发键。"""
    def __init__(self, *, clock=time.monotonic, guard=None, monitor=None, foreground=None, dispatcher=None, physical_query=None, window_bounds=None):
        self.clock=clock
        self.guard=guard or PhysicalInputPause(profile='balanced',clock=clock)
        self.foreground=foreground or WindowsForegroundDetector(allowed_process_names=('wow.exe','wowb.exe','wowclassic.exe','wowclassicb.exe','world of warcraft.exe'))
        self.monitor=monitor or WindowsPhysicalInputMonitor(self.guard,semi_auto_factory=self._new_semi_auto)
        self.physical_query=physical_query or self._async_key_down
        self.window_bounds=window_bounds or self._window_bounds
        self.dispatcher=dispatcher or WindowsSendInputDispatcher(physical_key_checker=self._physical_key_down)
        self.rate_limiter=MinIntervalRateLimiter(clock=clock)
        self.failure_tracker=DispatchFailureTracker(clock=clock)
        self.error_locked=False
        self.last_dispatch_outcome=INPUT_NOT_CALLED; self.last_dispatch_reason=None
        self.started=False; self.session=None; self.tick=None; self.counter=0; self.last_advance=None; self.source_bounds=None

    def _foreground_hwnd(self):
        try:
            snapshot=self.foreground.snapshot()
            return snapshot.hwnd if snapshot.ok else None
        except Exception:
            return None

    def _new_semi_auto(self,key):
        return SemiAutoTrigger(key,self._foreground_hwnd,lambda:None,clock=self.clock)

    def configure_semi_auto(self,key):
        configure=getattr(self.monitor,'configure_semi_auto',None)
        if not callable(configure): return None
        if key is not None and (not isinstance(key,str) or key not in SemiAutoTrigger.KEYS): return None
        try: return configure(key)
        except (ValueError,TypeError): return None

    def _cancel_semi_auto(self):
        trigger=getattr(self.monitor,'semi_auto_trigger',None)
        if trigger:
            try: trigger.cancel()
            except Exception: pass

    def start(self):
        # 全部豁免口径：连续输入异常锁定只作为诊断记录（diagnostics 仍可见），
        # 不再阻止监控启动。用户已明确要求任何问题都不暂停派发。
        if self.started: return self.monitor.health_reason() is None
        if self.dispatcher.recovery_pending(): return False
        if not self.monitor.start(): return False
        self.started=True
        return self.monitor.wait_until_ready(timeout_seconds=0.75)

    def observe_frame(self,session,tick,valid,*,observed_at=None,source_bounds=None):
        if valid is not True or type(session) is not int or not 1<=session<=0xffffffff or type(tick) is not int or not 0<=tick<=0xffffffff:
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; self._cancel_semi_auto(); return False
        now=self.clock()
        if not math.isfinite(now): self.session=None; self.tick=None; self.last_advance=None; self._cancel_semi_auto(); return False
        stamp=now if observed_at is None else observed_at
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5:
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; self._cancel_semi_auto(); return False
        if not isinstance(source_bounds,tuple) or len(source_bounds)!=4 or any(type(v) is not int for v in source_bounds):
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; self._cancel_semi_auto(); return False
        if self.session!=session:
            self.session=session; self.tick=tick; self.counter=0; self.last_advance=None; self.source_bounds=source_bounds
            trigger=getattr(self.monitor,'semi_auto_trigger',None)
            if trigger: trigger.observe_session(session)
            self.guard.observe_freshness(0,session_epoch=session,now=now); return False
        if self.source_bounds!=source_bounds:
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; self._cancel_semi_auto(); return False
        delta=(tick-self.tick)%0x100000000
        if delta==0: return False
        if delta>=0x80000000:
            self.session=None; self.tick=None; self.last_advance=None; self._cancel_semi_auto(); return False
        self.counter=(self.counter+delta)%65536; self.tick=tick; self.last_advance=stamp
        self.guard.observe_freshness(self.counter,session_epoch=session,now=now); return True

    def _keys_clear(self,binding):
        try: plan=plan_binding(binding)
        except (ValueError,TypeError): return False
        for key in {event.key for event in plan.events if event.event=='down'}:
            if self._physical_key_down(key) is not False: return False
        return True

    def _physical_key_down(self,key):
        try: held=self.monitor.is_key_physically_down(key); system_held=self.physical_query(key)
        except Exception: return None
        if held is True or system_held is True: return True
        return False if held is False and system_held is False else None

    @staticmethod
    def _async_key_down(key):
        vk=VIRTUAL_KEYS.get(key)
        if vk is None: return None
        try: return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        except Exception: return None

    @staticmethod
    def _window_bounds(hwnd):
        try:
            left,top=win32gui.ClientToScreen(hwnd,(0,0)); rect=win32gui.GetClientRect(hwnd)
            return left,top,left+rect[2],top+rect[3]
        except Exception: return None

    def _reason(self,binding):
        # 全部豁免口径：error_locked 不再作为发键阻断理由（仅 diagnostics 记录）。
        if not self.started: return '监控未启动'
        health=self.monitor.health_reason()
        if health: return '物理输入监控异常：'+health
        if self.dispatcher.recovery_pending(): return '存在待恢复按键'
        if self.session is None or self.last_advance is None: return '等待有效新帧'
        now=self.clock()
        if not math.isfinite(now) or now<self.last_advance or now-self.last_advance>0.5: return '观察帧已过期'
        reason=self.guard.dispatch_block_reason()
        if reason: return '人工输入阻断：'+reason
        if not self._keys_clear(binding): return '目标按键占用或状态未知'
        return None

    def destination_preflight(self,source_bounds):
        """仅确认系统输入将发往当前采集的魔兽窗口。"""
        if not isinstance(source_bounds,tuple) or len(source_bounds)!=4 or any(type(v) is not int for v in source_bounds):
            return None,'采集窗口身份未知'
        front=self.foreground.snapshot()
        if not front.ok: return None,'游戏不在前台：'+str(front.reason)
        if self.window_bounds(front.hwnd)!=source_bounds: return None,'前台窗口与采集窗口不一致'
        return DestinationPermit(front,source_bounds),'游戏前台目标确认通过'

    def destination_recheck(self,permit,source_bounds):
        """封存前及发键前确认前台仍是同一游戏客户区。"""
        if not isinstance(permit,DestinationPermit): return False,'游戏前台凭据无效'
        if source_bounds!=permit.source_bounds: return False,'采集窗口位置已变化'
        front=self.foreground.light_snapshot(permit.foreground)
        if not front.ok: return False,'派发前游戏前台已变化：'+str(front.reason)
        if self.window_bounds(permit.foreground.hwnd)!=permit.source_bounds: return False,'采集窗口位置已变化'
        return True,'游戏前台目标复核通过'

    def preflight(self,binding):
        reason=self._reason(binding)
        if reason: return None,reason
        front=self.foreground.snapshot()
        if not front.ok: return None,'游戏不在前台：'+str(front.reason)
        if self.window_bounds(front.hwnd)!=self.source_bounds: return None,'前台窗口与采集窗口不一致'
        return Permit(front,self.guard.epoch(),self.session,self.tick,binding,self.source_bounds),'保护检查通过（未发送）'

    def recheck(self,permit):
        if not isinstance(permit,Permit): return False,'保护凭据无效'
        reason=self._reason(permit.binding)
        if reason: return False,reason
        if self.session!=permit.session or self.guard.epoch()!=permit.manual_epoch: return False,'会话或人工输入状态已变化'
        front=self.foreground.light_snapshot(permit.foreground)
        if not front.ok: return False,'派发前前台已变化：'+str(front.reason)
        if self.source_bounds!=permit.source_bounds or self.window_bounds(permit.foreground.hwnd)!=permit.source_bounds: return False,'采集窗口位置已变化'
        return True,'保护复核通过（未发送）'

    def recover(self):
        try:
            if not self.dispatcher.recovery_pending(): return True,'无需恢复'
            if not self.started or self.monitor.health_reason() is not None: return False,'监控不可用，等待恢复'
            result=self.dispatcher.release_modifiers()
            if result.sent and not self.dispatcher.recovery_pending(): return True,result.reason
            return False,result.reason
        except Exception as exc:
            # 释放结果未知时保留 dispatcher 的恢复标记，并阻断后续输入。
            return False,'按键释放异常；恢复状态保留：'+type(exc).__name__

    def reserve_dispatch(self,plan):
        # 全部豁免口径：error_locked 不再拒绝派发预留（仅 diagnostics 记录）。
        return self.rate_limiter.reserve(plan)

    def rollback_dispatch(self,reservation):
        return self.rate_limiter.rollback(reservation)

    def commit_dispatch(self,reservation):
        return self.rate_limiter.commit(reservation)

    def record_dispatch_result(self,result):
        self.last_dispatch_outcome,self.last_dispatch_reason=classify_dispatch_result(result)
        if getattr(result,'sent',False) is True:
            self.failure_tracker.record_success()
            return None
        reason=str(getattr(result,'reason',''))
        if reason.startswith(('sendinput_exception:','sendinput_partial:')):
            locked,state=self.failure_tracker.record_failure()
            if locked: self.error_locked=True
            return state
        return self.failure_tracker.snapshot()

    def record_dispatch_exception(self,error=None):
        self.last_dispatch_outcome,self.last_dispatch_reason=classify_dispatch_result(error=error or RuntimeError('unknown'))
        locked,state=self.failure_tracker.record_failure()
        if locked: self.error_locked=True
        return state

    def recover_dispatch_error(self):
        """仅在用户核查后清除连续输入异常锁和频率历史。"""
        if self.dispatcher.recovery_pending(): return False,'存在待恢复按键'
        self.failure_tracker.reset(); self.rate_limiter.reset(); self.error_locked=False
        return True,'输入异常状态已由用户核查并恢复'

    def diagnostics(self):
        """只读保护快照；供诊断面板展示，不参与派发门禁。"""
        now=self.clock()
        fresh=(self.last_advance is not None and type(now) in (int,float)
               and math.isfinite(now) and now>=self.last_advance and now-self.last_advance<=0.5)
        return {'error_locked':self.error_locked,
                'dispatch_failures':self.failure_tracker.snapshot(),
                'rate_limiter':self.rate_limiter.snapshot(),
                'last_dispatch_outcome':self.last_dispatch_outcome,
                'last_dispatch_reason':self.last_dispatch_reason,
                'monitor_health':self.monitor.health_reason() if self.started else '未启动',
                'manual_epoch':self.guard.epoch() if self.guard else None,
                'frame_session':self.session,
                'frame_fresh':fresh}

    def stop(self):
        ok,reason=self.recover()
        if not ok: return False,reason
        if not self.started: return True,'已停止'
        try:
            if not self.monitor.stop(): return False,'输入监控正在停止'
        except Exception as exc:
            return False,'输入监控停止异常；资源状态保留：'+type(exc).__name__
        self.started=False; self.session=None; self.tick=None; self.last_advance=None
        return True,'已停止'
