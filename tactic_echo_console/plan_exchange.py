"""独立实验方案包：严格纯数据，保留数字键和未知字段。"""
import json
import copy
from bridge import encode, decode_saved

MAX_BYTES=4*1024*1024

def bundle_from_db(db):
    if not isinstance(db,dict): raise ValueError('没有可导出的方案')
    apl=db.get('apl')
    result={k:copy.deepcopy(db[k]) for k in ('classProfiles','planNames','maintenance') if k in db}
    if isinstance(apl,dict) and 'custom' in apl: result['aplCustom']=copy.deepcopy(apl['custom'])
    return result

def apply_bundle(db,bundle):
    if not isinstance(db,dict) or not isinstance(bundle,dict) or set(bundle)-{'classProfiles','planNames','maintenance','aplCustom'}:
        raise ValueError('方案整包字段无效')
    if any(not isinstance(value,dict) for value in bundle.values()): raise ValueError('方案整包结构无效')
    result=copy.deepcopy(db)
    for key in ('classProfiles','planNames','maintenance'):
        if key in bundle: result[key]=copy.deepcopy(bundle[key])
    if 'aplCustom' in bundle:
        apl=result.setdefault('apl',{})
        if not isinstance(apl,dict): raise ValueError('目标APL结构无效')
        apl['custom']=copy.deepcopy(bundle['aplCustom'])
    return result

def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result: raise ValueError('文件存在重复字段')
        result[key]=value
    return result

def parse_json(text):
    try: return json.loads(text,object_pairs_hook=_unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('数值无效')))
    except (ValueError,RecursionError) as exc: raise ValueError('JSON 格式无效或字段重复') from exc

def decode_payload(value):
    _validate(value)
    return decode_saved(value)

def _validate(value,depth=0,budget=None):
    if budget is None: budget=[0]
    budget[0]+=1
    if budget[0]>600000 or depth>24: raise ValueError('方案结构超过上限')
    if value is None or type(value) in (bool,int,str): return
    if type(value) is float:
        if not -1e12<=value<=1e12: raise ValueError('数值无效')
        return
    if isinstance(value,list):
        for v in value: _validate(v,depth+1,budget)
        return
    if isinstance(value,dict):
        if set(value)=={'__table__'}:
            entries=value['__table__']
            if not isinstance(entries,list): raise ValueError('表格式无效')
            keys=set()
            for entry in entries:
                if not isinstance(entry,list) or len(entry)!=2: raise ValueError('表条目无效')
                key,val=entry
                if type(key) not in (int,str) or key in keys: raise ValueError('表键无效或重复')
                keys.add(key); _validate(val,depth+1,budget)
            return
        if set(value)=={'__list__'}:
            _validate(value['__list__'],depth+1,budget); return
    raise ValueError('方案含不支持的数据类型')

def dumps(kind,data,metadata=None):
    if kind not in ('all','plan'): raise ValueError('方案包类型无效')
    payload=encode(data); _validate(payload)
    envelope={'format':'TEKNEXT_PLAN','version':1,'kind':kind,'metadata':metadata or {},'data':payload}
    text=json.dumps(envelope,ensure_ascii=False,indent=2,allow_nan=False)
    if len(text.encode('utf-8'))>MAX_BYTES: raise ValueError('方案包超过大小限制')
    return text

def loads(text):
    if not isinstance(text,str) or len(text.encode('utf-8'))>MAX_BYTES: raise ValueError('方案包无效或过大')
    value=parse_json(text)
    if not isinstance(value,dict) or set(value)!={'format','version','kind','metadata','data'} or value['format']!='TEKNEXT_PLAN' or type(value['version']) is not int or value['version']!=1 or value['kind'] not in ('all','plan') or not isinstance(value['metadata'],dict): raise ValueError('方案包版本或类型无效')
    data=decode_payload(value['data'])
    if not isinstance(data,dict): raise ValueError('方案内容不是表')
    return value['kind'],value['metadata'],data
