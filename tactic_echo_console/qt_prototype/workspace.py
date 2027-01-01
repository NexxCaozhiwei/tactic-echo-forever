"""Qt 独立工作区服务；原 Tk 文件只读，不参与游戏输入。"""
import copy
import json
import os
import tempfile
from pathlib import Path
from bridge import collections, encode, read_tef_db
from plan_exchange import decode_payload, parse_json
from plan_model import sequence
from workspace_context import CLASSES

SLOTS=('single','multi','third')
DEFAULT_ENABLED={'single':True,'multi':False,'third':False}

def empty_workspace():
    return {'schema':4,'classProfiles':{},'apl':{'schema':3,'template':'custom','custom':{}},
            'planNames':{},'selectedPlans':{'manual':'single','apl':'single'},
            'enabledPlans':{'manual':dict(DEFAULT_ENABLED),'apl':dict(DEFAULT_ENABLED)}}

class Workspace:
    def __init__(self,path):
        self.path=Path(path); self.data=empty_workspace(); self.saved=copy.deepcopy(self.data); self.reference=copy.deepcopy(self.data); self.error=None
        if self.path.exists():
            try: self.load(self.path)
            except (OSError,ValueError,TypeError,RecursionError) as exc: self.error=str(exc)

    def load(self,path):
        path=Path(path)
        if path.stat().st_size>32*1024*1024: raise ValueError('工作区文件过大')
        raw=parse_json(path.read_text(encoding='utf-8-sig'))
        if not isinstance(raw,dict) or type(raw.get('version')) is not int or raw.get('version')!=1 or not isinstance(raw.get('workspace_name'),str): raise ValueError('工作区格式无效')
        imported=decode_payload(raw['imported']) if raw.get('imported') is not None else None
        if imported is not None and not isinstance(imported,dict): raise ValueError('配置不是表')
        self.data=imported if imported is not None else empty_workspace()
        # 3.0.0 主工作台只保留 APL 与列表方案：忽略并清空旧独立增益配置段。
        if isinstance(self.data,dict): self.data.pop('maintenance',None)
        self.saved=copy.deepcopy(self.data); self.reference=copy.deepcopy(self.data); self.error=None

    def ensure_class(self,token):
        """只补齐原版三个固定槽，不覆盖现有方案或草稿。"""
        if self.error or token not in CLASSES.values() or not isinstance(self.data,dict): return False
        db=copy.deepcopy(self.data)
        def table(parent,key):
            value=parent.setdefault(key,{})
            if not isinstance(value,dict): raise ValueError('职业配置结构无效：'+key)
            return value
        profiles=table(db,'classProfiles')
        manual=table(profiles,token+':base')
        apl=table(db,'apl')
        custom=table(apl,'custom')
        priority=table(custom,token)
        for slot in SLOTS:
            table(manual,slot); table(priority,slot)
        names=table(table(db,'planNames'),token)
        table(names,'manual'); table(names,'apl')
        selected=table(db,'selectedPlans')
        enabled=table(db,'enabledPlans')
        for source in ('manual','apl'):
            selected.setdefault(source,'single')
            flags=table(enabled,source)
            for slot in SLOTS: flags.setdefault(slot,DEFAULT_ENABLED[slot])
        changed=db!=self.data
        if changed: self.data=db
        return changed

    def import_workspace(self,path):
        temporary=Workspace(path)
        if temporary.error: raise ValueError(temporary.error)
        if temporary.data is None: raise ValueError('工作区中没有方案')
        self.data=copy.deepcopy(temporary.data)
        if isinstance(self.data,dict): self.data.pop('maintenance',None)
        self.reference=copy.deepcopy(self.data)

    def import_tef(self,path):
        data=read_tef_db(path)
        if not collections(data): raise ValueError('未找到可识别的职业方案')
        if isinstance(data,dict): data.pop('maintenance',None)
        self.data=data; self.reference=copy.deepcopy(data)

    @property
    def dirty(self): return self.data!=self.saved

    def plans(self):
        return [plan for plan in collections(self.data) if plan[0] != '增益与紧急'] if isinstance(self.data,dict) else []

    def save(self):
        if self.error: raise ValueError('工作区读取失败，已阻止覆盖：'+self.error)
        if self.data is None: raise ValueError('没有可保存的方案')
        if isinstance(self.data,dict): self.data.pop('maintenance',None)
        self.validate_changed()
        encoded=encode(self.data); decode_payload(encoded)
        value={'version':1,'workspace_name':'Qt 工作区','imported':encoded}
        self.path.parent.mkdir(parents=True,exist_ok=True); tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.path.parent,delete=False) as f:
                tmp=f.name; json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,self.path)
        finally:
            if tmp and os.path.exists(tmp): os.unlink(tmp)
        self.saved=copy.deepcopy(self.data); self.reference=copy.deepcopy(self.data)

    def discard(self): self.data=copy.deepcopy(self.saved); self.reference=copy.deepcopy(self.saved)

    def validate_changed(self):
        """仅校验修改过的结构，原样导入的未知旧字段不做转换。"""
        previous={(kind,cls,scene):rows for kind,cls,scene,rows in collections(self.reference or {})}
        for kind,cls,scene,rows in self.plans():
            old=previous.get((kind,cls,scene),{})
            if rows==old: continue
            location=f'{kind} / {cls} / {scene}'
            try:
                sequence(rows,16)
                old_values=list(old.values()) if isinstance(old,dict) else []
                old_strategies=[v.get('strategies') for v in old_values if isinstance(v,dict)]
                old_groups=[v.get('group') for v in old_values if isinstance(v,dict)]
                for index,row in rows.items():
                    if row in old_values: continue
                    if not isinstance(row,dict): raise ValueError(f'第 {index} 项不是表')
                    strategies=row.get('strategies')
                    if strategies is not None and strategies not in old_strategies:
                        sequence(strategies,8)
                        for strategy_index,strategy in strategies.items():
                            if not isinstance(strategy,dict): raise ValueError(f'第 {index} 项策略 {strategy_index} 无效')
                            sequence(strategy.get('conditions'),8)
                    group=row.get('group')
                    if group is not None and group not in old_groups:
                        if not isinstance(group,dict): raise ValueError(f'第 {index} 项技能组无效')
                        steps=sequence(group.get('steps'),36)
                        if not steps: raise ValueError(f'第 {index} 项技能组没有步骤')
            except (ValueError,TypeError,KeyError) as exc: raise ValueError(location+'：'+str(exc)) from exc
