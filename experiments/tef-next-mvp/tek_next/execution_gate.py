"""实验执行状态机的纯数据部分；不发送输入。"""
from dataclasses import dataclass
from enum import Enum
import math

class Phase(Enum):
    STOPPED='停止'
    READY='等待'
    PENDING='等待回执'
    LOCKED='需要人工恢复'

@dataclass(frozen=True)
class Candidate:
    session: int
    tick: int
    observed_at: float
    spell_id: int
    key: int
    identity_valid: bool
    condition_valid: bool

@dataclass(frozen=True)
class Gates:
    foreground: bool | None
    input_clear: bool | None
    player_ready: bool | None
    protocol_valid: bool | None

class ExecutionGate:
    """只决定能否提出一次尝试；派发器、输入恢复和可靠回执均未接入。"""
    def __init__(self):
        self.phase=Phase.STOPPED; self.pending=None; self.last_identity=None; self.reason='未启动'

    def start(self):
        if self.phase==Phase.LOCKED: return False
        self.phase=Phase.READY; self.reason='等待候选'; return True

    def stop(self):
        self.pending=None; self.phase=Phase.STOPPED; self.reason='手动停止'

    def offer(self,candidate,gates,now):
        if self.phase!=Phase.READY: return False
        if not isinstance(candidate,Candidate) or not isinstance(gates,Gates): self.reason='候选或门禁格式未知'; return False
        if any(value is not True for value in (gates.foreground,gates.input_clear,gates.player_ready,gates.protocol_valid)):
            self.reason='实时门禁未确认'; return False
        if type(now) not in (int,float) or not math.isfinite(now) or type(candidate.observed_at) not in (int,float) or not math.isfinite(candidate.observed_at) or now<candidate.observed_at or now-candidate.observed_at>0.5:
            self.reason='候选过期或时钟未知'; return False
        if type(candidate.session) is not int or not 1<=candidate.session<=0xffffffff or type(candidate.tick) is not int or not 0<=candidate.tick<=0xffffffff:
            self.reason='帧身份未知'; return False
        if candidate.identity_valid is not True or candidate.condition_valid is not True or type(candidate.spell_id) is not int or candidate.spell_id<=0 or type(candidate.key) is not int or candidate.key<=0:
            self.reason='动作或条件未确认'; return False
        identity=(candidate.session,candidate.tick)
        if identity==self.last_identity: self.reason='等待新帧'; return False
        self.last_identity=identity; self.pending=candidate; self.phase=Phase.PENDING; self.reason='等待精确回执'; return True

    def uncertain(self,reason):
        if self.phase==Phase.PENDING:
            self.pending=None; self.phase=Phase.LOCKED; self.reason=reason or '结果未知，已锁定'

    def receipt(self,spell_id,request_identity,success):
        if self.phase!=Phase.PENDING or self.pending is None: return False
        expected=(self.pending.session,self.pending.tick)
        if request_identity!=expected or type(spell_id) is not int or spell_id!=self.pending.spell_id or type(success) is not bool: return False
        self.pending=None; self.phase=Phase.READY; self.reason='已确认成功' if success else '已确认失败，等待新帧'; return True
