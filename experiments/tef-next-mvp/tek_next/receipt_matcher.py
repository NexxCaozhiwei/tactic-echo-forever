"""以公开施法身份关联单次输入尝试；缺失证据时失败关闭。"""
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
    def __init__(self):
        self.pending=None; self.state='IDLE'; self.reason='无在途请求'
        self.last_sequence=None; self.cast_token=None

    def begin(self,attempt):
        if self.state!='IDLE' or not isinstance(attempt,Attempt): return False
        if not isinstance(attempt.request_id,str) or not attempt.request_id or type(attempt.session) is not int or not 1<=attempt.session<=0xffffffff or type(attempt.event_baseline) is not int or not 0<=attempt.event_baseline<=0xffffffff or type(attempt.spell_id) is not int or attempt.spell_id<=0 or type(attempt.issued_at) not in (int,float) or not math.isfinite(attempt.issued_at): return False
        self.pending=attempt; self.state='PENDING'; self.reason='等待公开施法事件'
        self.last_sequence=attempt.event_baseline; self.cast_token=None; return True

    def observe(self,session,events,continuity,manual_clear,identity_version=2,latest_sequence=None):
        if self.state!='PENDING': return []
        if (session!=self.pending.session or continuity is not True or manual_clear is not True
                or identity_version!=2):
            self.state='AMBIGUOUS'; self.reason='会话、事件连续性、castGUID 格式或人工输入状态不明'; return []
        if not isinstance(events,(list,tuple)):
            self.state='AMBIGUOUS'; self.reason='施法事件记录格式无效'; return []
        ordered=[]
        for event in events:
            if not isinstance(event,dict) or event.get('status','EVENT')!='EVENT':
                self.state='AMBIGUOUS'; self.reason='施法事件记录无效'; return []
            serial=event.get('sequence',event.get('序号'))
            kind=event.get('kind',event.get('类型'))
            spell_id=event.get('spellID',event.get('技能ID'))
            token=event.get('castToken',event.get('施法身份'))
            if type(serial) is not int or serial<1 or serial>0xffffffff or type(kind) is not int or kind not in (0,3,4,5,6,7,8,9,10,11):
                self.state='AMBIGUOUS'; self.reason='施法事件序号或类型无效'; return []
            if serial<=self.last_sequence: continue
            if kind==0:
                self.state='AMBIGUOUS'; self.reason='事件技能身份不可公开读取'; return []
            if type(spell_id) is not int or spell_id<=0 or type(token) is not int or token<=0:
                self.state='AMBIGUOUS'; self.reason='事件缺少公开技能 ID 或 castGUID 身份'; return []
            ordered.append((serial,kind,spell_id,token))
        ordered.sort(key=lambda item:item[0])
        if latest_sequence is None:
            latest_sequence=max((item[0] for item in ordered),default=self.last_sequence)
        if type(latest_sequence) is not int or latest_sequence<self.last_sequence or latest_sequence>0xffffffff:
            self.state='AMBIGUOUS'; self.reason='施法事件序号倒退或无效'; return []
        fresh=[item for item in ordered if item[0]>self.last_sequence]
        expected=self.last_sequence+1
        if latest_sequence>self.last_sequence:
            if not fresh or fresh[0][0]!=expected or fresh[-1][0]!=latest_sequence or any(b[0]!=a[0]+1 for a,b in zip(fresh,fresh[1:])):
                self.state='AMBIGUOUS'; self.reason='施法事件环丢失了在途期间的记录'; return []
        self.last_sequence=latest_sequence
        result=[]
        for serial,kind,spell_id,token in fresh:
            if kind in (3,4,6):
                if spell_id!=self.pending.spell_id:
                    self.state='AMBIGUOUS'; self.reason='在途期间观察到其他施法起手'; return []
                if self.cast_token is None:
                    self.cast_token=token
                elif self.cast_token!=token:
                    self.state='AMBIGUOUS'; self.reason='同一尝试出现多个 castGUID 身份'; return []
                continue
            if kind in (8,9,10,11):
                if self.cast_token is None or token!=self.cast_token or spell_id!=self.pending.spell_id:
                    self.state='AMBIGUOUS'; self.reason='终态事件未匹配已确认的起手身份'; return []
                success=kind==8
                self.state='SUCCEEDED' if success else 'FAILED'
                self.reason='观察到同一 castGUID 的施法成功' if success else '观察到同一 castGUID 的施法失败或中断'
                result.append({'request_id':self.pending.request_id,'sequence':serial,'spellID':spell_id,
                               'castToken':token,'kind':kind,'status':'OBSERVED_SUCCEEDED' if success else 'OBSERVED_FAILED'})
                break
        return result

    def reset(self):
        self.pending=None; self.state='IDLE'; self.reason='已清除'; self.last_sequence=None; self.cast_token=None
