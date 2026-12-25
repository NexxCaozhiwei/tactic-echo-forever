"""HUD展示事件及状态点；不持有输入权限，不读取磁盘或策略。"""
import time

COLORS={'ordinary':(0.96,0.68,0.20),'queue':(0.25,0.78,1.00)}
DOT_COLORS={'off':'#ed6570','waiting':'#399ff3','open':'#32d875','unknown':'#929aa8'}
# 本地三档状态点颜色：红=停止不派发、蓝=待命进战派发、绿=派发中。
# 与 game_dot_state 的游戏门禁读数彻底分离，避免蓝灯被门禁上报/新鲜度门槛吞掉。
LAMP_COLORS={'off':'#ed6570','standby':'#399ff3','dispatch':'#32d875'}


def hud_lamp_state(intent_stopped,dispatching,run_intent):
    """本地三档灯，对齐用户确认的语义：红=一定不派发，蓝=待命进战派发，绿=派发中。

    只依赖本机运行意图与派发状态，不读游戏门禁上报，因此蓝灯是稳定的中间态：

    - intent_stopped（Stop 硬停止）优先 → off 红，且派发链据此停止。
    - 正在派发（优先级/列表/增益任一 active）→ dispatch 绿。
    - 意图已开启但尚未派发（待命、脱战暂停、开门等进战、关门待机）→ standby 蓝。
    - 从未开启 → off 红。
    """
    if intent_stopped: return 'off'
    if dispatching: return 'dispatch'
    if run_intent: return 'standby'
    return 'off'

class HudVisualState:
    def __init__(self,clock=time.monotonic):
        self.clock=clock;self.seen=set();self.until=0.;self.kind='ordinary'
    def observe(self,event):
        if not isinstance(event,dict) or not str(event.get('event','')).endswith('_input_outcome'):return False
        if event.get('input_outcome')!='INTERFACE_ACCEPTED_GAME_PENDING':return False
        request=event.get('request_id')
        if not isinstance(request,str) or not request or request in self.seen:return False
        self.seen.add(request)
        self.kind='queue' if event.get('cast_queue') is True or event.get('early_dispatch') is True else 'ordinary'
        self.until=self.clock()+.240;return True
    @property
    def active(self):return self.clock()<self.until

class HudEventLog:
    """监听既有审计写入结果，不额外写日志，也不改变其返回值。"""
    def __init__(self,log,callback):self.log=log;self.callback=callback
    def __getattr__(self,name):return getattr(self.log,name)
    def write(self,event,**details):
        result=self.log.write(event,**details)
        if result is True:
            try:self.callback({'event':event,**details})
            except Exception as exc:self.display_error=type(exc).__name__
        return result

def game_dot_state(control,fresh):
    if not fresh or not isinstance(control,dict) or control.get('quality')!='VALID':return 'unknown'
    if control.get('intent') is False:return 'off'
    if control.get('intent') is not True:return 'unknown'
    if control.get('permission') is False or control.get('signal') is False:return 'waiting'
    if control.get('permission') is not True or control.get('signal') is not True:return 'unknown'
    gate=control.get('gate')
    return 'open' if type(gate) is int and gate==1 else 'waiting' if type(gate) is int and gate in (0,2) else 'unknown'

def hud_dot_state(local_active,game_state):
    """单点三态，对齐原版 dispatchDotColors 的红/蓝/绿。

    - 本地停止 → off(红，等同原版「意图关闭」)，与游戏数据无关。
    - 本地运行且游戏门禁开放 → open(绿)。
    - 本地运行但门禁未开 → waiting(蓝)；游戏端意图关闭也算「已开门待机」的蓝，
      不再因为游戏端尚未上报 intent=true 而落灰。
    - 仅当游戏数据无效或过期 → unknown(灰)。
    """
    if not local_active:return 'off'
    if game_state=='open':return 'open'
    if game_state in ('off','waiting'):return 'waiting'
    return 'unknown'
