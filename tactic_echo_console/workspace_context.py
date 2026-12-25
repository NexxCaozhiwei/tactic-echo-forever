"""职业身份和只读游戏配置发现，不推断角色或技能身份。"""
from pathlib import Path

CLASSES={1:'WARRIOR',2:'PALADIN',3:'HUNTER',4:'ROGUE',5:'PRIEST',6:'DEATHKNIGHT',7:'SHAMAN',8:'MAGE',9:'WARLOCK',10:'MONK',11:'DRUID',12:'DEMONHUNTER',13:'EVOKER'}
CLASS_LABELS={'WARRIOR':'战士','PALADIN':'圣骑士','HUNTER':'猎人','ROGUE':'潜行者','PRIEST':'牧师',
              'DEATHKNIGHT':'死亡骑士','SHAMAN':'萨满祭司','MAGE':'法师','WARLOCK':'术士',
              'MONK':'武僧','DRUID':'德鲁伊','DEMONHUNTER':'恶魔猎手','EVOKER':'唤魔师'}

def class_label(token):
    """UI 显示用中文职业名；未知或特殊值原样返回，不影响存储 token。"""
    if isinstance(token,str):
        if token.endswith(':base'): token=token[:-5]
        return CLASS_LABELS.get(token,token)
    return token

def public_class(status, fields):
    value=fields.get('职业') if status in ('VALID','OBSERVING') and isinstance(fields,dict) else None
    return CLASSES.get(value) if type(value) is int else None

def game_roots(configured=None, drives=None):
    roots=[]
    if configured: roots.append(Path(configured))
    for drive in (drives if drives is not None else [f'{letter}:/' for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ']):
        roots.extend((Path(drive)/'World of Warcraft'/'_forever_',Path(drive)/'Program Files (x86)'/'World of Warcraft'/'_forever_'))
    unique={}
    for root in roots:
        if (root/'WTF'/'Account').is_dir(): unique.setdefault(str(root).casefold(),root)
    return list(unique.values())

def discover_configs(roots):
    found={}
    for root in roots:
        for path in (Path(root)/'WTF'/'Account').glob('*/SavedVariables/Tactic Echo Forever.lua'):
            if path.is_file(): found.setdefault(str(path).casefold(),path)
    return sorted(found.values(),key=lambda p:str(p).casefold())

def class_plans(plans, token):
    if not token: return list(plans)
    return [plan for plan in plans if plan[1]==token+':base']
