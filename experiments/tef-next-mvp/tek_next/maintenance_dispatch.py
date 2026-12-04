"""独立增益维护：有界单次尝试；不把观察事件认作派发回执。"""
from dataclasses import dataclass
import copy
import math
from maintenance_preview import evaluate_row, cdm_state
from plan_model import sequence
from binding_codes import binding_from_token
from tek.src.input_planner import plan_binding

ALLOWED_FIELDS={'spellID','enabled','activity','behavior','distanceOp','cdmState','moving','cdmKind','experimentalEnemies','strategies','targetMode','name','matchIDs'}
ALLOWED_BEHAVIOR={'emergency','after','trigger','preemptChannel','preempt','scope'}
def arcane_only_config(config):
    if not isinstance(config,dict): raise ValueError('法师增益配置未知')
    rows=sequence(config.get('rows'),16)
    matches=[row for row in rows.values() if isinstance(row,dict) and row.get('spellID')==10157 and row.get('enabled',True) is True]
    if len(matches)!=1: raise ValueError('奥术智慧专项需要且只允许一条已启用的 10157 配置')
    return {'enabled':config.get('enabled'),'rows':{1:copy.deepcopy(matches[0])}}
def diagnostic_category(reason):
    if '过期' in reason: return '观察过期或身份未知'
    if '目录' in reason or '按键冲突' in reason or '动作身份不唯一' in reason: return '目录异常'
    if '没有符合策略' in reason: return '条件不满足'
    if '未知' in reason or '未完整' in reason or '无效' in reason: return '状态未知'
    return '条件或资格阻断'
@dataclass(frozen=True)
class Decision:
    spell_id:int
    token:int
    binding:str
    session:int
    tick:int
    observed_at:float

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
    observation_ids={sid}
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
                            observed_id=condition.get('spellID') or sid
                            if type(observed_id) is int: observation_ids.add(observed_id)
    known=fields.get('当前精确技能资格'); known=known if isinstance(known,dict) else {}
    actions=fields.get('动作目录'); actions=actions if isinstance(actions,list) else []
    matching=[a for a in actions if isinstance(a,dict) and a.get('id')==sid and a.get('kind')=='spell']
    token=decision.token if isinstance(decision,Decision) else None
    records=fields.get('配置观察'); records=records if isinstance(records,(list,tuple)) else ()
    relevant=[]
    for item in records:
        if not isinstance(item,dict) or item.get('kind')!='cdm' or item.get('spellID') not in observation_ids: continue
        relevant.append({key:item.get(key) for key in ('index','revision','flags','spellID','cooldownID','enabled','value','quality')})
        relevant[-1]['age_ms']=age(item.get('observed_at'))
        if len(relevant)>=8: break
    return {'session':frame.get('session'),'tick':frame.get('tick'),'frame_age_ms':age(stamp),
            'revision':meta.get('revision'),'total':meta.get('total'),'observed_count':len(records),
            'configuration_quality':fields.get('配置观察质量'),
            'player':{name:fields.get(name) for name in ('职业','玩家存活','战斗','施法','目标存在','目标敌对')},
            'spellID':sid,'known_ready':known.get(sid),'direct_matches':len(matching),
            'matching_tokens':[a.get('key') for a in matching[:8]],
            'token_uses':sum(1 for a in actions if isinstance(a,dict) and a.get('key')==token) if token is not None else None,
            'cdm':relevant}

class SingleAttempt:
    """仅一个受控输入尝试；无精确回执时锁定，不重试、不自动推进。"""
    def __init__(self):
        self.rows=None; self.phase='STOPPED'; self.reason='未启用'; self.attempted=False; self.attempted_spell_id=None; self.diagnostic=None
    def arm(self,config,class_token):
        if self.attempted: self.reason='本次进程已有在途尝试，缺少精确回执'; return False
        if class_token!='MAGE' or not isinstance(config,dict) or config.get('enabled') is not True:
            self.reason='仅支持法师且须明确启用增益维护'; return False
        try: rows=sequence(config.get('rows'),16)
        except ValueError: self.reason='增益列表无效'; return False
        self.rows=copy.deepcopy(rows); self.phase='ARMED'; self.reason='等待有效观察'; return True
    def stop(self):
        self.phase='LOCKED' if self.attempted else 'STOPPED'; self.reason='已停止，等待精确回执' if self.attempted else '已停止'
    def choose(self,fields,actions,now,verify_locked=False):
        if self.phase!='ARMED' and not (verify_locked and self.phase=='LOCKED' and self.attempted): return None
        if not isinstance(fields,dict) or type(now) not in (int,float) or not math.isfinite(now): self.reason='状态未知'; return None
        frame=fields.get('采集帧身份')
        if not isinstance(frame,dict): self.reason='帧身份未知'; return None
        stamp=frame.get('observed_at'); session=frame.get('session'); tick=frame.get('tick')
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5 or type(session) is not int or not 1<=session<=255 or type(tick) is not int or not 0<=tick<=255:
            self.reason='观察帧过期或身份未知'; return None
        if any(type(fields.get(k)) is not int for k in ('职业','玩家存活','战斗','施法','目标存在')) or fields.get('职业')!=8 or fields.get('玩家存活')!=1 or fields.get('战斗') not in (0,1) or fields.get('施法')!=0:
            self.reason='职业、存活、战斗或施法状态未知／阻断'; return None
        exists=fields.get('目标存在'); hostile=fields.get('目标敌对')
        if exists not in (0,1) or (exists==1 and hostile!=1): self.reason='友方或未知目标，无法确认施放对象'; return None
        if fields.get('配置观察质量')!='VALID': self.reason='观察配置分页无效'; return None
        metadata=fields.get('配置观察诊断')
        if not isinstance(metadata,dict) or type(metadata.get('revision')) is not int:
            self.reason='观察配置代次未知'; return None
        records=fields.get('配置观察',())
        if not isinstance(records,(list,tuple)) or len(records)!=metadata.get('total') or any(not isinstance(r,dict) or r.get('revision')!=metadata['revision'] for r in records):
            self.reason='观察配置尚未完整接收'; return None
        state=cdm_state(records,now,expected_total=metadata.get('total'),public_only=True)
        for name,key in (('战斗','combat'),('移动','moving')):
            v=fields.get(name)
            if type(v) is int and v in (0,1): state[key]=bool(v)
        known=fields.get('当前精确技能资格',{})
        if not isinstance(known,dict): known={}
        for index in sorted(self.rows):
            row=self.rows[index]
            if not isinstance(row,dict): self.reason='增益条目无效'; return None
            enabled=row.get('enabled',True)
            if enabled is False: continue
            if enabled is not True: self.reason='条目启用状态未知'; return None
            if set(row)-ALLOWED_FIELDS or row.get('group') is not None or row.get('activity','any')!='any' or row.get('distanceOp','any')!='any' or row.get('moving','any')!='any' or row.get('cdmKind','none')!='none' or row.get('experimentalEnemies',False) is not False or row.get('targetMode','auto') not in ('auto','self'):
                self.reason='条目包含尚未支持的旧版条件或目标'; return None
            behavior=row.get('behavior') or {}
            if not isinstance(behavior,dict) or set(behavior)-ALLOWED_BEHAVIOR or behavior.get('trigger','continuous')!='continuous' or behavior.get('scope','entry')!='entry' or behavior.get('after','resume')!='resume' or behavior.get('emergency',False) is not False or behavior.get('preempt',False) is not False or behavior.get('preemptChannel',False) is not False:
                self.reason='触发或抢占语义尚未支持'; return None
            sid=row.get('spellID')
            if type(sid) is not int or sid<=0: self.reason='精确技能身份无效'; return None
            allowed,reason=evaluate_row(row,state)
            if allowed is False: continue
            if allowed is not True: self.reason='条目 %s（技能 ID %s）：%s' % (index,sid,reason); return None
            if known.get(sid) is not True: self.reason='精确技能已学、身份或公开可用性未知'; return None
            if not isinstance(actions,list): self.reason='动作目录未知'; return None
            matches=[a for a in actions if isinstance(a,dict) and a.get('id')==sid and a.get('kind')=='spell']
            if len(matches)!=1: self.reason='直接技能动作身份不唯一'; return None
            action=matches[0]; token=action.get('key'); binding=binding_from_token(token)
            if type(token) is not int or token<=0 or not isinstance(binding,str) or not binding:
                self.reason='按键、可用性或资源状态未知'; return None
            if sum(1 for a in actions if isinstance(a,dict) and a.get('key')==token)!=1:
                self.reason='动作按键冲突'; return None
            self.reason='候选已确认，等待输入保护复核'
            return Decision(sid,token,binding,session,tick,stamp)
        self.reason='没有符合策略的增益'; return None
    def seal(self,decision):
        if self.phase!='ARMED' or self.attempted or not isinstance(decision,Decision): return False
        self.attempted=True; self.attempted_spell_id=decision.spell_id; self.phase='LOCKED'; self.reason='已封存尝试；等待可关联的精确回执'; return True


def attempt_once(run,fields,actions,now,protection,latest,clock,audit,external_clear):
    """封存一次身份后才调用独立输入实例；失败与未知均锁定，不推测成功。"""
    run.diagnostic=None
    if not callable(external_clear) or external_clear() is not True: return None,'正式 TEK 正在运行或进程状态未知'
    initial=run.choose(fields,actions,now)
    if initial is None: return None,run.reason
    permit,reason=protection.preflight(initial.binding)
    if permit is None:
        run.diagnostic={'stage':'输入保护预检','category':'保护检查失败','detail':reason}; return None,reason
    latest_frame=latest()
    if not isinstance(latest_frame,tuple) or len(latest_frame)!=3 or latest_frame[0]!='VALID' or not isinstance(latest_frame[2],dict): return None,'最新观察帧未知'
    fresh=latest_frame[2]; refreshed=run.choose(fresh,fresh.get('动作目录'),clock())
    if refreshed is None or (refreshed.spell_id,refreshed.token,refreshed.binding,refreshed.session)!=(initial.spell_id,initial.token,initial.binding,initial.session):
        run.diagnostic={'stage':'复核','category':diagnostic_category(run.reason) if refreshed is None else '动作身份变化','detail':run.reason if refreshed is None else '技能、按键或会话身份不一致'}
        return None,'复核阻断：'+run.diagnostic['detail']
    frame=fresh.get('采集帧身份')
    if not isinstance(frame,dict): return None,'复核帧身份未知'
    protection.observe_frame(frame.get('session'),frame.get('tick'),True,observed_at=frame.get('observed_at'),source_bounds=frame.get('bounds'))
    valid,reason=protection.recheck(permit)
    if not valid:
        run.diagnostic={'stage':'输入保护复核','category':'保护检查失败','detail':reason}; return None,reason
    try: plan=plan_binding(refreshed.binding)
    except (ValueError,TypeError): return None,'按键计划无效'
    if not run.seal(refreshed): return None,run.reason
    try: recorded=callable(audit) and audit(refreshed) is True
    except Exception: recorded=False
    if not recorded:
        run.reason='尝试身份记录失败，已锁定且未发送'; return False,run.reason
    final_frame=latest()
    if not isinstance(final_frame,tuple) or len(final_frame)!=3 or final_frame[0]!='VALID' or not isinstance(final_frame[2],dict):
        run.reason='末次观察不可用，已锁定且未发送'; return False,run.reason
    final=final_frame[2]; final_now=clock(); final_decision=run.choose(final,final.get('动作目录'),final_now,verify_locked=True)
    if final_decision is None or (final_decision.spell_id,final_decision.token,final_decision.binding,final_decision.session)!=(refreshed.spell_id,refreshed.token,refreshed.binding,refreshed.session):
        run.diagnostic={'stage':'末次复核','category':diagnostic_category(run.reason) if final_decision is None else '动作身份变化','detail':run.reason if final_decision is None else '技能、按键或会话身份不一致',
                        'before':diagnostic_snapshot(fresh,refreshed,final_now,run.rows),'after':diagnostic_snapshot(final,refreshed,final_now,run.rows)}
        run.reason='末次复核阻断：'+run.diagnostic['detail']+'；已锁定且未发送'; return False,run.reason
    frame=final.get('采集帧身份')
    if not isinstance(frame,dict): run.reason='末次帧身份未知，已锁定且未发送'; return False,run.reason
    protection.observe_frame(frame.get('session'),frame.get('tick'),True,observed_at=frame.get('observed_at'),source_bounds=frame.get('bounds'))
    if external_clear() is not True: run.reason='正式 TEK 状态变化，已锁定且未发送'; return False,run.reason
    valid,reason=protection.recheck(permit)
    if not valid:
        run.diagnostic={'stage':'末次输入保护复核','category':'保护检查失败','detail':reason}
        run.reason='末次保护复核失败，已锁定且未发送：'+reason; return False,run.reason
    try:
        result=protection.dispatcher.dispatch(plan)
    except Exception as exc:
        run.reason='输入异常，已锁定：'+type(exc).__name__; return False,run.reason
    run.reason='输入尝试已发送，结果未关联' if result.sent else '输入未完整发送，已锁定：'+str(result.reason)
    return bool(result.sent),run.reason
