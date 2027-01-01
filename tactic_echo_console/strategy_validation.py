"""与原版 Custom.CleanStrategies 对照的离线条件校验。"""
import math
import copy
from condition_capabilities import CONDITION_CAPABILITIES, supported_kinds

KINDS=set(supported_kinds())
FIELDS={'kind','value','min','max','spellID','cdmSpellID','cooldownID','cdmCategory','op','threshold','target','radius','control','classification','creatureType'}
RANGES={kind:item['limits'] for kind,item in CONDITION_CAPABILITIES.items() if item['limits'] is not None}

def _number(v): return type(v) in (int,float) and math.isfinite(v)

def _sequence(value,limit):
    if not isinstance(value,dict) or len(value)>limit or any(type(k) is not int for k in value) or sorted(value)!=list(range(1,len(value)+1)):
        raise ValueError('策略列表索引或容量无效')
    return value

def clean_condition(raw):
    if not isinstance(raw,dict) or set(raw)-FIELDS or raw.get('kind') not in KINDS: raise ValueError('条件格式无效')
    kind=raw['kind']; out={'kind':kind}
    if kind=='internalCooldown':
        n=raw.get('threshold')
        if not _number(n) or not 0<n<=86400: raise ValueError('人工内置 CD 参数无效')
        out['threshold']=n
    elif kind in RANGES:
        op=raw.get('op'); threshold=raw.get('threshold')
        if op is not None:
            if kind!='distance' or op not in ('lt','le','eq','ne','ge','gt') or not _number(threshold) or not 0<=threshold<=2000: raise ValueError('距离比较无效')
            out.update(op=op,threshold=threshold)
        seconds=kind in ('targetCastDuration','targetCastRemaining')
        for key in ('min','max'):
            n=raw.get(key)
            if n is not None:
                if not _number(n) or not 0<=n<=RANGES[kind] or (kind!='distance' and not seconds and n%1!=0):
                    raise ValueError('条件范围无效')
                out[key]=n
        if not any(k in out for k in ('min','max','op')) or ('min' in out and 'max' in out and out['min']>out['max']): raise ValueError('条件范围缺失或倒置')
    elif kind=='targetType':
        # Custom.CleanStrategies 仅接受 enemy/friendly/self/none。
        # AP 虽能报告 neutral，原版普通 APL 不允许将它保存为条件参数。
        if raw.get('target') not in ('enemy','friendly','self','none'): raise ValueError('目标类型无效')
        out['target']=raw['target']
    elif kind in ('targetClassification','targetCreatureType'):
        field='classification' if kind=='targetClassification' else 'creatureType'
        allowed=dict(CONDITION_CAPABILITIES[kind]['values'] or ())
        if raw.get(field) not in allowed: raise ValueError('目标详情条件值无效')
        out[field]=raw[field]
    elif kind=='auraPresence' and (raw.get('min') is not None or raw.get('max') is not None):
        # 光环层数范围：旧配置只有 value+spellID 仍走下面的存在性分支。
        # min/max 与 threshold 同源，AP 阈值上限为 255。
        for key in ('min','max'):
            n=raw.get(key)
            if n is not None:
                if not _number(n) or not 0<=n<=255 or n%1!=0: raise ValueError('光环层数范围无效')
                out[key]=int(n)
        if 'min' in out and 'max' in out and out['min']>out['max']: raise ValueError('光环层数范围倒置')
    else:
        if type(raw.get('value')) is not bool: raise ValueError('条件布尔值未知')
        out['value']=raw['value']
    if kind=='lossOfControl':
        if raw.get('control') not in ('any','stun','fear','confuse'): raise ValueError('控制类型无效')
        out['control']=raw['control']
    if kind in ('cdmCooldown','cdmBuff'):
        cooldown=raw.get('cooldownID'); category=raw.get('cdmCategory')
        cdm_spell=raw.get('cdmSpellID')
        if cdm_spell is not None:
            if not _number(cdm_spell) or cdm_spell%1!=0 or not 1<=cdm_spell<=2147483647: raise ValueError('CDM 提示框 SpellID 无效')
            out['cdmSpellID']=int(cdm_spell)
        if cooldown is not None or category is not None:
            if not _number(cooldown) or cooldown%1!=0 or not 1<=cooldown<=2147483647: raise ValueError('CDM 冷却 ID 无效')
            if type(category) is not int or category not in range(4): raise ValueError('CDM 分类无效')
            if (kind=='cdmBuff' and category not in (2,3)) or (kind=='cdmCooldown' and category not in (0,1)):
                raise ValueError('CDM 条件与观察分类不匹配')
            if raw.get('spellID') is not None: raise ValueError('CDM 条件不能同时使用旧式 SpellID 和精确 CDM 身份')
            out['cooldownID']=int(cooldown); out['cdmCategory']=category
    if kind in ('nearbyEnemies','rangedEnemies'):
        radius=raw.get('radius',10 if kind=='rangedEnemies' else None)
        if not _number(radius) or not 0<radius<=40: raise ValueError('半径无效')
        out['radius']=radius
    # rangedEnemies 的 spellID 在完成别名归一后一定被丢弃，不应先对它做
    # 身份校验；否则一个最终不存在的字段会让本可保存的旧配置报错。
    if kind in ('cdmCooldown','cdmBuff','auraPresence','cdmStacks','learned','succeeded') and raw.get('spellID') is not None:
        sid=raw['spellID']
        if not _number(sid) or sid%1!=0 or not 1<=sid<=2147483647: raise ValueError('技能身份无效')
        out['spellID']=int(sid)
    if kind=='rangedEnemies': out['kind']='nearbyEnemies'; out.pop('spellID',None)
    return out

def clean_strategies(raw):
    if raw is None: return None
    strategies=_sequence(raw,8); out={}
    for index in sorted(strategies):
        strategy=strategies[index]
        if not isinstance(strategy,dict) or set(strategy)-{'mode','conditions'} or strategy.get('mode') not in ('use','skip'):
            raise ValueError('策略类型无效')
        conditions=_sequence(strategy.get('conditions'),8)
        if not conditions: raise ValueError('策略条件为空')
        out[index]={'mode':strategy['mode'],'conditions':{i:clean_condition(conditions[i]) for i in sorted(conditions)}}
    return out

def clean_behavior(row):
    if not isinstance(row,dict): raise ValueError('条目无效')
    behavior=row.get('behavior')
    if behavior is None: return None
    fields={'trigger','scope','emergency','after','preempt','preemptChannel','outsideCombat'}
    if not isinstance(behavior,dict) or set(behavior)-fields: raise ValueError('触发行为无效')
    trigger=behavior.get('trigger') if behavior.get('trigger') is not None else 'continuous'
    scope=behavior.get('scope') if behavior.get('scope') is not None else 'entry'
    after=behavior.get('after') if behavior.get('after') is not None else 'resume'
    if trigger not in ('continuous','edge','target','combat') or scope not in ('entry','spell') or after not in ('resume','exit'): raise ValueError('触发行为无效')
    if scope=='spell' and (trigger=='edge' or row.get('group') is not None): raise ValueError('触发范围无效')
    for field in ('emergency','preempt','preemptChannel','outsideCombat'):
        if behavior.get(field) is not None and type(behavior[field]) is not bool: raise ValueError('触发开关无效')
    preempt=behavior.get('preempt') is True
    result={'trigger':trigger,'scope':scope,'emergency':behavior.get('emergency') is True,'after':after,'preempt':preempt,'preemptChannel':preempt and behavior.get('preemptChannel') is True}
    # 仅新增开启态才写入，保持旧配置与原版行为清洗结果逐字段一致。
    if behavior.get('outsideCombat') is True: result['outsideCombat']=True
    return result

def upgrade_legacy(raw):
    """镜像原版旧字段升级；返回副本以保护未保存草稿。"""
    if not isinstance(raw,dict): raise ValueError('策略条目无效')
    row=copy.deepcopy(raw); conditions=[]
    moving=row.get('moving')
    if moving and moving!='any': conditions.append({'kind':'moving','value':moving=='yes'}); row['moving']='any'
    activity=row.get('activity')
    if activity and activity!='any': conditions.append({'kind':'cooldown','value':activity=='active'}); row['activity']='any'
    op=row.get('distanceOp')
    if op and op!='any':
        item={'kind':'distance','op':op}
        if row.get('distanceValue') is not None: item['threshold']=row['distanceValue']
        conditions.append(item); row['distanceOp']='any'; row.pop('distanceValue',None)
    kind=row.get('cdmKind')
    if kind and kind!='none':
        item={'kind':'cdmBuff' if kind=='buff' else 'cdmCooldown','value':row.get('cdmState')=='active'}
        if row.get('cdmSpellID') is not None: item['spellID']=row['cdmSpellID']
        conditions.append(item); row['cdmKind']='none'; row.pop('cdmSpellID',None)
    if row.get('experimentalEnemies') and (row.get('enemyMin') is not None or row.get('enemyMax') is not None):
        item={'kind':'enemies'}
        for key,old in (('min','enemyMin'),('max','enemyMax')):
            if row.get(old) is not None: item[key]=row[old]
            row.pop(old,None)
        conditions.append(item)
    strategies=row.get('strategies')
    if strategies is None: strategies={}; row['strategies']=strategies
    if not isinstance(strategies,dict) or sorted(strategies)!=list(range(1,len(strategies)+1)): raise ValueError('策略列表无效')
    if conditions:
        if len(strategies)>=8: row['invalid']='CUSTOM_STRATEGY_CAPACITY'
        else: strategies[len(strategies)+1]={'mode':'use','conditions':{i+1:c for i,c in enumerate(conditions)}}
    return row
