"""职业身份和只读游戏配置发现，不推断角色或技能身份。"""
from pathlib import Path

CLASSES={1:'WARRIOR',2:'PALADIN',3:'HUNTER',4:'ROGUE',5:'PRIEST',6:'DEATHKNIGHT',7:'SHAMAN',8:'MAGE',9:'WARLOCK',10:'MONK',11:'DRUID',12:'DEMONHUNTER',13:'EVOKER'}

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
