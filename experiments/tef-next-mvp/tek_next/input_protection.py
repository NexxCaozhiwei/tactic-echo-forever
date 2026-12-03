"""TEK Next 独立输入保护；复用原 TEK 基础组件，不连接正式派发链。"""
from dataclasses import dataclass
import math
import time
import ctypes
import win32gui
from tek.src.physical_input import PhysicalInputPause, WindowsPhysicalInputMonitor
from tek.src.windows_foreground import WindowsForegroundDetector
from tek.src.windows_sendinput import WindowsSendInputDispatcher, VIRTUAL_KEYS
from tek.src.input_planner import plan_binding

@dataclass(frozen=True)
class Permit:
    foreground: object
    manual_epoch: int
    session: int
    tick: int
    binding: str
    source_bounds: tuple

class InputProtection:
    """只检查和恢复输入；本阶段没有自动发键入口。"""
    def __init__(self, *, clock=time.monotonic, guard=None, monitor=None, foreground=None, dispatcher=None, physical_query=None, window_bounds=None):
        self.clock=clock
        self.guard=guard or PhysicalInputPause(profile='balanced',clock=clock)
        self.monitor=monitor or WindowsPhysicalInputMonitor(self.guard)
        self.foreground=foreground or WindowsForegroundDetector(allowed_process_names=('wow.exe','wowb.exe','wowclassic.exe','wowclassicb.exe','world of warcraft.exe'))
        self.physical_query=physical_query or self._async_key_down
        self.window_bounds=window_bounds or self._window_bounds
        self.dispatcher=dispatcher or WindowsSendInputDispatcher(physical_key_checker=self._physical_key_down)
        self.started=False; self.session=None; self.tick=None; self.counter=0; self.last_advance=None; self.source_bounds=None

    def start(self):
        if self.started: return self.monitor.health_reason() is None
        if self.dispatcher.recovery_pending(): return False
        if not self.monitor.start(): return False
        self.started=True
        return self.monitor.wait_until_ready(timeout_seconds=0.75)

    def observe_frame(self,session,tick,valid,*,observed_at=None,source_bounds=None):
        if valid is not True or type(session) is not int or not 1<=session<=255 or type(tick) is not int or not 0<=tick<=255:
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; return False
        now=self.clock()
        if not math.isfinite(now): self.session=None; self.tick=None; self.last_advance=None; return False
        stamp=now if observed_at is None else observed_at
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5:
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; return False
        if not isinstance(source_bounds,tuple) or len(source_bounds)!=4 or any(type(v) is not int for v in source_bounds):
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; return False
        if self.session!=session:
            self.session=session; self.tick=tick; self.counter=0; self.last_advance=None; self.source_bounds=source_bounds
            self.guard.observe_freshness(0,session_epoch=session,now=now); return False
        if self.source_bounds!=source_bounds:
            self.session=None; self.tick=None; self.last_advance=None; self.source_bounds=None; return False
        delta=(tick-self.tick)%256
        if delta==0: return False
        if delta>=128:
            self.session=None; self.tick=None; self.last_advance=None; return False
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
        if not self.dispatcher.recovery_pending(): return True,'无需恢复'
        if not self.started or self.monitor.health_reason() is not None: return False,'监控不可用，等待恢复'
        result=self.dispatcher.release_modifiers()
        return bool(result.sent and not self.dispatcher.recovery_pending()),result.reason

    def stop(self):
        ok,reason=self.recover()
        if not ok: return False,reason
        if not self.started: return True,'已停止'
        if not self.monitor.stop(): return False,'输入监控正在停止'
        self.started=False; self.session=None; self.tick=None; self.last_advance=None
        return True,'已停止'
