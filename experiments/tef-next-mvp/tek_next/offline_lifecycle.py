"""只用于离线差分的请求和精确回执模型；不连接观察器或输入。"""
from dataclasses import dataclass
import math
from offline_maintenance import OfflineMaintenance

def timing_phase(*,intent,queue,retry,channel,channel_tail,initiation,pending,state,reason):
    if not intent: return 'IDLE'
    if queue: return 'QUEUE_WINDOW'
    if retry: return 'RETRY_WAIT'
    if channel: return 'CHANNEL_TAIL_WINDOW' if channel_tail else 'CHANNELING'
    if initiation: return 'CASTING' if reason=='CONTINUOUS_CAST_PRESENT_OR_UNKNOWN' else 'WAIT_RECEIPT'
    if pending: return 'REQUESTED'
    return 'READY' if state=='running' else 'BLOCKED'

def retry_decision(*,initiation,retry,retry_class,intent,state,apl,pending):
    if initiation: return 'WAIT'
    if retry: return retry_class or 'RETRY'
    if not intent or state=='standby': return 'WAIT'
    if state=='blocked': return 'REEVALUATE' if apl else 'WAIT'
    if pending: return 'WAIT'
    return 'READY'

def timing_window(client,lead,*,mode=None,channel=False,compensate=False,cap=None,world_ms=None):
    """原版 TimingWindow 的纯计算部分；不会排队或请求输入。"""
    if type(client) not in (int,float) or not math.isfinite(client) or not 0<client<=1: return None
    if mode=='client' and not channel: lead=min(client,0.5)
    if type(lead) not in (int,float) or not math.isfinite(lead) or not 0<lead<=0.5: return None
    if type(cap) not in (int,float) or not math.isfinite(cap): cap=0.15
    world=world_ms if type(world_ms) in (int,float) and math.isfinite(world_ms) and 0<=world_ms<=10000 else None
    extra=min(0.15,max(0,cap),world/2000) if not channel and mode!='client' and compensate is True and world is not None else 0
    return min(client,0.5,lead+extra)

def combat_allowed(combat,*,same_engine,intent,manual,mode,hud_shot=False,gate_round=None,pull_window=False,maintenance_allowed=False):
    outside=same_engine is True and (hud_shot is True or (intent is True and ((gate_round=='opened' and pull_window is True) or (gate_round is None and manual is True and mode in ('manual','semi')))))
    return combat is True or (combat is False and (outside or maintenance_allowed is True))

def dispatch_fault_action(reason,engine_matches):
    if engine_matches is not True: return 'IGNORE'
    return 'SUSPEND_RETRY' if reason=='CONTINUOUS_FAILURE_STOP' else 'FATAL'

@dataclass(frozen=True)
class Identity:
    generation:int
    index:int
    request:int
    spell_id:int
    session:int=1

class OfflineRetry:
    """模拟已有重试资格判断；不调度任务、不发出输入。"""
    def __init__(self): self.wait=None; self.retry_class=None
    def defer(self,intent,identity,now,delay,apl=False):
        self.retry_class='REEVALUATE' if apl else 'RETRY'
        if intent is not True or type(delay) not in (int,float) or not math.isfinite(delay) or delay<=0:
            self.wait=None; return
        self.wait={'identity':identity,'started_at':now,'delay':delay}
    def ready(self,identity,now):
        w=self.wait
        if w is None: return True,None
        if w['identity']!=identity: self.wait=None; return True,None
        if type(now) not in (int,float) or not math.isfinite(now): return False,'CONTINUOUS_RETRY_CLOCK_UNKNOWN'
        if type(w['started_at']) not in (int,float) or not math.isfinite(w['started_at']) or now<w['started_at']: w['started_at']=now
        if now-w['started_at']<w['delay']: return False,'CONTINUOUS_RETRY_DELAY'
        self.wait=None; return True,None

class OfflineCooldowns:
    """只记录合成事件，镜像原版成功身份去重与有界冷却历史。"""
    def __init__(self): self.times={}; self.seen={}; self.saturated=False
    def record(self,spell_id,guid,now):
        if guid is not None:
            if guid in self.seen: return False
            if len(self.seen)>=4096:
                if spell_id in self.times: self.times[spell_id]=False
                self.saturated=True; return False
            self.seen[guid]=spell_id
        if spell_id in self.times or len(self.times)<128:
            self.times[spell_id]=now if type(now) in (int,float) and math.isfinite(now) else False
        else: self.saturated=True
        return True
    def ready(self,spell_id,seconds,now):
        if spell_id not in self.times: return None if self.saturated else True
        last=self.times[spell_id]
        if last is False or type(now) not in (int,float) or not math.isfinite(now) or now<last: return None
        return now-last>=seconds
    def observe(self,unit,spell_id,guid,uses_cooldown,now,*,retired=False,failed=False):
        if unit!='player' or type(spell_id) is not int or not 1<=spell_id<=2147483647 or uses_cooldown is not True: return
        if not isinstance(guid,str) or not 1<=len(guid.encode('utf-8'))<=128:
            self.record(spell_id,None,now)
            if spell_id in self.times: self.times[spell_id]=False
            return
        if retired is True or failed is True: return
        self.record(spell_id,guid,now)

class OfflinePolicy:
    """原版策略触发额度的离线模型，不与实时状态或输入连接。"""
    def __init__(self): self.records={}; self.epoch=1; self.last_combat=None; self.combat=None
    def context(self,combat):
        if self.last_combat is True and combat is False: self.epoch+=1
        if type(combat) is bool: self.last_combat=combat
        self.combat=combat if type(combat) is bool else None
    @staticmethod
    def key(entry,scope,source,class_token,scene,spell_id,trigger):
        # 原版按技能共享额度仍被 source/class/scene 隔离；条目额度使用稳定条目身份，
        # 同一行号在另一方案或来源中不得继承历史。
        return (('spell',source,class_token,scene,spell_id,trigger) if scope=='spell'
                else ('entry',source,class_token,scene,entry,trigger))
    def allowed(self,key,trigger,spell_id,live_combat=None,target=None,progress=None):
        if trigger=='continuous': return True
        if spell_id==6603: return None
        record=self.records.get(key)
        if record and record.get('blocked'): return None
        if record is None and len(self.records)>=256: return None
        if trigger=='edge': return not (record and record.get('consumed',False))
        if trigger=='combat':
            if self.combat is not True or live_combat is not True: return None
            if progress is not None and progress!=self.epoch: return None
            return self.epoch not in (record.get('epochs',set()) if record else set())
        if trigger=='target':
            if target is None or target is False or (progress is not None and progress!=target): return None
            targets=record.get('targets',set()) if record else set()
            if len(targets)>=256 and target not in targets: return None
            return target not in targets
        return None
    def succeeded(self,key,trigger,target=None):
        if trigger=='continuous': return
        record=self.records.get(key)
        if record is None:
            if len(self.records)>=256: return
            record={}; self.records[key]=record
        if trigger=='edge': record['consumed']=True
        elif trigger=='combat':
            if self.combat is not True: record['blocked']=True
            else: record['epochs']={self.epoch}
        elif trigger=='target':
            if target is None or target is False: record['blocked']=True; return
            targets=record.setdefault('targets',set())
            if target not in targets and len(targets)>=256: record['blocked']=True
            else: targets.add(target)
    def observe_edge(self,key,strategy_result,*,intent=True,settings_open=False,read_only=False,identity_valid=True):
        if intent is not True or settings_open is not False or read_only is not False or identity_valid is not True: return
        record=self.records.get(key)
        if record is None:
            if len(self.records)>=256: return
            record={}; self.records[key]=record
        if strategy_result is False: record.pop('consumed',None)

class OfflineUsage:
    """固定序列的离线目标／战斗额度；不采样客户端。"""
    def __init__(self): self.epoch=1; self.last_combat=None; self.combat_used=set(); self.targets={}; self.cached_target=None
    def target_identity(self,exists,guid,selection):
        if exists is not True or type(selection) is not int: return None
        if not isinstance(guid,str) or not 1<=len(guid.encode('utf-8'))<=128: guid=None
        cached=self.cached_target
        if cached and cached['selection']==selection and (cached['kind']=='selection' or not guid): return cached['key']
        key='GUID:'+guid if guid else 'SELECTION:'+str(selection)
        self.cached_target={'selection':selection,'key':key,'kind':'guid' if guid else 'selection'}
        return key
    def observe_combat(self,combat):
        if type(combat) is not bool: return False
        if self.last_combat is True and combat is False: self.epoch+=1; self.combat_used.clear()
        self.last_combat=combat; return True
    def eligible(self,policy,key,index,combat,*,target_exists=None,target_guid=None,selection=0,manual=True):
        if policy in (None,'always') or manual is not True: return True,None
        if policy not in ('target','combat') or not self.observe_combat(combat): return None,None
        context={'policy':policy,'epoch':self.epoch,'index':index,'key':key}
        if policy=='target':
            target=self.target_identity(target_exists,target_guid,selection)
            if not target: return None,None
            context['target']=target; used=self.targets.get(target)
            if used is None and len(self.targets)>=256: return None,None
        else: used=self.combat_used
        return (False if used and key in used else True),context
    @staticmethod
    def same_context(a,b):
        if a is None and b is None: return True
        if not isinstance(a,dict) or not isinstance(b,dict): return False
        return a.get('policy')==b.get('policy') and a.get('index')==b.get('index') and a.get('key')==b.get('key') and ((a.get('policy')=='target' and a.get('target')==b.get('target')) or (a.get('policy')=='combat' and a.get('epoch')==b.get('epoch')))
    def mark(self,context):
        if not isinstance(context,dict): return
        if context.get('policy')=='combat':
            if context.get('epoch')==self.epoch: self.combat_used.add(context['key'])
        elif context.get('policy')=='target':
            target=context.get('target')
            if target not in self.targets and len(self.targets)>=256: return
            self.targets.setdefault(target,set()).add(context['key'])

class OfflineLifecycle:
    def __init__(self):
        self.intent=False; self.session=1; self.generation=1; self.index=1; self.request=0; self.receipt_serial=0; self.attack_streak=0
        self.pending=None; self.started=False; self.blocked=None; self.world_seen=False; self.manual_intent=False; self.target_pending=False
        self.steps=None; self.step_casts=0; self.completed=False; self.loop=False; self.group=None; self.group_blocked=None; self.priority=False; self.policy_successes=0; self.group_consumed=False
        self.group_consumed_serial=None; self.group_consumed_target=None
        self.maintenance=OfflineMaintenance(); self.maintenance_active=False; self.maintenance_base=None; self.maintenance_behavior=None; self.maintenance_index=None; self.emergency_exit_group=False
        self.queued=None
        self.cast_guid=None; self.seen_guids=set(); self.identity_saturated=False; self.cooldowns=OfflineCooldowns(); self.policy=OfflinePolicy(); self.usage=OfflineUsage(); self.pending_policy=None; self.pending_usage=None; self.usage_progress=None; self.successes=set(); self.success_saturated=False; self.target_identity=None; self.live_combat=None

    def update_combat(self,value):
        self.live_combat=value if type(value) is bool else None
        self.policy.context(self.live_combat)

    def observe_group_context(self,serial,identity,*,maintenance=False,settings_open=False,phase=None):
        """模拟技能组心跳的目标上下文更新，不连接游戏或调度器。"""
        if maintenance or settings_open or (phase=='progress' and self.group is None) or (phase=='admit' and self.group is not None): return
        serial=serial if type(serial) is int else 0
        if self.group_consumed_serial!=serial:
            self.group_consumed=False; self.group_consumed_serial=serial
        if isinstance(identity,str) and 1<=len(identity.encode('utf-8'))<=128 and identity!=self.group_consumed_target:
            self.group_consumed=False; self.group_consumed_target=identity

    def strategy_succeeded(self,spell_id):
        if spell_id in self.successes: return True
        return None if self.success_saturated else False

    def strategy_state(self,spell_ids,cooldown_checks,now):
        """按需提供成功和冷却状态，避免把未采样的键误当作未知历史。"""
        successes={sid:self.strategy_succeeded(sid) for sid in spell_ids if type(sid) is int and 1<=sid<=2147483647}
        cooldowns={}
        for item in cooldown_checks:
            if not isinstance(item,tuple) or len(item)!=2: continue
            sid,seconds=item
            if type(sid) is int and 1<=sid<=2147483647 and type(seconds) in (int,float) and math.isfinite(seconds) and seconds>0:
                cooldowns[(sid,seconds)]=self.cooldowns.ready(sid,seconds,now)
        return {'succeeded':successes,'internal_cooldown_ready':cooldowns}

    def _mark_success(self,spell_id,guid,now):
        self.cooldowns.record(spell_id,guid,now)
        if spell_id in self.successes: return
        if len(self.successes)>=128: self.success_saturated=True
        else: self.successes.add(spell_id)

    def observe_spell_success(self,unit,spell_id,guid,uses_cooldown,now,*,retired=False,failed=False):
        """记录人工或外部公开成功的内置 CD 时间，不将它计作已接受的策略成功。"""
        self.cooldowns.observe(unit,spell_id,guid,uses_cooldown,now,retired=retired,failed=failed)

    def _retire_pending(self):
        if self.cast_guid is not None: self._retire_guid(self.cast_guid)
        self.pending=None; self.started=False; self.cast_guid=None; self.pending_policy=None; self.pending_usage=None

    def _retire_guid(self,guid):
        if guid in self.seen_guids: return
        if len(self.seen_guids)>=4096: self.identity_saturated=True; return
        self.seen_guids.add(guid)

    def drop_queue(self):
        if self.queued and self.queued.get('guid'): self._retire_guid(self.queued['guid'])
        self.queued=None

    def set_priority(self,value):
        if type(value) is not bool or self.pending is not None or self.group is not None: return False
        self.priority=value; return True

    def set_sequence(self,steps,loop=False):
        if self.pending is not None or not isinstance(steps,list) or not 1<=len(steps)<=16 or type(loop) is not bool: return False
        if any(not isinstance(s,dict) or type(s.get('spellID')) is not int or not 1<=s['spellID']<=2147483647 or type(s.get('repeatCount',1)) is not int or not 1<=s.get('repeatCount',1)<=99 or s.get('usagePolicy','always') not in ('always','target','combat') for s in steps): return False
        self.steps=tuple((s['spellID'],1 if s['spellID']==6603 else s.get('repeatCount',1),s.get('usagePolicy','always')) for s in steps)
        self.index=1; self.step_casts=0; self.completed=False; self.loop=loop
        return True

    def replace_recommendation(self,steps):
        if self.pending is not None or self.queued is not None: return False
        previous_loop=self.loop
        valid=self.set_sequence(steps,previous_loop)
        self.generation+=1
        if not valid: self.steps=None; self.index=1; self.completed=False; self.step_casts=0
        return True

    def start(self,manual=True):
        if self.identity_saturated: self.intent=False; return False
        fresh_start=not self.intent or self.completed
        if fresh_start:
            self.maintenance.done.clear()
            # 与原版 Engine:Start/ClearUsage 一致：额度及精确 succeeded 清空，独立内置 CD 历史保留。
            self.policy=OfflinePolicy(); self.usage=OfflineUsage(); self.usage_progress=None
            self.successes.clear(); self.success_saturated=False
            if self.steps:
                self.index=1; self.step_casts=0; self.completed=False
        if fresh_start or self.blocked is not None: self.generation+=1
        if self.completed: self.completed=False; self.index=1; self.step_casts=0
        self.intent=True; self.blocked=None; self.manual_intent=manual is True; return True

    def suspend(self,reason):
        if not isinstance(reason,str) or not reason: raise ValueError('阻断原因未知')
        self._retire_pending(); self.drop_queue()
        if self.intent and self.blocked is None: self.generation+=1
        self.blocked=reason

    def stop(self,*,restore_group=False):
        if self.maintenance_active: self.restore_maintenance()
        if restore_group and self.group is not None: self._restore_group_unfinished()
        self.intent=False; self.blocked=None; self.manual_intent=False
        self._retire_pending(); self.drop_queue(); self.target_pending=False; self.group_consumed=False
        self.generation+=1

    def edit(self):
        self.stop(restore_group=True)
        self.index=1; self.step_casts=0; self.completed=False; self.group=None; self.group_blocked=None; self.policy=OfflinePolicy(); self.usage=OfflineUsage(); self.usage_progress=None; self.successes.clear(); self.success_saturated=False

    def world(self,auto_start=False,gate_key=''):
        first=not self.world_seen; self.world_seen=True
        self.stop(restore_group=True); self.policy=OfflinePolicy(); self.usage=OfflineUsage(); self.usage_progress=None; self.successes.clear(); self.success_saturated=False; self.target_identity=None; self.live_combat=None
        if first and auto_start is True and gate_key=='': self.start(manual=False)

    def reload(self):
        self._retire_pending(); self.drop_queue()
        if self.maintenance_active: self.restore_maintenance()
        if self.group is not None: self.steps=self.group['steps']; self.loop=self.group['loop']
        self.intent=False; self.session+=1; self.generation=1; self.index=1; self.request=0; self.receipt_serial=0; self.attack_streak=0
        self.step_casts=0; self.completed=False; self.blocked=None; self.group=None; self.group_blocked=None; self.world_seen=False; self.manual_intent=False; self.target_pending=False
        self.group_consumed=False; self.group_consumed_serial=None; self.group_consumed_target=None
        self.seen_guids.clear(); self.identity_saturated=False; self.cooldowns=OfflineCooldowns(); self.policy=OfflinePolicy(); self.usage=OfflineUsage(); self.maintenance=OfflineMaintenance(); self.usage_progress=None; self.successes.clear(); self.success_saturated=False; self.target_identity=None; self.live_combat=None

    def target_changed(self,initiation,cast_idle,target_identity=None):
        self.target_identity=target_identity
        if initiation is True or cast_idle is not True:
            if self.queued is not None and not self.queued.get('guid'): self.drop_queue()
            self.target_pending=True; self.blocked='TARGET_WAIT_CURRENT_RECEIPT'
        else:
            self.target_pending=False; self.suspend('RUNTIME_TARGET_CHANGED')

    def target_reconciled(self):
        if self.pending is not None: return False
        self.target_pending=False; self.blocked=None; return True

    def prepare_usage(self,allowed,context,alternatives=None):
        if allowed is None: return None,'SEQUENCE_USAGE_CONTEXT_UNKNOWN'
        if type(allowed) is not bool: return None,'SEQUENCE_USAGE_CONTEXT_UNKNOWN'
        changed=(self.usage_progress is not None and not self.usage.same_context(self.usage_progress,context)) or (self.pending_usage is not None and not self.usage.same_context(self.pending_usage,context))
        if changed:
            self._retire_pending(); self.generation+=1; self.step_casts=0; self.usage_progress=None
            return None,'SEQUENCE_USAGE_SCOPE_CHANGED'
        if allowed: return True,None
        if self.pending is not None: return None,'SEQUENCE_USAGE_WAIT_RECEIPT'
        if self.steps is None or not isinstance(alternatives,dict): return None,'SEQUENCE_USAGE_CONTEXT_UNKNOWN'
        following=self.index
        for _ in range(len(self.steps)):
            following+=1
            if following>len(self.steps):
                if not self.loop: following=None; break
                following=1
            eligible=alternatives.get(following)
            if type(eligible) is not bool: return None,'SEQUENCE_USAGE_CONTEXT_UNKNOWN'
            if eligible: break
            if following==self.index: return None,'SEQUENCE_USAGE_EXHAUSTED'
        self.generation+=1; self.step_casts=0; self.usage_progress=None
        if following is None: self.completed=True
        else: self.index=following
        return None,'SEQUENCE_USAGE_SKIPPED'

    def confirm_attack(self,generation,index,serial,enabled,*,usage_allowed=None,usage_context=None):
        if enabled is not True or not self.intent or self.blocked is not None or self.completed or self.steps is None or self.steps[self.index-1][0]!=6603 or self.pending is not None: return False
        if (generation,index,serial)!=(self.generation,self.index,self.receipt_serial) or self.attack_streak>=len(self.steps): return False
        requires_usage=(not self.priority or self.group is not None) and self.steps[self.index-1][2]!='always'
        if requires_usage and (usage_allowed is not True or not isinstance(usage_context,dict) or usage_context.get('index')!=self.index or usage_context.get('policy')!=self.steps[self.index-1][2]): return False
        if not requires_usage and usage_context is not None: return False
        self.usage.mark(usage_context)
        self.generation+=1; self.receipt_serial+=1; self.attack_streak+=1; self.step_casts=1
        self._advance_after_step()
        return True

    def begin_group(self,steps,rounds,source='manual',policy=None,*,maintain=False,exit_mode='next'):
        if self.maintenance_active or self.group is not None or self.steps is None or self.pending is not None or not self.intent or self.blocked is not None or self.completed: return False
        if source not in ('manual','apl') or type(maintain) is not bool or exit_mode not in ('next','stop') or not isinstance(steps,list) or not 1<=len(steps)<=36 or type(rounds) is not int or not 1<=rounds<=99: return False
        if any(not isinstance(s,dict) or 'group' in s or ('enabled' in s and type(s['enabled']) is not bool) for s in steps): return False
        active=[s for s in steps if s.get('enabled',True) is not False]
        if not active: return False
        if any(type(s.get('spellID')) is not int or not 1<=s['spellID']<=2147483647 or type(s.get('repeatCount',1)) is not int or not 1<=s.get('repeatCount',1)<=99 or s.get('usagePolicy','always') not in ('always','target','combat') for s in active): return False
        if policy is not None and (not isinstance(policy,dict) or policy.get('trigger') not in ('edge','target','combat') or 'key' not in policy): return False
        if policy is not None:
            trigger=policy['trigger']; target=policy.get('target')
            try: allowed=self.policy.allowed(policy['key'],trigger,self.steps[self.index-1][0],live_combat=self.live_combat,target=target)
            except TypeError: return False
            if allowed is not True: return False
            if trigger=='target': self.target_identity=target
            stamp=target if trigger=='target' else self.policy.epoch if trigger=='combat' else 'stable'
        else: stamp=None
        self.group={'steps':self.steps,'index':self.index,'step_casts':self.step_casts,'loop':self.loop,'usage_progress':self.usage_progress,'round':1,'rounds':rounds,'source':source,'policy':dict(policy) if policy is not None else None,'policy_stamp':stamp,'successful':False,'maintain':maintain,'exit':exit_mode}
        self.steps=tuple((s['spellID'],1 if s['spellID']==6603 else s.get('repeatCount',1),s.get('usagePolicy','always')) for s in active); self.index=1; self.step_casts=0; self.loop=False; self.generation+=1
        return True

    def _finish_group(self,reason='GROUP_FINISHED'):
        group=self.group
        self.steps,self.index,self.step_casts,self.loop=group['steps'],group['index'],group['step_casts'],group['loop']
        self.usage_progress=group['usage_progress']
        self.group=None; self.group_blocked=None; self.completed=False; self.generation+=1
        if reason=='GROUP_FINISHED' and group['successful'] and group['policy'] is not None:
            policy=group['policy']; trigger=policy['trigger']
            stamp=self.target_identity if trigger=='target' else self.policy.epoch if trigger=='combat' and self.policy.combat is True and self.live_combat is True else 'stable' if trigger=='edge' else None
            if stamp is not None and stamp==group['policy_stamp']: self.policy.succeeded(policy['key'],trigger,target=stamp if trigger=='target' else None)
        if group['source']=='apl': self.group_consumed=True; return
        self.step_casts=0; self.usage_progress=None
        if self.index<len(self.steps): self.index+=1
        elif self.loop: self.index=1
        else: self.completed=True

    def _restore_group_unfinished(self):
        group=self.group
        self._retire_pending(); self.steps=group['steps']; self.index=group['index']; self.step_casts=group['step_casts']; self.loop=group['loop']; self.usage_progress=group['usage_progress']
        self.group=None; self.group_blocked=None; self.completed=False; self.generation+=1

    def progress_group(self,*,target_valid=None,keep_allowed=None):
        if self.maintenance_active or self.group is None or self.pending is not None or self.queued is not None: return False
        if target_valid is False:
            self._finish_group('GROUP_TARGET_CHANGED'); return True
        if target_valid is not True: return False
        if self.group['maintain']:
            self.group_blocked='GROUP_KEEP_UNKNOWN' if type(keep_allowed) is not bool else None
        if self.group['maintain'] and type(keep_allowed) is not bool: return False
        if self.group['maintain'] and keep_allowed is False:
            exit_mode=self.group['exit']
            self._finish_group('GROUP_KEEP_ENDED')
            if exit_mode=='stop': self.stop()
            return True
        if not self.completed: return False
        if self.group['round']<self.group['rounds']:
            self.group['round']+=1; self.index=1; self.step_casts=0; self.completed=False; self.generation+=1
        else: self._finish_group()
        return True

    def _advance_after_step(self):
        if self.index<len(self.steps): self.index+=1; self.step_casts=0
        elif self.group: self.completed=True
        elif self.loop: self.index=1; self.step_casts=0
        else: self.completed=True

    def save_plan(self):
        if self.maintenance_active: self.restore_maintenance()
        if self.group is not None: self._restore_group_unfinished()
        self._retire_pending(); self.drop_queue(); self.blocked=None; self.generation+=1

    def begin_maintenance(self,spell_id,behavior=None):
        if self.maintenance_active or self.pending is not None or type(spell_id) is not int or not 1<=spell_id<=2147483647: return False
        self.maintenance_base={'steps':self.steps,'index':self.index,'step_casts':self.step_casts,'completed':self.completed,'usage_progress':self.usage_progress,'priority':self.priority}
        self.maintenance_active=True; self.maintenance_behavior=dict(behavior) if isinstance(behavior,dict) else None
        self.steps=((spell_id,1,'always'),); self.index=1; self.step_casts=0; self.completed=False; self.priority=True; self.generation+=1
        return True

    def refresh_maintenance(self,rows,results,buff_eligible,*,enabled,combat,manual,locked=False):
        if locked is False and self.pending is None and self.queued is None and self.maintenance_active and self.emergency_exit_group: self.restore_maintenance()
        candidate,trace=self.maintenance.select(rows,results,buff_eligible,enabled=enabled,combat=combat,manual=manual,locked=locked)
        if locked is not False or self.pending is not None or self.queued is not None: return candidate,trace
        if candidate is None:
            if self.maintenance_active: self.restore_maintenance()
            return None,trace
        index=candidate['index']; sid=candidate['spellID']; behavior=rows[index].get('behavior')
        if not self.maintenance_active:
            if not self.begin_maintenance(sid,behavior): return None,trace
            self.maintenance_index=index
        elif self.steps is None or self.steps[self.index-1][0]!=sid or self.maintenance_index!=index:
            self.steps=((sid,1,'always'),); self.index=1; self.step_casts=0; self.completed=False; self.maintenance_behavior=dict(behavior) if isinstance(behavior,dict) else None; self.maintenance_index=index; self.generation+=1
        return candidate,trace

    def restore_maintenance(self):
        if not self.maintenance_active or self.maintenance_base is None: return False
        self._retire_pending(); base=self.maintenance_base
        self.steps=base['steps']; self.index=base['index']; self.step_casts=base['step_casts']; self.completed=base['completed']; self.usage_progress=base['usage_progress']; self.priority=base['priority']
        self.maintenance_active=False; self.maintenance_base=None; self.maintenance_behavior=None; self.maintenance_index=None; self.generation+=1
        if self.emergency_exit_group:
            self.emergency_exit_group=False
            if self.group is not None: self._finish_group('GROUP_EMERGENCY_EXIT')
        return True

    def offer(self,spell_id,policy=None,usage_context=None,usage_allowed=None):
        if not self.intent or self.identity_saturated or self.blocked is not None or self.pending is not None or self.queued is not None or self.completed or type(spell_id) is not int or spell_id<=0: return None
        if self.steps is not None and self.steps[self.index-1][0]!=spell_id: return None
        requires_usage=self.steps is not None and not self.maintenance_active and (not self.priority or self.group is not None) and self.steps[self.index-1][2]!='always'
        if requires_usage:
            if usage_allowed is not True or not isinstance(usage_context,dict) or usage_context.get('policy')!=self.steps[self.index-1][2] or usage_context.get('index')!=self.index: return None
            if self.usage_progress is not None and not self.usage.same_context(self.usage_progress,usage_context): return None
        elif usage_context is not None: return None
        if policy is not None:
            if not isinstance(policy,dict) or 'key' not in policy or policy.get('trigger') not in ('continuous','edge','target','combat'): return None
            try: allowed=self.policy.allowed(policy['key'],policy['trigger'],spell_id,live_combat=policy.get('live_combat'),target=policy.get('target'),progress=policy.get('progress'))
            except TypeError: return None
            if allowed is not True: return None
        self.request+=1
        self.pending=Identity(self.generation,self.index,self.request,spell_id,self.session); self.started=False; self.pending_policy=dict(policy) if policy is not None else None; self.pending_usage=dict(usage_context) if usage_context is not None else None
        return self.pending

    def reserve_queue(self,identity,next_index,spell_id,*,window_open,usage_context=None,usage_allowed=None):
        if window_open is not True or not self.intent or self.blocked is not None or self.queued is not None or self.pending is None or identity!=self.pending or not self.started or self.steps is None: return False
        if self.maintenance_active or (self.priority and self.group is None) or identity.spell_id in (5019,6603,75) or spell_id in (5019,6603,75): return False
        if type(next_index) is not int or not 1<=next_index<=len(self.steps) or type(spell_id) is not int or self.steps[next_index-1][0]!=spell_id: return False
        expected=self.index if self.step_casts+1<self.steps[self.index-1][1] else self.index+1
        if self.group is not None and expected>len(self.steps) and self.group['round']<self.group['rounds']: expected=1
        if next_index!=expected: return False
        usage_policy=self.steps[next_index-1][2]
        if usage_policy!='always':
            if usage_allowed is not True or not isinstance(usage_context,dict) or usage_context.get('policy')!=usage_policy or usage_context.get('index')!=next_index: return False
        elif usage_context is not None: return False
        self.request+=1
        self.queued={'origin':identity,'origin_guid':self.cast_guid,'generation':self.generation,'index':self.index,'serial':self.receipt_serial,'next_index':next_index,'spellID':spell_id,'request':self.request,'guid':None,'usage_context':dict(usage_context) if isinstance(usage_context,dict) else None,'next_round':self.group['round']+1 if self.group is not None and self.index==len(self.steps) and next_index==1 else None}
        return True

    def queued_start(self,spell_id,guid):
        q=self.queued
        if q is None or q['generation']!=self.generation or q['index']!=self.index or q['serial']!=self.receipt_serial or q['spellID']!=spell_id: return False
        if not isinstance(guid,str) or not 1<=len(guid.encode('utf-8'))<=128 or guid==q['origin_guid'] or guid in self.seen_guids: return False
        if len(self.seen_guids)>=4096: self.identity_saturated=True; return False
        if q['guid'] is not None: return q['guid']==guid
        q['guid']=guid; return True

    def queued_early_result(self,spell_id,guid):
        q=self.queued
        if q is None or q.get('guid')!=guid or q.get('spellID')!=spell_id: return False
        self.drop_queue(); return True

    def promote_queue(self,origin,guid,*,usage_context=None):
        q=self.queued
        if self.target_pending or self.blocked is not None:
            if q is not None: self.drop_queue()
            return False
        if q is None or q['origin']!=origin or q['origin_guid']!=guid or q['generation']!=self.generation or self.receipt_serial!=q['serial']+1 or self.pending is not None: return False
        if q['next_round'] is not None:
            if self.group is None or not self.completed or q['next_round']!=self.group['round']+1 or q['next_round']>self.group['rounds']: self.drop_queue(); return False
            self.group['round']=q['next_round']; self.completed=False; self.index=1; self.step_casts=0; self.usage_progress=None
        if self.completed or self.index!=q['next_index'] or not self.usage.same_context(q['usage_context'],usage_context): self.drop_queue(); return False
        next_guid=q['guid']; self.queued=None
        if not next_guid or next_guid in self.seen_guids: return False
        self.pending=Identity(self.generation,self.index,q['request'],q['spellID'],self.session); self.pending_usage=q['usage_context']; self.cast_guid=next_guid; self.started=True
        return True

    def sent(self,identity,guid):
        if self.pending is None or identity!=self.pending: return False
        if not isinstance(guid,str) or not 1<=len(guid.encode('utf-8'))<=128 or guid in self.seen_guids: return False
        if len(self.seen_guids)>=4096: self.identity_saturated=True; return False
        if self.started: return self.cast_guid==guid
        self.started=True; self.cast_guid=guid; return True

    def receipt(self,identity,success,guid,now=None,usage_context=None):
        if self.pending is None or type(success) is not bool or identity!=self.pending or not self.started or guid!=self.cast_guid: return False
        if identity.spell_id==6603: return False
        if not self.usage.same_context(self.pending_usage,usage_context): return False
        if len(self.seen_guids)>=4096: self.identity_saturated=True; return False
        if success:
            self._mark_success(identity.spell_id,guid,now)
            if self.group is not None and not self.maintenance_active: self.group['successful']=True
            if self.maintenance_active:
                self.maintenance.succeeded(identity.spell_id,exact=True)
                if self.maintenance_behavior and self.maintenance_behavior.get('emergency') is True and self.maintenance_behavior.get('after')=='exit': self.emergency_exit_group=True
            if self.pending_policy is not None:
                self.policy.succeeded(self.pending_policy['key'],self.pending_policy['trigger'],target=self.pending_policy.get('target'))
        accepted_usage=self.pending_usage; self._retire_pending()
        if not success: self.drop_queue()
        if success:
            self.receipt_serial+=1; self.attack_streak=0
            if self.maintenance_active or (self.priority and self.group is None): self.policy_successes+=1; self.step_casts=0
            elif self.steps is None: self.index+=1
            else:
                self.usage_progress=accepted_usage
                self.step_casts+=1
                if self.step_casts>=self.steps[self.index-1][1]:
                    self.usage.mark(accepted_usage); self.usage_progress=None
                    self._advance_after_step()
        return True
