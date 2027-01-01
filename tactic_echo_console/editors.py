"""本地方案编辑器：不执行条件，也不触发输入。"""
import copy
import math
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from plan_model import CONDITION_KINDS, sequence, set_fields, set_behavior, set_internal_cd, set_legacy, replace_group, replace_strategies
from condition_capabilities import CONDITION_CAPABILITIES

KINDS={'usable':'技能可用性','range':'技能范围','distance':'目标距离','moving':'移动状态','enemies':'可见敌人数','nearbyEnemies':'范围内敌人数','auraPresence':'光环存在状态','cdmCooldown':'CDM冷却','cdmBuff':'CDM增益','cooldown':'技能冷却','combat':'战斗状态','targetType':'目标类型','targetClassification':'目标分类','targetCreatureType':'目标生物类型','targetIsPlayer':'目标是否玩家','targetDead':'目标死亡状态','learned':'已学技能','succeeded':'成功记录','lossOfControl':'自身失控','comboPoints':'连击点','arcaneBlastStacks':'奥冲层数','health':'自身生命档位','resource':'当前资源档位','mana':'法力档位','targetHealth':'目标生命档位','targetCasting':'目标施法状态','targetInterruptible':'目标可打断','targetCastDuration':'目标施法总时长','targetCastRemaining':'目标施法剩余时长','selfDispellable':'自身可驱散减益','targetDispellable':'目标可驱散减益'}
NUMERIC={'distance','enemies','nearbyEnemies','comboPoints','arcaneBlastStacks','health','resource','mana','targetHealth','targetCastDuration','targetCastRemaining'}
BOOL_LABELS={'usable':('可用','不可用'),'range':('范围内','范围外'),'moving':('移动中','站定'),'combat':('战斗中','脱战'),'cooldown':('冷却中','可用'),'auraPresence':('存在','不存在'),'cdmCooldown':('活动','非活动'),'cdmBuff':('存在','不存在'),'learned':('已学','未学'),'succeeded':('已成功','未成功'),'lossOfControl':('存在','不存在'),'targetCasting':('施法／引导中','空闲'),'targetInterruptible':('可打断','不可打断'),'targetIsPlayer':('玩家','非玩家'),'targetDead':('已死亡','存活')}
LABELS={'auto':'自动','self':'自身','friendly':'友方','enemy':'敌对','neutral':'中立','ground':'地面','none':'无目标',
        'always':'每轮','target':'每目标一次','combat':'每战斗一次','continuous':'持续推荐','edge':'条件重触发',
        'entry':'本条目','spell':'同技能共享','resume':'恢复原位置','exit':'结束原技能组',
        'next':'继续下一项','stop':'停止','true':'是','false':'否',
        'any':'不限','yes':'移动中','no':'站定','active':'活动','inactive':'非活动','buff':'增益','cooldown':'冷却',
        'lt':'<','le':'≤','eq':'=','ne':'≠','ge':'≥','gt':'>','stun':'昏迷','fear':'恐惧','confuse':'迷惑'}
for _detail_kind in ('targetClassification','targetCreatureType'):
    LABELS.update(dict(CONDITION_CAPABILITIES[_detail_kind]['values']))

class Choice:
    def __init__(self,var,labels): self.var=var; self.labels=labels; self.reverse={v:k for k,v in labels.items()}
    def get(self): return self.reverse.get(self.var.get(),self.var.get())
    def set(self,value): self.var.set(self.labels.get(value,value))

def _select(parent,label,values,value):
    line=ttk.Frame(parent); line.pack(fill='x',pady=2)
    ttk.Label(line,text=label,width=14).pack(side='left')
    labels={v:(KINDS.get(v,v) if label=='条件类型' else '无' if label=='CDM类型' and v=='none' else LABELS.get(v,v)) for v in values}
    var=tk.StringVar(master=parent,value=labels.get(value,str(value))); box=ttk.Combobox(line,textvariable=var,values=tuple(labels.values()),state='readonly',width=20); box.pack(side='left',fill='x',expand=True)
    result=Choice(var,labels); result.line=line; result.box=box
    return result

def _entry(parent,label,value):
    line=ttk.Frame(parent); line.pack(fill='x',pady=2)
    ttk.Label(line,text=label,width=14).pack(side='left')
    var=tk.StringVar(master=parent,value=str(value)); var.line=line; ttk.Entry(line,textvariable=var).pack(side='left',fill='x',expand=True)
    return var

def condition_text(c):
    kind=c.get('kind','未知'); name=KINDS.get(kind,kind)
    if kind not in KINDS: return f'{name}（旧条件，保留原值）'
    if c.get('op'): return f'{name}：旧比较 {c["op"]} {c.get("threshold", "?")}（保留原值）'
    if kind in NUMERIC:
        detail=f'{c.get("min", "不限")} ～ {c.get("max", "不限")}'
        if kind=='nearbyEnemies': detail+=f'，{c.get("radius", "?")} 码内'
    elif kind=='targetType': detail=LABELS.get(c.get('target'),c.get('target','未知'))
    elif kind=='targetClassification': detail=LABELS.get(c.get('classification'),c.get('classification','未知'))
    elif kind=='targetCreatureType': detail=LABELS.get(c.get('creatureType'),c.get('creatureType','未知'))
    else:
        detail=BOOL_LABELS.get(kind,('是','否'))[0 if c.get('value',True) else 1]
        if kind=='lossOfControl': detail=LABELS.get(c.get('control','any'),'任意')+' · '+detail
        if kind in ('auraPresence','cdmCooldown','cdmBuff','learned','succeeded'): detail+=f' · ID {c.get("spellID") or "本技能"}'
    return f'{name}：{detail}'

def _check(parent,label,value):
    var=tk.BooleanVar(master=parent,value=bool(value)); ttk.Checkbutton(parent,text=label,variable=var).pack(anchor='w'); return var

def _scroll(parent):
    canvas=tk.Canvas(parent,highlightthickness=0); bar=ttk.Scrollbar(parent,orient='vertical',command=canvas.yview)
    bar.pack(side='right',fill='y'); canvas.pack(side='left',fill='both',expand=True); canvas.configure(yscrollcommand=bar.set)
    content=ttk.Frame(canvas,padding=8); window=canvas.create_window((0,0),window=content,anchor='nw')
    content.bind('<Configure>',lambda event:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda event:canvas.itemconfigure(window,width=event.width))
    return content

def _seconds(row):
    try:
        return max((c.get('threshold',0) for s in (row.get('strategies') or {}).values() for c in (s.get('conditions') or {}).values() if isinstance(c,dict) and c.get('kind')=='internalCooldown'),default=0)
    except (TypeError,AttributeError): return 0

class RowEditor:
    def __init__(self,parent,row,manual,on_save,maintenance=False):
        if not isinstance(row,dict): raise ValueError('条目格式未知')
        for key in ('enabled','skipUnavailable'):
            if key in row and type(row[key]) is not bool: raise ValueError('条目开关格式未知：'+key)
        behavior=row.get('behavior')
        if behavior is not None and not isinstance(behavior,dict): raise ValueError('触发设置格式未知')
        if isinstance(behavior,dict):
            for key in ('preempt','preemptChannel','emergency'):
                if key in behavior and type(behavior[key]) is not bool: raise ValueError('触发开关格式未知：'+key)
        group=row.get('group')
        if group is not None and not isinstance(group,dict): raise ValueError('技能组格式未知')
        if isinstance(group,dict):
            for key in ('maintain','adoptCurrentCast'):
                if key in group and type(group[key]) is not bool: raise ValueError('技能组开关格式未知：'+key)
        for key in ('requireReady','experimentalEnemies'):
            if key in row and type(row[key]) is not bool: raise ValueError('旧条件开关格式未知：'+key)
        self.row=copy.deepcopy(row); self.manual=manual; self.on_save=on_save; self.maintenance=maintenance
        self.window=tk.Toplevel(parent); self.window.title('条目设置'); self.window.geometry('660x680')
        self.tabs=ttk.Notebook(self.window); self.tabs.pack(fill='both',expand=True,padx=10,pady=10)
        base=ttk.Frame(self.tabs,padding=10); self.tabs.add(base,text='基本与触发')
        ttk.Label(base,text=f"{row.get('name') or '技能组／技能'} · 精确 ID {row.get('spellID','—')}").pack(anchor='w')
        self.spell_id=self.spell_name=self.match_ids=None
        if not row.get('group'):
            self.spell_id=_entry(base,'精确技能 ID',row.get('spellID',''))
            if manual:
                self.spell_name=_entry(base,'技能名称',row.get('name',''))
                matches=row.get('matchIDs') or {}
                self.match_ids=_entry(base,'匹配ID（逗号）',','.join(str(v) for v in sequence(matches,16).values()))
        self.enabled=_check(base,'启用',row.get('enabled',True))
        self.target=None if row.get('group') else _select(base,'目标方式',('auto','self','friendly','enemy','ground'),row.get('targetMode','auto'))
        if self.target is None: ttk.Label(base,text='技能组目标由组内步骤确定。').pack(anchor='w')
        self.repeat=self.usage=self.skip=None
        if manual and not row.get('group'):
            self.repeat=_entry(base,'使用次数',row.get('repeatCount',1))
            self.usage=_select(base,'使用轮次',('always','target','combat'),row.get('usagePolicy','always'))
            self.skip=_check(base,'不可用时跳过',row.get('skipUnavailable',False))
        behavior=row.get('behavior') if isinstance(row.get('behavior'),dict) else {}
        self.trigger=_select(base,'触发方式',('continuous','edge','target','combat'),behavior.get('trigger','continuous'))
        self.scope=_select(base,'额度范围',('entry','spell'),behavior.get('scope','entry'))
        self.preempt=_check(base,'允许抢占施法',behavior.get('preempt',False)) if not manual and not maintenance else None
        self.channel=_check(base,'同时允许打断引导',behavior.get('preemptChannel',False)) if self.preempt is not None else None
        self.emergency=_check(base,'紧急规则',behavior.get('emergency',False)) if maintenance else None
        self.after=_select(base,'紧急后技能组',('resume','exit'),behavior.get('after','resume')) if maintenance else None
        self.cd=_entry(base,'人工内置CD（秒）',_seconds(row))
        self.strategies=copy.deepcopy(row.get('strategies') or {})
        container=ttk.Frame(self.tabs); self.tabs.add(container,text='使用／跳过策略'); page=_scroll(container)
        ttk.Label(page,text='满足时：任一使用策略组满足即允许使用（组内条件全部满足）。除非：任一跳过策略组的条件全部满足时跳过。',wraplength=590).pack(anchor='w',pady=(0,6))
        self.strategy_list=tk.Listbox(page,height=5,exportselection=False); self.strategy_list.pack(fill='x'); self.strategy_list.bind('<<ListboxSelect>>',self.show_conditions)
        bar=ttk.Frame(page); bar.pack(fill='x'); ttk.Button(bar,text='＋ 满足时',command=lambda:self.add_strategy('use')).pack(side='left'); ttk.Button(bar,text='＋ 除非',command=lambda:self.add_strategy('skip')).pack(side='left'); ttk.Button(bar,text='删除策略',command=self.delete_strategy).pack(side='left')
        ttk.Label(page,text='所选策略的条件（全部满足）').pack(anchor='w',pady=(8,0))
        self.conditions=tk.Listbox(page,height=6,exportselection=False); self.conditions.pack(fill='x',pady=5); self.conditions.bind('<<ListboxSelect>>',self.load_condition)
        self.kind=_select(page,'条件类型',tuple(KINDS), 'usable')
        self.value=_select(page,'条件值',('true','false'),'true')
        fields=ttk.Frame(page); fields.pack(fill='x')
        self.minimum=_entry(fields,'下限',''); self.maximum=_entry(fields,'上限',''); self.spell=_entry(fields,'观察技能 ID',''); self.radius=_entry(fields,'范围（码）','')
        self.target_kind=_select(fields,'目标类型',('enemy','friendly','self','none','neutral'),'enemy')
        self.control=_select(fields,'失控类型',('any','stun','fear','confuse'),'any')
        self.classification=_select(fields,'目标分类',tuple(dict(CONDITION_CAPABILITIES['targetClassification']['values'])),'normal')
        self.creature_type=_select(fields,'目标生物类型',tuple(dict(CONDITION_CAPABILITIES['targetCreatureType']['values'])),'beast')
        self.kind.var.trace_add('write',lambda *_:self.update_condition_fields())
        self.update_condition_fields()
        buttons=ttk.Frame(page); buttons.pack(fill='x'); ttk.Button(buttons,text='新增条件',command=lambda:self.save_condition(False)).pack(side='left'); ttk.Button(buttons,text='修改所选条件',command=lambda:self.save_condition(True)).pack(side='left'); ttk.Button(buttons,text='删除条件',command=self.delete_condition).pack(side='left')
        ttk.Label(page,text='旧版未知或已删除条件可保留和删除，不能新建；人工 CD 在基本页独立设置。',wraplength=610).pack(anchor='w')
        self.legacy_vars={}
        if not manual and not maintenance: self.legacy_page()
        if row.get('group'): self.group_page()
        bottom=ttk.Frame(self.window); bottom.pack(fill='x',padx=10,pady=6)
        ttk.Button(bottom,text='保存到草稿',command=self.save).pack(side='right'); ttk.Button(bottom,text='取消',command=self.window.destroy).pack(side='right',padx=6)
        self.refresh_strategies()

    def legacy_page(self):
        container=ttk.Frame(self.tabs); self.tabs.add(container,text='旧版条件'); page=_scroll(container)
        ttk.Label(page,text='旧字段按原版格式保存，实际含义以原版策略为准。',wraplength=560).pack(anchor='w')
        for key,label,choices,default in (('moving','移动',('any','yes','no'),'any'),('activity','冷却活动',('any','active','inactive'),'any'),('manaOp','法力比较',('any','lt','le','eq','ne','ge','gt'),'any'),('distanceOp','距离比较',('any','lt','le','eq','ne','ge','gt'),'any'),('cdmKind','CDM类型',('none','buff','cooldown'),'none'),('cdmState','CDM状态',('active','inactive'),'inactive')):
            self.legacy_vars[key]=_select(page,label,choices,self.row.get(key,default))
        for key,label in (('enemyMin','敌人数下限'),('enemyMax','敌人数上限'),('manaValue','法力数值'),('distanceValue','距离数值'),('cdmSpellID','CDM观察ID')):
            self.legacy_vars[key]=_entry(page,label,self.row.get(key,''))
        for key,label in (('requireReady','要求冷却就绪'),('experimentalEnemies','启用敌人数条件')):
            self.legacy_vars[key]=_check(page,label,self.row.get(key,False))

    def refresh_strategies(self):
        self.strategy_list.delete(0,'end')
        try:
            for i,s in sequence(self.strategies,8).items(): self.strategy_list.insert('end',f"{i} · {'满足时使用' if s.get('mode')=='use' else '除非满足则跳过'} · {len(s.get('conditions') or {})} 条条件")
        except (ValueError,AttributeError): self.strategy_list.insert('end','格式未知：保留原数据')
        self.conditions.delete(0,'end')

    def selected_strategy(self):
        choice=self.strategy_list.curselection()
        return self.strategies.get(choice[0]+1) if choice and isinstance(self.strategies,dict) else None

    def show_conditions(self,event=None):
        self.conditions.delete(0,'end'); s=self.selected_strategy()
        if not s: return
        for i,c in sequence(s.get('conditions'),8).items(): self.conditions.insert('end',f'{i} · {condition_text(c)}')

    def add_strategy(self,mode):
        try:
            sequence(self.strategies,8)
            if len(self.strategies)>=8: raise ValueError('最多8条策略')
            self.strategies[len(self.strategies)+1]={'mode':mode,'conditions':{1:{'kind':'usable','value':True}}}; self.refresh_strategies()
            self.strategy_list.selection_set('end'); self.show_conditions(); self.conditions.selection_set(0); self.load_condition()
        except ValueError as exc: messagebox.showerror('无法添加',str(exc),parent=self.window)

    def delete_strategy(self):
        choice=self.strategy_list.curselection()
        if not choice: return
        values=list(sequence(self.strategies,8).values()); values.pop(choice[0]); self.strategies={i+1:v for i,v in enumerate(values)}; self.refresh_strategies()

    def load_condition(self,event=None):
        s=self.selected_strategy(); choice=self.conditions.curselection()
        if not s or not choice: return
        c=s['conditions'][choice[0]+1]; kind=c.get('kind')
        if kind not in KINDS: return
        self.kind.set(kind); self.value.set('true' if c.get('value',True) else 'false')
        self.minimum.set(str(c.get('min',''))); self.maximum.set(str(c.get('max',''))); self.spell.set(str(c.get('spellID',''))); self.radius.set(str(c.get('radius','')))
        self.target_kind.set(c.get('target','enemy')); self.control.set(c.get('control','any'))
        self.classification.set(c.get('classification','normal')); self.creature_type.set(c.get('creatureType','beast'))

    def update_condition_fields(self):
        kind=self.kind.get()
        for widget in (self.value,self.minimum,self.maximum,self.spell,self.radius,self.target_kind,self.control,self.classification,self.creature_type): widget.line.pack_forget()
        if kind in NUMERIC:
            self.minimum.line.pack(fill='x',pady=2); self.maximum.line.pack(fill='x',pady=2)
            if kind=='nearbyEnemies': self.radius.line.pack(fill='x',pady=2)
        elif kind=='targetType': self.target_kind.line.pack(fill='x',pady=2)
        elif kind=='targetClassification': self.classification.line.pack(fill='x',pady=2)
        elif kind=='targetCreatureType': self.creature_type.line.pack(fill='x',pady=2)
        else:
            current=self.value.get(); yes,no=BOOL_LABELS.get(kind,('是','否'))
            self.value.labels={'true':yes,'false':no}; self.value.reverse={yes:'true',no:'false'}; self.value.box.configure(values=(yes,no)); self.value.set(current if current in ('true','false') else 'true'); self.value.line.pack(fill='x',pady=2)
            if kind in ('auraPresence','cdmCooldown','cdmBuff','learned','succeeded'): self.spell.line.pack(fill='x',pady=2)
            if kind=='lossOfControl': self.control.line.pack(fill='x',pady=2)

    def save_condition(self,replace):
        try:
            strategy=self.selected_strategy()
            if not strategy: raise ValueError('请先选择策略')
            conditions=sequence(strategy['conditions'],8); choice=self.conditions.curselection()
            if replace and not choice: raise ValueError('请先选择条件')
            if not replace and len(conditions)>=8: raise ValueError('每条策略最多8个条件')
            old=conditions[choice[0]+1] if replace else {}
            if replace and old.get('kind') not in CONDITION_KINDS: raise ValueError('旧条件只可保留或删除')
            if replace and old.get('op'): raise ValueError('旧比较条件请保留或删除后重建，避免改变原有语义')
            kind=self.kind.get()
            if kind not in KINDS: raise ValueError('条件类型无效')
            c=copy.deepcopy(old)
            for field in ('kind','value','min','max','spellID','radius','target','control','op','threshold','classification','creatureType'): c.pop(field,None)
            c['kind']=kind
            if kind in NUMERIC:
                for field,var in (('min',self.minimum),('max',self.maximum)):
                    if var.get().strip():
                        number=float(var.get()) if kind=='distance' else int(var.get())
                        limit=2000 if kind=='distance' else 10 if kind=='comboPoints' else 4 if kind=='arcaneBlastStacks' else 40
                        if not math.isfinite(number) or number<0 or number>limit: raise ValueError('条件数值超出范围')
                        c[field]=number
                if 'min' not in c and 'max' not in c: raise ValueError('请填写下限或上限')
                if c.get('min',0)>c.get('max',2000): raise ValueError('下限不能大于上限')
                if kind=='nearbyEnemies':
                    radius=int(self.radius.get());
                    if radius not in (5,10,20,25,30,35,40): raise ValueError('请选择有效范围')
                    c['radius']=radius
            elif kind=='targetType': c['target']=self.target_kind.get()
            elif kind=='targetClassification': c['classification']=self.classification.get()
            elif kind=='targetCreatureType': c['creatureType']=self.creature_type.get()
            else: c['value']=self.value.get()=='true'
            if kind=='lossOfControl': c['control']=self.control.get()
            if kind in ('auraPresence','cdmCooldown','cdmBuff','learned','succeeded') and self.spell.get().strip():
                sid=int(self.spell.get());
                if not 1<=sid<=16777215: raise ValueError('观察技能ID无效')
                c['spellID']=sid
            conditions[choice[0]+1 if replace else len(conditions)+1]=c; self.show_conditions()
        except (ValueError,TypeError,KeyError) as exc: messagebox.showerror('条件无效',str(exc),parent=self.window)

    def delete_condition(self):
        s=self.selected_strategy(); choice=self.conditions.curselection()
        if not s or not choice: return
        values=list(sequence(s['conditions'],8).values())
        if len(values)==1: messagebox.showerror('无法删除','每条策略至少保留一个条件；可直接删除策略。',parent=self.window); return
        values.pop(choice[0]); s['conditions']={i+1:v for i,v in enumerate(values)}; self.show_conditions()

    def group_page(self):
        group=self.row['group']; page=ttk.Frame(self.tabs,padding=8); self.tabs.add(page,text='技能组')
        self.group_name=_entry(page,'技能组名称',group.get('name',''))
        self.group_rounds=_entry(page,'循环次数',group.get('rounds',1))
        self.group_exit=_select(page,'退出方式',('next','stop'),group.get('exit','next'))
        self.group_maintain=_check(page,'持续检查组条件',group.get('maintain',False)); self.group_adopt=_check(page,'将当前施法纳入技能组',group.get('adoptCurrentCast',False))
        self.steps=copy.deepcopy(group.get('steps') or {}); self.steps_list=tk.Listbox(page,exportselection=False); self.steps_list.pack(fill='both',expand=True,pady=6)
        bar=ttk.Frame(page); bar.pack(fill='x')
        for text,command in (('添加ID',self.add_step),('编辑',self.edit_step),('上移',lambda:self.move_step(-1)),('下移',lambda:self.move_step(1)),('复制',self.copy_step),('删除',self.delete_step)): ttk.Button(bar,text=text,command=command).pack(side='left')
        self.refresh_steps()

    def refresh_steps(self):
        self.steps_list.delete(0,'end')
        for i,row in sequence(self.steps,36).items(): self.steps_list.insert('end',f"{i} · {row.get('name','名称未知')} · ID {row.get('spellID','?')}")
    def edit_step(self):
        choice=self.steps_list.curselection()
        if choice:
            key=choice[0]+1; original=self.steps[key]; snapshot=copy.deepcopy(original)
            RowEditor(self.window,original,True,lambda row:self._save_step(key,row,original,snapshot))
    def _save_step(self,key,row,original,snapshot):
        if self.steps.get(key) is not original or self.steps.get(key)!=snapshot: raise ValueError('组内步骤已变化，请重新打开编辑器。')
        self.steps[key]=row; self.refresh_steps()
    def add_step(self):
        if len(self.steps)>=36: messagebox.showerror('无法添加','技能组最多36步。',parent=self.window); return
        sid=simpledialog.askinteger('添加技能','输入精确技能 ID：',minvalue=1,maxvalue=16777215,parent=self.window)
        if sid is None: return
        name=simpledialog.askstring('添加技能','输入技能名称（供显示）：',parent=self.window)
        if not name or len(name.encode('utf-8'))>128 or any(ord(c)<32 or c=='|' for c in name): messagebox.showerror('无法添加','技能名称无效。',parent=self.window); return
        self.steps[len(self.steps)+1]={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
        self.refresh_steps()
    def move_step(self,delta):
        choice=self.steps_list.curselection()
        if not choice: return
        key=choice[0]+1; other=key+delta
        if other in self.steps: self.steps[key],self.steps[other]=self.steps[other],self.steps[key]; self.refresh_steps(); self.steps_list.selection_set(other-1)
    def copy_step(self):
        choice=self.steps_list.curselection()
        if choice and len(self.steps)<36: self.steps[len(self.steps)+1]=copy.deepcopy(self.steps[choice[0]+1]); self.refresh_steps()
    def delete_step(self):
        choice=self.steps_list.curselection()
        if choice:
            if len(self.steps)==1: messagebox.showerror('无法删除','技能组至少需要一个步骤。',parent=self.window); return
            rows=list(self.steps.values()); rows.pop(choice[0]); self.steps={i+1:v for i,v in enumerate(rows)}; self.refresh_steps()

    def save(self):
        try:
            source=copy.deepcopy(self.row)
            if self.spell_id is not None:
                sid=int(self.spell_id.get())
                if sid==0 and source.get('unverified') is True and self.row.get('spellID')==0: pass
                elif not 1<=sid<=16777215 or sid==7268: raise ValueError('精确技能ID无效')
                else: source.pop('unverified',None)
                if self.manual:
                    name=self.spell_name.get().strip()
                    if not name or len(name.encode('utf-8'))>128 or any(ord(c)<32 or c=='|' for c in name): raise ValueError('技能名称无效')
                    pieces=[part.strip() for part in self.match_ids.get().split(',') if part.strip()]
                    matches=[int(part) for part in pieces]
                    if len(matches)>16 or any(x<1 or x>16777215 or x==7268 for x in matches) or (sid==0 and matches) or (sid!=0 and not matches): raise ValueError('匹配ID无效')
                    if sid!=self.row.get('spellID') and sid not in matches: raise ValueError('更换技能ID时，请同时调整匹配ID')
                    source['name']=name; source['matchIDs']={i+1:value for i,value in enumerate(matches)}
                source['spellID']=sid
            fields={'enabled':self.enabled.get()}
            if self.target is not None: fields['targetMode']=self.target.get()
            if self.repeat is not None: fields.update(repeatCount=int(self.repeat.get()),usagePolicy=self.usage.get(),skipUnavailable=self.skip.get())
            result=set_fields(source,fields)
            preempt=self.preempt.get() if self.preempt is not None else False
            channel=self.channel.get() if self.channel is not None else False
            if self.row.get('behavior') or (self.trigger.get(),self.scope.get(),preempt,channel)!=('continuous','entry',False,False) or (self.emergency is not None and (self.emergency.get() or self.after.get()!='resume')):
                changes={'trigger':self.trigger.get(),'scope':self.scope.get()}
                if self.preempt is not None: changes.update(preempt=preempt,preemptChannel=channel)
                if self.emergency is not None: changes.update(emergency=self.emergency.get(),after=self.after.get())
                result=set_behavior(result,changes)
            result=replace_strategies(result,self.strategies)
            seconds=float(self.cd.get())
            if seconds!=_seconds(self.row): result=set_internal_cd(result,seconds)
            if self.legacy_vars:
                changes={}
                defaults={'moving':'any','activity':'any','manaOp':'any','distanceOp':'any','cdmKind':'none','cdmState':'inactive','requireReady':False,'experimentalEnemies':False}
                for key,var in self.legacy_vars.items():
                    value=var.get()
                    if key in ('enemyMin','enemyMax','manaValue','distanceValue','cdmSpellID'):
                        value=(float(value) if key in ('manaValue','distanceValue') else int(value)) if value.strip() else None
                    if value!=self.row.get(key,defaults.get(key)): changes[key]=value
                if changes: result=set_legacy(result,changes)
            if self.row.get('group'):
                result=replace_group(result,{'name':self.group_name.get(),'rounds':int(self.group_rounds.get()),'exit':self.group_exit.get(),'maintain':self.group_maintain.get(),'adoptCurrentCast':self.group_adopt.get()},self.steps)
            self.on_save(result); self.window.destroy()
        except (ValueError,TypeError,KeyError) as exc: messagebox.showerror('无法保存',str(exc),parent=self.window)
