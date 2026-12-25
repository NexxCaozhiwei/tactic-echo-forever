"""原版分享码的有限纯数据编解码，不执行输入或 Lua 代码。"""
import base64
import binascii
import math
import re
import zlib
from plan_model import sequence, CONDITION_KINDS

MAX_PAYLOAD=4*1024*1024
MAX_CODE=6*1024*1024
MANUAL={'name','spellID','matchIDs','unverified','repeatCount','usagePolicy','skipUnavailable','enabled','strategies','targetMode','behavior','group'}
APL={'spellID','enabled','strategies','targetMode','behavior','group','requireReady','moving','activity','experimentalEnemies','enemyMin','enemyMax','manaOp','manaValue','distanceOp','distanceValue','cdmKind','cdmState','cdmSpellID'}
GROUP={'name','rounds','steps','maintain','adoptCurrentCast','exit'}
CONDITION={'kind','value','min','max','spellID','op','threshold','target','radius','control'}

def _fields(value,allowed,where):
    if not isinstance(value,dict) or set(value)-allowed: raise ValueError(where+'含不支持的字段，无法无损转换为原版分享码')

def validate_plan(value):
    _fields(value,{'schema','class','source','name','rows'},'方案')
    if type(value.get('schema')) is not int or value.get('schema')!=1 or value.get('source') not in ('manual','apl') or value.get('class') not in {'MAGE','WARRIOR','PALADIN','HUNTER','ROGUE','PRIEST','SHAMAN','WARLOCK','DRUID','DEATHKNIGHT','MONK','DEMONHUNTER','EVOKER'}: raise ValueError('方案版本、职业或类型无效')
    name=value.get('name')
    if not isinstance(name,str) or not name.strip() or len(name.encode('utf-8'))>64 or any(ord(c)<32 or c=='|' for c in name): raise ValueError('方案名称无效')
    def rows(items,source,group=False):
        sequence(items,36 if group else 16)
        for row in items.values():
            _fields(row,MANUAL if source=='manual' else APL,'技能条目')
            if source=='apl' and any(k in row for k in ('requireReady','manaOp','manaValue')):
                raise ValueError('原版方案清洗会丢弃部分旧字段，请使用实验JSON保留')
            for field in ('enabled','unverified','skipUnavailable','requireReady','experimentalEnemies'):
                if field in row and type(row[field]) is not bool: raise ValueError('技能条目开关类型无效')
            if 'targetMode' in row and row['targetMode'] not in ('auto','self','friendly','enemy','ground'): raise ValueError('目标方式无效')
            sid=row.get('spellID')
            if type(sid) is not int or not 0<=sid<=16777215 or sid==7268 or (sid==0 and not row.get('group') and row.get('unverified') is not True): raise ValueError('技能精确ID无效')
            if 'group' in row:
                if group: raise ValueError('不支持嵌套技能组')
                g=row['group']; _fields(g,GROUP,'技能组')
                if not isinstance(g.get('name'),str) or not g['name'] or len(g['name'].encode('utf-8'))>64: raise ValueError('技能组名称无效')
                if type(g.get('rounds',1)) is not int or not 1<=g.get('rounds',1)<=99: raise ValueError('技能组轮数无效')
                if g.get('exit','next') not in ('next','stop') or any(type(g[k]) is not bool for k in ('maintain','adoptCurrentCast') if k in g): raise ValueError('技能组设置无效')
                rows(g.get('steps'),'manual',True)
                if 'targetMode' in row:
                    steps=g['steps']; first=next((step for step in steps.values() if step.get('enabled',True) is not False),next(iter(steps.values()),{}))
                    if source!='apl' or row['targetMode']!=first.get('targetMode'): raise ValueError('原版技能组会重算父级目标方式，请使用实验JSON保留')
            elif source=='manual':
                if not isinstance(row.get('name'),str) or not row['name']: raise ValueError('列表技能名称无效')
                matches=sequence(row.get('matchIDs'),16)
                if (sid!=0 and not matches) or (sid==0 and matches) or any(type(x) is not int or not 1<=x<=16777215 or x==7268 for x in matches.values()): raise ValueError('技能匹配ID无效')
                if type(row.get('repeatCount',1)) is not int or not 1<=row.get('repeatCount',1)<=99: raise ValueError('使用次数无效')
                if row.get('usagePolicy','always') not in ('always','target','combat'): raise ValueError('使用轮次无效')
            if 'behavior' in row:
                behavior=row['behavior']; _fields(behavior,{'trigger','scope','emergency','after','preempt','preemptChannel'},'触发设置')
                if behavior.get('trigger','continuous') not in ('continuous','edge','target','combat') or behavior.get('scope','entry') not in ('entry','spell') or behavior.get('after','resume') not in ('resume','exit') or any(type(behavior[k]) is not bool for k in ('emergency','preempt','preemptChannel') if k in behavior): raise ValueError('触发设置无效')
                if behavior.get('scope')=='spell' and (behavior.get('trigger')=='edge' or 'group' in row): raise ValueError('触发额度不适用于此条目')
                if behavior.get('preemptChannel') and not behavior.get('preempt'): raise ValueError('引导抢占需要先启用抢占')
            if 'strategies' in row:
                sequence(row['strategies'],8)
                for strategy in row['strategies'].values():
                    _fields(strategy,{'mode','conditions'},'策略')
                    if strategy.get('mode') not in ('use','skip'): raise ValueError('策略类型无效')
                    conditions=sequence(strategy.get('conditions'),8)
                    if not conditions: raise ValueError('策略条件为空')
                    for condition in conditions.values():
                        _fields(condition,CONDITION,'条件')
                        kind=condition.get('kind')
                        if kind not in CONDITION_KINDS|{'internalCooldown','rangedEnemies'}: raise ValueError('包含已删除或未知条件，请使用实验方案包保留')
                        if kind=='rangedEnemies': raise ValueError('原版会改写旧人数条件，请使用实验JSON保留')
                        allowed={'kind','threshold'} if kind=='internalCooldown' else {'kind','target'} if kind=='targetType' else {'kind','min','max','op','threshold'} if kind=='distance' else {'kind','min','max','radius'} if kind=='nearbyEnemies' else {'kind','min','max'} if kind in ('arcaneBlastStacks','comboPoints','enemies') else {'kind','value','control'} if kind=='lossOfControl' else {'kind','value','spellID'} if kind in ('cdmCooldown','cdmBuff','auraPresence','learned','succeeded') else {'kind','value'}
                        if set(condition)-allowed: raise ValueError('原版会清理条件中的附加字段，请使用实验JSON保留')
                        if kind=='internalCooldown':
                            n=condition.get('threshold')
                            if type(n) not in (int,float) or not math.isfinite(n) or not 0<n<=86400: raise ValueError('人工内置CD无效')
                        elif kind in ('arcaneBlastStacks','comboPoints','distance','enemies','nearbyEnemies','rangedEnemies'):
                            lo,hi=condition.get('min'),condition.get('max'); limit=2000 if kind=='distance' else 4 if kind=='arcaneBlastStacks' else 10 if kind=='comboPoints' else 40
                            for number in (lo,hi):
                                if number is not None and (type(number) not in (int,float) or not math.isfinite(number) or not 0<=number<=limit or (kind!='distance' and number%1!=0)): raise ValueError('范围条件数值无效')
                            if lo is not None and hi is not None and lo>hi: raise ValueError('范围条件上下限颠倒')
                            if lo is None and hi is None and not (kind=='distance' and condition.get('op') in ('lt','le','eq','ne','ge','gt') and type(condition.get('threshold')) in (int,float) and 0<=condition['threshold']<=2000): raise ValueError('范围条件缺少上下限')
                            if kind in ('nearbyEnemies','rangedEnemies') and (type(condition.get('radius',10)) not in (int,float) or not 0<condition.get('radius',10)<=40): raise ValueError('人数范围无效')
                        elif kind=='targetType':
                            if condition.get('target') not in ('enemy','friendly','self','none','neutral'): raise ValueError('目标类型无效')
                        elif type(condition.get('value')) is not bool: raise ValueError('条件值无效')
                        if kind=='lossOfControl' and condition.get('control') not in ('any','stun','fear','confuse'): raise ValueError('失控类型无效')
                        if 'spellID' in condition and (type(condition['spellID']) is not int or not 1<=condition['spellID']<=16777215): raise ValueError('条件观察ID无效')
    rows(value.get('rows'),value['source'])
    return value

def validate_policy(value):
    _fields(value,{'schema','class','strategies'},'策略包')
    plan={'schema':1,'class':value.get('class'),'source':'apl','name':'策略校验','rows':{1:{'spellID':1,'strategies':value.get('strategies')}}}
    if type(value.get('schema')) is not int or value.get('schema')!=1: raise ValueError('策略包版本无效')
    validate_plan(plan); return value

def validate_bundle(value):
    _fields(value,{'schema','class','plans','maintenance'},'整包')
    version=value.get('schema')
    if type(version) is not int or version not in (1,2) or (version==1 and 'maintenance' in value) or (version==2 and 'maintenance' not in value): raise ValueError('方案整包版本无效')
    plans=value.get('plans'); _fields(plans,{'manual','apl'},'整包来源')
    for source in ('manual','apl'):
        group=plans.get(source); _fields(group,{'single','multi','third'},'整包槽位')
        if set(group)!={'single','multi','third'}: raise ValueError('方案整包缺少方案槽位')
        for plan in group.values():
            validate_plan(plan)
            if plan['source']!=source or plan['class']!=value.get('class'): raise ValueError('方案整包职业或来源不一致')
    if version==2:
        maintenance=value['maintenance']; _fields(maintenance,{'rows'},'增益与紧急')
        plan={'schema':1,'class':value['class'],'source':'apl','name':'增益与紧急','rows':maintenance.get('rows')}
        validate_plan(plan)
        ids=[r.get('spellID') for r in plan['rows'].values()]
        if len(ids)!=len(set(ids)) or any(r.get('group') for r in plan['rows'].values()): raise ValueError('增益与紧急包含重复技能或技能组')
    return value

def serialize(value):
    out=bytearray(); seen=set(); nodes=0
    def write(v,depth):
        nonlocal nodes
        nodes+=1
        if nodes>600000 or depth>20: raise ValueError('分享码结构超过上限')
        if type(v) is bool: out.extend(b't' if v else b'f')
        elif type(v) in (int,float):
            if not math.isfinite(v) or abs(v)>1e12: raise ValueError('分享码数值无效')
            out.extend(('n'+format(v,'.17g')+':').encode('ascii'))
        elif isinstance(v,str):
            b=v.encode('utf-8')
            if len(b)>2048: raise ValueError('分享码文本过长')
            out.extend(('s'+str(len(b))+':').encode('ascii')); out.extend(b)
        elif isinstance(v,dict):
            if id(v) in seen or len(v)>64: raise ValueError('分享码包含循环或字段过多')
            if any(type(k) not in (int,str) or (type(k) is int and k<1) for k in v): raise ValueError('分享码字段无效')
            seen.add(id(v)); out.extend(('m'+str(len(v))+':').encode('ascii'))
            for key in sorted(v,key=lambda k:(0,k) if type(k) is int else (1,k.encode('utf-8'))): write(key,depth+1); write(v[key],depth+1)
            seen.remove(id(v))
        else: raise ValueError('分享码包含不支持的数据')
        if len(out)>MAX_PAYLOAD: raise ValueError('分享码内容过大')
    write(value,0); return bytes(out)

def deserialize(data):
    if len(data)>MAX_PAYLOAD: raise ValueError('分享码内容过大')
    at=0; nodes=0
    def length(limit):
        nonlocal at
        end=data.find(b':',at)
        if end<0 or end-at>7 or not data[at:end].isdigit(): raise ValueError('分享码长度无效')
        n=int(data[at:end]); at=end+1
        if n>limit: raise ValueError('分享码长度超限')
        return n
    def read(depth):
        nonlocal at,nodes
        nodes+=1
        if nodes>600000 or depth>20 or at>=len(data): raise ValueError('分享码结构损坏')
        tag=data[at:at+1]; at+=1
        if tag==b't': return True
        if tag==b'f': return False
        if tag==b's':
            n=length(2048)
            if at+n>len(data): raise ValueError('分享码文本不完整')
            text=data[at:at+n]; at+=n
            try: return text.decode('utf-8')
            except UnicodeDecodeError as exc: raise ValueError('分享码文本编码无效') from exc
        if tag==b'n':
            end=data.find(b':',at); token=data[at:end] if end>=0 else b''
            if end<0 or len(token)>32 or not re.fullmatch(rb'[0-9.eE+\-]+',token): raise ValueError('分享码数值无效')
            try: n=float(token)
            except ValueError as exc: raise ValueError('分享码数值无效') from exc
            if not math.isfinite(n) or abs(n)>1e12: raise ValueError('分享码数值无效')
            at=end+1; return int(n) if n.is_integer() else n
        if tag==b'm':
            size=length(64); result={}
            for _ in range(size):
                key=read(depth+1)
                if type(key) not in (int,str) or (type(key) is int and key<1) or key in result: raise ValueError('分享码字段无效或重复')
                result[key]=read(depth+1)
            return result
        raise ValueError('分享码包含不支持的标记')
    result=read(0)
    if at!=len(data): raise ValueError('分享码存在多余内容')
    return result

def loads(code):
    if not isinstance(code,str) or len(code)>MAX_CODE: raise ValueError('分享码无效或过长')
    code=''.join(code.split())
    parts=code.split(':',3)
    if len(parts)!=4 or parts[0] not in ('TEFPLAN','TEFPOLICY','TEFBUNDLE') or parts[1] not in (('1','2') if parts[0]=='TEFBUNDLE' else ('1',)) or not re.fullmatch(r'[0-9a-fA-F]{8}',parts[2]): raise ValueError('分享码标识或版本无效')
    try: data=base64.b64decode(parts[3],validate=True)
    except (binascii.Error,ValueError) as exc: raise ValueError('分享码编码无效') from exc
    if len(data)>MAX_PAYLOAD or base64.b64encode(data).decode('ascii')!=parts[3] or f'{zlib.adler32(data):08x}'!=parts[2].lower(): raise ValueError('分享码校验失败')
    value=deserialize(data)
    if not isinstance(value,dict) or type(value.get('schema')) is not int or value.get('schema')!=int(parts[1]): raise ValueError('分享码数据版本不一致')
    return parts[0],value

def dumps(kind,value):
    if kind not in ('TEFPLAN','TEFPOLICY','TEFBUNDLE') or not isinstance(value,dict): raise ValueError('分享码类型无效')
    version=value.get('schema')
    if type(version) is not int or version not in ((1,2) if kind=='TEFBUNDLE' else (1,)): raise ValueError('分享码版本无效')
    raw=serialize(value)
    return f'{kind}:{version}:{zlib.adler32(raw):08x}:'+base64.b64encode(raw).decode('ascii')
