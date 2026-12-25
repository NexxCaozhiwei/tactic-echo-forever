"""离线方案清洗模型；返回副本，不覆盖工作区原配置。"""
from strategy_validation import clean_behavior, clean_strategies

class GroupError(ValueError):
    def __init__(self,code): super().__init__(code); self.code=code

def _array(value,limit):
    if not isinstance(value,dict) or len(value)>limit or any(type(i) is not int for i in value) or sorted(value)!=list(range(1,len(value)+1)): raise ValueError('列表无效')
    return value

def _id(value):
    if type(value) not in (int,float) or value%1!=0 or not 1<=value<=2147483647: return None
    return int(value)

def _enabled(row):
    value=row.get('enabled')
    if value is not None and type(value) is not bool: raise ValueError('启用状态无效')
    return value is not False

def clean_group(raw):
    if not isinstance(raw,dict): raise GroupError('GROUP_INVALID')
    name=raw.get('name'); rounds=raw.get('rounds',1)
    if rounds is None: rounds=1
    if not isinstance(name,str) or not 1<=len(name.encode('utf-8'))<=64 or any(c=='|' or ord(c)<32 or ord(c)==127 for c in name): raise GroupError('GROUP_INVALID')
    if type(rounds) not in (int,float) or not 1<=rounds<=99 or rounds%1!=0: raise GroupError('GROUP_INVALID')
    try: steps=_array(raw.get('steps'),36)
    except ValueError: raise GroupError('GROUP_CAPACITY') from None
    if any(isinstance(row,dict) and row.get('group') is not None for row in steps.values()): raise GroupError('GROUP_NESTED')
    try: clean=clean_profile(steps,36)
    except ValueError: raise GroupError('GROUP_STEPS_INVALID') from None
    for key in ('maintain','adoptCurrentCast'):
        if raw.get(key) is not None and type(raw[key]) is not bool: raise GroupError('GROUP_POLICY_INVALID')
    exit_mode=raw.get('exit'); exit_mode='next' if exit_mode is None else exit_mode
    if exit_mode not in ('next','stop'): raise GroupError('GROUP_POLICY_INVALID')
    result={'name':name,'rounds':rounds,'steps':clean,'maintain':raw.get('maintain') is True,'exit':exit_mode}
    if raw.get('adoptCurrentCast') is True: result['adoptCurrentCast']=True
    return result

def clean_profile(raw,limit=16):
    rows=_array(raw,limit); result={}
    for i in sorted(rows):
        row=rows[i]
        if not isinstance(row,dict): raise ValueError('条目无效')
        behavior=clean_behavior(row)
        strategies=clean_strategies(row.get('strategies'))
        enabled=_enabled(row)
        if row.get('group') is not None:
            group=clean_group(row['group']); steps=group['steps']
            first=next((steps[k] for k in sorted(steps) if steps[k].get('enabled') is not False),steps.get(1))
            clean={'group':group,'name':group['name'],'spellID':first['spellID'] if first else 0,'matchIDs':first.get('matchIDs',{}) if first else {},'repeatCount':1,'usagePolicy':'always','enabled':enabled,'strategies':strategies or {}}
            if not first or first.get('unverified'): clean['unverified']=True
        else:
            raw_id=row.get('spellID'); sid=_id(raw_id); pending=row.get('unverified') is True and type(raw_id) in (int,float) and raw_id==0
            name=row.get('name'); ids=_array(row.get('matchIDs'),16)
            repeats=row.get('repeatCount'); repeats=1 if repeats is None else repeats
            policy=row.get('usagePolicy'); policy='always' if policy is None else policy
            if type(repeats) not in (int,float) or repeats%1!=0 or not 1<=repeats<=99 or policy not in ('always','target','combat'): raise ValueError('次数或策略无效')
            if (sid is None and not pending) or sid==7268 or not isinstance(name,str) or not 1<=len(name.encode('utf-8'))<=128 or (len(ids)==0 and not pending) or (pending and ids): raise ValueError('技能身份无效')
            matches={j:_id(ids[j]) for j in sorted(ids)}
            if any(not value or value==7268 for value in matches.values()): raise ValueError('匹配身份无效')
            clean={'name':name,'spellID':sid or 0,'matchIDs':matches,'repeatCount':1 if sid==6603 else repeats,'usagePolicy':policy,'skipUnavailable':sid!=6603 and row.get('skipUnavailable') is True,'enabled':enabled}
            if pending: clean['unverified']=True
            if strategies is not None: clean['strategies']=strategies
            mode=row.get('targetMode')
            if mode is not None:
                if mode not in ('auto','self','friendly','enemy','ground'): raise ValueError('目标模式无效')
                clean['targetMode']=mode
        if behavior is not None: clean['behavior']=behavior
        result[i]=clean
    return result
