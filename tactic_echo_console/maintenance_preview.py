"""增益维护只读预览：缺乏公开证据时保留未知，不执行输入。"""
from plan_model import sequence
from strategy_validation import clean_condition
from condition_capabilities import CONDITION_CAPABILITIES
from qualification_policy import UNKNOWN_PASS_CONDITIONS
from band_selection import band_in_range
import math

def cdm_state(records,now,expected_total=None,*,public_only=False,allow_native_visual=False):
    """按精确分类／冷却 ID读取 CDM；原生颜色仅在调用方显式授权时进入策略。"""
    result={'cdm_buff':{},'cdm_cooldown':{},'cdm_identity':{},'cdm_identity_spell':{},
            'cdm_buff_quality':{},'cdm_cooldown_quality':{},'cdm_identity_quality':{},
            'cdm_buff_reason':{},'cdm_cooldown_reason':{},'cdm_identity_reason':{}}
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
        # AP 原因码 8 表示游戏端已按精确目录身份写入颜色；桌面观察器还要求
        # 同一槽位身份与颜色跨三个不同 AP 序号稳定。PUBLIC 消费者拒绝此来源；
        # 上层来源能力表授权后才读取 NATIVE_VISUAL，且质量不会改标为 PUBLIC。
        if quality in ('OBSERVATION_ONLY','NATIVE_VISUAL'):
            if not allow_native_visual or item.get('reason')!=8: return None,None
            quality='NATIVE_VISUAL'
        if public_only and quality!='PUBLIC': return None,None
        if item.get('enabled') is not True or type(value) is not bool: return None,None
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5: return None,None
        return (value,quality) if quality in ('PUBLIC','NATIVE_VISUAL') else (None,None)
    for identity,items in identities.items():
        item=items[0] if len(items)==1 else None
        value,quality=observed_value(item) if item is not None else (None,None)
        if value is not None:
            result['cdm_identity'][identity]=value
            result['cdm_identity_quality'][identity]=quality
        result['cdm_identity_spell'][identity]=item.get('spellID') if item is not None else None
        result['cdm_identity_reason'][identity]=item.get('reason') if item is not None else '重复 CDM 身份'
    for (bucket,sid),items in grouped.items():
        item=items[0] if len(items)==1 else None
        value,quality=observed_value(item) if item is not None else (None,None)
        if value is not None:
            result[bucket][sid]=value
            quality_key=bucket+'_quality'
            result[quality_key][sid]=quality
        result[bucket+'_reason'][sid]=item.get('reason') if item is not None else '重复 CDM 法术身份'
    return result


def aura_presence_state(observations,now):
    """保留精确配置光环身份的自身有益存在状态；原生来源与质量原样保留。"""
    result={}
    if not isinstance(observations,(list,tuple)) or type(now) not in (int,float) or not math.isfinite(now): return result
    grouped={}
    for item in observations:
        if not isinstance(item,dict) or item.get('enabled') is not True: continue
        sid=item.get('spellID')
        if type(sid) is int and sid>0: grouped.setdefault(sid,[]).append(item)
    for sid,matches in grouped.items():
        if len(matches)!=1:
            result[sid]={'value':None,'source':'UNKNOWN','quality':'UNKNOWN','reason':'光环身份重复或冲突'}; continue
        item=matches[0]; value=item.get('value'); stamp=item.get('observed_at')
        source=item.get('source'); quality=item.get('quality')
        reason=''
        if (item.get('condition')!='presence' or item.get('unit')!='player'
              or item.get('filter')!='HELPFUL' or item.get('reason_code')!=9):
            value=None; reason='光环槽不是已就绪的自身有益存在观察'
        elif source!='NATIVE_VISUAL' or quality!='OBSERVATION_ONLY' or type(value) is not bool:
            value=None; reason='光环视觉状态未知'
        elif type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5:
            value=None; reason='光环观察已过期'
        result[sid]={'value':value,'source':source if source in ('NATIVE_VISUAL','PUBLIC','UNKNOWN') else 'UNKNOWN',
                     'quality':quality if quality in ('OBSERVATION_ONLY','PUBLIC','UNKNOWN') else 'UNKNOWN',
                     'observed_at':stamp,'reason':reason}
    return result

def aura_stack_state(observations,now):
    """把同一光环的连续阈值视觉观察聚合为精确层数；来源与质量原样保留。

    每条观察只表达“是否达到该阈值”；阈值必须从 1 连续、状态必须真在前假在后，
    全灭表示 0 层，任一未知或身份混杂都保留 UNKNOWN，不伪装成公开数值。
    """
    result={}
    if not isinstance(observations,(list,tuple)) or type(now) not in (int,float) or not math.isfinite(now): return result
    grouped={}
    for item in observations:
        if not isinstance(item,dict) or item.get('enabled') is not True: continue
        sid=item.get('spellID')
        if type(sid) is not int or sid<=0: continue
        if (item.get('condition')!='threshold' or item.get('reason_code')!=9
              or item.get('unit')!='player' or item.get('filter') not in ('HELPFUL','HARMFUL')
              or item.get('source')!='NATIVE_VISUAL' or item.get('quality')!='OBSERVATION_ONLY'):
            continue
        threshold=item.get('threshold')
        if type(threshold) is not int or threshold<1 or threshold>255: continue
        grouped.setdefault(sid,[]).append((threshold,item))
    for sid,items in grouped.items():
        thresholds=[entry[0] for entry in items]
        filters={entry[1].get('filter') for entry in items}
        base={'value':None,'source':'UNKNOWN','quality':'UNKNOWN','reason':'',
              'thresholds':tuple(sorted(thresholds))}
        if len(set(thresholds))!=len(thresholds):
            result[sid]=dict(base,reason='同一光环存在重复阈值观察'); continue
        if len(filters)!=1:
            result[sid]=dict(base,reason='同一光环混入增益与减益过滤'); continue
        if not 1<=len(thresholds)<=16 or sorted(thresholds)!=list(range(1,len(thresholds)+1)):
            result[sid]=dict(base,reason='光环阈值未从 1 连续配置'); continue
        stamps=[entry[1].get('observed_at') for entry in items]
        if any(type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5 for stamp in stamps):
            result[sid]=dict(base,reason='光环阈值观察已过期'); continue
        ordered=sorted(items,key=lambda entry:entry[0])
        values=[_bool(entry[1].get('value')) for entry in ordered]
        if any(value is None for value in values):
            result[sid]=dict(base,reason='光环视觉状态未知'); continue
        stacks=0; seen_false=False; broken=False
        for value in values:
            if value is True:
                if seen_false: broken=True; break
                stacks+=1
            else:
                seen_false=True
        if broken:
            result[sid]=dict(base,reason='光环阈值层数顺序错乱'); continue
        result[sid]={'value':stacks,'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY',
                     'observed_at':min(stamps),'reason':'','thresholds':tuple(sorted(thresholds)),
                     'filter':next(iter(filters))}
    return result

def dispel_state(observations, now):
    """保留自身／目标可驱散二态原生视觉观察；来源与质量原样保留。"""
    result={}
    if not isinstance(observations,(list,tuple)) or type(now) not in (int,float) or not math.isfinite(now): return result
    for item in observations:
        if not isinstance(item,dict): continue
        unit=item.get('unit')
        if unit not in ('self','target') or unit in result: continue
        value=item.get('value'); stamp=item.get('observed_at')
        source=item.get('source'); quality=item.get('quality'); why=item.get('reason')
        reason=''
        if source!='NATIVE_VISUAL' or quality!='OBSERVATION_ONLY' or type(value) is not bool:
            value=None; reason='可驱散视觉状态未知：'+str(why or '颜色不可确认')
        elif type(stamp) not in (int,float) or not math.isfinite(stamp) or now<stamp or now-stamp>0.5:
            value=None; reason='可驱散视觉观察已过期'
        elif why not in ('OK',''):
            value=None; reason='可驱散观察无效：'+str(why)
        result[unit]={'value':value,'source':source if source in ('NATIVE_VISUAL','UNKNOWN') else 'UNKNOWN',
                      'quality':quality if quality in ('OBSERVATION_ONLY','UNKNOWN') else 'UNKNOWN',
                      'observed_at':stamp,'reason':reason}
    return result

def _bool(value):
    return value if type(value) is bool else None

def _and(values):
    if False in values: return False
    return None if None in values else True

def _or(values):
    if True in values: return True
    return None if None in values else False

def _interval_in_range(low,high,minimum,maximum):
    """有界区间与条件阈值的三态比较；完全在内为真、完全在外为假、交叉为未知。"""
    if (any(type(v) not in (int,float) or not math.isfinite(v) for v in (low,high))
            or any(v is not None and (type(v) not in (int,float) or not math.isfinite(v))
                   for v in (minimum,maximum))):
        return None
    if (minimum is not None and high<minimum) or (maximum is not None and low>maximum): return False
    if (minimum is None or low>=minimum) and (maximum is None or high<=maximum): return True
    return None

def _configured_cdm_dependency(c,state):
    """Format 10 状态必须对应唯一、启用的 TEFN CDM 配置项。"""
    if state.get('source')!='format10_observed_conditions': return None
    if state.get('configured_cdm_valid') is not True:
        return 'CDM 依赖未满足：TEFN 观察配置分页缺失、过期或不完整'
    configured=state.get('configured_cdm_entries')
    if not isinstance(configured,(list,tuple)):
        return 'CDM 依赖未满足：TEFN 配置身份未知'
    kind=c.get('kind'); allowed=(2,3) if kind=='cdmBuff' else (0,1)
    cooldown=c.get('cooldownID'); category=c.get('cdmCategory')
    tooltip=c.get('cdmSpellID'); legacy=c.get('spellID')
    matches=[]; disabled=[]
    for item in configured:
        if not isinstance(item,dict) or item.get('kind')!='cdm': continue
        item_category=item.get('flags',item.get('category'))
        item_cooldown=item.get('cooldownID'); item_spell=item.get('spellID')
        if type(item_category) is not int or type(item_cooldown) is not int:
            continue
        if item_spell is not None and type(item_spell) is not int:
            continue
        if item_category not in allowed: continue
        matched=False
        if cooldown is not None:
            matched=item_category==category and item_cooldown==cooldown
            if matched and tooltip is not None: matched=item_spell==tooltip
        elif tooltip is not None:
            matched=item_spell==tooltip
        elif legacy is not None:
            matched=(item_spell==legacy or (item_spell is None and item_cooldown==legacy))
        if not matched: continue
        (matches if item.get('enabled') is True else disabled).append(item)
    if len(matches)>1:
        return 'CDM 依赖未满足：TEFN 存在重复的分类／冷却 ID 配置'
    if not matches:
        if disabled: return 'CDM 依赖未满足：对应 TEFN CDM 观察项已停用'
        return 'CDM 依赖未满足：TEFN 未配置唯一匹配的已启用观察项'
    return None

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
    capability=CONDITION_CAPABILITIES.get(kind)
    if capability is None: return None,'未登记的策略条件：'+str(kind)
    if capability['classes']:
        class_token=state.get('class_token')
        if class_token is None:
            return None,'职业身份未知，不能确认该条件适用于当前角色'
        if class_token not in capability['classes']:
            return None,'职业限制：该条件仅适用于 '+'、'.join(capability['classes'])
    if capability['status'] in ('UNSUPPORTED','LEGACY'):
        return None,capability['reason'] or ('条件尚未实现：'+str(kind))
    mode=state.get('evaluation_mode')
    if mode and mode not in capability['modes']:
        if kind=='auraPresence': return None,'光环来源 NATIVE_VISUAL／OBSERVATION_ONLY；当前模式不消费该观察（仅供观察）'
        return None,'当前模式未接入该条件：'+str(kind)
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
        if state.get('allow_native_aura') is not True:
            return None,'auraPresence 来源为 NATIVE_VISUAL／OBSERVATION_ONLY，仅供观察；当前运行路径未获实验策略授权'
        sid=c.get('spellID')
        if type(sid) is not int or sid<=0:
            return None,'光环条件必须指定独立的观察 SpellID；不会用派发技能 ID 推断'
        if c.get('min') is not None or c.get('max') is not None:
            # 层数范围：读取聚合后的连续阈值结果，来源与质量保持观察标签。
            record=state.get('aura_stacks',{}).get(sid)
            if not isinstance(record,dict):
                return None,'光环层数未知：没有连续阈值观察槽'
            if record.get('source')!='NATIVE_VISUAL' or record.get('quality')!='OBSERVATION_ONLY':
                return None,'光环层数未知：来源或质量不符合要求'
            value=record.get('value')
            if type(value) is not int or value<0:
                return None,'光环层数未知：'+str(record.get('reason') or '阈值状态不可确认')
            low,high=c.get('min'),c.get('max')
            if any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in (low,high)):
                return None,'光环层数条件参数无效'
            result=(low is None or value>=low) and (high is None or value<=high)
            return result,'光环层数来源 NATIVE_VISUAL／OBSERVATION_ONLY'
        record=state.get('aura_presence',{}).get(sid)
        if not isinstance(record,dict):
            return None,'光环 NATIVE_VISUAL 状态未知：没有唯一且启用的观察槽'
        if record.get('source')!='NATIVE_VISUAL' or record.get('quality')!='OBSERVATION_ONLY':
            return None,'光环 NATIVE_VISUAL 状态未知：来源或质量不符合要求'
        value=_bool(record.get('value'))
        if value is None:
            return None,'光环 NATIVE_VISUAL 状态未知：'+str(record.get('reason') or '颜色不可确认')
        expected=c.get('value')
        if type(expected) is not bool: return None,'光环条件值无效'
        return value==expected,'光环来源 NATIVE_VISUAL'
    elif kind in ('selfDispellable','targetDispellable'):
        unit='self' if kind=='selfDispellable' else 'target'
        if state.get('allow_native_dispel') is not True:
            return None,'可驱散来源 NATIVE_VISUAL／OBSERVATION_ONLY；当前模式未授权'
        if mode=='maintenance' and unit=='target':
            return None,'目标可驱散观察不进入增益维护入口'
        record=state.get('dispel_observation',{}).get(unit)
        if not isinstance(record,dict):
            return None,'可驱散观察未知：缺少对应原生视觉格'
        if record.get('source')!='NATIVE_VISUAL' or record.get('quality')!='OBSERVATION_ONLY':
            return None,'可驱散观察未知：来源或质量不符合要求'
        value=_bool(record.get('value'))
        if value is None:
            return None,'可驱散观察未知：'+str(record.get('reason') or '颜色不可确认')
        expected=c.get('value')
        if type(expected) is not bool: return None,'可驱散条件值无效'
        return value==expected,'可驱散来源 NATIVE_VISUAL'
    elif kind=='targetType':
        target=state.get('target_type')
        if target is None or target is False: return None,'公开状态未知：targetType'
        return target==c.get('target'),''
    elif kind in ('targetClassification','targetCreatureType','targetIsPlayer','targetDead'):
        details=state.get('target_details')
        if not isinstance(details,dict): return None,'公开状态未知：'+kind
        key={'targetClassification':'classification','targetCreatureType':'creature_type',
             'targetIsPlayer':'is_player','targetDead':'dead'}[kind]
        observed=details.get(key)
        if kind in ('targetClassification','targetCreatureType'):
            field='classification' if kind=='targetClassification' else 'creatureType'
            allowed=dict(capability['values'] or ())
            expected=c.get(field)
            if type(expected) is not str or expected not in allowed: return None,'条件参数无效：'+kind
            if type(observed) is not str or observed not in allowed: return None,'公开状态未知：'+kind
            return observed==expected,''
        value=_bool(observed)
        if value is None: return None,'公开状态未知：'+kind
    elif kind=='distance':
        if c.get('op') is not None:
            result=distance_compare(state,c.get('op'),c.get('threshold'))
        else:
            lower=True if c.get('min') is None else distance_compare(state,'ge',c.get('min'))
            upper=True if c.get('max') is None else distance_compare(state,'le',c.get('max'))
            result=_and([lower,upper])
        return result,'' if result is not None else '公开状态未知：distance'
    elif kind in ('nearbyEnemies','rangedEnemies'):
        radius=c.get('radius') or 10
        if radius not in CONDITION_CAPABILITIES['nearbyEnemies']['radius_options']:
            return None,'公开观察未提供 %s 码半径计数；仅支持 %s 码' % (
                radius,'、'.join(str(value) for value in CONDITION_CAPABILITIES['nearbyEnemies']['radius_options']))
        records=state.get('nearby_enemies',{}); record=records.get(radius) if isinstance(records,dict) else None
        if not isinstance(record,dict) or record.get('state')!='PUBLIC_BOUNDS': return None,'公开状态未知：'+kind
        low,high,minimum,maximum=record.get('lower'),record.get('upper'),c.get('min'),c.get('max')
        if any(type(v) not in (int,float) or not math.isfinite(v) for v in (low,high)) or low<0 or high>40 or low>high or any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in (minimum,maximum)):
            return None,'公开状态未知：'+kind
        if (minimum is not None and high<minimum) or (maximum is not None and low>maximum): return False,''
        if (minimum is None or low>=minimum) and (maximum is None or high<=maximum): return True,''
        return None,'公开状态未知：'+kind
    elif kind in ('health','resource','mana','targetHealth'):
        if state.get('allow_native_bands') is not True:
            return None,'生命／资源档位来源为 NATIVE_VISUAL／OBSERVATION_ONLY；当前模式不消费该观察'
        key={'health':'health','resource':'resource','mana':'mana','targetHealth':'target_health'}[kind]
        records=state.get('bands'); record=records.get(key) if isinstance(records,dict) else None
        if not isinstance(record,dict): return None,'公开状态未知：'+kind
        if record.get('source')!='NATIVE_VISUAL' or record.get('quality')!='OBSERVATION_ONLY':
            return None,'生命／资源档位来源或质量不符合要求：'+kind
        low,high=record.get('low'),record.get('high')
        minimum,maximum=c.get('min'),c.get('max')
        if (any(type(v) not in (int,float) or not math.isfinite(v) for v in (low,high))
                or low<0 or high>100 or low>=high
                or any(v is not None and (type(v) not in (int,float) or not math.isfinite(v) or v<0 or v>100)
                       for v in (minimum,maximum))):
            return None,'公开状态未知：'+kind
        result=band_in_range(low,high,record.get('upper_exclusive') is True,minimum,maximum)
        return result,('档位来源 NATIVE_VISUAL／OBSERVATION_ONLY' if result is True
                       else '' if result is False else '公开状态未知：'+kind)
    elif kind in ('targetCasting','targetInterruptible','targetCastDuration','targetCastRemaining'):
        if state.get('allow_native_casts') is not True:
            return None,'目标施法观察来源为 NATIVE_VISUAL／OBSERVATION_ONLY；当前模式不消费该观察'
        obs=state.get('cast_observation')
        if not isinstance(obs,dict): return None,'公开状态未知：'+kind
        source_reason='施法来源 NATIVE_VISUAL／OBSERVATION_ONLY'
        if kind=='targetCasting':
            status=obs.get('目标状态')
            if status not in ('施法','引导','空闲'): return None,'目标施法状态未知'
            value=status in ('施法','引导')
            expected=c.get('value')
            if type(expected) is not bool: return None,'条件值无效：'+kind
            return value==expected,source_reason
        if kind=='targetInterruptible':
            value=_bool(obs.get('目标可打断'))
            if value is None: return None,'目标可打断状态未知'
            expected=c.get('value')
            if type(expected) is not bool: return None,'条件值无效：'+kind
            return value==expected,source_reason
        bounds=obs.get('目标总时长' if kind=='targetCastDuration' else '目标剩余')
        if not isinstance(bounds,(list,tuple)) or len(bounds)!=2: return None,'公开状态未知：'+kind
        low,high=bounds; minimum,maximum=c.get('min'),c.get('max')
        if (any(type(v) not in (int,float) or not math.isfinite(v) for v in (low,high))
                or low<0 or high>10 or low>high
                or any(v is not None and (type(v) not in (int,float) or not math.isfinite(v) or v<0 or v>10)
                       for v in (minimum,maximum))):
            return None,'公开状态未知：'+kind
        result=_interval_in_range(low,high,minimum,maximum)
        return result,(source_reason if result is True else '' if result is False else '公开状态未知：'+kind)
    elif kind=='enemies':
        bounds=state.get('enemy_bounds')
        minimum,maximum=c.get('min'),c.get('max')
        if isinstance(bounds,dict) and bounds.get('state')=='PUBLIC_BOUNDS':
            low,high=bounds.get('lower'),bounds.get('upper')
            if (any(type(v) not in (int,float) or not math.isfinite(v) for v in (low,high))
                    or low<0 or high>40 or low>high
                    or any(v is not None and (type(v) not in (int,float) or not math.isfinite(v))
                           for v in (minimum,maximum))):
                return None,'公开状态未知：enemies'
            result=_interval_in_range(low,high,minimum,maximum)
            return result,'' if result is not None else '公开状态未知：enemies'
        # 兼容直接注入精确人数的旧调用方；区间不可确认时仍保持未知。
        value=state.get('enemy_count')
        if type(value) not in (int,float) or not math.isfinite(value): return None,'公开状态未知：enemies'
        if any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in (minimum,maximum)):
            return None,'条件参数无效：enemies'
        return (minimum is None or value>=minimum) and (maximum is None or value<=maximum),''
    elif kind=='comboPoints':
        if state.get('class_token')!='ROGUE': return None,'职业身份未知：comboPoints'
        obs=state.get('combo_point_observation')
        if not isinstance(obs,dict) or obs.get('source')!='PUBLIC' or obs.get('quality')!='PUBLIC' or obs.get('class_token')!='ROGUE':
            return None,'公开状态未知：comboPoints'
        value=obs.get('value')
        if type(value) is not int or not 0<=value<=10: return None,'公开状态未知：comboPoints'
        low,high=c.get('min'),c.get('max')
        if any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in (low,high)): return None,'条件参数无效：comboPoints'
        result=(low is None or value>=low) and (high is None or value<=high)
        return result,('连击点来源 PUBLIC' if result else '')
    elif kind=='arcaneBlastStacks':
        value=state.get('arcane_blast_stacks')
        if type(value) not in (int,float) or not math.isfinite(value):
            return None,'公开状态未知：'+kind
        low,high=c.get('min'),c.get('max')
        if any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in (low,high)): return None,'条件参数无效：'+kind
        return (low is None or value>=low) and (high is None or value<=high),''
    elif kind in ('cdmBuff','cdmCooldown'):
        dependency_reason=_configured_cdm_dependency(c,state)
        if dependency_reason: return None,dependency_reason
        key='cdm_buff' if kind=='cdmBuff' else 'cdm_cooldown'
        quality=None; unknown_reason=None
        if c.get('cooldownID') is not None:
            category=c.get('cdmCategory'); allowed=(2,3) if kind=='cdmBuff' else (0,1)
            identity=(category,c.get('cooldownID'))
            linked_spell=state.get('cdm_identity_spell',{}).get(identity)
            if category not in allowed:
                value=None; unknown_reason='CDM 类别与条件类型不匹配'
            elif c.get('cdmSpellID') is not None and linked_spell!=c.get('cdmSpellID'):
                value=None; unknown_reason='CDM 观察项与提示框 SpellID 不匹配'
            else:
                value=_bool(state.get('cdm_identity',{}).get(identity))
            quality=state.get('cdm_identity_quality',{}).get(identity)
            if unknown_reason is None: unknown_reason=state.get('cdm_identity_reason',{}).get(identity)
        elif c.get('cdmSpellID') is not None:
            observed_id=c.get('cdmSpellID'); allowed=(2,3) if kind=='cdmBuff' else (0,1)
            matches=[identity for identity,spell in state.get('cdm_identity_spell',{}).items()
                     if identity[0] in allowed and spell==observed_id]
            if len(matches)==1:
                identity=matches[0]
                value=_bool(state.get('cdm_identity',{}).get(identity))
                quality=state.get('cdm_identity_quality',{}).get(identity)
                unknown_reason=state.get('cdm_identity_reason',{}).get(identity)
            else:
                value=None
                unknown_reason=('CDM 提示框 SpellID 对应多个观察身份' if len(matches)>1 else
                                '当前 AP 观察中找不到该 CDM 提示框 SpellID')
        else:
            observed_id=c.get('spellID')
            if observed_id is None:
                return None,'CDM 条件观察身份未知：未指定观察身份，不会用当前派发技能 ID 推断'
            if observed_id not in state.get(key,{}):
                allowed=(2,3) if kind=='cdmBuff' else (0,1)
                matches=[identity for identity in state.get('cdm_identity',{})
                         if identity[1]==observed_id and identity[0] in allowed
                         and state.get('cdm_identity_spell',{}).get(identity) is None]
                if len(matches)==1:
                    identity=matches[0]
                    value=_bool(state.get('cdm_identity',{}).get(identity))
                    quality=state.get('cdm_identity_quality',{}).get(identity)
                    unknown_reason=state.get('cdm_identity_reason',{}).get(identity)
                else: value=None
            else:
                value=_bool(state.get(key,{}).get(observed_id or row.get('spellID')))
                quality=state.get(key+'_quality',{}).get(observed_id or row.get('spellID'))
                unknown_reason=state.get(key+'_reason',{}).get(observed_id or row.get('spellID'))
    else: return None, '条件未接入公开观察：'+str(kind)
    if value is None:
        if kind in ('cdmBuff','cdmCooldown') and type(unknown_reason) is int:
            if unknown_reason==6 and c.get('cooldownID') is not None:
                category=c.get('cdmCategory'); typed_id=c.get('cooldownID')
                aliases=[(identity,spell) for identity,spell in state.get('cdm_identity_spell',{}).items()
                         if identity[0]==category and spell==typed_id]
                if len(aliases)==1:
                    identity,_=aliases[0]
                    return None,('CDM 条件把 SpellID %s 填进冷却 ID；公开目录身份为分类 %s／冷却 ID %s'
                                 % (typed_id,identity[0],identity[1]))
            labels={1:'观察槽未启用',4:'CDM目录或状态API不可用',5:'CDM面板或颜色状态不可确认',
                    6:'CDM精确身份未能唯一匹配',8:'原生颜色尚未跨三个不同 AP 序号稳定，或当前路径不接受'}
            return None,'CDM 状态未知：%s（AP原因码 %s）' % (labels.get(unknown_reason,'观察结果不可用'),unknown_reason)
        if kind in ('cdmBuff','cdmCooldown') and unknown_reason:
            return None,'CDM 状态未知：'+str(unknown_reason)
        return None, '公开状态未知：'+str(kind)
    expected=c.get('value')
    if type(expected) is not bool: return None, '条件值无效：'+str(kind)
    source_reason='CDM 来源 NATIVE_VISUAL' if kind in ('cdmBuff','cdmCooldown') and quality=='NATIVE_VISUAL' else ''
    return value==expected, source_reason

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
    use=[]; skip=[]; reasons=[]; passed_unknown=set()
    for strategy in strategies.values():
        if not isinstance(strategy,dict) or strategy.get('mode') not in ('use','skip'): return None,'策略类型未知'
        try: conditions=sequence(strategy.get('conditions'),8)
        except ValueError: return None,'条件格式未知'
        if not conditions: return None,'策略条件为空'
        results=[]
        for c in conditions.values():
            if not isinstance(c,dict): return None,'条件格式未知'
            if c.get('kind')=='internalCooldown': continue
            try:
                normalized=clean_condition(c)
            except (ValueError,TypeError):
                return None,'条件配置无效'
            result,reason=condition(normalized,row,state)
            if result is None and normalized.get('kind') in UNKNOWN_PASS_CONDITIONS:
                # 用户要求：技能资格观察未知不否决策略；未知值仍保留在 State 中，
                # 这里只把该条件作为“无否决项”，不将 UNKNOWN 改写成 TRUE。
                passed_unknown.add(normalized['kind'])
                continue
            results.append(result)
            if reason: reasons.append(reason)
        group_result=_and(results) if results else (strategy['mode']=='use')
        (use if strategy['mode']=='use' else skip).append(group_result)
    source_reasons={reason for reason in reasons if reason.startswith(('CDM 来源 ','光环来源 ','档位来源 ','施法来源 ','连击点来源 ','可驱散来源 '))}
    source_detail='；'.join(sorted(source_reasons))
    notes=[]
    if source_detail: notes.append(source_detail)
    if passed_unknown:
        notes.append('技能资格条件未知按约束放行：'+', '.join(sorted(passed_unknown)))
    suffix='；'+'；'.join(notes) if notes else ''
    # 跳过策略任一组满足即拒绝；跳过状态未知时不授权。
    # 使用策略组间为 OR（组内仍为 AND）：任一组确定满足即通过，
    # 全部确定为 False 才拒绝，存在 UNKNOWN 且无 True 时保持未知。
    unknown_reason=next((reason for reason in reasons
                         if not reason.startswith(('CDM 来源 ','光环来源 ','档位来源 ','施法来源 ','连击点来源 ','可驱散来源 '))),'策略状态未知')
    if True in skip: return False,'跳过策略满足'+suffix
    if None in skip: return None,unknown_reason+suffix
    if not use or _or(use) is True: return True,'策略满足；仍需资格、优先级与运行门禁'+suffix
    if None in use: return None,unknown_reason+suffix
    return False,'使用策略未满足'+suffix

def preview(rows,state,enabled):
    if enabled is not True: return {'status':'DISABLED' if enabled is False else 'UNKNOWN','reason':'维护未启用或状态未知','rows':[]}
    try: sequence(rows,16)
    except ValueError: return {'status':'UNKNOWN','reason':'维护列表格式未知','rows':[]}
    trace=[]
    for i,row in rows.items():
        if not isinstance(row,dict): trace.append({'index':i,'result':None,'reason':'条目格式未知'}); continue
        result,reason=evaluate_row(row,state); trace.append({'index':i,'spellID':row.get('spellID'),'result':result,'reason':reason})
    return {'status':'PREVIEW','reason':'只读策略诊断，不代表技能可派发','rows':trace}
