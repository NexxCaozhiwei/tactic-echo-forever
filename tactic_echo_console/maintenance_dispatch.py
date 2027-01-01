"""增益维护的单次受保护尝试单元；持续手动循环由 Qt 工作台逐次复用。"""
from qualification_policy import passive_qualification_passes
from dataclasses import dataclass
import copy
import math
from maintenance_preview import evaluate_row, cdm_state
from strategy_preview import (action_key_conflicts, action_public_state,
                              public_state as format10_public_state, select_direct_action,
                              select_direct_spell_action, with_item_state,
                              runtime_dispatch_context)
from plan_model import sequence
from binding_codes import binding_from_token
from tek_io.input_planner import plan_binding
from condition_capabilities import CLASS_IDS, MAINTENANCE_SUPPORTED_CLASSES
from dispatch_outcome import INPUT_NOT_CALLED, INPUT_CALLING, classify_dispatch_result
from qualification_policy import unknown_qualification_passes, target_mode_decision, cooldown_qualification_passes
from skill_eligibility import unit_range_eligibility

ALLOWED_FIELDS={'spellID','enabled','activity','behavior','distanceOp','cdmState','moving','cdmKind','experimentalEnemies','strategies','targetMode','name','matchIDs','kind'}
ACTION_KINDS=('spell','macro','item')
ALLOWED_BEHAVIOR={'emergency','after','trigger','preemptChannel','preempt','scope','outsideCombat'}
def arcane_only_config(config):
    if not isinstance(config,dict): raise ValueError('法师增益配置未知')
    rows=sequence(config.get('rows'),16)
    matches=[row for row in rows.values() if isinstance(row,dict) and row.get('spellID')==10157 and row.get('enabled',True) is True]
    if len(matches)!=1: raise ValueError('奥术智慧专项需要且只允许一条已启用的 10157 配置')
    return {'enabled':config.get('enabled'),'rows':{1:copy.deepcopy(matches[0])}}

def configured_maintenance(config):
    """复制已保存的完整增益列表；条目顺序就是候选优先级。"""
    if not isinstance(config,dict) or config.get('enabled') is not True: raise ValueError('增益维护配置未明确启用')
    rows=sequence(config.get('rows'),16)
    if not any(isinstance(row,dict) and row.get('enabled',True) is True for row in rows.values()):
        raise ValueError('增益维护列表没有启用条目')
    return {'enabled':True,'rows':copy.deepcopy(rows)}
def diagnostic_category(reason):
    if '过期' in reason: return '观察过期或身份未知'
    if '目录' in reason or '按键冲突' in reason or '动作身份不唯一' in reason: return '目录异常'
    if '没有符合策略' in reason: return '条件不满足'
    if '未知' in reason or '未完整' in reason or '无效' in reason: return '状态未知'
    return '条件或资格阻断'

def public_cast_identity(fields):
    """从第十版 AP 生命周期页读取精确读条身份；只供尾部派发复核。"""
    if not isinstance(fields,dict): return None
    life=fields.get('生命周期观察')
    if not isinstance(life,dict) or life.get('质量')!='PUBLIC': return None
    cast=life.get('当前施法')
    if not isinstance(cast,dict) or cast.get('quality')!='PUBLIC': return None
    if cast.get('kind') not in ('cast','channel'): return None
    spell=cast.get('spellID'); start=cast.get('startMS'); end=cast.get('endMS')
    if type(spell) is not int or spell<=0 or type(start) is not int or type(end) is not int or end<=start: return None
    return (cast['kind'],spell,start,end)
@dataclass(frozen=True)
class Decision:
    spell_id:int
    token:int
    binding:str
    session:int
    tick:int
    observed_at:float
    control_revision:int
    row_index:int
    source:str='maintenance'
    event_baseline:int|None=None
    cast_identity:tuple|None=None
    action_kind:str='spell'

def diagnostic_snapshot(fields, decision, now, rows=None):
    """只导出有限的公开元数据；不改变任何派发判断。"""
    if not isinstance(fields,dict): return {'frame':'未知'}
    frame=fields.get('采集帧身份'); frame=frame if isinstance(frame,dict) else {}
    meta=fields.get('配置观察诊断'); meta=meta if isinstance(meta,dict) else {}
    stamp=frame.get('observed_at')
    def age(value):
        if type(value) not in (int,float) or not math.isfinite(value) or type(now) not in (int,float) or not math.isfinite(now) or now<value: return None
        return round((now-value)*1000,1)
    sid=decision.spell_id if isinstance(decision,Decision) else None
    observation_ids={sid}; observation_cdm=set()
    if isinstance(rows,dict):
        for row in rows.values():
            if not isinstance(row,dict) or row.get('spellID')!=sid: continue
            strategies=row.get('strategies') or {}
            if not isinstance(strategies,dict): continue
            for strategy in strategies.values():
                conditions=strategy.get('conditions') if isinstance(strategy,dict) else None
                if isinstance(conditions,dict):
                    for condition in conditions.values():
                        if isinstance(condition,dict) and condition.get('kind') in ('cdmBuff','cdmCooldown'):
                            observed_id=condition.get('spellID')
                            if type(observed_id) is int: observation_ids.add(observed_id)
                            cooldown_id=condition.get('cooldownID'); category=condition.get('cdmCategory')
                            if type(cooldown_id) is int and type(category) is int: observation_cdm.add((category,cooldown_id))
    known=fields.get('当前精确技能资格'); known=known if isinstance(known,dict) else {}
    actions=fields.get('动作目录'); actions=actions if isinstance(actions,list) else []
    action_kind=getattr(decision,'action_kind','spell') if isinstance(decision,Decision) else 'spell'
    matching_kinds=('item',) if action_kind=='item' else ('spell','macro')
    matching=[a for a in actions if isinstance(a,dict) and a.get('id')==sid and a.get('kind') in matching_kinds]
    token=decision.token if isinstance(decision,Decision) else None
    records=fields.get('配置观察'); records=records if isinstance(records,(list,tuple)) else ()
    relevant=[]
    for item in records:
        if not isinstance(item,dict) or item.get('kind')!='cdm': continue
        if item.get('spellID') not in observation_ids and (item.get('flags'),item.get('cooldownID')) not in observation_cdm: continue
        relevant.append({key:item.get(key) for key in ('index','revision','flags','spellID','cooldownID','enabled','value','quality')})
        relevant[-1]['age_ms']=age(item.get('observed_at'))
        if len(relevant)>=8: break
    return {'session':frame.get('session'),'tick':frame.get('tick'),'frame_age_ms':age(stamp),
            'revision':meta.get('revision'),'total':meta.get('total'),'observed_count':len(records),
            'configuration_quality':fields.get('配置观察质量'),
            'player':{name:fields.get(name) for name in ('职业','玩家存活','战斗','施法','目标存在','目标敌对')},
            'dispatch_control':fields.get('游戏派发控制'),
            'row_index':getattr(decision,'row_index',None),'spellID':sid,'action_kind':action_kind,'known_ready':known.get(sid),'direct_matches':len(matching),
            'matching_tokens':[a.get('key') for a in matching[:8]],
            'token_uses':sum(1 for a in actions if isinstance(a,dict) and a.get('key')==token) if token is not None else None,
            'cdm':relevant}

def decision_difference(expected,actual):
    if actual is None: return None
    if expected.control_revision!=actual.control_revision: return '游戏端运行控制设置已更改'
    if expected.session!=actual.session: return 'AP 会话已更改'
    if expected.row_index!=actual.row_index: return '策略条目身份已更改'
    if expected.spell_id!=actual.spell_id: return '候选技能身份已更改'
    if expected.action_kind!=actual.action_kind: return '候选动作类型已更改'
    if expected.token!=actual.token or expected.binding!=actual.binding: return '技能按键身份已更改'
    if expected.cast_identity!=actual.cast_identity: return '当前读条身份已变化'
    if expected.event_baseline is not None and expected.event_baseline!=actual.event_baseline: return '施法事件序号在派发前已变化'
    return None


def outside_combat_priority_rows(rows, fields, pull_allowed):
    """APL 脱战行级过滤的单一事实源：返回 (有效行, 原索引映射, 是否收窄)。

    仅公开战斗==0、非 HUD 15 秒拉怪窗口且方案含启用「脱战可用」条目时收窄，
    与 SingleAttempt.choose 和 HudRecommendation.refresh 共享，避免推荐与派发分叉。
    """
    if not isinstance(fields, dict) or fields.get('战斗') != 0 or pull_allowed:
        return rows, {}, False
    picked = [(i, row) for i, row in (rows or {}).items()
              if isinstance(row, dict) and row.get('enabled', True) is not False
              and SingleAttempt._row_outside_combat(row)]
    if not picked:
        return rows, {}, False
    return ({n: row for n, (_, row) in enumerate(picked, 1)},
            {n: i for n, (i, _) in enumerate(picked, 1)}, True)


class SingleAttempt:
    """保存当前候选；精确成功才推进，未确认结果可重试当前候选。"""
    def __init__(self):
        self.rows=None; self.phase='STOPPED'; self.reason='未启用'; self.attempted=False; self.attempted_spell_id=None; self.attempted_action_kind=None; self.attempted_row_index=None; self.external_call_started=False; self.input_outcome=INPUT_NOT_CALLED; self.input_reason=None; self.input_outcome_persisted=None; self.persistence_failure=False; self.diagnostic=None; self.source='maintenance'; self.class_token=None; self.sequence_index=None; self.sequence_context_rows=[]; self.sequence_target_generation=None; self.sequence_event_sequence=None
    def arm(self,config,class_token):
        if self.attempted: self.reason='本次进程已有在途尝试，缺少精确回执'; return False
        token=class_token.split(':')[0] if isinstance(class_token,str) else None
        if token not in CLASS_IDS or not isinstance(config,dict) or config.get('enabled') is not True:
            self.reason='增益维护职业身份未知或配置须明确启用'; return False
        try: rows=sequence(config.get('rows'),16)
        except ValueError: self.reason='增益列表无效'; return False
        self.rows=copy.deepcopy(rows); self.source='maintenance'; self.class_token=token; self.phase='ARMED'; self.reason='等待有效观察'; return True
    def arm_priority(self,rows,class_token):
        if self.attempted: self.reason='本次进程已有在途尝试，缺少精确回执'; return False
        token=class_token.split(':')[0] if isinstance(class_token,str) else None
        if token not in CLASS_IDS: self.reason='优先级方案职业未知'; return False
        try: rows=sequence(rows,16)
        except ValueError: self.reason='优先级方案列表无效'; return False
        self.rows=copy.deepcopy(rows); self.source='priority'; self.class_token=token; self.phase='ARMED'; self.reason='等待有效观察'; return True
    def arm_sequence(self,rows,class_token,index,context_rows=(),target_generation=None,event_sequence=None):
        if self.attempted: self.reason='本次进程已有在途尝试，缺少精确回执'; return False
        token=class_token.split(':')[0] if isinstance(class_token,str) else None
        if token not in CLASS_IDS: self.reason='列表循环方案职业未知'; return False
        try: rows=sequence(rows,36)
        except ValueError: self.reason='列表循环方案无效'; return False
        if type(index) is not int or index not in rows: self.reason='当前列表步骤身份无效'; return False
        if not isinstance(context_rows,(list,tuple)) or len(context_rows)>1 or any(not isinstance(row,dict) for row in context_rows):
            self.reason='列表循环上下文策略无效'; return False
        if target_generation is not None and (type(target_generation) is not int or not 0<=target_generation<=0xffffffff):
            self.reason='技能组目标代次无效'; return False
        if event_sequence is not None and (type(event_sequence) is not int or not 0<=event_sequence<=0xffffffff):
            self.reason='技能组施法事件代次无效'; return False
        self.rows=copy.deepcopy(rows); self.sequence_context_rows=copy.deepcopy(list(context_rows)); self.sequence_target_generation=target_generation; self.sequence_event_sequence=event_sequence; self.source='sequence'; self.class_token=token; self.sequence_index=index; self.phase='ARMED'; self.reason='等待有效观察'; return True
    def stop(self):
        self.phase='LOCKED' if self.attempted else 'STOPPED'; self.reason='已停止，等待精确回执' if self.attempted else '已停止'
    @staticmethod
    def _row_outside_combat(row):
        behavior=row.get('behavior') if isinstance(row,dict) else None
        return isinstance(behavior,dict) and behavior.get('outsideCombat') is True


    def _outside_combat_row_allowed(self):
        """APL／列表是否含显式开启「脱战可用」的启用条目；兼容层维护入口沿用原语义。"""
        if self.source=='maintenance': return True
        if self.source=='priority':
            return any(isinstance(row,dict) and row.get('enabled',True) is not False
                       and self._row_outside_combat(row) for row in (self.rows or {}).values())
        if self.source=='sequence':
            return self._row_outside_combat((self.rows or {}).get(self.sequence_index))
        return False

    @staticmethod
    def _row_uses_cdm(rows):
        for row in rows.values():
            if not isinstance(row,dict): continue
            strategies=row.get('strategies')
            if not isinstance(strategies,dict): continue
            for strategy in strategies.values():
                conditions=strategy.get('conditions') if isinstance(strategy,dict) else None
                if not isinstance(conditions,dict): continue
                if any(isinstance(c,dict) and c.get('kind') in ('cdmBuff','cdmCooldown') for c in conditions.values()): return True
        return False
    def choose(self,fields,actions,now,verify_locked=False,runtime_state=None,trigger_policy=None,
               trigger_namespace=None,cast_expected=None,outside_combat_allowed=False):
        self.diagnostic=None
        if self.phase!='ARMED' and not (verify_locked and self.phase=='LOCKED' and self.attempted): return None
        if not isinstance(fields,dict) or type(now) not in (int,float) or not math.isfinite(now): self.reason='状态未知'; return None
        frame=fields.get('采集帧身份')
        if not isinstance(frame,dict): self.reason='帧身份未知'; return None
        stamp=frame.get('observed_at'); session=frame.get('session'); tick=frame.get('tick')
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5 or type(session) is not int or not 1<=session<=0xffffffff or type(tick) is not int or not 0<=tick<=0xffffffff:
            self.reason='观察帧过期或身份未知'; return None
        if any(type(fields.get(k)) is not int for k in ('职业','玩家存活','战斗','施法')) or fields.get('职业')!=CLASS_IDS.get(self.class_token) or fields.get('玩家存活')!=1 or fields.get('战斗') not in (0,1):
            self.reason='职业、存活、战斗或施法状态未知／阻断'; return None
        observed_cast=public_cast_identity(fields)
        if cast_expected is not None:
            # 尾部派发允许原读条已结束（公开页为空闲），但不允许换成另一条读条。
            if observed_cast is not None and observed_cast!=cast_expected:
                self.reason='当前读条身份已变化，不能尾部派发'; return None
        elif fields.get('施法')!=0:
            self.reason='当前施法中；不接受普通派发'; return None
        control=fields.get('游戏派发控制')
        if not isinstance(control,dict) or control.get('quality')!='VALID':
            self.reason='游戏端派发控制未知：'+str(control.get('reason') if isinstance(control,dict) else '控制区缺失'); return None
        if type(control.get('revision')) is not int or not 1<=control['revision']<=255:
            self.reason='游戏端控制代次无效'; return None
        if control.get('permission') is not True: self.reason='游戏端派发许可已关闭'; return None
        if control.get('signal') is not True: self.reason='游戏端 AP 信号已关闭'; return None
        # HUD 左键 15 秒拉怪窗口（对齐原版 OutsideCombatAllowed）内允许脱战派发普通技能；
        # 其余自动模式脱战仍阻断，不授予任何自动进入世界的脱战输入资格。
        pull_allowed=outside_combat_allowed() if callable(outside_combat_allowed) else bool(outside_combat_allowed)
        outside_combat_row_allowed=self._outside_combat_row_allowed()
        # 脱战补增益／使用物品／高级「脱战可用」条目：不依赖游戏端自动模式的运行意图与门禁状态，
        # 仍要求控制有效、许可／信号开启、非停止模式与合法模式。
        # 2027-01-01 调整：脱战判定只认可公开战斗==0；未知不推断为脱战，
        # 仍按常规意图与门禁复核。
        out_of_combat_maintenance=(self.source=='maintenance' or outside_combat_row_allowed) and fields.get('战斗')==0
        if not out_of_combat_maintenance and control.get('intent') is not True: self.reason='游戏端运行意图未开启'; return None
        if control.get('mode')=='stop': self.reason='游戏端处于停止模式'; return None
        if control.get('mode') not in ('manual','auto','semi'): self.reason='游戏端运行模式未知'; return None
        if control.get('mode')=='semi' and not control.get('semi_key'):
            self.reason='半自动模式尚未配置有效触发键'; return None
        if not out_of_combat_maintenance and control.get('gate')!=1:
            self.reason='游戏端门禁正在等待进入战斗' if control.get('gate')==2 else '游戏端门禁已关闭'; return None
        event_baseline=None
        if self.source in ('priority','sequence','maintenance'):
            event_state=fields.get('施法事件观察')
            event_baseline=event_state.get('序号') if isinstance(event_state,dict) else None
            if type(event_baseline) is not int or not 0<=event_baseline<=0xffffffff:
                self.reason='施法事件基线未知，无法安全记录本次尝试'; return None
            if event_state.get('身份版本')!=2:
                self.reason='施法事件缺少公开 castGUID 身份，无法关联本次尝试'; return None
            if self.source=='sequence' and self.sequence_target_generation is not None:
                if fields.get('目标代次')!=self.sequence_target_generation:
                    self.phase='STOPPED'; self.reason='技能组目标代次变化；阻止旧目标步骤派发'; return None
                if self.sequence_event_sequence is None or event_baseline<self.sequence_event_sequence:
                    self.phase='STOPPED'; self.reason='技能组施法事件代次倒退；阻止派发并重新核对'; return None
        # 高级「脱战可用」条目与 HUD 拉怪窗口同样允许自动模式脱战发键；其余仍受门禁约束。
        if self.source!='maintenance' and control.get('mode')=='auto' and fields.get('战斗')!=1 and not (pull_allowed or outside_combat_row_allowed):
            self.reason='自动模式需要公开战斗状态'; return None
        # 脱战且非 HUD 拉怪窗口时，APL 只让显式勾选「脱战可用」的条目参与候选，
        # 避免同方案内普通攻击条目绕过脱战门禁；未知战斗状态不套用此过滤。
        active_rows=self.rows; active_index_map={}
        if self.source=='priority':
            active_rows,active_index_map,_=outside_combat_priority_rows(self.rows,fields,pull_allowed)
        observation_rows=({self.sequence_index:active_rows.get(self.sequence_index)}
                          if self.source=='sequence' and isinstance(active_rows,dict) else active_rows)
        needs_cdm=(self._row_uses_cdm(observation_rows)
                   or self.source=='sequence' and self._row_uses_cdm({i+1:r for i,r in enumerate(self.sequence_context_rows)}))
        records=(); metadata={}
        if needs_cdm:
            if fields.get('配置观察质量')!='VALID': self.reason='CDM 策略所需的观察配置分页无效'; return None
            metadata=fields.get('配置观察诊断')
            if not isinstance(metadata,dict) or type(metadata.get('revision')) is not int:
                self.reason='观察配置代次未知'; return None
            records=fields.get('配置观察',())
            if not isinstance(records,(list,tuple)) or len(records)!=metadata.get('total') or any(not isinstance(r,dict) or r.get('revision')!=metadata['revision'] for r in records):
                self.reason='观察配置尚未完整接收'; return None
        evaluation_mode='maintenance' if self.source=='maintenance' else 'list' if self.source=='sequence' else 'priority'
        state=format10_public_state(fields,now,mode=evaluation_mode)
        if state is None:
            self.reason='Format 10 公开状态帧无效或过期'; return None
        allow_native_cdm=state.get('allow_native_cdm') is True
        state.update(action_public_state(actions,fields.get('技能属性目录')))
        if isinstance(runtime_state,dict): state.update(runtime_state)
        # 使用当前配置分页重新确认 CDM 身份与完整性；公开环境条件复用同一份格式化结果。
        if needs_cdm:
            observed=cdm_state(records,now,expected_total=metadata.get('total'),
                               public_only=not allow_native_cdm,allow_native_visual=allow_native_cdm)
            for key in ('cdm_buff','cdm_cooldown','cdm_identity','cdm_identity_spell',
                        'cdm_buff_quality','cdm_cooldown_quality','cdm_identity_quality',
                        'cdm_buff_reason','cdm_cooldown_reason','cdm_identity_reason'):
                for identity,value in observed[key].items(): state[key].setdefault(identity,value)
        if self.source=='sequence':
            for context_row in self.sequence_context_rows:
                context_result,context_reason=evaluate_row(context_row,state)
                if context_result is not True:
                    self.reason='技能组维持策略：'+(context_reason or '条件未明确满足')
                    if context_result is False: self.phase='STOPPED'
                    return None
        if self.source=='priority':
            from priority_preview import preview_priority
            report=preview_priority(active_rows,fields,now,runtime_state=runtime_state,
                                    trigger_policy=trigger_policy,observe_triggers=False,
                                    trigger_namespace=trigger_namespace)
            candidate=report.get('candidate')
            if not candidate:
                detail=report.get('reason','没有明确候选')
                status=report.get('status')
                self.diagnostic={'stage':'APL 策略求值','category':'状态未知' if status=='UNKNOWN' else '条件不满足',
                                 'detail':detail,'rows':report.get('rows',[])[:16]}
                self.reason='优先级方案：'+detail; return None
            ordered=[(active_index_map.get(candidate['index'],candidate['index']),active_rows[candidate['index']])]
        elif self.source=='sequence':
            from priority_preview import preview_priority
            row=self.rows.get(self.sequence_index)
            if not isinstance(row,dict): self.reason='当前列表步骤已丢失'; return None
            candidate_row=copy.deepcopy(row)
            trial_state=dict(runtime_state) if isinstance(runtime_state,dict) else {}
            prior_counts=trial_state.get('priority_usage_counts',{})
            prior_count=prior_counts.get(self.sequence_index,0) if isinstance(prior_counts,dict) else 0
            # 末次复核只传一个条目，求值器的列表索引必须从1开始；
            # 原始序号仍保留在外层用于回执身份和列表进度。
            trial_state['priority_usage_counts']={1:prior_count}
            report=preview_priority({1:candidate_row},fields,now,runtime_state=trial_state,
                                     selection_mode='list')
            candidate=report.get('candidate')
            if not candidate:
                detail=report.get('reason','没有明确候选')
                self.diagnostic={'stage':'列表策略求值','category':'状态未知' if report.get('status')=='UNKNOWN' else '条件不满足',
                                 'detail':detail,'rows':report.get('rows',[])[:1]}
                self.reason='列表循环当前步骤：'+detail; return None
            ordered=[(self.sequence_index,row)]
        else: ordered=sorted(self.rows.items())
        for index,row in ordered:
            if not isinstance(row,dict): self.reason='增益条目无效'; return None
            enabled=row.get('enabled',True)
            if enabled is False: continue
            if enabled is not True: self.reason='条目启用状态未知'; return None
            target_allowed,target_mode,target_note=target_mode_decision(row.get('targetMode','auto'),fields)
            if not target_allowed:
                self.reason=target_note; return None
            row_kind=row.get('kind','spell') if self.source in ('maintenance','priority','sequence') else 'spell'
            if row_kind not in ACTION_KINDS:
                self.reason='条目动作类型无效'; return None
            if self.source=='maintenance':
                if set(row)-ALLOWED_FIELDS or row.get('group') is not None or row.get('activity','any')!='any' or row.get('distanceOp','any')!='any' or row.get('moving','any')!='any' or row.get('cdmKind','none')!='none' or row.get('experimentalEnemies',False) is not False or target_mode not in ('auto','self'):
                    self.reason='条目包含尚未支持的旧版条件或目标'; return None
                row_kind=row.get('kind','spell')
                if row_kind not in ACTION_KINDS:
                    self.reason='条目动作类型无效'; return None
                behavior=row.get('behavior') or {}
                if not isinstance(behavior,dict) or set(behavior)-ALLOWED_BEHAVIOR or behavior.get('trigger','continuous')!='continuous' or behavior.get('scope','entry')!='entry' or behavior.get('after','resume')!='resume' or behavior.get('emergency',False) is not False or behavior.get('preempt',False) is not False or behavior.get('preemptChannel',False) is not False:
                    self.reason='触发或抢占语义尚未支持'; return None
            sid=row.get('spellID')
            if type(sid) is not int or sid<=0: self.reason='精确技能身份无效'; return None
            resolve_note=None
            if row_kind=='item':
                row_state=with_item_state(state,actions,sid)
            else:
                row,row_state,resolve_note=runtime_dispatch_context(actions,row,state)
            sid=row.get('spellID')
            allowed,reason=evaluate_row(row,row_state)
            if allowed is False: continue
            if allowed is not True: self.reason='条目 %s（技能 ID %s）：%s' % (index,sid,reason); return None
            if self.source=='priority' and row_kind!='item':
                # 普通 APL 默认只禁止明确冷却中的技能；冷却 UNKNOWN 按
                # 2026-12-10 策略放行，但保留原始状态与诊断，不改写为就绪。
                # 该门禁不依赖旧版 requireReady 字段，也不复用汇总资格值。
                passed_unknown=[]
                qualification_fields=[('learned','技能学习状态'),('usable','技能可用性'),('power_ok','资源状态')]
                for field,label in qualification_fields:
                    value=row_state.get(field,{}).get(sid)
                    if value is False or (value is not True and not unknown_qualification_passes(field,value)):
                        category='公开资格未通过' if value is False else '公开资格未知'
                        detail=category+'：'+label
                        self.diagnostic={'stage':'APL 派发前复核','category':category,'detail':detail,
                                         'row_index':index,'spellID':sid,'field':field,'value':value}
                        self.reason=detail; return None
                    if unknown_qualification_passes(field,value): passed_unknown.append(label)
                if sid!=6603:
                    metadata=(fields.get('技能属性目录',{}).get(sid)
                              if isinstance(fields.get('技能属性目录'),dict) else None)
                    range_status=unit_range_eligibility(row_state.get('in_range',{}).get(sid),metadata,sid,
                        target_mode=row.get('targetMode','auto'),target_relation=state.get('target_type'))
                    if range_status=='FALSE':
                        detail='公开资格未通过：当前单位超出已确认目标技能范围'
                        self.diagnostic={'stage':'APL 派发前复核','category':'公开资格未通过','detail':detail,
                                         'row_index':index,'spellID':sid,'field':'range_eligibility','value':range_status}
                        self.reason=detail; return None
                    if range_status=='UNKNOWN':
                        if not unknown_qualification_passes('in_range',None):
                            detail='公开资格未知：单位范围适用性'
                            self.diagnostic={'stage':'APL 派发前复核','category':'公开资格未知','detail':detail,
                                             'row_index':index,'spellID':sid,'field':'range_eligibility','value':range_status}
                            self.reason=detail; return None
                        passed_unknown.append('单位范围适用性')
                    elif range_status not in ('TRUE','NOT_APPLICABLE'):
                        detail='公开资格未知：单位范围适用性状态码异常'
                        self.diagnostic={'stage':'APL 派发前复核','category':'公开资格未知','detail':detail,
                                         'row_index':index,'spellID':sid,'field':'range_eligibility','value':range_status}
                        self.reason=detail; return None
                if not passive_qualification_passes(row_state.get('passive',{}).get(sid)):
                    self.reason='法术书公开标记为被动技能'; return None
                if row_state.get('passive',{}).get(sid) is None:
                    passed_unknown.append('被动属性')
                cooldown_active=row_state.get('cooldown_active',{}).get(sid)
                if not cooldown_qualification_passes(cooldown_active):
                    detail='技能处于公开冷却中；默认禁止派发'
                    self.diagnostic={'stage':'APL 派发前复核','category':'冷却门禁','detail':detail,
                                     'row_index':index,'spellID':sid,'field':'cooldown_active','value':True}
                    self.reason=detail; return None
                if cooldown_active is not False:
                    passed_unknown.append('冷却状态')
            else:
                # 固定列表与增益维护保留已知不可用及明确冷却中阻断；冷却
                # UNKNOWN 与指定的三个资格字段一样只作非否决项，不改写原始状态。
                if not isinstance(actions,list): self.reason='动作目录未知'; return None
                qualifications=action_public_state(actions,fields.get('技能属性目录'))
                passed_unknown=[]
                if row_kind=='item':
                    # 物品没有已学／被动属性；仅复核公开可用性、资源与冷却。
                    for field,label in (('usable','物品可用性'),('power_ok','资源状态')):
                        value=row_state.get(field,{}).get(sid)
                        if value is False or (value is not True and not unknown_qualification_passes(field,value)):
                            self.reason=('公开物品资格未通过：' if value is False else '公开物品资格未知：')+label
                            return None
                        if unknown_qualification_passes(field,value): passed_unknown.append(label)
                    cooldown_active=row_state.get('cooldown_active',{}).get(sid)
                    if not cooldown_qualification_passes(cooldown_active):
                        self.reason='物品公开冷却状态为冷却中'; return None
                    if cooldown_active is not False:
                        passed_unknown.append('冷却状态')
                else:
                    for field,label in (('learned','技能学习状态'),('usable','技能可用性'),('power_ok','资源状态')):
                        value=qualifications.get(field,{}).get(sid)
                        if value is False or (value is not True and not unknown_qualification_passes(field,value)):
                            self.reason=('公开技能资格未通过：' if value is False else '公开技能资格未知：')+label
                            return None
                        if unknown_qualification_passes(field,value): passed_unknown.append(label)
                    if not passive_qualification_passes(qualifications.get('passive',{}).get(sid)):
                        self.reason='法术书公开标记为被动技能'; return None
                    if qualifications.get('passive',{}).get(sid) is None:
                        passed_unknown.append('被动属性')
                    cooldown_active=row_state.get('cooldown_active',{}).get(sid)
                    if not cooldown_qualification_passes(cooldown_active):
                        self.reason='技能公开冷却状态为冷却中'; return None
                    if cooldown_active is not False:
                        passed_unknown.append('冷却状态')
            if not isinstance(actions,list): self.reason='动作目录未知'; return None
            action,identity_note=select_direct_action(actions,row_kind,sid)
            if action is None: self.reason=identity_note or ('直接物品动作身份缺失' if row_kind=='item' else '直接技能动作身份缺失'); return None
            token=action.get('key'); binding=binding_from_token(token)
            if type(token) is not int or token<=0 or not isinstance(binding,str) or not binding:
                self.reason='按键、可用性或资源状态未知'; return None
            if action_key_conflicts(actions,action):
                self.reason='动作按键冲突'; return None
            pass_notes=[]
            if passed_unknown:
                pass_notes.append('资格未知按约束放行：'+', '.join(passed_unknown))
            if target_note:
                pass_notes.append(target_note)
            if identity_note: pass_notes.append(identity_note)
            if resolve_note: pass_notes.append(resolve_note)
            if pass_notes:
                pass_category=('未知资格按约束放行'
                               if passed_unknown or '未知' in target_note
                               else '目标方式提示')
                self.diagnostic={'stage':'技能资格复核','category':pass_category,
                                 'detail':'；'.join(pass_notes),'row_index':index,'spellID':sid}
            self.reason='候选已确认，等待输入保护复核'
            return Decision(sid,token,binding,session,tick,stamp,control['revision'],index,self.source,event_baseline,
                            observed_cast if cast_expected is not None else None,row_kind)
        self.reason='没有符合策略的增益'; return None
    def seal(self,decision):
        if self.phase!='ARMED' or self.attempted or not isinstance(decision,Decision): return False
        self.attempted=True; self.attempted_spell_id=decision.spell_id; self.attempted_action_kind=getattr(decision,'action_kind','spell'); self.attempted_row_index=decision.row_index; self.external_call_started=False; self.input_outcome=INPUT_NOT_CALLED; self.input_reason=None; self.input_outcome_persisted=None; self.persistence_failure=False; self.phase='LOCKED'; self.reason='已封存尝试；等待输入调用边界'; return True

    def rearm_if_input_not_called(self):
        """仅在已确认尚未调用输入器时重建尝试；调用过输入器的未知结果不可重试。"""
        if self.phase!='LOCKED' or not self.attempted or self.external_call_started: return False
        self.attempted=False; self.attempted_spell_id=None; self.attempted_action_kind=None; self.attempted_row_index=None
        self.external_call_started=False; self.input_outcome=INPUT_NOT_CALLED; self.input_reason=None
        self.input_outcome_persisted=None; self.persistence_failure=False
        self.phase='ARMED'; self.reason='上次末次复核已阻断；输入器未调用，可重新评估'; self.diagnostic=None
        return True


def attempt_once(run,fields,actions,now,protection,latest,clock,audit,runtime_state=None,before_send=None,
                 trigger_policy=None,trigger_namespace=None,after_input_call=None,cast_expected=None,
                 outside_combat_allowed=False,last_input_call_at=None,min_cast_interval=0.0):
    """封存一次身份后才调用独立输入实例；失败与未知均锁定，不推测成功。"""
    run.diagnostic=None
    # 施放后最小间隔：在入口单次判定，不改 choose 的三次一致性语义，也不触碰游戏观察真值。
    try: interval=float(min_cast_interval)
    except (TypeError,ValueError): interval=0.0
    if (math.isfinite(interval) and interval>0 and last_input_call_at is not None
            and type(now) in (int,float) and math.isfinite(now)
            and type(last_input_call_at) in (int,float) and math.isfinite(last_input_call_at)
            and 0<=now-last_input_call_at<interval):
        run.diagnostic={'stage':'发键节流','category':'输入节奏保护',
                        'detail':'距上次发键不足 %.2f 秒，等待 GCD 后重评' % interval}
        return None,'施放后最小间隔抑制：距上次发键不足 %.2f 秒' % interval
    initial=run.choose(fields,actions,now,runtime_state=runtime_state,trigger_policy=trigger_policy,
                       trigger_namespace=trigger_namespace,cast_expected=cast_expected,
                       outside_combat_allowed=outside_combat_allowed)
    if initial is None: return None,run.reason
    initial_control=fields.get('游戏派发控制') if isinstance(fields,dict) else None
    semi_mode=isinstance(initial_control,dict) and initial_control.get('mode')=='semi'
    permit,reason=protection.preflight(initial.binding)
    if permit is None:
        run.diagnostic={'stage':'输入保护预检','category':'保护检查失败','detail':reason,'spellID':initial.spell_id,'row_index':initial.row_index}; return None,reason
    destination_permit=None
    frame=fields.get('采集帧身份') if isinstance(fields,dict) else None
    destination_preflight=getattr(protection,'destination_preflight',None)
    destination_recheck=getattr(protection,'destination_recheck',None)
    if callable(destination_preflight) and callable(destination_recheck):
        destination_permit,reason=destination_preflight(frame.get('bounds') if isinstance(frame,dict) else None)
        if destination_permit is None:
            run.diagnostic={'stage':'游戏前台目标检查','category':'派发目标未确认','detail':reason,'spellID':initial.spell_id,'row_index':initial.row_index}; return None,reason
    semi_trigger=None; semi_ticket=None
    if semi_mode:
        semi_trigger=getattr(getattr(protection,'monitor',None),'semi_auto_trigger',None)
        if semi_trigger is None or semi_trigger.key!=initial_control.get('semi_key'):
            return None,'半自动触发键未同步到物理输入监控'
        semi_ticket,trigger_reason=semi_trigger.ticket(permit.foreground.hwnd)
        if trigger_reason:
            return None,{'semi_auto_wait_trigger':'等待半自动触发键按下',
                         'semi_auto_foreground_changed':'触发按键期间游戏前台已变化',
                         'semi_auto_wait_hold':'半自动触发尚未达到重复派发间隔'}.get(trigger_reason,'半自动触发授权无效')
    latest_frame=latest()
    if not isinstance(latest_frame,tuple) or len(latest_frame)!=3 or latest_frame[0] not in ('VALID','OBSERVING') or not isinstance(latest_frame[2],dict): return None,'最新观察帧未知'
    fresh=latest_frame[2]; refreshed=run.choose(fresh,fresh.get('动作目录'),clock(),runtime_state=runtime_state,
                                                trigger_policy=trigger_policy,trigger_namespace=trigger_namespace,
                                                cast_expected=cast_expected,
                                                outside_combat_allowed=outside_combat_allowed)
    difference=decision_difference(initial,refreshed)
    if refreshed is None or difference:
        run.diagnostic={'stage':'复核','category':diagnostic_category(run.reason) if refreshed is None else '运行状态变化','detail':run.reason if refreshed is None else difference}
        return None,'复核阻断：'+run.diagnostic['detail']
    frame=fresh.get('采集帧身份')
    if not isinstance(frame,dict): return None,'复核帧身份未知'
    protection.observe_frame(frame.get('session'),frame.get('tick'),True,observed_at=frame.get('observed_at'),source_bounds=frame.get('bounds'))
    valid,reason=protection.recheck(permit)
    if not valid:
        run.diagnostic={'stage':'输入保护复核','category':'保护检查失败','detail':reason}; return None,reason
    if destination_permit is not None:
        valid,reason=protection.destination_recheck(destination_permit,frame.get('bounds'))
        if not valid:
            run.diagnostic={'stage':'游戏前台目标复核','category':'派发目标已变化','detail':reason}; return None,reason
    try: plan=plan_binding(refreshed.binding)
    except (ValueError,TypeError): return None,'按键计划无效'
    if semi_trigger and any(event.key==semi_trigger.key for event in plan.events):
        return None,'半自动触发键与技能派发按键冲突'
    if not run.seal(refreshed): return None,run.reason
    try: recorded=callable(audit) and audit(refreshed) is True
    except Exception: recorded=False
    if not recorded:
        run.persistence_failure=True
        run.reason='尝试身份记录失败，已锁定且未发送'; return False,run.reason
    final_frame=latest()
    if not isinstance(final_frame,tuple) or len(final_frame)!=3 or final_frame[0] not in ('VALID','OBSERVING') or not isinstance(final_frame[2],dict):
        run.reason='末次观察不可用，已锁定且未发送'; return False,run.reason
    final=final_frame[2]; final_now=clock(); final_decision=run.choose(
        final,final.get('动作目录'),final_now,verify_locked=True,runtime_state=runtime_state,
        trigger_policy=trigger_policy,trigger_namespace=trigger_namespace,cast_expected=cast_expected,
        outside_combat_allowed=outside_combat_allowed)
    difference=decision_difference(refreshed,final_decision)
    if final_decision is None or difference:
        run.diagnostic={'stage':'末次复核','category':diagnostic_category(run.reason) if final_decision is None else '运行状态变化','detail':run.reason if final_decision is None else difference,
                        'before':diagnostic_snapshot(fresh,refreshed,final_now,run.rows),'after':diagnostic_snapshot(final,refreshed,final_now,run.rows)}
        run.reason='末次复核阻断：'+run.diagnostic['detail']+'；已锁定且未发送'; return False,run.reason
    frame=final.get('采集帧身份')
    if not isinstance(frame,dict): run.reason='末次帧身份未知，已锁定且未发送'; return False,run.reason
    protection.observe_frame(frame.get('session'),frame.get('tick'),True,observed_at=frame.get('observed_at'),source_bounds=frame.get('bounds'))
    valid,reason=protection.recheck(permit)
    if not valid:
        run.diagnostic={'stage':'末次输入保护复核','category':'保护检查失败','detail':reason}
        run.reason='末次输入保护复核失败，已锁定且未发送：'+reason; return False,run.reason
    if destination_permit is not None:
        valid,reason=protection.destination_recheck(destination_permit,frame.get('bounds'))
        if not valid:
            run.diagnostic={'stage':'末次游戏前台目标复核','category':'派发目标已变化','detail':reason}
            run.reason='末次目标复核失败，已锁定且未发送：'+reason; return False,run.reason
    reservation=None
    reserve_dispatch=getattr(protection,'reserve_dispatch',None)
    if callable(reserve_dispatch):
        try: reservation,rate_reason=reserve_dispatch(plan)
        except Exception: reservation,rate_reason=None,'dispatch_rate_limiter_error'
        if reservation is None:
            run.diagnostic={'stage':'输入频率保护','category':'保护检查失败','detail':rate_reason}
            run.reason='输入频率保护阻断：'+str(rate_reason); return False,run.reason
    if semi_trigger and not semi_trigger.consume(semi_ticket,permit.foreground.hwnd):
        rollback=getattr(protection,'rollback_dispatch',None)
        if callable(rollback): rollback(reservation)
        run.reason='半自动按键已抬起、前台已变化或授权过期，已锁定且未发送'; return False,run.reason
    if not callable(before_send):
        rollback=getattr(protection,'rollback_dispatch',None)
        if callable(rollback): rollback(reservation)
        run.persistence_failure=True
        run.reason='缺少输入调用前的持久记录回调；已锁定且未发送'; return False,run.reason
    try: ready=before_send(refreshed) is True
    except Exception: ready=False
    if not ready:
        rollback=getattr(protection,'rollback_dispatch',None)
        if callable(rollback): rollback(reservation)
        run.persistence_failure=True
        run.reason='输入调用前的持久记录失败，已锁定且未发送'; return False,run.reason
    commit=getattr(protection,'commit_dispatch',None)
    if callable(commit) and reservation is not None:
        try: committed=commit(reservation) is True
        except Exception as exc:
            rollback=getattr(protection,'rollback_dispatch',None)
            if callable(rollback):
                try: rollback(reservation)
                except Exception: pass
            run.persistence_failure=True
            run.diagnostic={'stage':'输入频率保护提交','category':'保护检查失败',
                            'detail':'频率保护提交异常：'+type(exc).__name__}
            run.reason='输入频率保护提交异常；输入器未调用'; return False,run.reason
        if not committed:
            rollback=getattr(protection,'rollback_dispatch',None)
            if callable(rollback): rollback(reservation)
            run.persistence_failure=True
            run.reason='输入频率额度已失效；输入器未调用'; return False,run.reason
    run.external_call_started=True
    run.input_outcome=INPUT_CALLING

    def persist_outcome(outcome, detail):
        run.input_outcome=outcome; run.input_reason=str(detail)[:500]
        if not callable(after_input_call):
            run.input_outcome_persisted=None
            run.persistence_failure=True
            run.diagnostic={'stage':'输入结果持久记录','category':'记录回调缺失',
                            'detail':'输入器已调用，但没有结果持久记录回调；记录仍须人工核查'}
            return False
        try: persisted=after_input_call(outcome,run.input_reason) is True
        except Exception: persisted=False
        run.input_outcome_persisted=persisted
        if not persisted:
            run.persistence_failure=True
            run.diagnostic={'stage':'输入结果持久记录','category':'记录写入失败',
                            'detail':'输入器已调用；接口结果未能完整写入日志，游戏结果仍须回执核查'}
        return persisted

    try:
        result=protection.dispatcher.dispatch(plan)
    except Exception as exc:
        record_failure=getattr(protection,'record_dispatch_exception',None)
        outcome,detail=classify_dispatch_result(error=exc)
        persist_outcome(outcome,detail)
        if callable(record_failure):
            try: record_failure(exc)
            except TypeError: record_failure()
        run.reason='输入接口异常；游戏结果未知，已锁定：'+type(exc).__name__; return False,run.reason
    outcome,detail=classify_dispatch_result(result)
    persist_outcome(outcome,detail)
    record_result=getattr(protection,'record_dispatch_result',None)
    if callable(record_result): record_result(result)
    run.reason=('输入尝试已发送，结果未关联；Windows 输入接口已接受序列，游戏施法仍待公开回执'
                if outcome=='INTERFACE_ACCEPTED_GAME_PENDING'
                else '输入接口结果：'+outcome+'；游戏动作结果未知：'+str(detail))
    if run.persistence_failure:
        run.reason+='；接口结果持久记录失败或回调缺失，保持待核查锁'
    return getattr(result,'sent',False) is True,run.reason
