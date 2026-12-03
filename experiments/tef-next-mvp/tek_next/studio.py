"""TEK Next 独立工作台，K1 仅保存本地工作区名称。"""
import json
import copy
import sys
import queue
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

ROOT = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'TEKNextLab'
FILE = ROOT / 'workspace.json'
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tek_lab'))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import Observer, read_tef_db, encode, decode_saved, collections, library

BG, WHITE, BORDER, MUTED = '#f3f4f6', '#ffffff', '#d1d5db', '#6b7280'

class Draft:
    def __init__(self, path=FILE):
        self.path = Path(path)
        self.saved = {'version': 1, 'workspace_name': '我的工作区'}
        self.error = None
        if self.path.exists():
            try:
                value = json.loads(self.path.read_text(encoding='utf-8'))
                if not isinstance(value, dict) or value.get('version') != 1 or not isinstance(value.get('workspace_name'), str):
                    raise ValueError('不支持的工作区格式')
                self.saved = value
            except (OSError, ValueError) as exc:
                self.error = str(exc)
        self.name = self.saved['workspace_name']
        self.imported = decode_saved(self.saved.get('imported')) if self.saved.get('imported') else None

    def save(self):
        if self.error:
            raise ValueError('原配置无法读取，已阻止覆盖：' + self.error)
        name = self.name.strip()
        if not name or len(name) > 80:
            raise ValueError('工作区名称须为 1～80 个字符')
        value = dict(self.saved, workspace_name=name, imported=encode(self.imported) if self.imported is not None else None)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.path.parent, delete=False) as f:
                tmp = f.name
                json.dump(value, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        finally:
            if tmp and os.path.exists(tmp): os.unlink(tmp)
        self.saved = value
        self.name = name

    def cancel(self):
        self.name = self.saved['workspace_name']
        self.imported = decode_saved(self.saved.get('imported')) if self.saved.get('imported') else None

class App:
    def __init__(self, root, path=FILE):
        self.root, self.draft = root, Draft(path)
        self.observer=Observer(); self.plans=[]; self.selected_plan=None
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
        ttk.Button(left,text='一键导入原版 TEF_DB',command=self.import_original).pack(fill='x',pady=5)
        ttk.Label(left, text='技能库', font=('Microsoft YaHei UI', 12, 'bold')).pack(anchor='w', pady=(20,6))
        self.search=tk.StringVar(); search=ttk.Entry(left,textvariable=self.search); search.pack(fill='x'); self.search.trace_add('write',lambda *_: self.refresh_library())
        self.library=tk.Listbox(left,exportselection=False); self.library.pack(fill='both',expand=True,pady=8)
        ttk.Label(left,text='导入方案中的技能；不代表已学',foreground=MUTED,wraplength=190).pack(anchor='w')
        tabs=ttk.Notebook(middle); tabs.pack(fill='both', expand=True); self.tabs=tabs; self.tables={}; self.pages={}
        for title in ('优先级推荐','列表循环','技能组'):
            page=ttk.Frame(tabs, padding=8); tabs.add(page, text=title); self.pages[title]=page
            bar=ttk.Frame(page); bar.pack(fill='x', pady=(0,8))
            ttk.Button(bar,text='切换启用',command=self.toggle_row).pack(side='left',padx=(0,4))
            ttk.Button(bar,text='上移',command=lambda:self.move_row(-1)).pack(side='left',padx=4)
            ttk.Button(bar,text='下移',command=lambda:self.move_row(1)).pack(side='left',padx=4)
            ttk.Button(bar,text='删除',command=self.delete_row).pack(side='left',padx=4)
            ttk.Button(bar,text='添加所选技能',command=self.add_skill).pack(side='left',padx=4)
            table=ttk.Treeview(page, columns=('id','key','enabled'), show='headings')
            for col, text, width in [('id','技能 / 精确 ID',260),('key','按键',80),('enabled','启用',80)]:
                table.heading(col,text=text); table.column(col,width=width,anchor='center')
            table.pack(fill='both', expand=True); self.tables[title]=table
            table.bind('<<TreeviewSelect>>',self.select_row)
            ttk.Label(page,text='选择左侧方案；修改后请保存。策略条件编辑仍待接入。',foreground=MUTED).pack(anchor='w',pady=8)
        ttk.Label(right,text='策略详情',font=('Microsoft YaHei UI',12,'bold')).pack(anchor='w')
        ttk.Separator(right).pack(fill='x',pady=10)
        self.details=ttk.Label(right,text='未选择条目',font=('Microsoft YaHei UI',12,'bold'),wraplength=290,justify='left'); self.details.pack(anchor='w',pady=8)
        ttk.Label(right,text='技能身份、使用条件、跳过条件、\n人工内置 CD 和触发方式待迁移。',foreground=MUTED,justify='left',wraplength=290).pack(anchor='w',pady=8)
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
        self.status.config(text='观察已停止 | 当前状态未知'); self.diag_text.config(text='观察已停止；当前数据已清除。')
    def poll_observe(self):
        try:
            status,reason,fields=self.observer.events.get_nowait()
            if not self.observer.stop_event.is_set():
                labels={'VALID':'已连接','WAITING':'等待心跳','DISCONNECTED':'未连接','STALE':'已过期','INVALID':'识别失败','SIMULATED':'模拟帧'}
                self.ap_label.config(text='● AP '+labels.get(status,status),foreground='#16813b' if status=='VALID' else MUTED)
                self.status.config(text='AP：'+labels.get(status,status)+' | 协议：'+('Format 9' if status=='VALID' else '未确认')+' | '+reason)
                self.diag_text.config(text=('公开字段：'+str(fields)) if fields is not None else ('观察状态：'+labels.get(status,status)+'；'+reason))
        except queue.Empty: pass
        self.root.after(200,self.poll_observe)
    def import_original(self):
        pattern=Path(r'C:\Program Files (x86)\World of Warcraft\_forever_\WTF\Account')
        candidates=list(pattern.glob('*/SavedVariables/Tactic Echo Forever.lua')) if pattern.exists() else []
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
            self.tree.insert('', 'end',iid=str(i),text=f'{kind} · {cls} · {scene} ({len(rows)})')
        self.refresh_library()
        for table in self.tables.values(): table.delete(*table.get_children())
    def refresh_library(self):
        self.library.delete(0,'end'); query=self.search.get().strip().lower()
        for item in library(self.plans):
            text=f"{item['name']} ({item['spellID']})"
            if query in text.lower(): self.library.insert('end',text)
    def select_plan(self,event=None):
        choice=self.tree.selection()
        if not choice: return
        self.selected_plan=self.plans[int(choice[0])]; self.tabs.select(self.pages[self.selected_plan[0]]); self.refresh_rows()
    def refresh_rows(self):
        for table in self.tables.values(): table.delete(*table.get_children())
        if not self.selected_plan: return
        kind,_,_,rows=self.selected_plan; table=self.tables[kind]
        for key,row in sorted(rows.items(),key=lambda x: str(x[0]).zfill(8)):
            if not isinstance(row,dict): continue
            name=row.get('name') or ('技能组' if row.get('group') else '名称未知'); sid=row.get('spellID','—')
            table.insert('', 'end',iid=str(key),values=(f'{name} / {sid}','—','是' if row.get('enabled',True) else '否'))
    def active_row(self):
        if not self.selected_plan: return None
        table=self.tables[self.selected_plan[0]]; selected=table.selection()
        if not selected: return None
        key=selected[0]; rows=self.selected_plan[3]
        return rows.get(int(key) if key.isdecimal() else key)
    def select_row(self,event=None):
        row=self.active_row()
        if row: self.details.config(text=str(row.get('name') or '技能组')+'\n精确 ID：'+str(row.get('spellID','—'))+'\n条件及原始字段已保留，编辑待接入。')
    def toggle_row(self):
        row=self.active_row()
        if row is not None: row['enabled']=not row.get('enabled',True); self.refresh_rows()
    def move_row(self,delta):
        if not self.selected_plan: return
        table=self.tables[self.selected_plan[0]]; selection=table.selection()
        if not selection or not selection[0].isdecimal(): return
        rows=self.selected_plan[3]; key=int(selection[0]); other=key+delta
        if key not in rows or other not in rows: return
        rows[key],rows[other]=rows[other],rows[key]; self.refresh_rows(); table.selection_set(str(other))
    def delete_row(self):
        if not self.selected_plan: return
        table=self.tables[self.selected_plan[0]]; selection=table.selection()
        if not selection or not selection[0].isdecimal(): return
        rows=self.selected_plan[3]; key=int(selection[0])
        if any(type(k) is not int for k in rows) or sorted(rows)!=list(range(1,len(rows)+1)): messagebox.showerror('无法删除','列表索引异常，已保留原始数据。'); return
        del rows[key]
        for i in range(key+1,len(rows)+2): rows[i-1]=rows.pop(i)
        self.refresh_rows()
    def add_skill(self):
        if not self.selected_plan or not self.library.curselection(): return
        selection=self.library.get(self.library.curselection()[0]); candidates=library(self.plans)
        match=next((x for x in candidates if f"{x['name']} ({x['spellID']})"==selection),None)
        if not match: return
        rows=self.selected_plan[3]
        if any(type(k) is not int for k in rows) or sorted(rows)!=list(range(1,len(rows)+1)) or len(rows)>=16:
            messagebox.showerror('无法添加','列表索引异常或已达到 16 项上限。'); return
        row=None
        for kind,_,_,source in self.plans:
            if kind != self.selected_plan[0]: continue
            for candidate in source.values():
                if isinstance(candidate,dict) and candidate.get('spellID')==match['spellID'] and str(candidate.get('name') or '名称未知')==match['name']:
                    row=copy.deepcopy(candidate); break
            if row is not None: break
        if row is None:
            messagebox.showerror('无法添加','该技能在当前方案类型中没有可复制的原始条目。'); return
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
    root=tk.Tk(); App(root); root.mainloop()
if __name__ == '__main__': main()
