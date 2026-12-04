"""原版自定义策略条目的离线清洗模型；不改写工作区。"""
import math
from profile_validation import GroupError, clean_group
from strategy_validation import clean_behavior, clean_strategies

FIELDS={'group','targetMode','strategies','spellID','enabled','moving','enemyMin','enemyMax','activity','experimentalEnemies','invalid','requireReady','behavior','manaOp','manaValue','distanceOp','distanceValue','cdmKind','cdmState','cdmSpellID'}
TYPES={'enabled':bool,'requireReady':bool,'moving':str,'activity':str,'enemyMin':'number','enemyMax':'number','experimentalEnemies':bool,'manaOp':str,'manaValue':'number','distanceOp':str,'distanceValue':'number','cdmKind':str,'cdmState':str,'cdmSpellID':'number'}

def _number(value): return type(value) in (int,float) and math.isfinite(value)
def _id(value): return int(value) if _number(value) and value%1==0 and 1<=value<=2147483647 else None

def clean_custom_rows(raw):
    if not isinstance(raw,dict): return {}
    if len(raw)>16 or any(type(k) is not int for k in raw) or sorted(raw)!=list(range(1,len(raw)+1)):
        return {1:{'enabled':False,'invalid':'CUSTOM_CAPACITY'}}
    output={}
    for index in sorted(raw):
        source=raw[index]; valid_source=isinstance(source,dict)
        source=source if valid_source else {}
        sid=_id(source.get('spellID'))
        row={'enabled':True,'moving':'any','activity':'any','distanceOp':'any','cdmKind':'none','cdmState':'inactive'}
        if sid is not None: row['spellID']=sid
        try: behavior=clean_behavior(source); behavior_error=None
        except (ValueError,TypeError): behavior=None; behavior_error='BEHAVIOR_INVALID'
        if behavior is not None: row['behavior']=behavior
        if behavior_error: row['invalid']=behavior_error
        if not valid_source or sid is None: row['invalid']='CUSTOM_ID_INVALID'
        if valid_source:
            mode=source.get('targetMode')
            if mode is not None:
                if not isinstance(mode,str) or mode not in ('auto','self','friendly','enemy','ground'): row['invalid']='CUSTOM_TARGET_INVALID'
                else: row['targetMode']=mode
            raw_strategies=source.get('strategies')
            try: strategies=clean_strategies(raw_strategies)
            except (ValueError,TypeError):
                strategies=None; row['invalid']='CUSTOM_STRATEGY_CAPACITY' if isinstance(raw_strategies,dict) and len(raw_strategies)>8 else 'CUSTOM_STRATEGY_INVALID'
            if strategies is not None: row['strategies']=strategies
            for field,kind in TYPES.items():
                value=source.get(field)
                if value is not None and not (_number(value) if kind=='number' else type(value) is kind): row['invalid']='CUSTOM_CONDITION_INVALID'
            if len(source)>24 or any(type(k) is not str or k not in FIELDS for k in source): row['invalid']='CUSTOM_CONDITION_UNSUPPORTED'
            if type(source.get('enabled')) is bool: row['enabled']=source['enabled']
            for field,allowed in (('moving',('yes','no','any')),('activity',('active','inactive','any'))):
                value=source.get(field)
                if isinstance(value,str):
                    if value in allowed: row[field]=value
                    else: row['invalid']='CUSTOM_CONDITION_INVALID'
            row['experimentalEnemies']=source.get('experimentalEnemies') is True
            for field in ('enemyMin','enemyMax'):
                value=source.get(field)
                if _number(value):
                    if 0<=value<=40 and value%1==0: row[field]=value
                    else: row['invalid']='CUSTOM_CONDITION_INVALID'
            if 'enemyMin' in row and 'enemyMax' in row and row['enemyMin']>row['enemyMax']: row['invalid']='CUSTOM_CONDITION_INVALID'
            for prefix,limit in (('mana',100),('distance',2000)):
                value=source.get(prefix+'Value'); value=value if _number(value) else None
                op=source.get(prefix+'Op'); op=op if isinstance(op,str) else 'any'
                if op not in ('any','lt','le','eq','ne','ge','gt') or (value is not None and not 0<=value<=limit) or (op!='any' and value is None): row['invalid']='CUSTOM_CONDITION_INVALID'
                if prefix=='distance':
                    row['distanceOp']=op
                    if value is not None: row['distanceValue']=value
            kind=source.get('cdmKind'); kind=kind if isinstance(kind,str) else 'none'
            active=source.get('cdmState'); active=active if isinstance(active,str) else 'inactive'
            if kind not in ('none','buff','cooldown') or active not in ('active','inactive'): row['invalid']='CUSTOM_CONDITION_INVALID'
            row['cdmKind']=kind; row['cdmState']=active
            raw_id=source.get('cdmSpellID')
            if _number(raw_id):
                cdmid=_id(raw_id)
                if cdmid is None: row['invalid']='CUSTOM_CONDITION_INVALID'
                else: row['cdmSpellID']=cdmid
            if isinstance(source.get('invalid'),str) and 'invalid' not in row: row['invalid']='CUSTOM_CONDITION_INVALID'
        if source.get('group') is not None:
            try:
                if not isinstance(source['group'],dict): raise GroupError('NO_DATA')
                group=clean_group(source['group'])
            except GroupError as exc: row['invalid']=exc.code
            else:
                row['group']=group; steps=group['steps']
                first=next((steps[k] for k in sorted(steps) if steps[k].get('enabled') is not False),steps.get(1))
                row['spellID']=first['spellID'] if first else 0
                if first:
                    if row.get('invalid')=='CUSTOM_ID_INVALID': row.pop('invalid')
                    if first.get('targetMode') is not None: row['targetMode']=first['targetMode']
                    else: row.pop('targetMode',None)
                else: row['invalid']='GROUP_EMPTY'
        if behavior_error: row['invalid']=behavior_error
        output[index]=row
    return output
