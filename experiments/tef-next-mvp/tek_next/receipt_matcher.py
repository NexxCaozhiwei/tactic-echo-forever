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

@dataclass(frozen=True)
class ObservationInterpretation:
    """对 observe() 批次的只读解释；不持有运行权威，也不推进任何状态。"""
    terminal: str | None = None
    basis: str | None = None
    ambiguous_reason: str | None = None
    resolved_request_id: str | None = None
    observed: dict | None = None
    reason: str | None = None

def interpret_observation(matches, receipt):
    """把回执批次解释为统一结构；纯函数，不修改 receipt/matches。"""
    for item in matches or ():
        if not isinstance(item, dict): continue
        status = item.get('status')
        if status not in ('OBSERVED_SUCCEEDED', 'OBSERVED_FAILED'): continue
        return ObservationInterpretation(
            terminal='SUCCEEDED' if status == 'OBSERVED_SUCCEEDED' else 'FAILED',
            basis=item.get('basis'),
            resolved_request_id=item.get('request_id'),
            observed=item,
            reason=None,
        )
    state = getattr(receipt, 'state', None)
    if state == 'AMBIGUOUS':
        return ObservationInterpretation(
            ambiguous_reason=getattr(receipt, 'failure_code', None) or getattr(receipt, 'reason', None),
            reason=getattr(receipt, 'reason', None),
        )
    return ObservationInterpretation(reason=getattr(receipt, 'reason', None))

class ReceiptMatcher:
    def __init__(self):
        self.pending=None; self.state='IDLE'; self.reason='无在途请求'
        self.last_sequence=None; self.cast_token=None; self.failure_code=None; self.last_events=[]
        self.foreign_cast_observed=False

    def _ambiguous(self,code,reason):
        self.state='AMBIGUOUS'; self.failure_code=code; self.reason=reason
        return []

    def diagnostic_fields(self):
        """返回有限的公开事件诊断，不包含原始 castGUID 或桌面输入数据。"""
        attempt=self.pending
        return {
            'receipt_failure_code':self.failure_code,
            'receipt_event_baseline':attempt.event_baseline if attempt else None,
            'receipt_event_last_sequence':self.last_sequence,
            'receipt_expected_spell_id':attempt.spell_id if attempt else None,
            'receipt_start_cast_token':self.cast_token,
            'receipt_observed_events':list(self.last_events[-8:]),
        }

    def begin(self,attempt):
        if self.state!='IDLE' or not isinstance(attempt,Attempt): return False
        if not isinstance(attempt.request_id,str) or not attempt.request_id or type(attempt.session) is not int or not 1<=attempt.session<=0xffffffff or type(attempt.event_baseline) is not int or not 0<=attempt.event_baseline<=0xffffffff or type(attempt.spell_id) is not int or attempt.spell_id<=0 or type(attempt.issued_at) not in (int,float) or not math.isfinite(attempt.issued_at): return False
        self.pending=attempt; self.state='PENDING'; self.reason='等待公开施法事件'
        self.last_sequence=attempt.event_baseline; self.cast_token=None; return True

    def observe(self,session,events,continuity,manual_clear,identity_version=2,latest_sequence=None,*,unstarted_terminal_allowed=True,observed_at=None,ignore_unstarted_tokens=None):
        if self.state!='PENDING': return []
        self.failure_code=None
        batch_events=[]
        if session!=self.pending.session:
            return self._ambiguous('SESSION_MISMATCH','AP 会话与本次尝试不一致')
        if continuity is not True:
            return self._ambiguous('EVENT_CONTINUITY_UNKNOWN','施法事件连续性未知')
        if manual_clear is not True:
            return self._ambiguous('MANUAL_INPUT_CHANGED','本次尝试期间人工输入状态发生变化')
        if identity_version!=2:
            return self._ambiguous('CASTGUID_VERSION_UNSUPPORTED','施法事件缺少受支持的公开 castGUID 身份')
        if not isinstance(events,(list,tuple)):
            return self._ambiguous('INVALID_EVENT_CONTAINER','施法事件记录格式无效')
        ordered=[]
        for event in events:
            if not isinstance(event,dict) or event.get('status','EVENT')!='EVENT':
                return self._ambiguous('INVALID_EVENT_RECORD','施法事件记录无效')
            serial=event.get('sequence',event.get('序号'))
            kind=event.get('kind',event.get('类型'))
            spell_id=event.get('spellID',event.get('技能ID'))
            token=event.get('castToken',event.get('施法身份'))
            if type(serial) is not int or serial<1 or serial>0xffffffff or type(kind) is not int or kind not in (0,3,4,5,6,7,8,9,10,11):
                return self._ambiguous('INVALID_EVENT_SEQUENCE_OR_KIND','施法事件序号或类型无效')
            if serial<=self.last_sequence: continue
            snapshot={'sequence':serial,'kind':kind,
                      'spellID':spell_id if type(spell_id) is int and spell_id>0 else None,
                      'castToken':token if type(token) is int and token>0 else None}
            batch_events.append(snapshot)
            self.last_events=batch_events[-8:]
            if kind==0:
                return self._ambiguous('PUBLIC_SPELL_ID_UNAVAILABLE','事件技能身份不可公开读取')
            if type(spell_id) is not int or spell_id<=0 or type(token) is not int or token<=0:
                return self._ambiguous('PUBLIC_CAST_IDENTITY_INCOMPLETE','事件缺少公开技能 ID 或 castGUID 身份')
            ordered.append((serial,kind,spell_id,token))
        ordered.sort(key=lambda item:item[0])
        if latest_sequence is None:
            latest_sequence=max((item[0] for item in ordered),default=self.last_sequence)
        if type(latest_sequence) is not int or latest_sequence<self.last_sequence or latest_sequence>0xffffffff:
            return self._ambiguous('EVENT_SEQUENCE_REGRESSION','施法事件序号倒退或无效')
        fresh=[item for item in ordered if item[0]>self.last_sequence]
        expected=self.last_sequence+1
        if latest_sequence>self.last_sequence:
            if not fresh or fresh[0][0]!=expected or fresh[-1][0]!=latest_sequence or any(b[0]!=a[0]+1 for a,b in zip(fresh,fresh[1:])):
                return self._ambiguous('EVENT_RING_GAP','施法事件环丢失了在途期间的记录')
        self.last_sequence=latest_sequence
        # 先完成整批连续性和身份检查，再按本次技能筛选。其他技能不证明
        # 本次成功或失败，也不应抢先覆盖随后到达的精确终态。
        foreign=[item for item in fresh if item[2]!=self.pending.spell_id]
        if any(item[1] in (3,4,6,8,10) for item in foreign):
            self.foreign_cast_observed=True
        if any(item[3]==self.cast_token and item[1] not in (9,11) for item in foreign) and self.cast_token is not None:
            return self._ambiguous('TERMINAL_SPELL_ID_MISMATCH','其他技能使用了本次已确认的 castGUID 身份')
        relevant=[item for item in fresh if item[2]==self.pending.spell_id]
        if foreign and not relevant:
            self.reason='观察到其他技能事件；等待本次技能精确回执'
        # 同一公开 castGUID 不可同时属于两个技能。
        if {item[3] for item in foreign if item[1] not in (9,11)} & {item[3] for item in relevant}:
            return self._ambiguous('PUBLIC_CAST_IDENTITY_CONFLICT','同一 castGUID 身份对应多个技能')
        result=[]
        for serial,kind,spell_id,token in relevant:
            if kind in (3,4,6):
                if spell_id!=self.pending.spell_id:
                    return self._ambiguous('OTHER_CAST_START_SPELL','在途期间观察到其他施法起手')
                if self.cast_token is None:
                    self.cast_token=token
                elif self.cast_token!=token:
                    return self._ambiguous('MULTIPLE_CAST_GUID_IDENTITIES','同一尝试出现多个 castGUID 身份')
                continue
            if kind in (8,9,10,11):
                # 同技能预派发时，原施法的同名终态仍属于前一条尝试；
                # 预派发必须等自己的新 castGUID 起手，不能抢先结清。
                if self.cast_token is None and ignore_unstarted_tokens \
                        and token in ignore_unstarted_tokens:
                    continue
                if self.cast_token is None:
                    if (kind in (9,11) or self.pending.spell_id==6603 and kind==8) and (unstarted_terminal_allowed is not True or (observed_at is not None and
                            (type(observed_at) not in (int,float) or not math.isfinite(observed_at) or not 0<=observed_at-self.pending.issued_at<=.75))):
                        return self._ambiguous('UNSTARTED_TERMINAL_UNATTRIBUTABLE','终态没有已确认起手身份，且人工操作变化或超出确认窗口；不能归因本次输入')
                    # 自动攻击没有普通法术START。只接受当前请求之后、
                    # 身份完整且本批唯一的6603成功，不推广到其他瞬发技能。
                    if (self.pending.spell_id==6603 and spell_id==6603 and kind==8
                            and len(relevant)==1):
                        self.cast_token=token
                        self.state='SUCCEEDED'; self.failure_code=None
                        self.reason='自动攻击公开成功确认；该动作不要求普通施法起手'
                        result.append({'request_id':self.pending.request_id,'sequence':serial,
                            'spellID':spell_id,'castToken':token,'kind':kind,
                            'status':'OBSERVED_SUCCEEDED','basis':'AUTO_ATTACK_PUBLIC_SUCCESS'})
                        break
                    if kind in (9,11):
                        if spell_id!=self.pending.spell_id:
                            return self._ambiguous('TERMINAL_SPELL_ID_MISMATCH','没有起手身份的公开失败事件与本次请求技能 ID 不一致')
                        if len(relevant)!=1:
                            return self._ambiguous('TERMINAL_WITHOUT_MATCHED_START','没有起手身份的公开失败事件与其他新事件同时到达，无法唯一关联')
                        self.state='FAILED'; self.failure_code=None
                        self.reason='只观察到与请求技能 ID 一致的公开失败终态；没有起手身份，不推进 APL'
                        result.append({'request_id':self.pending.request_id,'sequence':serial,'spellID':spell_id,
                                       'castToken':token,'kind':kind,'status':'OBSERVED_FAILED',
                                       'basis':'PUBLIC_FAILED_TERMINAL_WITHOUT_START'})
                        break
                    return self._ambiguous('TERMINAL_WITHOUT_MATCHED_START','终态事件到达前没有观察到本次尝试的起手身份')
                if token!=self.cast_token:
                    return self._ambiguous('TERMINAL_CAST_GUID_MISMATCH','终态事件的 castGUID 与已确认起手不一致')
                if spell_id!=self.pending.spell_id:
                    return self._ambiguous('TERMINAL_SPELL_ID_MISMATCH','终态事件技能 ID 与本次尝试不一致')
                success=kind==8
                self.state='SUCCEEDED' if success else 'FAILED'
                self.failure_code=None
                self.reason='观察到同一 castGUID 的施法成功' if success else '观察到同一 castGUID 的施法失败或中断'
                result.append({'request_id':self.pending.request_id,'sequence':serial,'spellID':spell_id,
                               'castToken':token,'kind':kind,'status':'OBSERVED_SUCCEEDED' if success else 'OBSERVED_FAILED',
                               'basis':'MATCHED_CASTGUID_TERMINAL'})
                break
        return result

    def reset(self):
        self.pending=None; self.state='IDLE'; self.reason='已清除'; self.last_sequence=None; self.cast_token=None
        self.failure_code=None; self.last_events=[]
        self.foreign_cast_observed=False
