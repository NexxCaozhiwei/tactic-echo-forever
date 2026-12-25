"""普通读条队列窗口的离线判断，不调度或发出输入。"""
import math
from offline_lifecycle import timing_window

def cast_queue_candidate(s):
    """只消费合成公开快照；缺失状态或校验失败均不提出候选。"""
    if not isinstance(s,dict): return None
    if any(s.get(k) is not True for k in ('queue_enabled','continuous','enabled','initiation_valid','running','combat','settings_closed','channel_absent')): return None
    if s.get('maintenance') is not False or s.get('completed') is not False: return None
    if type(s.get('group')) is not bool: return None
    steps=s.get('steps'); index=s.get('index'); count=s.get('step_casts'); initiation=s.get('initiation_spell')
    if not isinstance(steps,list) or type(index) is not int or not 1<=index<=len(steps) or type(count) is not int or count<0: return None
    step=steps[index-1]
    if not isinstance(step,dict) or step.get('spellID') in (5019,6603,75) or type(initiation) is not int or step.get('spellID')!=initiation: return None
    if s.get('cast_spell')!=initiation: return None
    start,end,now=s.get('cast_start'),s.get('cast_end'),s.get('now')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end,now)) or start<0 or end<=start or now<start: return None
    lead=timing_window(s.get('client_window'),s.get('lead'),mode=s.get('window_mode'),compensate=s.get('compensate') is True,cap=s.get('latency_cap'),world_ms=s.get('world_ms'))
    if lead is None or end-now<=0 or end-now>lead: return None
    if s.get('group') is True:
        if s.get('group_target_matches') is not True or type(s.get('group_maintain')) is not bool: return None
        if s['group_maintain'] and s.get('group_keep_allowed') is not True: return None
    if type(s.get('apl')) is not bool: return None
    apl=s['apl']
    if apl and (s.get('apl_preparation_valid') is not True or not isinstance(s.get('apl_step'),dict)): return None
    repeats=step.get('repeatCount')
    if type(repeats) is not int or not 1<=repeats<=99: return None
    next_index=index if apl or count+1<repeats else index+1
    if s.get('group') is True and next_index>len(steps) and type(s.get('group_round')) is int and type(s.get('group_rounds')) is int and s['group_round']<s['group_rounds']: next_index=1
    if next_index>len(steps): return None
    nxt=s['apl_step'] if apl else steps[next_index-1]
    if not isinstance(nxt,dict) or nxt.get('group') or nxt.get('unverified') or type(nxt.get('spellID')) is not int: return None
    if nxt['spellID']==initiation and s.get('next_internal_cd') is not False: return None
    if s.get('arcane_stack_dependency') is not False or s.get('next_step_allowed') is not True or s.get('next_usage_allowed') is not True or s.get('identity_unchanged') is not True: return None
    for row in (step,nxt):
        behavior=row.get('behavior')
        if behavior is not None and (not isinstance(behavior,dict) or behavior.get('trigger')!='continuous'): return None
    return next_index

def select_apl_preparation(s):
    """模拟 APL 尾部候选缓存或重新求值，绝不实际请求输入。"""
    if not isinstance(s,dict): return None
    existing=s.get('existing')
    if isinstance(existing,dict) and existing.get('source')=='apl': return ('EXISTING',existing) if s.get('existing_valid') is True else None
    now=s.get('now'); generation=s.get('generation'); serial=s.get('receipt_serial'); revision=s.get('revision'); origin=s.get('origin_guid'); interval=s.get('sample_interval')
    if type(now) not in (int,float) or not math.isfinite(now) or type(interval) not in (int,float) or not math.isfinite(interval) or interval<0: return None
    if type(generation) is not int or type(serial) is not int or type(revision) is not int or not isinstance(origin,str) or not origin: return None
    cached=s.get('cached')
    if isinstance(cached,dict):
        sampled=cached.get('sampled_at')
        if cached.get('same_engine') is True and cached.get('generation')==generation and cached.get('receipt_serial')==serial and cached.get('origin_guid')==origin and type(sampled) in (int,float) and math.isfinite(sampled) and 0<=now-sampled<=interval and cached.get('revision')==revision:
            return 'CACHED',cached
    candidate=s.get('new_candidate'); first=s.get('target_before'); second=s.get('target_after')
    if not isinstance(candidate,dict) or first is None or first is False or first!=second: return None
    return 'NEW',candidate

def channel_tail_allowed(s):
    """镜像引导尾部的公开门禁；只返回离线布尔值。"""
    if not isinstance(s,dict): return False
    if any(s.get(k) is not True for k in ('tail_enabled','queue_enabled','intent','same_runtime','settings_closed','combat','receipt_identity_valid','cast_absent','channel_fields_public','next_step_allowed')): return False
    if s.get('maintenance') is not False or s.get('initiation_present') is not False or type(s.get('group')) is not bool or type(s.get('completed')) is not bool: return False
    round_tail=s['completed'] and s['group'] and type(s.get('group_round')) is int and type(s.get('group_rounds')) is int and s['group_round']<s['group_rounds']
    if s['completed'] and not round_tail: return False
    start,end,now,receipt_at,receipt_start=(s.get(k) for k in ('channel_start','channel_end','now','receipt_at','receipt_start'))
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end,now,receipt_at,receipt_start)): return False
    if end<=start or start!=receipt_start or not start<=receipt_at<=end or s.get('channel_spell')!=s.get('receipt_spell') or type(s.get('channel_spell')) is not int or s['channel_spell']<=0: return False
    lead=timing_window(s.get('client_window'),s.get('lead'),channel=True)
    if lead is None or end-now<=0 or end-now>lead: return False
    if s['group']:
        if s.get('group_target_matches') is not True or type(s.get('group_maintain')) is not bool: return False
        if s['group_maintain'] and s.get('group_keep_allowed') is not True: return False
    return True

def promote_queued_round(state,queue,guid):
    """模拟已收到精确起手回执后的组内跨轮推进，不触发输入。"""
    if not isinstance(state,dict) or not isinstance(queue,dict) or not isinstance(guid,str) or not guid: return False
    group=state.get('group'); next_round=queue.get('next_round'); serial=queue.get('receipt_serial')
    if not isinstance(group,dict) or type(next_round) is not int or type(serial) is not int or type(group.get('round')) is not int or type(group.get('rounds')) is not int: return False
    if guid!=queue.get('origin_guid') or state.get('generation')!=queue.get('generation') or state.get('completed') is not True or queue.get('group') is not group or next_round!=group['round']+1 or next_round>group['rounds'] or state.get('receipt_serial',0)!=serial+1: return False
    group['round']=next_round
    state.update(completed=False,running=True,index=1,step_casts=0,usage_progress=None,policy_progress=None,skip_streak=0,policy_skip_streak=0,attack_activation_streak=0)
    return True

def preempt_origin(snapshot):
    """只选择已由实验假事件确认的抢发原施法，绝不输出输入请求。"""
    if not isinstance(snapshot,dict) or snapshot.get('protected_current') is not False: return None
    generation=snapshot.get('generation')
    if type(generation) is not int or generation<=0: return None
    initiation=snapshot.get('initiation')
    if snapshot.get('current_initiation') is True and isinstance(initiation,dict) and initiation.get('dispatched') is True:
        if not isinstance(initiation.get('guid'),str) or not initiation['guid'] or type(initiation.get('spellID')) is not int or initiation['spellID']<=0: return None
        return {'guid':initiation['guid'],'spellID':initiation['spellID'],'channel':False,'generation':generation}
    channel=snapshot.get('channel')
    if snapshot.get('channel_lock') is True and isinstance(channel,dict) and channel.get('same_engine') is True and channel.get('generation')==generation and channel.get('dispatched') is True:
        if not isinstance(channel.get('guid'),str) or not channel['guid'] or type(channel.get('spellID')) is not int or channel['spellID']<=0: return None
        result={'guid':channel['guid'],'spellID':channel['spellID'],'channel':True,'generation':generation}
        if channel.get('startMS') is not None: result['startMS']=channel['startMS']
        return result
    return None

def preempt_cast_matches(origin,cast,now):
    if not isinstance(origin,dict) or not isinstance(cast,dict) or cast.get('public') is not True or not isinstance(cast.get('name'),str): return False
    start,end=cast.get('startMS'),cast.get('endMS')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (start,end,now)): return False
    return cast.get('spellID')==origin.get('spellID') and now>=start/1000 and now<end/1000 and (origin.get('startMS') is None or start==origin['startMS'])

def preempt_candidate(snapshot,origin):
    """只评估已采样的抢发资格，不请求停止或输入。"""
    if not isinstance(snapshot,dict) or not isinstance(origin,dict): return None
    required=('same_runtime','intent','running','enabled','transport_enabled','signal_enabled','settings_closed','input_idle','apl_active','combat_allowed','target_valid','sample_valid','candidate_valid','evidence_valid','binding_valid')
    if any(snapshot.get(k) is not True for k in required): return None
    if snapshot.get('group_active') is not False or snapshot.get('maintenance') is not False or snapshot.get('template')!='custom': return None
    candidate=snapshot.get('candidate'); row=snapshot.get('row')
    if not isinstance(candidate,dict) or not isinstance(row,dict): return None
    behavior=row.get('behavior')
    if not isinstance(behavior,dict) or behavior.get('preempt') is not True: return None
    sid=candidate.get('spellID')
    if type(sid) is not int or sid<=0 or sid==origin.get('spellID') or sid in (5019,6603,75): return None
    if origin.get('channel') is True and behavior.get('preemptChannel') is not True: return None
    if row.get('group') is not None:
        if any(snapshot.get(k) is not True for k in ('first_step_identity_valid','first_step_policy_valid')) or type(snapshot.get('first_step_skip_unavailable')) is not bool: return None
        if snapshot['first_step_skip_unavailable'] and snapshot.get('first_step_available') is not True: return None
    return sid

class PreemptionSimulation:
    """原版抢占状态的离线模型；仅封存合成身份，不产生控制请求。"""
    def __init__(self): self.pending=None; self.followup=None; self.last_origin=None; self.serial=0
    def tick(self,s):
        if not isinstance(s,dict) or s.get('semi_auto_ready') is not True: return False
        now=s.get('now')
        if self.pending is not None:
            p=self.pending
            if type(now) not in (int,float) or not math.isfinite(now) or now<p['at'] or now-p['at']>=.5 or s.get('generation')!=p['generation'] or s.get('target')!=p['target'] or s.get('cast_valid') is not True:
                self.pending=None; return False
            return True
        origin=s.get('origin'); candidate=s.get('candidate')
        if not isinstance(origin,dict) or not isinstance(candidate,dict) or not isinstance(origin.get('guid'),str) or not origin['guid'] or self.last_origin==origin['guid']: return False
        if any(s.get(k) is not True for k in ('stop_macro_configured','cast_valid','candidate_valid','runtime_valid','macro_unique')) or s.get('queue_present') is not False: return False
        remaining=origin.get('remaining')
        if type(remaining) not in (int,float) or not math.isfinite(remaining) or remaining<=.15: return False
        if type(now) not in (int,float) or not math.isfinite(now) or s.get('generation')!=origin.get('generation') or s.get('target') is None or s.get('entry') is None or s.get('binding') is None or type(candidate.get('spellID')) is not int or candidate['spellID']<=0: return False
        if self.serial>=4096: return False
        self.serial+=1; self.last_origin=origin['guid']
        self.pending={'origin':dict(origin),'spellID':candidate.get('spellID'),'generation':s['generation'],'target':s['target'],'entry':s.get('entry'),'binding':s.get('binding'),'at':now,'sequence':self.serial,'published':False}
        return True
    def packet_valid(self,s):
        p=self.pending
        if p is None or not isinstance(s,dict): return False
        now=s.get('now'); remaining=s.get('remaining')
        checks=(type(now) in (int,float) and math.isfinite(now) and p['at']<=now<p['at']+.5,
                s.get('generation')==p['generation'],s.get('target')==p['target'],s.get('entry')==p['entry'],
                s.get('spellID')==p['spellID'],s.get('binding')==p['binding'],s.get('cast_valid') is True,
                s.get('candidate_valid') is True,s.get('binding_valid') is True,s.get('runtime_valid') is True,
                p['published'] or (type(remaining) in (int,float) and math.isfinite(remaining) and remaining>.15))
        if not all(checks): self.pending=None; return False
        p['authorized']=True
        return True
    def observe_channel_end(self,unit,spell_id,guid,now,*,fallback_guid_matches=False):
        p=self.pending
        if p is None or unit!='player' or p.get('authorized') is not True: return False
        origin=p.get('origin',{})
        if origin.get('channel') is not True or origin.get('spellID')!=spell_id or not isinstance(origin.get('guid'),str) or not origin['guid']: return False
        if guid!=origin.get('guid') and not (guid is None and fallback_guid_matches is True): return False
        self.pending=None
        if type(now) in (int,float) and math.isfinite(now): p['at']=now
        self.followup=p
        return True
    def observe_cast_failure(self,s):
        if not isinstance(s,dict) or s.get('owned') is not True or s.get('intent') is not True or s.get('unit')!='player' or s.get('failure') is not True or s.get('step_matches') is not True: return 'IGNORED'
        guid=s.get('guid')
        if not isinstance(guid,str) or not 1<=len(guid.encode('utf-8'))<=128: return 'IDENTITY_UNKNOWN'
        if s.get('association_valid') is not True: return 'NO_CURRENT_INITIATION'
        if s.get('identity_capacity_available') is not True: return 'IDENTITY_CAPACITY'
        p=self.pending; intentional=isinstance(p,dict) and p.get('origin',{}).get('guid')==guid and p['origin'].get('spellID')==s.get('spellID')
        self.pending=None
        if intentional and p.get('authorized') is True:
            now=s.get('now')
            if type(now) in (int,float) and math.isfinite(now): p['at']=now
            self.followup=p; return 'FOLLOWUP'
        return 'INTENTIONAL_WITHOUT_FOLLOWUP' if intentional else 'RETRY_ELIGIBILITY_ONLY'
    def followup_candidate(self,s):
        p=self.followup
        if p is None or not isinstance(s,dict): return None
        now=s.get('now'); at=p.get('at')
        if type(now) not in (int,float) or type(at) not in (int,float) or not math.isfinite(now) or not math.isfinite(at) or now<at or now-at>=.75 or s.get('target')!=p.get('target'):
            self.followup=None; return None
        if s.get('entry_match') is not True or s.get('spellID')!=p.get('spellID') or s.get('strategy_allowed') is not True:
            self.followup=None; return None
        if s.get('group') is True and (s.get('first_step_policy_valid') is not True or s.get('first_step_available') is not True):
            self.followup=None; return None
        if type(s.get('group')) is not bool: self.followup=None; return None
        return p['spellID']

def waiting_preempt_receipt(s):
    """只读检查抢发后续请求的回执等待窗口。"""
    if not isinstance(s,dict): return False
    if any(s.get(k) is not True for k in ('same_runtime','intent','settings_closed','running','same_generation','same_index','same_serial','same_target')): return False
    now,at=s.get('now'),s.get('at')
    return type(now) in (int,float) and type(at) in (int,float) and math.isfinite(now) and math.isfinite(at) and at<=now<at+.75

def adopted_cast_interleaving(s):
    """离线镜像 SkillGroups.AdoptCurrentCast 与排队/抢占交错；不请求输入。

    原版锚点：SkillGroups.lua:132-137 在 castQueue/preemption、目标代次、
    战斗门禁存在时拒绝沿用；:169-175 再次核验身份与关联；:181 沿用后不重复发键。
    """
    if not isinstance(s,dict): return None
    required=('intent','running','same_runtime','settings_closed','not_maintenance',
              'identity_valid','adopt_enabled','first_step_valid','preempt_cast_valid',
              'combat_allowed','association_valid')
    if any(s.get(k) is not True for k in required): return None
    if s.get('target_change_pending') is True or s.get('seen_observed_cast') is True: return None
    if s.get('queued_cast') is True or s.get('preemption') is True: return None
    guid=s.get('observed_guid')
    if not isinstance(guid,str) or not guid: return None
    spell=s.get('observed_spell'); first=s.get('first_step_spell')
    if type(spell) is not int or spell<=0 or spell!=first: return None
    if type(s.get('generation')) is not int or s.get('generation')!=s.get('observed_generation'): return None
    if s.get('target') is None or s.get('target')!=s.get('observed_target'): return None
    if s.get('target_serial')!=s.get('observed_target_serial'): return None
    return {'guid':guid,'spellID':spell,'generation':s['generation']}

def followup_preempt_target_boundary(s):
    """离线判断抢发 followup 是否跨目标变化仍成立；不输出输入请求。

    原版锚点：Dispatch.lua:185 followup_candidate 在 target 变化时清空 followup；
    :197 waiting_preempt_receipt 要求 same_target，:150 packet_valid 要求 generation/target/entry 一致。
    """
    if not isinstance(s,dict): return None
    followup=s.get('followup')
    if not isinstance(followup,dict): return None
    guid=followup.get('guid')
    if not isinstance(guid,str) or not guid: return None
    spell=followup.get('spellID')
    if type(spell) is not int or spell<=0: return None
    now,at=s.get('now'),followup.get('at')
    if (type(now) not in (int,float) or type(at) not in (int,float)
            or not math.isfinite(now) or not math.isfinite(at) or now<at or now-at>=.75): return None
    if s.get('target') is None or s.get('target')!=followup.get('target'): return 'TARGET_CHANGED'
    if s.get('generation')!=followup.get('generation'): return 'GENERATION_CHANGED'
    if s.get('entry')!=followup.get('entry') or s.get('binding')!=followup.get('binding'): return 'BINDING_CHANGED'
    if s.get('strategy_allowed') is not True: return 'STRATEGY_BLOCKED'
    return spell

def promote_queued_attempt(state,queue,origin_guid):
    """模拟当前精确成功后的队列接续；不输出输入。"""
    if not isinstance(state,dict) or not isinstance(queue,dict): return False
    if queue.get('source')=='apl' and (not isinstance(queue.get('step'),dict) or not isinstance(queue.get('snapshot'),dict) or not isinstance(queue.get('candidate'),dict) or type(state.get('revision')) is not int): return False
    serial=queue.get('receipt_serial'); next_index=queue.get('next_index')
    if type(serial) is not int or type(next_index) is not int: return False
    if queue.get('next_round') is not None and not promote_queued_round(state,queue,origin_guid): return False
    if origin_guid!=queue.get('origin_guid') or state.get('generation')!=queue.get('generation') or state.get('index')!=next_index or state.get('receipt_serial')!=serial+1 or state.get('completed') is not False:
        state['queue']=None; state['initiation']=None; return False
    if queue.get('source')=='apl':
        state['steps']=[dict(queue['step'])]; state['index']=1; state['apl_candidate']=queue['candidate']; state['apl_snapshot']=queue['snapshot']
        queue['snapshot'].update(generation=state['generation'],receiptSerial=state['receipt_serial'],revision=state['revision'])
    state['queue']=None
    guid=queue.get('guid'); associations=state.get('associations',{}); seen=state.get('seen',set())
    association=associations.get(guid) if isinstance(associations,dict) and guid else None
    if isinstance(association,dict) and isinstance(seen,(set,dict)) and association.get('failed') is not True and guid not in seen:
        state['initiation']={'generation':state['generation'],'index':state['index'],'spellID':queue.get('spellID'),'guid':guid,'dispatched':queue.get('published') is True}
        state['wait_receipt']=state['receipt_serial']; return True
    state['wait_receipt']=None; state['initiation']=None
    return False
