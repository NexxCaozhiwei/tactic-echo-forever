"""工作台内嵌策略编辑，所有变更只作用于草稿。"""
import copy
import math
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from editors import KINDS, LABELS, NUMERIC, condition_text, _seconds
from plan_model import sequence, set_fields, set_behavior, set_internal_cd, replace_strategies
from condition_capabilities import CONDITION_CAPABILITIES

CATEGORIES = {
    '技能状态': ('usable','range','cooldown','learned','succeeded'),
    '自身状态': ('moving','combat','lossOfControl','health','resource','mana'),
    '目标与环境': ('distance','enemies','nearbyEnemies','targetType','targetClassification','targetCreatureType',
                   'targetIsPlayer','targetDead','targetHealth','targetCasting','targetInterruptible',
                   'targetCastDuration','targetCastRemaining'),
    '光环状态': ('auraPresence',),
    'CDM状态': ('cdmCooldown','cdmBuff'),
    '职业专属': ('comboPoints','arcaneBlastStacks'),
}
BOOLEAN_LABELS = {'usable':('可用','不可用'),'range':('范围内','范围外'),'moving':('移动中','站定'),'combat':('战斗中','脱战'),'cooldown':('冷却中','可用'),'auraPresence':('存在','不存在'),'cdmCooldown':('活动','非活动'),'cdmBuff':('存在','不存在'),'learned':('已学','未学'),'succeeded':('已成功','未成功'),'lossOfControl':('存在','不存在'),'targetCasting':('施法／引导中','空闲'),'targetInterruptible':('可打断','不可打断'),'targetIsPlayer':('玩家','非玩家'),'targetDead':('已死亡','存活')}

class Inspector(ttk.Frame):
    def __init__(self, parent, commit):
        super().__init__(parent); self.commit=commit; self.row=None; self.vars=[]
        self.title=ttk.Label(self,text='选择技能以编辑',font=('Microsoft YaHei UI',12,'bold')); self.title.pack(anchor='w',pady=4)
        self.canvas=tk.Canvas(self,highlightthickness=0,background='#f3f4f6'); bar=ttk.Scrollbar(self,orient='vertical',command=self.canvas.yview)
        bar.pack(side='right',fill='y'); self.canvas.pack(side='left',fill='both',expand=True); self.canvas.configure(yscrollcommand=bar.set)
        self.content=ttk.Frame(self.canvas,padding=4); self.window=self.canvas.create_window((0,0),window=self.content,anchor='nw')
        self.content.bind('<Configure>',lambda e:self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>',lambda e:self.canvas.itemconfigure(self.window,width=e.width))

    def show(self,row=None):
        self.row=row; self.vars=[]
        for child in self.content.winfo_children(): child.destroy()
        if not isinstance(row,dict): self.title.config(text='选择技能以编辑'); return
        self.title.config(text=f"{row.get('name') or '技能'} · ID {row.get('spellID','未知')}")
        base=ttk.LabelFrame(self.content,text='常用设置',padding=6); base.pack(fill='x',pady=4)
        enabled=tk.BooleanVar(master=self,value=row.get('enabled',True)); self.vars.append(enabled)
        ttk.Checkbutton(base,text='启用',variable=enabled,command=lambda:self.field('enabled',enabled.get())).pack(anchor='w')
        line=ttk.Frame(base); line.pack(fill='x'); ttk.Label(line,text='人工内置CD（秒）').pack(side='left')
        cd=tk.StringVar(master=self,value=str(_seconds(row))); self.vars.append(cd)
        box=ttk.Entry(line,textvariable=cd,width=10); box.pack(side='right'); box.bind('<FocusOut>',lambda e:self.cooldown(cd,box)); box.bind('<Return>',lambda e:self.cooldown(cd,box))
        behavior=row.get('behavior') or {}; line=ttk.Frame(base); line.pack(fill='x',pady=3); ttk.Label(line,text='触发方式').pack(side='left')
        choices={'持续推荐':'continuous','条件重触发':'edge','每目标':'target','每战斗':'combat'}; reverse={v:k for k,v in choices.items()}
        trigger=tk.StringVar(master=self,value=reverse.get(behavior.get('trigger','continuous'),'未知')); self.vars.append(trigger)
        select=ttk.Combobox(line,textvariable=trigger,values=list(choices),state='readonly',width=16); select.pack(side='right')
        select.bind('<<ComboboxSelected>>',lambda e:self.behavior('trigger',choices[trigger.get()]))
        try: strategies=sequence(row.get('strategies') or {},8)
        except ValueError:
            ttk.Label(self.content,text='策略格式未知，原数据已保留；请使用高级编辑器查看。',wraplength=380).pack(anchor='w'); return
        for mode,title in (('use','使用策略 · 全部满足才允许'),('skip','跳过策略 · 任一组满足则跳过')):
            block=ttk.LabelFrame(self.content,text=title,padding=6); block.pack(fill='x',pady=4)
            for key,strategy in strategies.items():
                if strategy.get('mode')!=mode: continue
                card=ttk.LabelFrame(block,text=f'条件组 {key} · 组内全部满足',padding=5); card.pack(fill='x',pady=3)
                try: conditions=sequence(strategy.get('conditions'),8)
                except ValueError:
                    ttk.Label(card,text='条件格式未知，已保留').pack(anchor='w'); continue
                for ci,c in conditions.items():
                    if not isinstance(c,dict): ttk.Label(card,text='未知条件，已保留').pack(anchor='w'); continue
                    self.condition(card,key,ci,c)
                controls=ttk.Frame(card); controls.pack(fill='x')
                ttk.Button(controls,text='＋ 条件',command=lambda k=key:self.choose_condition(k)).pack(side='left')
                ttk.Button(controls,text='删除条件组',command=lambda k=key:self.delete_strategy(k)).pack(side='right')
            ttk.Button(block,text='＋ 新条件组',command=lambda m=mode:self.choose_condition(None,m)).pack(anchor='w',pady=3)

    def apply(self,row):
        self.commit(row)

    def field(self,key,value):
        try: self.apply(set_fields(self.row,{key:value}))
        except ValueError as exc: messagebox.showerror('设置无效',str(exc),parent=self)

    def behavior(self,key,value):
        try: self.apply(set_behavior(self.row,{key:value}))
        except ValueError as exc: messagebox.showerror('设置无效',str(exc),parent=self)

    def cooldown(self,var,widget):
        try:
            n=float(var.get())
            if n==_seconds(self.row): return
            self.apply(set_internal_cd(self.row,n))
        except ValueError as exc: messagebox.showerror('人工内置CD无效',str(exc),parent=self); widget.focus_set()

    def condition(self,parent,si,ci,c):
        panel=ttk.Frame(parent); panel.pack(fill='x',pady=3)
        top=ttk.Frame(panel); top.pack(fill='x'); ttk.Label(top,text=condition_text(c),wraplength=290).pack(side='left',fill='x',expand=True)
        ttk.Button(top,text='删除',command=lambda:self.delete_condition(si,ci)).pack(side='right')
        kind=c.get('kind')
        if kind not in KINDS or c.get('op'): return
        if kind in NUMERIC:
            for field,label in (('min','下限'),('max','上限')):
                self.number(panel,si,ci,c,field,label,2000 if kind=='distance' else 10 if kind=='comboPoints' else 4 if kind=='arcaneBlastStacks' else 40,kind!='distance')
            if kind=='nearbyEnemies': self.choice(panel,si,ci,c,'radius','范围', {f'{n} 码':n for n in (5,10,20,25,30,35,40)})
        elif kind=='targetType': self.choice(panel,si,ci,c,'target','目标',{'敌对':'enemy','友方':'friendly','自身':'self','无目标':'none','中立':'neutral'})
        elif kind=='targetClassification':
            self.choice(panel,si,ci,c,'classification','目标分类',
                        {label:value for value,label in CONDITION_CAPABILITIES[kind]['values']})
        elif kind=='targetCreatureType':
            self.choice(panel,si,ci,c,'creatureType','目标生物类型',
                        {label:value for value,label in CONDITION_CAPABILITIES[kind]['values']})
        else:
            yes,no=BOOLEAN_LABELS.get(kind,('是','否')); self.choice(panel,si,ci,c,'value','状态',{yes:True,no:False},True)
            if kind=='lossOfControl': self.choice(panel,si,ci,c,'control','类型',{'任意':'any','昏迷':'stun','恐惧':'fear','迷惑':'confuse'})
            if kind in ('auraPresence','cdmCooldown','cdmBuff','learned','succeeded'): self.number(panel,si,ci,c,'spellID','观察技能ID（空为本技能）',16777215,True)

    def choice(self,parent,si,ci,c,field,label,choices,default=None):
        line=ttk.Frame(parent); line.pack(fill='x'); ttk.Label(line,text=label).pack(side='left')
        current=c.get(field,default); value=next((name for name,v in choices.items() if type(v)==type(current) and v==current),'未知')
        var=tk.StringVar(master=self,value=value); self.vars.append(var); box=ttk.Combobox(line,textvariable=var,values=list(choices),state='readonly',width=15); box.pack(side='right')
        box.bind('<<ComboboxSelected>>',lambda e:self.update_condition(si,ci,field,choices[var.get()]))

    def number(self,parent,si,ci,c,field,label,limit,integer):
        line=ttk.Frame(parent); line.pack(fill='x'); ttk.Label(line,text=label).pack(side='left')
        var=tk.StringVar(master=self,value=str(c.get(field,''))); self.vars.append(var); box=ttk.Entry(line,textvariable=var,width=12); box.pack(side='right')
        def save(event=None):
            try:
                text=var.get().strip(); value=(int(text) if integer else float(text)) if text else None
                if value is not None and (not math.isfinite(value) or value<0 or value>limit or (field=='spellID' and value==0)): raise ValueError('数值超出范围')
                if value==c.get(field): return
                self.update_condition(si,ci,field,value)
            except ValueError as exc: messagebox.showerror('条件无效',str(exc),parent=self); box.focus_set()
        box.bind('<FocusOut>',save); box.bind('<Return>',save)

    def update_condition(self,si,ci,field,value):
        try:
            strategies=copy.deepcopy(self.row.get('strategies') or {}); c=strategies[si]['conditions'][ci]
            if value is None: c.pop(field,None)
            else: c[field]=value
            if c.get('min',0)>c.get('max',2000): raise ValueError('下限不能大于上限')
            self.apply(replace_strategies(self.row,strategies))
        except (ValueError,KeyError,TypeError) as exc: messagebox.showerror('条件无效',str(exc),parent=self)

    def choose_condition(self,si,mode=None):
        names=[f'{category} · {KINDS[kind]}' for category,kinds in CATEGORIES.items() for kind in kinds]
        dialog=tk.Toplevel(self); dialog.title('选择条件'); dialog.geometry('400x440'); ttk.Label(dialog,text='搜索并选择条件').pack(anchor='w',padx=8,pady=5)
        search=tk.StringVar(master=dialog); ttk.Entry(dialog,textvariable=search).pack(fill='x',padx=8); listing=tk.Listbox(dialog,exportselection=False); listing.pack(fill='both',expand=True,padx=8,pady=5)
        pairs=[(f'{category} · {KINDS[kind]}',kind) for category,kinds in CATEGORIES.items() for kind in kinds]; visible=[]
        def refresh(*_):
            visible[:]=[(label,kind) for label,kind in pairs if search.get().strip().lower() in label.lower()]; listing.delete(0,'end')
            for label,_ in visible: listing.insert('end',label)
        def add():
            selection=listing.curselection()
            if not selection: return
            kind=visible[selection[0]][1]; c={'kind':kind}
            if kind in NUMERIC: c['min']=0; c.update({'radius':10} if kind=='nearbyEnemies' else {})
            elif kind=='targetType': c['target']='enemy'
            elif kind=='targetClassification': c['classification']='normal'
            elif kind=='targetCreatureType': c['creatureType']='beast'
            else: c['value']=True; c.update({'control':'any'} if kind=='lossOfControl' else {})
            try:
                strategies=copy.deepcopy(self.row.get('strategies') or {}); sequence(strategies,8)
                if si is None:
                    if len(strategies)>=8: raise ValueError('最多8条策略')
                    strategies[len(strategies)+1]={'mode':mode,'conditions':{1:c}}
                else:
                    cond=sequence(strategies[si]['conditions'],8)
                    if len(cond)>=8: raise ValueError('每条策略最多8个条件')
                    cond[len(cond)+1]=c
                self.apply(replace_strategies(self.row,strategies)); dialog.destroy()
            except (ValueError,KeyError,TypeError) as exc: messagebox.showerror('无法添加',str(exc),parent=dialog)
        search.trace_add('write',refresh); refresh(); ttk.Button(dialog,text='添加所选条件',command=add).pack(pady=5)

    def delete_strategy(self,si):
        if not messagebox.askyesno('删除条件组','确定删除此条件组及其中全部条件？',parent=self): return
        strategies=copy.deepcopy(self.row.get('strategies') or {}); strategies.pop(si); self.apply(replace_strategies(self.row,{i+1:s for i,s in enumerate(strategies.values())}))

    def delete_condition(self,si,ci):
        strategies=copy.deepcopy(self.row.get('strategies') or {}); conditions=strategies[si]['conditions']
        if len(conditions)<=1: messagebox.showinfo('无法删除','每组至少保留一个条件；可删除整个条件组。',parent=self); return
        conditions.pop(ci); strategies[si]['conditions']={i+1:c for i,c in enumerate(conditions.values())}; self.apply(replace_strategies(self.row,strategies))
