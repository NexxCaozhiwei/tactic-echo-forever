"""增益维护只读预览：缺乏公开证据时保留未知，不执行输入。"""
from plan_model import sequence
from strategy_validation import clean_condition
import math

# 此映射仅用于显式的光环存在性实验，不改写原版 CDM 策略语义。
VERIFIED_AURAS={10157,22783}
# 仅纳入用户确认及日志身份对应的视觉条件；其他条目仍待逐项验证。
VERIFIED_CDM_VISUAL={(2,199349,10157)}

def cdm_state(records,now,expected_total=None,*,public_only=False):
    result={'cdm_buff':{},'cdm_cooldown':{},'cdm_identity':{},'cdm_identity_spell':{}}
    if not isinstance(records,(list,tuple)) or type(now) not in (int,float) or not math.isfinite(now): return result
    if expected_total is not None:
        if type(expected_total) is not int or not 1<=expected_total<=255 or len(records)!=expected_total: return result
        indices=[r.get('index') if isinstance(r,dict) else None for r in records]
        if any(type(i) is not int for i in indices) or set(indices)!=set(range(1,expected_total+1)): return result
    grouped={}; identities={}
    for item in records:
        if not isinstance(item,dict) or item.get('kind')!='cdm': continue
        sid=item.get('spellID'); cat=item.get('flags'); cooldown=item.get('cooldownID')
        if type(cat) is not int or cat not in range(4) or type(cooldown) is not int or cooldown<=0: continue
        bucket='cdm_buff' if cat>=2 else 'cdm_cooldown'
        identities.setdefault((cat,cooldown),[]).append(item)
        if type(sid) is int and sid>0: grouped.setdefault((bucket,sid),[]).append(item)
    def observed_value(item):
        stamp=item.get('observed_at'); value=item.get('value'); quality=item.get('quality')
        if public_only and quality!='PUBLIC': return None
        if item.get('enabled') is not True or type(value) is not bool: return None
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5: return None
        sid=item.get('spellID'); cat=item.get('flags'); cooldown=item.get('cooldownID')
        if quality=='NATIVE_VISUAL' and ((cat,cooldown,sid) not in VERIFIED_CDM_VISUAL or value is not True): return None
        return value if quality in ('PUBLIC','NATIVE_VISUAL') else None
    for identity,items in identities.items():
        item=items[0] if len(items)==1 else None
        value=observed_value(item) if item is not None else None
        if value is not None: result['cdm_identity'][identity]=value
        result['cdm_identity_spell'][identity]=item.get('spellID') if item is not None else None
    for (bucket,sid),items in grouped.items():
        item=items[0] if len(items)==1 else None
        value=observed_value(item) if item is not None else None
        if value is not None: result[bucket][sid]=value
    return result


def aura_candidate(spell_id,observations,actions,now):
    if type(spell_id) is not int or spell_id not in VERIFIED_AURAS: return {'result':None,'reason':'光环身份尚未列入实验映射'}
    if type(now) not in (int,float) or not math.isfinite(now): return {'result':None,'reason':'时钟未知'}
    hits=[v for v in observations if isinstance(v,dict) and v.get('spellID')==spell_id and v.get('condition')=='presence']
    if len(hits)!=1: return {'result':None,'reason':'光环观察身份缺失或冲突'}
    obs=hits[0]; stamp=obs.get('observed_at'); value=obs.get('value')
    if obs.get('quality')!='NATIVE_VISUAL' or type(value) is not bool: return {'result':None,'reason':'光环视觉状态未知'}
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5: return {'result':None,'reason':'光环观察已过期'}
    if value: return {'result':False,'reason':'光环已存在','source':'NATIVE_VISUAL'}
    known_keys=set(range(1,21))|set(range(24,31))
    matches=[a for a in actions if isinstance(a,dict) and a.get('kind')=='spell' and a.get('id')==spell_id and type(a.get('key')) is int and 0<a['key']<256 and a['key']%64 in known_keys]
    keys={a['key'] for a in matches}
    if len(keys)!=1: return {'result':None,'reason':'精确动作身份或唯一按键未知','source':'NATIVE_VISUAL'}
    return {'result':True,'reason':'光环不存在且精确动作身份已观察；仅预览，未确认派发门禁','source':'NATIVE_VISUAL','key':next(iter(keys))}

def aura_presence_state(observations,now):
    """保留原生视觉来源与质量，只输出精确且新鲜的光环身份记录。"""
    result={}
    if not isinstance(observations,(list,tuple)) or type(now) not in (int,float) or not math.isfinite(now): return result
    grouped={}
    for item in observations:
        if not isinstance(item,dict) or item.get('condition')!='presence': continue
        sid=item.get('spellID')
        if type(sid) is int and sid>0: grouped.setdefault(sid,[]).append(item)
    for sid,matches in grouped.items():
        if len(matches)!=1:
            result[sid]={'value':None,'source':'UNKNOWN','quality':'UNKNOWN','reason':'光环身份重复或冲突'}; continue
        item=matches[0]; value=item.get('value'); stamp=item.get('observed_at')
        source=item.get('source'); quality=item.get('quality')
        reason=''
        if sid not in VERIFIED_AURAS:
            value=None; reason='光环身份尚未列入验证映射'
        elif source!='NATIVE_VISUAL' or quality!='OBSERVATION_ONLY' or type(value) is not bool:
            value=None; reason='光环视觉状态未知'
        elif type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5:
            value=None; reason='光环观察已过期'
        result[sid]={'value':value,'source':source if source in ('NATIVE_VISUAL','PUBLIC','UNKNOWN') else 'UNKNOWN',
                     'quality':quality if quality in ('OBSERVATION_ONLY','PUBLIC','UNKNOWN') else 'UNKNOWN',
                     'observed_at':stamp,'reason':reason}
    return result

def _bool(value):
    return value if type(value) is bool else None

def _and(values):
    if False in values: return False
    return None if None in values else True

def distance_compare(state,op,threshold):
    if op=='any': return True
    if type(threshold) not in (int,float) or not math.isfinite(threshold): return None
    distance=state.get('distance')
    if distance is not None:
        if type(distance) not in (int,float) or not math.isfinite(distance): return None
        return {'lt':lambda:distance<threshold,'le':lambda:distance<=threshold,'eq':lambda:distance==threshold,'ne':lambda:distance!=threshold,'ge':lambda:distance>=threshold,'gt':lambda:distance>threshold}.get(op,lambda:None)()
    low,high=state.get('distance_low'),state.get('distance_high')
    if type(low) not in (int,float) or not math.isfinite(low) or (high is not None and (type(high) not in (int,float) or not math.isfinite(high))): return None
    if op=='lt': return True if high is not None and high<threshold else False if low>=threshold else None
    if op=='le': return True if high is not None and high<=threshold else False if low>=threshold else None
    if op=='gt': return True if low>=threshold else False if high is not None and high<=threshold else None
    if op=='ge': return True if low>=threshold else False if high is not None and high<threshold else None
    if op in ('eq','ne') and (threshold<=low or (high is not None and threshold>high)): return op=='ne'
    return None

def condition(c, row, state):
    kind=c.get('kind'); value=None
    if kind=='internalCooldown':
        threshold=c.get('threshold'); values=state.get('internal_cooldown_ready',{})
        value=values.get((row.get('spellID'),threshold)) if isinstance(values,dict) and type(threshold) in (int,float) else None
        return _bool(value),'' if type(value) is bool else '人工内置 CD 时间未知'
    if kind=='combat': value=_bool(state.get('combat'))
    elif kind=='moving': value=_bool(state.get('moving'))
    elif kind=='usable':
        usable=_bool(state.get('usable',{}).get(row.get('spellID')))
        power=_bool(state.get('power_ok',{}).get(row.get('spellID')))
        value=False if usable is False or power is False else True if usable is True and power is True else None
    elif kind=='cooldown': value=_bool(state.get('cooldown_active',{}).get(row.get('spellID')))
    elif kind=='range': value=_bool(state.get('in_range',{}).get(row.get('spellID')))
    elif kind=='lossOfControl':
        probe=state.get('control_probe'); control=c.get('control')
        if not isinstance(probe,dict): return None,'公开状态未知：lossOfControl'
        types=probe.get('types',{})
        if not isinstance(types,dict): return None,'公开状态未知：lossOfControl'
        groups={'stun':('STUN','STUN_MECHANIC'),'fear':('FEAR','FEAR_MECHANIC'),'confuse':('CONFUSE',)}
        keys=('STUN','STUN_MECHANIC','FEAR','FEAR_MECHANIC','CONFUSE')
        absent=False if probe.get('complete') is True else None
        if control=='any': selected=tuple(types.get(k,absent) for k in keys)
        elif control in groups: selected=tuple(types.get(k,absent) for k in groups[control])
        else: return None,'公开状态未知：lossOfControl'
        if any(item is True for item in selected): value=True
        elif selected and all(item is False for item in selected) and probe.get('complete') is True: value=False
        else: value=None
    elif kind in ('learned','succeeded'):
        value=_bool(state.get(kind,{}).get(c.get('spellID') or row.get('spellID')))
    elif kind=='auraPresence':
        sid=c.get('spellID') or row.get('spellID')
        records=state.get('aura_presence')
        record=records.get(sid) if isinstance(records,dict) else None
        if not isinstance(record,dict) or record.get('source')!='NATIVE_VISUAL' or record.get('quality')!='OBSERVATION_ONLY':
            return None,'原生视觉光环状态未知：auraPresence'
        stamp=record.get('observed_at'); now=state.get('observed_at')
        if (type(stamp) not in (int,float) or not math.isfinite(stamp) or type(now) not in (int,float)
                or not math.isfinite(now) or now<stamp or now-stamp>0.5):
            return None,'原生视觉光环状态过期：auraPresence'
        value=_bool(record.get('value'))
        if value is None: return None,record.get('reason') or '原生视觉光环状态未知：auraPresence'
    elif kind=='targetType':
        target=state.get('target_type')
        if target is None or target is False: return None,'公开状态未知：targetType'
        return target==c.get('target'),''
    elif kind=='distance':
        if c.get('op') is not None:
            result=distance_compare(state,c.get('op'),c.get('threshold'))
        else:
            lower=True if c.get('min') is None else distance_compare(state,'ge',c.get('min'))
            upper=True if c.get('max') is None else distance_compare(state,'le',c.get('max'))
            result=_and([lower,upper])
        return result,'' if result is not None else '公开状态未知：distance'
    elif kind in ('nearbyEnemies','rangedEnemies'):
        records=state.get('nearby_enemies',{}); record=records.get(c.get('radius') or 10) if isinstance(records,dict) else None
        if not isinstance(record,dict) or record.get('state')!='PUBLIC_BOUNDS': return None,'公开状态未知：'+kind
        low,high,minimum,maximum=record.get('lower'),record.get('upper'),c.get('min'),c.get('max')
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (low,high)) or low<0 or high>40 or low>high or any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in (minimum,maximum)):
            return None,'公开状态未知：'+kind
        if (minimum is not None and high<minimum) or (maximum is not None and low>maximum): return False,''
        if (minimum is None or low>=minimum) and (maximum is None or high<=maximum): return True,''
        return None,'公开状态未知：'+kind
    elif kind in ('enemies','arcaneBlastStacks','comboPoints'):
        value=state.get({'enemies':'enemy_count','arcaneBlastStacks':'arcane_blast_stacks','comboPoints':'combo_points'}[kind])
        if kind=='comboPoints' and state.get('class_token')!='ROGUE': return None,'公开状态未知：comboPoints'
        if type(value) not in (int,float) or not math.isfinite(value) or (kind=='comboPoints' and (value<0 or value>10 or value%1!=0)):
            return None,'公开状态未知：'+kind
        low,high=c.get('min'),c.get('max')
        if any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in (low,high)): return None,'条件参数无效：'+kind
        return (low is None or value>=low) and (high is None or value<=high),''
    elif kind in ('cdmBuff','cdmCooldown'):
        key='cdm_buff' if kind=='cdmBuff' else 'cdm_cooldown'
        if c.get('cooldownID') is not None:
            category=c.get('cdmCategory'); allowed=(2,3) if kind=='cdmBuff' else (0,1)
            value=_bool(state.get('cdm_identity',{}).get((category,c.get('cooldownID'))) if category in allowed else None)
        else:
            observed_id=c.get('spellID')
            if observed_id is not None and observed_id not in state.get(key,{}):
                allowed=(2,3) if kind=='cdmBuff' else (0,1)
                matches=[identity for identity in state.get('cdm_identity',{})
                         if identity[1]==observed_id and identity[0] in allowed
                         and state.get('cdm_identity_spell',{}).get(identity) is None]
                if len(matches)==1:
                    value=_bool(state.get('cdm_identity',{}).get(matches[0]))
                else: value=None
            else:
                value=_bool(state.get(key,{}).get(observed_id or row.get('spellID')))
    else: return None, '条件未接入公开观察：'+str(kind)
    if value is None: return None, '公开状态未知：'+str(kind)
    expected=c.get('value')
    if type(expected) is not bool: return None, '条件值无效：'+str(kind)
    return value==expected, ''

def evaluate_row(row,state):
    if row.get('enabled',True) is False: return False,'条目已停用'
    if type(row.get('enabled',True)) is not bool: return None,'条目启用状态未知'
    try: strategies=sequence(row.get('strategies') or {},8)
    except ValueError: return None,'策略格式未知'
    cds=[]
    for strategy in strategies.values():
        if not isinstance(strategy,dict) or set(strategy)-{'mode','conditions'} or strategy.get('mode') not in ('use','skip'): return None,'策略类型未知'
        try: conditions=sequence(strategy.get('conditions'),8)
        except ValueError: return None,'条件格式未知'
        if not conditions: return None,'策略条件为空'
        for c in conditions.values():
            try: clean_condition(c)
            except (ValueError,TypeError): return None,'条件配置无效'
            if c.get('kind')=='internalCooldown':
                n=c.get('threshold')
                if type(n) not in (int,float) or not math.isfinite(n) or n<=0 or n>86400: return None,'人工内置 CD 参数无效'
                cds.append(n)
    if cds:
        ready,_=condition({'kind':'internalCooldown','threshold':max(cds)},row,state)
        if ready is not True: return ready,'人工内置 CD 未就绪' if ready is False else '人工内置 CD 时间未知'
    use=[]; skip=[]; reasons=[]
    for strategy in strategies.values():
        if not isinstance(strategy,dict) or strategy.get('mode') not in ('use','skip'): return None,'策略类型未知'
        try: conditions=sequence(strategy.get('conditions'),8)
        except ValueError: return None,'条件格式未知'
        if not conditions: return None,'策略条件为空'
        results=[]
        for c in conditions.values():
            if not isinstance(c,dict): return None,'条件格式未知'
            if c.get('kind')=='internalCooldown': continue
            result,reason=condition(c,row,state); results.append(result)
            if reason: reasons.append(reason)
        if results: (use if strategy['mode']=='use' else skip).append(_and(results))
    if True in skip: return False,'跳过策略满足'
    if False in use: return False,'使用策略未满足'
    if None in skip or None in use: return None, next(iter(reasons),'策略状态未知')
    return True,'策略满足；仍需资格、优先级与运行门禁'

def preview(rows,state,enabled):
    if enabled is not True: return {'status':'DISABLED' if enabled is False else 'UNKNOWN','reason':'维护未启用或状态未知','rows':[]}
    try: sequence(rows,16)
    except ValueError: return {'status':'UNKNOWN','reason':'维护列表格式未知','rows':[]}
    trace=[]
    for i,row in rows.items():
        if not isinstance(row,dict): trace.append({'index':i,'result':None,'reason':'条目格式未知'}); continue
        result,reason=evaluate_row(row,state); trace.append({'index':i,'spellID':row.get('spellID'),'result':result,'reason':reason})
    return {'status':'PREVIEW','reason':'只读策略诊断，不代表技能可派发','rows':trace}
