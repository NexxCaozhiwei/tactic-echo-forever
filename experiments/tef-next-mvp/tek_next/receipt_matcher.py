"""实验事件与在途请求的离线匹配；不把同技能事件升级为精确回执。"""
from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Attempt:
    request_id: str
    session: int
    event_baseline: int
    spell_id: int
    issued_at: float

class ReceiptMatcher:
    def __init__(self): self.pending=None; self.state='IDLE'; self.reason='无在途请求'

    def begin(self,attempt):
        if self.state!='IDLE' or not isinstance(attempt,Attempt): return False
        if not attempt.request_id or type(attempt.session) is not int or not 1<=attempt.session<=255 or type(attempt.event_baseline) is not int or attempt.event_baseline<0 or type(attempt.spell_id) is not int or attempt.spell_id<=0 or type(attempt.issued_at) not in (int,float) or not math.isfinite(attempt.issued_at): return False
        self.pending=attempt; self.state='PENDING'; self.reason='等待事件'; return True

    def observe(self,session,events,continuity,manual_clear):
        if self.state!='PENDING': return []
        if session!=self.pending.session or continuity is not True or manual_clear is not True:
            self.state='AMBIGUOUS'; self.reason='会话变化、事件缺失或人工输入状态不明'; return []
        result=[]
        for event in events:
            if not isinstance(event,dict) or event.get('status')!='EVENT': continue
            serial=event.get('sequence'); kind=event.get('kind'); spell_id=event.get('spellID')
            if type(serial) is not int or serial<=self.pending.event_baseline or spell_id!=self.pending.spell_id: continue
            if kind in (8,9):
                self.state='AMBIGUOUS'; self.reason='同技能事件已观察，缺少请求关联证明'
                result.append({'request_id':self.pending.request_id,'sequence':serial,'spellID':spell_id,'kind':kind,'status':'OBSERVED_UNCORRELATED'})
                break
        return result

    def reset(self): self.pending=None; self.state='IDLE'; self.reason='已清除'
