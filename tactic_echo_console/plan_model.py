"""独立方案草稿操作；不执行策略、不修改原始配置文件。"""
import copy
import math

CONDITION_KINDS={'arcaneBlastStacks','comboPoints','lossOfControl','usable','range','distance','moving','enemies','cdmCooldown','cdmBuff','auraPresence','cooldown','combat','targetType','targetClassification','targetCreatureType','targetIsPlayer','targetDead','learned','succeeded','nearbyEnemies','health','resource','mana','targetHealth','targetCasting','targetInterruptible','targetCastDuration','targetCastRemaining','selfDispellable','targetDispellable'}
LEGACY_FIELDS={'requireReady','moving','activity','experimentalEnemies','enemyMin','enemyMax','manaOp','manaValue','distanceOp','distanceValue','cdmKind','cdmState','cdmSpellID'}

def set_legacy(row,changes):
    if set(changes)-LEGACY_FIELDS: raise ValueError('旧字段不支持编辑')
    result=copy.deepcopy(row)
    for key,value in changes.items():
        if value is None: result.pop(key,None)
        else: result[key]=value
    for key in ('requireReady','experimentalEnemies'):
        if key in result and type(result[key]) is not bool: raise ValueError('旧条件开关无效')
    for key,allowed in (('moving',('any','yes','no')),('activity',('any','active','inactive')),('cdmKind',('none','buff','cooldown')),('cdmState',('active','inactive')),('manaOp',('any','lt','le','eq','ne','ge','gt')),('distanceOp',('any','lt','le','eq','ne','ge','gt'))):
        if key in result and result[key] not in allowed: raise ValueError('旧条件选项无效：'+key)
    for key,limit in (('enemyMin',40),('enemyMax',40),('manaValue',100),('distanceValue',2000),('cdmSpellID',16777215)):
        n=result.get(key)
        if n is not None and (type(n) not in (int,float) or not math.isfinite(n) or n<0 or n>limit or (key in ('enemyMin','enemyMax','cdmSpellID') and n%1!=0) or (key=='cdmSpellID' and n==0)): raise ValueError('旧条件数值无效：'+key)
    if result.get('enemyMin',0)>result.get('enemyMax',40): raise ValueError('敌人数下限大于上限')
    for prefix in ('mana','distance'):
        if result.get(prefix+'Op','any')!='any' and result.get(prefix+'Value') is None: raise ValueError('比较条件需要填写数值')
    return result

def sequence(value,limit):
    if not isinstance(value,dict) or len(value)>limit or any(type(k) is not int for k in value) or sorted(value)!=list(range(1,len(value)+1)):
        raise ValueError('列表索引不连续或超过容量，已保留原数据')
    return value

def set_fields(row,fields):
    if not isinstance(row,dict): raise ValueError('条目格式无效')
    allowed={'enabled','repeatCount','usagePolicy','skipUnavailable','targetMode'}
    if set(fields)-allowed: raise ValueError('包含不可编辑字段')
    result=copy.deepcopy(row)
    for key,value in fields.items():
        if key in ('enabled','skipUnavailable') and type(value) is not bool: raise ValueError('开关值无效')
        if key=='repeatCount' and (type(value) is not int or not 1<=value<=99): raise ValueError('使用次数必须为1～99')
        if key=='repeatCount' and row.get('spellID')==6603 and value!=1: raise ValueError('自动攻击使用次数只能为1')
        if key=='usagePolicy' and value not in ('always','target','combat'): raise ValueError('使用轮次无效')
        if key=='targetMode' and value not in ('auto','self','friendly','enemy','ground'): raise ValueError('目标方式无效')
        result[key]=value
    return result

def set_behavior(row,changes):
    current=copy.deepcopy(row.get('behavior') or {})
    if not isinstance(current,dict): raise ValueError('触发字段格式未知')
    allowed={'trigger','scope','emergency','after','preempt','preemptChannel','outsideCombat'}
    if set(changes)-allowed: raise ValueError('包含不可编辑触发字段')
    current.update(changes)
    if current.get('trigger','continuous') not in ('continuous','edge','target','combat'): raise ValueError('触发方式无效')
    if current.get('scope','entry') not in ('entry','spell'): raise ValueError('额度范围无效')
    if current.get('after','resume') not in ('resume','exit'): raise ValueError('恢复方式无效')
    for key in ('emergency','preempt','preemptChannel','outsideCombat'):
        if key in current and type(current[key]) is not bool: raise ValueError('触发开关无效')
    if current.get('scope')=='spell' and (current.get('trigger')=='edge' or row.get('group')): raise ValueError('技能组与条件重触发只能使用本条目额度')
    if current.get('preemptChannel') and not current.get('preempt'): raise ValueError('允许打断引导前须开启抢占')
    result=copy.deepcopy(row); result['behavior']=current; return result

def group_steps(row):
    group=row.get('group')
    if not isinstance(group,dict): raise ValueError('当前条目不是技能组')
    return sequence(group.get('steps'),36)

def replace_group(row,changes,steps):
    original=row.get('group')
    if not isinstance(original,dict): raise ValueError('当前条目不是技能组')
    allowed={'name','rounds','maintain','adoptCurrentCast','exit'}
    if set(changes)-allowed: raise ValueError('包含不可编辑组字段')
    group=copy.deepcopy(original); group.update(changes); sequence(steps,36)
    if not steps: raise ValueError('技能组至少需要一个步骤')
    if not isinstance(group.get('name'),str) or not 1<=len(group['name'].encode('utf-8'))<=64 or any(ord(c)<32 or c=='|' for c in group['name']): raise ValueError('技能组名称无效')
    if type(group.get('rounds',1)) is not int or not 1<=group.get('rounds',1)<=99: raise ValueError('组循环次数必须为1～99')
    if group.get('exit','next') not in ('next','stop'): raise ValueError('组退出方式无效')
    for key in ('maintain','adoptCurrentCast'):
        if key in group and type(group[key]) is not bool: raise ValueError('技能组开关无效：'+key)
    if any(not isinstance(x,dict) or 'group' in x for x in steps.values()): raise ValueError('组内条目无效或包含嵌套组')
    group['steps']=copy.deepcopy(steps); result=copy.deepcopy(row); result['group']=group
    first=next((step for step in steps.values() if step.get('enabled',True) is not False),next(iter(steps.values()),None))
    result['spellID']=first.get('spellID',0) if first else 0
    if 'matchIDs' in result: result['matchIDs']=copy.deepcopy(first.get('matchIDs',{})) if first else {}
    if 'name' in result: result['name']=group['name']
    if not first or first.get('unverified'): result['unverified']=True
    else: result.pop('unverified',None)
    return result

def replace_strategies(row,strategies):
    sequence(strategies,8)
    previous=[c for strategy in (row.get('strategies') or {}).values() if isinstance(strategy,dict) for c in (strategy.get('conditions') or {}).values()]
    for strategy in strategies.values():
        if not isinstance(strategy,dict) or strategy.get('mode') not in ('use','skip'): raise ValueError('策略类型无效')
        conditions=sequence(strategy.get('conditions'),8)
        if not conditions: raise ValueError('每条策略至少需要一个条件')
        for condition in conditions.values():
            if not isinstance(condition,dict): raise ValueError('条件格式无效')
            kind=condition.get('kind')
            if kind not in CONDITION_KINDS and kind!='internalCooldown' and condition not in previous: raise ValueError('不能新建已删除或未知条件')
    result=copy.deepcopy(row); result['strategies']=copy.deepcopy(strategies); return result

def set_internal_cd(row,seconds):
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<=seconds<=86400: raise ValueError('人工内置CD须为0～86400秒')
    result=copy.deepcopy(row); strategies=copy.deepcopy(result.get('strategies') or {})
    sequence(strategies,8); clean=[]
    for strategy in strategies.values():
        if not isinstance(strategy,dict): raise ValueError('策略格式未知')
        conditions=sequence(strategy.get('conditions'),8)
        remain=[copy.deepcopy(c) for c in conditions.values() if not (isinstance(c,dict) and c.get('kind')=='internalCooldown')]
        if remain:
            strategy['conditions']={i+1:c for i,c in enumerate(remain)}; clean.append(strategy)
        elif set(strategy)-{'mode','conditions'}:
            raise ValueError('人工CD所在策略含未知字段，无法安全删除')
    if seconds>0:
        carrier=next((s for s in clean if len(s['conditions'])<8),None)
        if carrier is None:
            if len(clean)>=8: raise ValueError('策略容量已满，无法设置人工CD')
            carrier={'mode':'use','conditions':{}}; clean.append(carrier)
        carrier['conditions'][len(carrier['conditions'])+1]={'kind':'internalCooldown','threshold':seconds}
    result['strategies']={i+1:s for i,s in enumerate(clean)}
    return result
