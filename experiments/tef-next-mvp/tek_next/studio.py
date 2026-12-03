"""TEK Next 独立工作台，K1 仅保存本地工作区名称。"""
import json
import copy
import sys
import queue
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

if os.environ.get('TEK_NEXT_WORKSPACE'):
    ROOT=Path(os.environ['TEK_NEXT_WORKSPACE'])
elif getattr(sys,'frozen',False) and 'Candidate' in Path(sys.executable).stem:
    ROOT=Path(sys.executable).resolve().parent/'candidate-data'
else:
    ROOT=Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'TEKNextLab'
FILE = ROOT / 'workspace.json'
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tek_lab'))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import Observer, read_tef_db, encode, collections, library, key_label
from editors import RowEditor
from plan_model import sequence
from plan_exchange import dumps as export_pack, loads as import_pack, bundle_from_db, apply_bundle, parse_json, decode_payload, MAX_BYTES
from tef_share import loads as load_tef_code, dumps as dump_tef_code, validate_plan, validate_policy, validate_bundle
from plan_model import replace_strategies

BG, WHITE, BORDER, MUTED = '#f3f4f6', '#ffffff', '#d1d5db', '#6b7280'

class Draft:
    def __init__(self, path=FILE):
        self.path = Path(path)
        self.saved = {'version': 1, 'workspace_name': '我的工作区'}
        self.error = None
        self.imported = None
        if self.path.exists():
            try:
                if self.path.stat().st_size>32*1024*1024: raise ValueError('工作区文件过大')
                value = parse_json(self.path.read_text(encoding='utf-8'))
                if not isinstance(value, dict) or type(value.get('version')) is not int or value.get('version') != 1 or not isinstance(value.get('workspace_name'), str):
                    raise ValueError('不支持的工作区格式')
                if value.get('imported') is not None:
                    imported=decode_payload(value['imported'])
                    if not isinstance(imported,dict): raise ValueError('导入配置格式无效')
                    self.imported=imported
                self.saved = value
            except (OSError, ValueError, TypeError, RecursionError) as exc:
                self.error = str(exc)
        self.name = self.saved['workspace_name']

    def save(self):
        if self.error:
            raise ValueError('原配置无法读取，已阻止覆盖：' + self.error)
        name = self.name.strip()
        if not name or len(name) > 80:
            raise ValueError('工作区名称须为 1～80 个字符')
        value = dict(self.saved, workspace_name=name, imported=encode(self.imported) if self.imported is not None else None)
        if value['imported'] is not None: decode_payload(value['imported'])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as f:
                tmp = f.name
                json.dump(value, f, ensure_ascii=False, indent=2,allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            if tmp and os.path.exists(tmp): os.unlink(tmp)
        self.saved = value
        self.name = name

    def cancel(self):
        self.name = self.saved['workspace_name']
        self.imported = decode_payload(self.saved['imported']) if self.saved.get('imported') is not None else None

class App:
    def __init__(self, root, path=FILE):
        self.root, self.draft = root, Draft(path)
        self.observer=Observer(); self.plans=[]; self.selected_plan=None; self.observed_actions=[]; self.library_entries=[]
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.title('TEK Next · 战术配置工作台')
        root.geometry('1200x760'); root.minsize(960, 600); root.configure(bg=BG)
        style = ttk.Style(root); style.theme_use('clam')
        style.configure('.', font=('Microsoft YaHei UI', 10), background=BG, foreground='#22252a')
        style.configure('TButton', padding=(9, 5)); style.configure('Treeview', rowheight=40, background=WHITE, fieldbackground=WHITE)
        style.configure('Treeview.Heading', background='#e7e9ec', font=('Microsoft YaHei UI', 10, 'bold'))
        style.configure('TNotebook.Tab', padding=(14, 7), background='#e7e9ec'); style.map('TNotebook.Tab', background=[('selected','#dceafe')], foreground=[('selected','#164a8a')], padding=[('selected',(17,10))]); style.map('Treeview', background=[('selected', '#dceafe')], foreground=[('selected','#22252a')])
        top = ttk.Frame(root, padding=10); top.pack(fill='x')
        ttk.Label(top, text='TEK Next', font=('Microsoft YaHei UI', 17, 'bold')).pack(side='left', padx=(5,22))
        ttk.Label(top, text='角色：未知').pack(side='left', padx=10)
        ttk.Label(top, text='编辑方案：未接入  |  实际使用方案：未知').pack(side='left', padx=10)
        self.ap_label=ttk.Label(top, text='● AP 未连接', foreground=MUTED); self.ap_label.pack(side='left', padx=10)
        ttk.Button(top, text='保存工作区', command=self.save).pack(side='right', padx=4)
        ttk.Button(top, text='取消修改', command=self.cancel).pack(side='right', padx=4)
        self.observe_button=ttk.Button(top, text='开始观察', command=self.start_observe); self.observe_button.pack(side='right', padx=4)
        ttk.Button(top, text='停止观察', command=self.stop_observe).pack(side='right', padx=4)
        body = ttk.Panedwindow(root, orient='horizontal'); body.pack(fill='both', expand=True, padx=10, pady=(0,8))
        left=ttk.Frame(body, padding=8, width=210); middle=ttk.Frame(body, padding=8); right=ttk.Frame(body, padding=10, width=320)
        body.add(left, weight=1); body.add(middle, weight=5); body.add(right, weight=2)
        ttk.Label(left, text='工作区', font=('Microsoft YaHei UI', 12, 'bold')).pack(anchor='w', pady=(0,7))
        self.name = tk.StringVar(value=self.draft.name)
        ttk.Entry(left, textvariable=self.name).pack(fill='x')
        ttk.Label(left, text='方案', font=('Microsoft YaHei UI', 12, 'bold')).pack(anchor='w', pady=(20,6))
        self.tree=ttk.Treeview(left, show='tree', height=5); self.tree.pack(fill='x')
        self.tree.bind('<<TreeviewSelect>>',self.select_plan)
        ttk.Button(left,text='重命名方案',command=self.rename_plan).pack(fill='x',pady=2)
        self.plan_status=ttk.Label(left,text='未选择方案',foreground=MUTED); self.plan_status.pack(anchor='w')
        controls=ttk.Frame(left); controls.pack(fill='x')
        ttk.Button(controls,text='启用／停用',command=self.toggle_plan).pack(side='left')
        ttk.Button(controls,text='设为草稿使用',command=self.select_active_plan).pack(side='left')
        ttk.Button(left,text='一键导入原版 TEF_DB',command=self.import_original).pack(fill='x',pady=5)
        share=ttk.Menubutton(left,text='方案导入／导出'); menu=tk.Menu(share,tearoff=False)
        for title,command in (('导出当前方案（实验JSON）',lambda:self.export_plan(False)),('导出全部方案（实验JSON）',lambda:self.export_plan(True)),('导入实验方案包',self.import_plan),('导出原版方案码',lambda:self.share_code('plan')),('导出原版整包码',lambda:self.share_code('bundle')),('导出原版策略码',lambda:self.share_code('policy')),('导入原版分享码',lambda:self.share_code('import'))):
            menu.add_command(label=title,command=command)
        share.configure(menu=menu); share.pack(fill='x',pady=2)
        ttk.Label(left, text='技能库', font=('Microsoft YaHei UI', 12, 'bold')).pack(anchor='w', pady=(20,6))
        self.search=tk.StringVar(); search=ttk.Entry(left,textvariable=self.search); search.pack(fill='x'); self.search.trace_add('write',lambda *_: self.refresh_library())
        self.library=tk.Listbox(left,exportselection=False); self.library.pack(fill='both',expand=True,pady=8)
        ttk.Label(left,text='方案及公开动作目录；不代表已学。物品保持独立类型。',foreground=MUTED,wraplength=190).pack(anchor='w')
        tabs=ttk.Notebook(middle); tabs.pack(fill='both', expand=True); self.tabs=tabs; self.tables={}; self.pages={}
        for title in ('优先级推荐','列表循环','增益与紧急','技能组'):
            page=ttk.Frame(tabs, padding=8); tabs.add(page, text=title); self.pages[title]=page
            if title=='技能组':
                ttk.Label(page,text='技能组嵌入列表循环或优先级推荐。请选择对应方案中的技能组，点击“编辑条目”查看组内技能与策略。',foreground=MUTED,wraplength=500).pack(anchor='w',pady=8)
                continue
            bar=ttk.Frame(page); bar.pack(fill='x', pady=(0,8))
            ttk.Button(bar,text='切换启用',command=self.toggle_row).pack(side='left',padx=(0,4))
            ttk.Button(bar,text='上移',command=lambda:self.move_row(-1)).pack(side='left',padx=4)
            ttk.Button(bar,text='下移',command=lambda:self.move_row(1)).pack(side='left',padx=4)
            ttk.Button(bar,text='删除',command=self.delete_row).pack(side='left',padx=4)
            ttk.Button(bar,text='添加所选技能',command=self.add_skill).pack(side='left',padx=4)
            ttk.Button(bar,text='添加ID',command=self.add_id).pack(side='left',padx=4)
            ttk.Button(bar,text='编辑条目',command=self.edit_row).pack(side='left',padx=4)
            ttk.Button(bar,text='编辑策略',command=lambda:self.edit_row(strategy=True)).pack(side='left',padx=4)
            ttk.Button(bar,text='新建技能组',command=self.add_group).pack(side='left',padx=4)
            table=ttk.Treeview(page, columns=('id','key','enabled'), show='headings')
            for col, text, width in [('id','技能 / 精确 ID',260),('key','按键',80),('enabled','启用',80)]:
                table.heading(col,text=text); table.column(col,width=width,anchor='center')
            table.pack(fill='both', expand=True); self.tables[title]=table
            table.bind('<<TreeviewSelect>>',self.select_row)
            ttk.Label(page,text='选择左侧方案；编辑仅影响实验草稿，保存工作区后生效。',foreground=MUTED).pack(anchor='w',pady=8)
        ttk.Label(right,text='策略详情',font=('Microsoft YaHei UI',12,'bold')).pack(anchor='w')
        ttk.Separator(right).pack(fill='x',pady=10)
        self.details=ttk.Label(right,text='未选择条目',font=('Microsoft YaHei UI',12,'bold'),wraplength=290,justify='left'); self.details.pack(anchor='w',pady=8)
        ttk.Label(right,text='选择条目并点击“编辑条目”，可调整策略、次数及技能组。',foreground=MUTED,justify='left',wraplength=290).pack(anchor='w',pady=8)
        ttk.Label(right,text='技能组无单一技能绑定，显示为“—”。',foreground=MUTED,wraplength=290).pack(anchor='w',pady=8)
        bottom=ttk.Frame(root,padding=(10,4)); bottom.pack(fill='x',side='bottom'); self.bottom=bottom
        self.status=ttk.Label(bottom,text='AP：未连接    |    协议：未确认    |    最后有效时间：无',foreground=MUTED); self.status.pack(side='left')
        ttk.Button(bottom,text='诊断 ▸',command=self.toggle).pack(side='right')
        self.diag=ttk.Frame(root,padding=8)
        self.diag_text=ttk.Label(self.diag,text='观察尚未启动；等待有效公开数据。\n原版配置可导入实验草稿，不会回写游戏。',justify='left',foreground=MUTED)
        self.diag_text.pack(anchor='w')
        self.refresh_plans(); root.after(200,self.poll_observe)
        if self.draft.error: self.diag_text.configure(text='工作区文件读取失败，已阻止覆盖：'+self.draft.error); self.diag.pack(fill='x',before=bottom)

    def close(self):
        self.observer.stop(); self.root.destroy()
    def start_observe(self):
        self.observer.start(); self.ap_label.config(text='● AP 等待游戏',foreground=MUTED)
    def stop_observe(self):
        self.observer.stop(); self.ap_label.config(text='● AP 已停止',foreground=MUTED)
        self.observed_actions=[]; self.refresh_library()
        self.status.config(text='观察已停止 | 当前状态未知'); self.diag_text.config(text='观察已停止；当前数据已清除。')
    def poll_observe(self):
        try:
            status,reason,fields=self.observer.events.get_nowait()
            if not self.observer.stop_event.is_set():
                labels={'VALID':'已连接','WAITING':'等待心跳','DISCONNECTED':'未连接','STALE':'已过期','INVALID':'识别失败','SIMULATED':'模拟帧','INCOMPLETE':'区域不足'}
                self.ap_label.config(text='● AP '+labels.get(status,status),foreground='#16813b' if status=='VALID' else MUTED)
                self.status.config(text='AP：'+labels.get(status,status)+' | 协议：'+('Format 9' if status=='VALID' else '未确认')+' | '+reason)
                shown={k:v for k,v in fields.items() if k!='动作目录'} if isinstance(fields,dict) else None
                self.diag_text.config(text=('公开字段：'+str(shown)+'；动作目录：'+str(len(fields.get('动作目录',[])))+'项') if shown is not None else ('观察状态：'+labels.get(status,status)+'；'+reason))
                actions=fields.get('动作目录',[]) if isinstance(fields,dict) else []
                if actions!=self.observed_actions:
                    self.observed_actions=actions; self.refresh_library()
                    if self.selected_plan:
                        table=self.tables[self.selected_plan[0]]; old=table.selection(); self.refresh_rows()
                        if old and table.exists(old[0]): table.selection_set(old[0])
        except queue.Empty: pass
        self.root.after(200,self.poll_observe)
    def import_original(self):
        roots=(Path(r'E:\World of Warcraft\_forever_\WTF\Account'),Path(r'C:\Program Files (x86)\World of Warcraft\_forever_\WTF\Account'))
        candidates=[file for root in roots if root.exists() for file in root.glob('*/SavedVariables/Tactic Echo Forever.lua')]
        path=str(candidates[0]) if len(candidates)==1 else filedialog.askopenfilename(title='选择原版 TEF_DB 文件',filetypes=[('Lua 配置','*.lua')])
        if not path: return
        try:
            data=read_tef_db(path)
            if not collections(data): raise ValueError('未找到可识别的职业方案')
            self.draft.imported=data; self.refresh_plans()
            messagebox.showinfo('导入完成','已导入原版配置草稿；请点击保存工作区。原文件不会被修改。')
        except (OSError,ValueError,TypeError,RecursionError) as exc: messagebox.showerror('导入失败',str(exc))
    def refresh_plans(self):
        self.plans=collections(self.draft.imported) if isinstance(self.draft.imported,dict) else []
        self.tree.delete(*self.tree.get_children()); self.selected_plan=None
        for i,(kind,cls,scene,rows) in enumerate(self.plans):
            name=self.plan_name(kind,cls,scene)
            self.tree.insert('', 'end',iid=str(i),text=f'{kind} · {cls} · {name or scene} ({len(rows)})')
        self.refresh_library()
        for table in self.tables.values(): table.delete(*table.get_children())
        self.refresh_plan_status()
    def export_plan(self,all_plans):
        if self.draft.imported is None: messagebox.showerror('无法导出','请先导入原版配置。'); return
        if not all_plans and not self.selected_plan: messagebox.showerror('无法导出','请选择方案。'); return
        if all_plans: kind,data,metadata='all',bundle_from_db(self.draft.imported),{}
        else:
            source,cls,scene,data=self.selected_plan
            kind,metadata='plan',{'source':source,'class':cls,'scene':scene,'name':self.plan_name(source,cls,scene)}
        try: content=export_pack(kind,data,metadata)
        except (ValueError,TypeError,RecursionError) as exc: messagebox.showerror('导出失败',str(exc)); return
        path=filedialog.asksaveasfilename(title='导出实验方案包',defaultextension='.json',filetypes=[('实验方案包','*.json')])
        if not path: return
        tmp=None
        try:
            target=Path(path)
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=target.parent,delete=False) as f:
                tmp=f.name; f.write(content); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,target)
        except OSError as exc: messagebox.showerror('导出失败',str(exc))
        finally:
            if tmp and os.path.exists(tmp): os.unlink(tmp)
    def import_plan(self):
        path=filedialog.askopenfilename(title='导入实验方案包',filetypes=[('实验方案包','*.json')])
        if not path: return
        try:
            source=Path(path)
            if source.stat().st_size>MAX_BYTES: raise ValueError('方案包过大')
            kind,metadata,data=import_pack(source.read_text(encoding='utf-8-sig'))
            if kind=='all':
                if self.draft.imported is None: raise ValueError('请先导入原版配置作为目标')
                merged=apply_bundle(self.draft.imported,data)
                if not collections(merged): raise ValueError('方案包中没有可识别方案')
                if not messagebox.askyesno('确认导入','替换当前实验工作区的全部方案草稿？'): return
                self.draft.imported=merged; self.refresh_plans()
            else:
                if not self.selected_plan: raise ValueError('请先选择目标方案')
                source_name,cls,scene,rows=self.selected_plan
                if metadata.get('source')!=source_name or metadata.get('class')!=cls: raise ValueError('方案类型或职业不匹配')
                sequence(data,16)
                if not messagebox.askyesno('确认导入','替换当前方案草稿？'): return
                imported_name=metadata.get('name')
                if imported_name is not None: self.set_plan_name(source_name,cls,scene,imported_name)
                rows.clear(); rows.update(data); self.refresh_rows()
        except (OSError,ValueError,TypeError,RecursionError) as exc: messagebox.showerror('导入失败',str(exc))
    def _share_plan(self,kind,cls,scene,rows):
        return {'schema':1,'class':cls.split(':')[0],'source':'manual' if kind=='列表循环' else 'apl',
                'name':self.plan_name(kind,cls,scene) or {'single':'方案一','multi':'方案二','third':'方案三'}.get(scene,'方案'),
                'rows':copy.deepcopy(rows)}
    def _share_bundle(self,cls):
        db=self.draft.imported; class_name=cls.split(':')[0]
        manual=(db.get('classProfiles') or {}).get(class_name+':base') or {}
        apl=((db.get('apl') or {}).get('custom') or {}).get(class_name) or {}
        if not isinstance(manual,dict) or not isinstance(apl,dict): raise ValueError('方案结构未知')
        plans={'manual':{},'apl':{}}
        for source,kind,group in (('manual','列表循环',manual),('apl','优先级推荐',apl)):
            for scene in ('single','multi','third'):
                plans[source][scene]=self._share_plan(kind,class_name+':base',scene,group.get(scene,{}) or {})
        result={'schema':1,'class':class_name,'plans':plans}
        maintenance=(db.get('maintenance') or {}).get(class_name)
        if maintenance is not None:
            if not isinstance(maintenance,dict) or not isinstance(maintenance.get('rows'),dict): raise ValueError('增益与紧急格式未知')
            result['schema']=2; result['maintenance']={'rows':copy.deepcopy(maintenance['rows'])}
        return validate_bundle(result)
    def share_code(self,mode):
        if not self.selected_plan: messagebox.showerror('分享码','请选择目标职业方案。'); return
        plan_snapshot=self.selected_plan
        kind,cls,scene,rows=plan_snapshot; class_name=cls.split(':')[0]
        row_snapshot=self.tables[kind].selection()
        try:
            if mode=='plan':
                if kind not in ('列表循环','优先级推荐'): raise ValueError('当前方案不能导出单方案码')
                code=dump_tef_code('TEFPLAN',validate_plan(self._share_plan(kind,cls,scene,rows)))
            elif mode=='bundle': code=dump_tef_code('TEFBUNDLE',self._share_bundle(cls))
            elif mode=='policy':
                row=self.active_row()
                if not row: raise ValueError('请选择技能条目')
                value={'schema':1,'class':class_name,'strategies':copy.deepcopy(row.get('strategies') or {})}
                code=dump_tef_code('TEFPOLICY',validate_policy(value))
            else: code=''
        except (ValueError,TypeError,KeyError,RecursionError) as exc: messagebox.showerror('分享码不可用',str(exc)); return
        dialog=tk.Toplevel(self.root); dialog.title('导入原版分享码' if mode=='import' else '导出原版分享码'); dialog.geometry('700x400')
        ttk.Label(dialog,text='分享码只处理纯数据；未知字段不能无损转换时请使用实验JSON。',wraplength=680).pack(anchor='w',padx=8,pady=5)
        text=tk.Text(dialog,wrap='word'); text.pack(fill='both',expand=True,padx=8,pady=5); text.insert('1.0',code)
        def action():
            if mode!='import':
                self.root.clipboard_clear(); self.root.clipboard_append(text.get('1.0','end-1c')); dialog.destroy(); return
            try:
                if self.selected_plan is not plan_snapshot: raise ValueError('目标方案已变化，请重新打开分享码窗口')
                tag,value=load_tef_code(text.get('1.0','end-1c'))
                if value.get('class')!=class_name: raise ValueError('分享码职业与目标方案不一致')
                if tag=='TEFPLAN':
                    validate_plan(value)
                    expected='manual' if kind=='列表循环' else 'apl' if kind=='优先级推荐' else None
                    if value['source']!=expected: raise ValueError('分享码方案类型与目标不一致')
                    if not messagebox.askyesno('确认导入','替换当前方案草稿？',parent=dialog): return
                    self.set_plan_name(kind,cls,scene,value['name']); rows.clear(); rows.update(copy.deepcopy(value['rows'])); self.refresh_rows()
                elif tag=='TEFPOLICY':
                    if self.tables[kind].selection()!=row_snapshot: raise ValueError('目标条目已变化，请重新打开分享码窗口')
                    validate_policy(value); row=self.active_row()
                    if not row: raise ValueError('请选择技能条目')
                    changed=replace_strategies(row,value['strategies'])
                    if not messagebox.askyesno('确认导入','替换当前条目的策略草稿？',parent=dialog): return
                    selected=self.tables[kind].selection(); rows[int(selected[0])]=changed; self.refresh_rows()
                else:
                    validate_bundle(value); db=copy.deepcopy(self.draft.imported)
                    manual=db.setdefault('classProfiles',{}).setdefault(class_name+':base',{})
                    apl=db.setdefault('apl',{}).setdefault('custom',{}).setdefault(class_name,{})
                    names=db.setdefault('planNames',{}).setdefault(class_name,{})
                    for source,target in (('manual',manual),('apl',apl)):
                        named=names.setdefault(source,{})
                        for slot,plan in value['plans'][source].items(): target[slot]=copy.deepcopy(plan['rows']); named[slot]=plan['name']
                    if value['schema']==2:
                        maintenance=db.setdefault('maintenance',{}).setdefault(class_name,{})
                        maintenance['rows']=copy.deepcopy(value['maintenance']['rows'])
                    if not messagebox.askyesno('确认导入','替换该职业六套方案及整包中的增益与紧急草稿？',parent=dialog): return
                    self.draft.imported=db; self.refresh_plans()
                dialog.destroy()
            except (ValueError,TypeError,KeyError,IndexError,AttributeError,RecursionError) as exc: messagebox.showerror('导入失败',str(exc),parent=dialog)
        ttk.Button(dialog,text='确认导入' if mode=='import' else '复制分享码',command=action).pack(pady=6)
    def refresh_library(self):
        self.library.delete(0,'end'); query=self.search.get().strip().lower(); self.library_entries=[]
        entries=[{'kind':'spell','id':item['spellID'],'name':item['name']} for item in library(self.plans)]
        observed_names={a['id']:a.get('name') for a in self.observed_actions if a['kind'] in ('spell','macro') and a.get('name')}
        for entry in entries:
            if entry['name']=='名称未知' and entry['id'] in observed_names: entry['name']=observed_names[entry['id']]
        seen={(x['kind'],x['id']) for x in entries}
        for action in self.observed_actions:
            key=(action['kind'],action['id'])
            if key not in seen:
                seen.add(key); entries.append({'kind':action['kind'],'id':action['id'],'name':action.get('name') or '名称未知'})
        labels={'spell':'技能','macro':'宏','item':'物品'}
        for item in entries:
            text=f"{labels[item['kind']]} · {item['name']} ({item['id']})"
            if query in text.lower(): self.library.insert('end',text); self.library_entries.append(item)
    def plan_name(self,kind,cls,scene):
        if not isinstance(self.draft.imported,dict) or kind not in ('列表循环','优先级推荐'): return None
        try: return self.draft.imported['planNames'][cls.split(':')[0]]['manual' if kind=='列表循环' else 'apl'][scene]
        except (KeyError,TypeError): return None
    def set_plan_name(self,kind,cls,scene,name):
        if kind not in ('列表循环','优先级推荐'): raise ValueError('当前方案不支持重命名')
        if not isinstance(name,str): raise ValueError('方案名称无效')
        name=name.strip()
        if not name or len(name.encode('utf-8'))>64 or any(ord(c)<32 or c=='|' for c in name): raise ValueError('方案名称须为1～64字节，且不能包含控制字符或竖线')
        try:
            names=self.draft.imported.setdefault('planNames',{}).setdefault(cls.split(':')[0],{}).setdefault('manual' if kind=='列表循环' else 'apl',{})
            if not isinstance(names,dict): raise ValueError('名称配置格式未知')
            names[scene]=name
        except (AttributeError,TypeError): raise ValueError('名称配置格式未知')
    def rename_plan(self):
        if not self.selected_plan: return
        kind,cls,scene,_=self.selected_plan
        if kind not in ('列表循环','优先级推荐'): messagebox.showerror('无法重命名','当前方案不支持重命名。'); return
        name=simpledialog.askstring('重命名方案','方案名称：',initialvalue=self.plan_name(kind,cls,scene) or '',parent=self.root)
        if name is None: return
        try:
            self.set_plan_name(kind,cls,scene,name)
            choice=self.tree.selection()
            if choice: self.tree.item(choice[0],text=f'{kind} · {cls} · {name.strip()} ({len(self.selected_plan[3])})')
        except ValueError as exc: messagebox.showerror('无法重命名',str(exc))
    def select_plan(self,event=None):
        choice=self.tree.selection()
        if not choice: return
        self.selected_plan=self.plans[int(choice[0])]
        kind,cls,scene,rows=self.selected_plan
        if kind=='列表循环': self.draft.imported['classProfiles'][cls].setdefault(scene,rows)
        elif kind=='优先级推荐': self.draft.imported['apl']['custom'][cls[:-5]].setdefault(scene,rows)
        self.refresh_plan_status()
        self.tabs.select(self.pages[kind]); self.refresh_rows()
    def refresh_plan_status(self):
        if not self.selected_plan: self.plan_status.config(text='未选择方案'); return
        kind,_,scene,_=self.selected_plan
        if kind not in ('列表循环','优先级推荐'): self.plan_status.config(text='增益启用状态保留原配置'); return
        source='manual' if kind=='列表循环' else 'apl'; db=self.draft.imported
        all_enabled=db.get('enabledPlans',{}); all_selected=db.get('selectedPlans',{})
        if not isinstance(all_enabled,dict) or not isinstance(all_selected,dict): self.plan_status.config(text='方案状态未知（配置格式异常）'); return
        enabled=all_enabled.get(source,{}); selected=all_selected.get(source,'single')
        if not isinstance(enabled,dict) or type(enabled.get(scene,scene=='single')) is not bool: self.plan_status.config(text='方案状态未知（配置格式异常）'); return
        active=enabled.get(scene,scene=='single')
        self.plan_status.config(text=('已启用' if active else '已停用')+(' · 草稿使用' if selected==scene else '')+'（不改变游戏运行）')
    def toggle_plan(self):
        if not self.selected_plan: return
        kind,_,scene,_=self.selected_plan
        if kind not in ('列表循环','优先级推荐'): return
        try:
            source='manual' if kind=='列表循环' else 'apl'; group=self.draft.imported.setdefault('enabledPlans',{}).setdefault(source,{})
            if not isinstance(group,dict): raise ValueError('方案启用配置格式未知')
            if type(group.get(scene,scene=='single')) is not bool: raise ValueError('方案启用状态格式未知')
            group[scene]=not group.get(scene,scene=='single'); self.refresh_plan_status()
        except (ValueError,AttributeError,TypeError) as exc: messagebox.showerror('无法更改',str(exc))
    def select_active_plan(self):
        if not self.selected_plan: return
        kind,_,scene,_=self.selected_plan
        if kind not in ('列表循环','优先级推荐'): return
        try:
            source='manual' if kind=='列表循环' else 'apl'; enabled=(self.draft.imported.get('enabledPlans') or {}).get(source,{})
            if not isinstance(enabled,dict) or type(enabled.get(scene,scene=='single')) is not bool: raise ValueError('方案启用状态格式未知')
            if not enabled.get(scene,scene=='single'): raise ValueError('请先启用该方案')
            selected=self.draft.imported.setdefault('selectedPlans',{})
            if not isinstance(selected,dict): raise ValueError('方案选择配置格式未知')
            selected[source]=scene; self.refresh_plan_status()
        except (ValueError,AttributeError,TypeError) as exc: messagebox.showerror('无法选择',str(exc))
    def refresh_rows(self):
        for table in self.tables.values(): table.delete(*table.get_children())
        if not self.selected_plan: return
        kind,_,_,rows=self.selected_plan; table=self.tables[kind]
        for key,row in sorted(rows.items(),key=lambda x: str(x[0]).zfill(8)):
            if not isinstance(row,dict): continue
            sid=row.get('spellID','—')
            observed_name=next((a.get('name') for a in self.observed_actions if a['kind'] in ('spell','macro') and a['id']==sid and a.get('name')),None)
            name=row.get('name') or ('技能组' if row.get('group') else observed_name or '名称未知')
            keys=[]
            if not row.get('group'):
                for action in self.observed_actions:
                    binding=key_label(action['key'])
                    if action['kind'] in ('spell','macro') and action['id']==sid and binding and binding not in keys: keys.append(binding)
            table.insert('', 'end',iid=str(key),values=(f'{name} / {sid}','、'.join(keys) or '—','是' if row.get('enabled',True) else '否'))
    def active_row(self):
        if not self.active_plan(): return None
        table=self.tables[self.selected_plan[0]]; selected=table.selection()
        if not selected: return None
        key=selected[0]; rows=self.selected_plan[3]
        return rows.get(int(key) if key.isdecimal() else key)
    def active_plan(self):
        return bool(self.selected_plan and self.tabs.select()==str(self.pages[self.selected_plan[0]]))
    def select_row(self,event=None):
        row=self.active_row()
        if row: self.details.config(text=str(row.get('name') or '技能组')+'\n精确 ID：'+str(row.get('spellID','—'))+'\n未知字段原样保留。')
    def edit_row(self, strategy=False):
        row=self.active_row()
        if not row:
            messagebox.showinfo('请选择条目','请先选择左侧方案，再选择要编辑的技能。',parent=self.root)
            return
        table=self.tables[self.selected_plan[0]]; selected=table.selection()
        if not selected or not selected[0].isdecimal(): return
        key=int(selected[0]); rows=self.selected_plan[3]; original=row; snapshot=copy.deepcopy(row)
        def save(value):
            if not self.selected_plan or self.selected_plan[3] is not rows: raise ValueError('目标方案已变化，请关闭编辑器并重新打开。')
            if rows.get(key) is not original or rows.get(key)!=snapshot: raise ValueError('条目已被其他操作修改，请关闭编辑器并重新打开。')
            rows[key]=value; self.refresh_rows(); table.selection_set(str(key))
        try:
            editor=RowEditor(self.root,row,self.selected_plan[0]=='列表循环',save,maintenance=self.selected_plan[0]=='增益与紧急')
            if strategy: editor.tabs.select(1)
        except (ValueError,TypeError,KeyError) as exc: messagebox.showerror('无法编辑',str(exc))
    def add_group(self):
        if self.selected_plan and self.selected_plan[0]=='增益与紧急': messagebox.showerror('无法新建','增益与紧急不支持技能组。'); return
        row=self.active_row()
        if not row or row.get('group') or type(row.get('spellID')) is not int or row['spellID']<=0: messagebox.showerror('无法新建','请选择一个精确技能条目作为首步。'); return
        rows=self.selected_plan[3]
        try:
            sequence(rows,16)
            if len(rows)>=16: raise ValueError('方案已达到16项上限')
            sid=row['spellID']; name=row.get('name') or next((x['name'] for x in library(self.plans) if x['spellID']==sid),'名称未知')
            step={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
            group={'name':'新技能组','rounds':1,'steps':{1:step}}
            parent={'name':'新技能组','spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True,'group':group}
            if self.selected_plan[0]!='列表循环': parent={'spellID':sid,'enabled':True,'group':group}
            rows[len(rows)+1]=parent; self.refresh_rows()
        except ValueError as exc: messagebox.showerror('无法新建',str(exc))
    def add_id(self):
        if not self.active_plan(): return
        if self.selected_plan[0]=='增益与紧急': messagebox.showerror('无法添加','当前没有可确认的增益资格目录，请复制已有条目。'); return
        rows=self.selected_plan[3]
        try:
            sequence(rows,16)
            if len(rows)>=16: raise ValueError('方案已达到16项上限')
            sid=simpledialog.askinteger('添加技能','输入精确技能 ID：',minvalue=1,maxvalue=16777215,parent=self.root)
            if sid is None: return
            if self.selected_plan[0]=='增益与紧急' and any(isinstance(x,dict) and x.get('spellID')==sid for x in rows.values()): raise ValueError('增益与紧急不支持重复技能ID')
            if self.selected_plan[0]=='列表循环':
                name=simpledialog.askstring('添加技能','输入技能名称（供显示）：',parent=self.root)
                if not name or len(name.encode('utf-8'))>128 or any(ord(c)<32 or c=='|' for c in name): raise ValueError('技能名称无效')
                row={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
            else: row={'spellID':sid,'enabled':True}
            rows[len(rows)+1]=row; self.refresh_rows()
        except ValueError as exc: messagebox.showerror('无法添加',str(exc))
    def toggle_row(self):
        row=self.active_row()
        if row is not None: row['enabled']=not row.get('enabled',True); self.refresh_rows()
    def move_row(self,delta):
        if not self.active_plan(): return
        table=self.tables[self.selected_plan[0]]; selection=table.selection()
        if not selection or not selection[0].isdecimal(): return
        rows=self.selected_plan[3]; key=int(selection[0]); other=key+delta
        if key not in rows or other not in rows: return
        rows[key],rows[other]=rows[other],rows[key]; self.refresh_rows(); table.selection_set(str(other))
    def delete_row(self):
        if not self.active_plan(): return
        table=self.tables[self.selected_plan[0]]; selection=table.selection()
        if not selection or not selection[0].isdecimal(): return
        rows=self.selected_plan[3]; key=int(selection[0])
        if any(type(k) is not int for k in rows) or sorted(rows)!=list(range(1,len(rows)+1)): messagebox.showerror('无法删除','列表索引异常，已保留原始数据。'); return
        del rows[key]
        for i in range(key+1,len(rows)+2): rows[i-1]=rows.pop(i)
        self.refresh_rows()
    def add_skill(self):
        if not self.active_plan() or not self.library.curselection(): return
        item=self.library_entries[self.library.curselection()[0]]
        if item['kind']=='item': messagebox.showerror('无法添加','原版技能方案没有确认的物品条目格式，已保留物品身份。'); return
        match={'spellID':item['id'],'name':item['name']}
        rows=self.selected_plan[3]
        if any(type(k) is not int for k in rows) or sorted(rows)!=list(range(1,len(rows)+1)) or len(rows)>=16:
            messagebox.showerror('无法添加','列表索引异常或已达到 16 项上限。'); return
        row=None
        for kind,_,_,source in self.plans:
            if kind != self.selected_plan[0]: continue
            for candidate in source.values():
                if isinstance(candidate,dict) and candidate.get('spellID')==match['spellID'] and not candidate.get('group'):
                    row=copy.deepcopy(candidate); break
            if row is not None: break
        if row is None:
            if self.selected_plan[0]=='增益与紧急': messagebox.showerror('无法添加','当前没有可确认的增益资格目录，请复制已有条目。'); return
            sid=match['spellID']; name=match['name']
            if self.selected_plan[0]=='列表循环':
                if name=='名称未知': name=simpledialog.askstring('添加技能','输入技能名称（供显示）：',parent=self.root)
                if not name or len(name.encode('utf-8'))>128 or any(ord(c)<32 or c=='|' for c in name): messagebox.showerror('无法添加','技能名称未知或无效。'); return
                row={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
            else: row={'spellID':sid,'enabled':True}
        rows[len(rows)+1]=row; self.refresh_rows()
    def toggle(self):
        if self.diag.winfo_manager(): self.diag.pack_forget()
        else: self.diag.pack(fill='x',before=self.bottom)
    def save(self):
        self.draft.name=self.name.get()
        try: self.draft.save(); self.name.set(self.draft.name); messagebox.showinfo('保存工作区','实验工作区和导入方案草稿已保存；原版配置未修改。')
        except (OSError, ValueError) as e: messagebox.showerror('保存失败',str(e))
    def cancel(self): self.draft.cancel(); self.name.set(self.draft.name); self.refresh_plans()

def main():
    root=tk.Tk(); app=App(root)
    if '--smoke-test' in sys.argv:
        root.withdraw(); root.update_idletasks(); app.close(); return
    root.mainloop()
if __name__ == '__main__': main()
