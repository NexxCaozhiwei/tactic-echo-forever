"""增益维护只读预览：缺乏公开证据时保留未知，不执行输入。"""
from plan_model import sequence
import math

# 此映射仅用于显式的光环存在性实验，不改写原版 CDM 策略语义。
VERIFIED_AURAS={10157,22783}
# 仅纳入用户确认及日志身份对应的视觉条件；其他条目仍待逐项验证。
VERIFIED_CDM_VISUAL={(2,199349,10157)}

def cdm_state(records,now,expected_total=None):
    result={'cdm_buff':{},'cdm_cooldown':{}}
    if not isinstance(records,(list,tuple)) or type(now) not in (int,float) or not math.isfinite(now): return result
    if expected_total is not None:
        if type(expected_total) is not int or not 1<=expected_total<=255 or len(records)!=expected_total: return result
        indices=[r.get('index') if isinstance(r,dict) else None for r in records]
        if any(type(i) is not int for i in indices) or set(indices)!=set(range(1,expected_total+1)): return result
    grouped={}
    for item in records:
        if not isinstance(item,dict) or item.get('kind')!='cdm': continue
        sid=item.get('spellID'); cat=item.get('flags'); cooldown=item.get('cooldownID')
        if type(sid) is not int or sid<=0 or type(cat) is not int or cat not in range(4) or type(cooldown) is not int or cooldown<=0: continue
        bucket='cdm_buff' if cat>=2 else 'cdm_cooldown'
        grouped.setdefault((bucket,sid),[]).append(item)
    for (bucket,sid),items in grouped.items():
        if len(items)!=1: continue
        item=items[0]; stamp=item.get('observed_at'); value=item.get('value'); quality=item.get('quality')
        if item.get('enabled') is not True or type(value) is not bool: continue
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5: continue
        if quality=='NATIVE_VISUAL' and ((item.get('flags'),item.get('cooldownID'),sid) not in VERIFIED_CDM_VISUAL or value is not True): continue
        if quality not in ('PUBLIC','NATIVE_VISUAL'): continue
        result[bucket][sid]=value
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

def _bool(value):
    return value if type(value) is bool else None

def _and(values):
    if False in values: return False
    return None if None in values else True

def condition(c, row, state):
    kind=c.get('kind'); value=None
    if kind=='combat': value=_bool(state.get('combat'))
    elif kind=='moving': value=_bool(state.get('moving'))
    elif kind=='usable': value=_bool(state.get('usable',{}).get(row.get('spellID')))
    elif kind=='cooldown': value=_bool(state.get('cooldown_active',{}).get(row.get('spellID')))
    elif kind in ('cdmBuff','cdmCooldown'):
        key='cdm_buff' if kind=='cdmBuff' else 'cdm_cooldown'
        value=_bool(state.get(key,{}).get(c.get('spellID') or row.get('spellID')))
    else: return None, '条件未接入公开观察：'+str(kind)
    if value is None: return None, '公开状态未知：'+str(kind)
    expected=c.get('value',True)
    if type(expected) is not bool: return None, '条件值无效：'+str(kind)
    return value==expected, ''

def evaluate_row(row,state):
    if row.get('enabled',True) is False: return False,'条目已停用'
    if type(row.get('enabled',True)) is not bool: return None,'条目启用状态未知'
    try: strategies=sequence(row.get('strategies') or {},8)
    except ValueError: return None,'策略格式未知'
    use=[]; skip=[]; reasons=[]
    for strategy in strategies.values():
        if not isinstance(strategy,dict) or strategy.get('mode') not in ('use','skip'): return None,'策略类型未知'
        try: conditions=sequence(strategy.get('conditions'),8)
        except ValueError: return None,'条件格式未知'
        if not conditions: return None,'策略条件为空'
        results=[]
        for c in conditions.values():
            if not isinstance(c,dict): return None,'条件格式未知'
            result,reason=condition(c,row,state); results.append(result)
            if reason: reasons.append(reason)
        (use if strategy['mode']=='use' else skip).append(_and(results))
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
