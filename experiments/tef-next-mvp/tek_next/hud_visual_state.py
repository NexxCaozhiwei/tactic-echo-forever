"""HUD展示事件及状态点；不持有输入权限，不读取磁盘或策略。"""
import time

COLORS={'ordinary':(0.96,0.68,0.20),'queue':(0.25,0.78,1.00)}
DOT_COLORS={'off':'#ed6570','waiting':'#399ff3','open':'#32d875','unknown':'#929aa8'}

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
    """单点四态：把原「圆点=游戏门禁」与「方点=本地意图」合并为一个点，对齐原版单点多色。

    本地未运行 → off(红，等同原版「意图关闭」)；本地运行时按游戏门禁 open(绿)/waiting(蓝)/unknown(灰)。
    这样一个点同时表达「本地是否在跑」与「游戏许可是否通」，不再需要第二个方点。
    """
    if not local_active:return 'off'
    return game_state if game_state in ('open','waiting','unknown') else 'unknown'
