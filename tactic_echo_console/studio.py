"""TEK Next 独立工作台，K1 仅保存本地工作区名称。"""
import json
import copy
import sys
import queue
import os
from pathlib import Path
import tempfile
import time
import uuid
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from app_resources import data_root

if os.environ.get('TEK_NEXT_WORKSPACE'):
    ROOT=Path(os.environ['TEK_NEXT_WORKSPACE'])
elif getattr(sys,'frozen',False) and 'Candidate' in Path(sys.executable).stem:
    ROOT=Path(sys.executable).resolve().parent/'candidate-data'
else:
    ROOT=data_root('TacticEchoLab', 'TEKNextLab')
FILE = ROOT / 'workspace.json'
if not getattr(sys, 'frozen', False):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from app_resources import repository_root
        _repo_root = repository_root()
    except ImportError:
        _repo_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(_repo_root / 'tek_lab'))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from bridge import Observer, read_tef_db, encode, collections, library, key_label
from editors import RowEditor
from inspector import Inspector
from maintenance_preview import preview as preview_maintenance, cdm_state
from input_protection import InputProtection
from maintenance_dispatch import SingleAttempt, attempt_once, arcane_only_config
from arcane_diagnostic import describe as describe_arcane
from maintenance_lease import MaintenanceLease
from maintenance_journal import PendingJournal
from dispatch_records import persist_before_input_call, persist_input_outcome, settle_not_called_attempt
from observation_presenter import observation_summary, current_actions
from diagnostics import SessionLog
from plan_model import sequence, replace_group
from plan_exchange import dumps as export_pack, loads as import_pack, bundle_from_db, apply_bundle, parse_json, decode_payload, MAX_BYTES
from tef_share import loads as load_tef_code, dumps as dump_tef_code, validate_plan, validate_policy, validate_bundle
from plan_model import replace_strategies
from workspace_context import CLASSES, public_class, game_roots, discover_configs, class_plans

BG, WHITE, BORDER, MUTED = '#f3f4f6', '#ffffff', '#d1d5db', '#6b7280'

class Draft:
    def __init__(self, path=FILE):
        self.path = Path(path)
        self.saved = {'version': 1, 'workspace_name': '我的工作区'}
        self.error = None
        self.imported = None
        self.saved_imported = None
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
                    self.saved_imported=copy.deepcopy(imported)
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
        self.saved_imported=copy.deepcopy(self.imported)
        self.name = name

    def cancel(self):
        self.name = self.saved['workspace_name']
        self.imported = decode_payload(self.saved['imported']) if self.saved.get('imported') is not None else None

class App:
    def __init__(self, root, path=FILE):
        self.root, self.draft = root, Draft(path)
        self.observer=Observer(Path(path).parent/'logs',protocol=10); self.plans=[]; self.selected_plan=None; self.observed_actions=[]; self.library_entries=[]; self.observed_fields=None
        self.current_class=None; self.game_root=self.draft.saved.get('game_root'); self.browse_class=self.draft.saved.get('browse_class','自动'); self.last_plans=copy.deepcopy(self.draft.saved.get('last_plans',{}))
        if not isinstance(self.last_plans,dict): self.last_plans={}
        self.undo_stack=[]; self.redo_stack=[]; self._selected_row_id=None; self.protection=None; self.maintenance_run=SingleAttempt(); self.maintenance_config=None; self.maintenance_lease=None; self.maintenance_audit=None; self.maintenance_journal=PendingJournal(); self.maintenance_request_id=None; self.maintenance_last_block=None
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.title('TEK Next · 战术配置工作台（候选版）')
        root.geometry('1280x800'); root.minsize(960, 600); root.configure(bg=BG)
        style = ttk.Style(root); style.theme_use('clam')
        style.configure('.', font=('Microsoft YaHei UI', 10), background=BG, foreground='#22252a')
        style.configure('TButton', padding=(9, 5)); style.configure('Treeview', rowheight=40, background=WHITE, fieldbackground=WHITE)
        style.configure('Treeview.Heading', background='#e7e9ec', font=('Microsoft YaHei UI', 10, 'bold'))
        style.configure('TNotebook.Tab', padding=(14, 7), background='#e7e9ec'); style.map('TNotebook.Tab', background=[('selected','#dceafe')], foreground=[('selected','#164a8a')], padding=[('selected',(17,10))]); style.map('Treeview', background=[('selected', '#dceafe')], foreground=[('selected','#22252a')])
        top = ttk.Frame(root, padding=10); top.pack(fill='x')
        ttk.Label(top, text='TEK Next', font=('Microsoft YaHei UI', 17, 'bold')).pack(side='left', padx=(5,22))
        self.ap_label=ttk.Label(top, text='● AP 未连接', foreground=MUTED); self.ap_label.pack(side='left', padx=10)
        ttk.Button(top, text='保存工作区', command=self.save).pack(side='right', padx=4)
        ttk.Button(top, text='取消修改', command=self.cancel).pack(side='right', padx=4)
        ttk.Button(top, text='重做', command=self.redo).pack(side='right', padx=4)
        ttk.Button(top, text='撤销', command=self.undo).pack(side='right', padx=4)
        self.draft_status=ttk.Label(top,text='草稿未修改',foreground=MUTED); self.draft_status.pack(side='right',padx=4)
        self.observe_button=ttk.Button(top, text='开始观察', command=self.start_observe); self.observe_button.pack(side='right', padx=4)
        ttk.Button(top, text='停止观察', command=self.stop_observe).pack(side='right', padx=4)
        body = ttk.Panedwindow(root, orient='horizontal'); body.pack(fill='both', expand=True, padx=10, pady=(0,8))
        left=ttk.Frame(body, padding=8, width=210); middle=ttk.Frame(body, padding=8); right=ttk.Frame(body, padding=10, width=430)
        body.add(left, weight=1); body.add(middle, weight=3); body.add(right, weight=2)
        ttk.Label(left, text='工作区', font=('Microsoft YaHei UI', 12, 'bold')).pack(anchor='w', pady=(0,7))
        self.class_status=ttk.Label(left,text='当前职业：未知',foreground=MUTED); self.class_status.pack(anchor='w')
        self.class_choice=tk.StringVar(value=self.browse_class)
        self.class_selector=ttk.Combobox(left,textvariable=self.class_choice,values=('自动','全部',*CLASSES.values()),state='readonly',width=18)
        self.class_selector.pack(fill='x'); self.class_selector.bind('<<ComboboxSelected>>',self.change_browse_class)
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
        ttk.Button(left,text='设置游戏目录',command=self.choose_game_root).pack(fill='x',pady=2)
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
            bar2=ttk.Frame(page); bar2.pack(fill='x',pady=(0,8))
            if title=='增益与紧急': ttk.Label(page,text='请添加增益或支持的解控技能；资格及已学状态仍需游戏确认。',foreground=MUTED,wraplength=500).pack(anchor='w')
            ttk.Button(bar,text='切换启用',command=self.toggle_row).pack(side='left',padx=(0,4))
            ttk.Button(bar,text='上移',command=lambda:self.move_row(-1)).pack(side='left',padx=4)
            ttk.Button(bar,text='下移',command=lambda:self.move_row(1)).pack(side='left',padx=4)
            ttk.Button(bar,text='删除',command=self.delete_row).pack(side='left',padx=4)
            ttk.Button(bar2,text='添加技能',command=self.add_skill).pack(side='left',padx=2)
            ttk.Button(bar2,text='添加ID',command=self.add_id).pack(side='left',padx=2)
            ttk.Button(bar2,text='高级编辑',command=self.edit_row).pack(side='left',padx=2)
            ttk.Button(bar2,text='新建技能组',command=self.add_group).pack(side='left',padx=2)
            table=ttk.Treeview(page, columns=('id','key','enabled','strategy'), show='tree headings')
            table.column('#0',width=28,minwidth=20,stretch=False)
            for col, text, width in [('id','技能 / 精确 ID',210),('key','按键',65),('enabled','启用',55),('strategy','策略摘要',150)]:
                table.heading(col,text=text); table.column(col,width=width,anchor='center')
            table.pack(fill='both', expand=True); self.tables[title]=table
            table.bind('<<TreeviewSelect>>',self.select_row)
            table.bind('<ButtonPress-1>',lambda e,t=table:self.table_press(e,t))
            table.bind('<ButtonRelease-1>',lambda e,t=table:self.table_release(e,t))
            table.bind('<Button-3>',lambda e,t=table:self.table_menu(e,t))
            ttk.Label(page,text='选择左侧方案；编辑仅影响实验草稿，保存工作区后生效。',foreground=MUTED).pack(anchor='w',pady=8)
        self.inspector=Inspector(right,self.commit_inspector); self.inspector.pack(fill='both',expand=True)
        self.tabs.bind('<<NotebookTabChanged>>',self.on_tab_changed)
        bottom=ttk.Frame(root,padding=(10,4)); bottom.pack(fill='x',side='bottom',before=body); self.bottom=bottom
        self.status=ttk.Label(bottom,text='AP：未连接    |    协议：未确认    |    最后有效时间：无',foreground=MUTED); self.status.pack(side='left')
        ttk.Button(bottom,text='诊断 ▸',command=self.toggle).pack(side='right')
        self.diag=ttk.Frame(root,padding=8)
        self.log_label=ttk.Label(self.diag,text='日志：观察启动后创建',foreground=MUTED); self.log_label.pack(anchor='w')
        protection_bar=ttk.Frame(self.diag); protection_bar.pack(fill='x')
        ttk.Button(protection_bar,text='启动半自动输入监控',command=self.start_protection).pack(side='left')
        ttk.Button(protection_bar,text='停止监控',command=self.stop_protection).pack(side='left',padx=4)
        self.protection_label=ttk.Label(protection_bar,text='半自动输入监控：未启动',foreground=MUTED); self.protection_label.pack(side='left',padx=6)
        run_bar=ttk.Frame(self.diag); run_bar.pack(fill='x')
        ttk.Button(run_bar,text='启动增益单次实验',command=self.arm_maintenance).pack(side='left')
        ttk.Button(run_bar,text='停止增益实验',command=self.stop_maintenance).pack(side='left',padx=4)
        ttk.Button(run_bar,text='核查后解除旧锁定',command=self.clear_maintenance_lock).pack(side='left',padx=4)
        self.maintenance_status=ttk.Label(run_bar,text='增益实验：已停止',foreground=MUTED); self.maintenance_status.pack(side='left',padx=6)
        self.arcane_label=ttk.Label(self.diag,text='奥术智慧专项：等待公开观察',justify='left',foreground=MUTED,wraplength=1200)
        self.arcane_label.pack(anchor='w')
        self.diag_text=ttk.Label(self.diag,text='观察尚未启动；等待有效公开数据。\n原版配置可导入实验草稿，不会回写游戏。',justify='left',foreground=MUTED)
        self.diag_text.pack(anchor='w')
        self.config_label=ttk.Label(self.diag,text='配置观察：等待数据',justify='left',foreground=MUTED,wraplength=1000); self.config_label.pack(anchor='w')
        self.quality_label=ttk.Label(self.diag,text='字段质量：等待数据',justify='left',foreground=MUTED,wraplength=1000); self.quality_label.pack(anchor='w')
        self.refresh_plans(); root.after(200,self.poll_observe)
        if Path(path)==FILE and '--smoke-test' not in sys.argv:
            root.after(500,self.start_observe)
            if self.draft.imported is None and not self.draft.error: root.after(800,self.offer_migration)
        root.bind_all('<FocusIn>',self.focus_disarms,add='+')
        root.bind('<Control-s>',lambda e:self._shortcut(self.save)); root.bind('<Control-z>',lambda e:self._shortcut(self.undo)); root.bind('<Control-y>',lambda e:self._shortcut(self.redo))
        root.bind('<Control-d>',lambda e:self._shortcut(self.copy_row,True)); root.bind('<Delete>',lambda e:self._shortcut(self.delete_row,True))
        if self.draft.error: self.diag_text.configure(text='工作区文件读取失败，已阻止覆盖：'+self.draft.error); self.diag.pack(fill='x',before=bottom)

    def focus_disarms(self,event=None):
        if self.maintenance_run.phase=='ARMED': self.stop_maintenance('工作台获得焦点')
    def arm_maintenance(self):
        try:
            if self.draft.error or not isinstance(self.draft.saved.get('imported'),dict): raise ValueError('请先导入并保存原版方案')
            saved=decode_payload(self.draft.saved['imported'])
            current=self.draft.imported if isinstance(self.draft.imported,dict) else {}
            config=(saved.get('maintenance') or {}).get('MAGE')
            if config!=(current.get('maintenance') or {}).get('MAGE'): raise ValueError('增益草稿有未保存修改')
            scoped=arcane_only_config(config)
            if not self.maintenance_run.arm(scoped,'MAGE'): raise ValueError(self.maintenance_run.reason)
            if not self.maintenance_lease: self.maintenance_lease=MaintenanceLease()
            if not self.maintenance_lease.acquire(): raise ValueError('另一实验实例已启用增益输入')
            self.maintenance_audit=SessionLog(self.draft.path.parent/'maintenance-audit',max_bytes=1024*1024)
            self.maintenance_request_id=uuid.uuid4().hex
            if not self.maintenance_audit.write('maintenance_armed',class_token='MAGE',mode='one_attempt'):
                raise ValueError('审计日志不可写')
            if not self.protection: self.protection=InputProtection()
            if not self.protection.start():
                self.protection.stop(); raise ValueError('输入监控启动失败')
            self.maintenance_config=copy.deepcopy(config)
            if not self.observer.thread or not self.observer.thread.is_alive(): self.start_observe()
            self.maintenance_last_block=None
            self.maintenance_audit.write('maintenance_ready')
            self.maintenance_status.config(text='增益实验：已手动启用，仅允许一次尝试；等待游戏前台与条件')
        except (ValueError,TypeError,RuntimeError) as exc:
            if self.maintenance_audit: self.maintenance_audit.write('maintenance_start_failed',reason=str(exc))
            self.maintenance_run.stop(); self.maintenance_config=None
            if self.maintenance_lease and not self.maintenance_run.attempted: self.maintenance_lease.close()
            self.maintenance_status.config(text='增益实验未启用：'+str(exc))
    def clear_maintenance_lock(self):
        if self.maintenance_run.phase=='ARMED': self.maintenance_status.config(text='请先停止增益实验'); return
        if not self.maintenance_journal.exists(): self.maintenance_status.config(text='没有跨进程待核查记录'); return
        if self.protection and self.protection.dispatcher.recovery_pending():
            self.maintenance_status.config(text='存在待恢复按键，不能解除'); return
        if not self.maintenance_lease: self.maintenance_lease=MaintenanceLease()
        if not self.maintenance_lease.acquire(): self.maintenance_status.config(text='另一实验实例正在运行'); return
        if not messagebox.askyesno('核查旧尝试','请先检查游戏及审计日志，并确认相关按键已经释放。解除锁定不会证明旧施法成功。确定手动解除吗？',parent=self.root):
            if not self.maintenance_run.attempted: self.maintenance_lease.close()
            return
        if not self.maintenance_audit:
            self.maintenance_audit=SessionLog(self.draft.path.parent/'maintenance-audit',max_bytes=1024*1024)
        if not self.maintenance_audit.write('maintenance_manual_unlock',note='用户确认已核查；不推断旧请求成功'):
            self.maintenance_status.config(text='审计日志不可写，不能解除锁定'); return
        if not self.maintenance_journal.clear(): self.maintenance_status.config(text='锁定记录无法清除'); return
        self.maintenance_run=SingleAttempt(); self.maintenance_lease.close()
        self.maintenance_status.config(text='旧尝试已由用户手动核查并解除；未推断成功')
    def stop_maintenance(self,reason='手动或配置操作停止'):
        was_armed=self.maintenance_run.phase=='ARMED'
        self.maintenance_run.stop()
        if was_armed and self.maintenance_audit: self.maintenance_audit.write('maintenance_stopped',reason=reason)
        if self.maintenance_lease and not self.maintenance_run.attempted: self.maintenance_lease.close()
        self.maintenance_status.config(text='增益实验：'+self.maintenance_run.reason)
    def tick_maintenance(self,fields,actions):
        if self.maintenance_run.phase!='ARMED': return
        current=self.draft.imported if isinstance(self.draft.imported,dict) else {}
        if (current.get('maintenance') or {}).get('MAGE')!=self.maintenance_config:
            self.stop_maintenance(); self.maintenance_status.config(text='增益配置已修改，实验已停止'); return
        if not self.protection or not self.protection.started: self.maintenance_run.stop(); return
        log=self.maintenance_audit
        if not log or log.error or log.stopped:
            self.stop_maintenance(); self.maintenance_status.config(text='增益实验已停止：诊断日志不可用'); return
        def audit(decision):
            if not self.maintenance_journal.seal(decision,self.maintenance_request_id): return False
            return log.write('maintenance_attempt_sealed',request_id=self.maintenance_request_id,
                spellID=decision.spell_id,token=decision.token,
                ap_session=decision.session,ap_tick=decision.tick,observed_at=decision.observed_at,
                control_revision=decision.control_revision)
        def before_send(decision):
            return persist_before_input_call(self.maintenance_journal,log,self.maintenance_request_id,
                'maintenance_input_calling',spellID=decision.spell_id,row_index=decision.row_index)
        def after_input_call(outcome,detail):
            return persist_input_outcome(self.maintenance_journal,log,self.maintenance_request_id,
                'maintenance_input_outcome',outcome,detail,
                spellID=self.maintenance_run.attempted_spell_id,row_index=self.maintenance_run.attempted_row_index)
        try:
            result,reason=attempt_once(self.maintenance_run,fields,actions,time.monotonic(),self.protection,
                lambda:self.observer.latest,time.monotonic,audit,before_send=before_send,
                after_input_call=after_input_call)
        except Exception as exc:
            if self.maintenance_run.attempted and not self.maintenance_run.external_call_started:
                if not settle_not_called_attempt(self.maintenance_run,self.maintenance_journal,
                        self.maintenance_request_id,'异常期间当前调用栈确认输入器未调用'):
                    self.maintenance_status.config(text='增益实验已锁定：未调用记录无法安全结清；输入器未调用')
                    return
            self.stop_maintenance(); log.write('maintenance_error',error=type(exc).__name__)
            self.maintenance_status.config(text='增益实验已停止：内部异常 '+type(exc).__name__); return
        detail=self.maintenance_run.diagnostic
        self.maintenance_status.config(text='增益实验：'+reason+('；'+detail['category']+'：'+detail['detail'] if detail else ''))
        block=(reason,repr(detail))
        if result is None and block!=self.maintenance_last_block:
            log.write('maintenance_waiting',reason=reason,diagnostic=detail)
            self.maintenance_last_block=block
        if result is not None:
            if (not self.maintenance_run.external_call_started and
                    not settle_not_called_attempt(self.maintenance_run,self.maintenance_journal,
                        self.maintenance_request_id,reason)):
                self.maintenance_status.config(text='增益实验已锁定：确认输入器未调用，但持久记录无法结清'); return
            if self.maintenance_run.persistence_failure:
                self.maintenance_status.config(text='增益实验已暂停：尝试或结果记录失败；输入阶段 '+
                    self.maintenance_run.input_outcome+'；需核查后再继续'); return
            if not log.write('maintenance_attempt',request_id=self.maintenance_request_id,
                    spellID=self.maintenance_run.attempted_spell_id,input_sent=result,reason=reason,
                    input_call_started=self.maintenance_run.external_call_started,
                    interface_outcome=self.maintenance_run.input_outcome,
                    interface_result_persisted=self.maintenance_run.input_outcome_persisted,
                    receipt='WAITING_PUBLIC_EVENT' if result else 'NOT_CONFIRMED',diagnostic=self.maintenance_run.diagnostic):
                self.maintenance_status.config(text='增益实验已锁定：结果日志写入失败；输入结果需人工核查')
            elif self.maintenance_run.external_call_started:
                self.maintenance_status.config(text='增益实验已锁定：输入阶段 '+self.maintenance_run.input_outcome+
                    '；游戏动作结果仍待公开回执，需人工核查后再解除')
    def close(self):
        self.maintenance_run.stop()
        if self.protection:
            ok,reason=self.protection.stop()
            if not ok: messagebox.showerror('输入保护尚未停止',reason,parent=self.root); return
        self.observer.stop()
        if self.maintenance_lease: self.maintenance_lease.close()
        self.root.destroy()
    def start_protection(self):
        try:
            if self.protection is None: self.protection=InputProtection()
            ok=self.protection.start()
            self.protection_label.config(text='输入保护：等待采集新帧' if ok else '输入保护：监控未就绪或启动失败')
        except Exception as exc: self.protection_label.config(text='输入保护启动失败：'+str(exc))
    def stop_protection(self):
        self.stop_maintenance()
        if not self.protection: return
        ok,reason=self.protection.stop(); self.protection_label.config(text='输入保护：'+reason)
        if not ok: messagebox.showerror('不能停止检测',reason,parent=self.root)
    def start_observe(self):
        self.observer.start(); self.ap_label.config(text='● AP 等待游戏',foreground=MUTED)
    def stop_observe(self):
        self.stop_maintenance()
        self.observer.stop(); self.ap_label.config(text='● AP 已停止',foreground=MUTED)
        self.observed_actions=[]; self.observed_fields=None; self.config_label.config(text='配置观察：已停止'); self.refresh_library()
        self.status.config(text='观察已停止 | 当前状态未知'); self.diag_text.config(text='观察已停止；当前数据已清除。')
    def poll_observe(self):
        log=self.observer.log
        if log:
            self.log_label.config(text=('日志写入失败：'+str(log.error)+'；路径：'+str(log.path)) if log.error else '事件日志：'+str(log.path))
        try:
            status,reason,fields=self.observer.events.get_nowait()
            if not self.observer.stop_event.is_set():
                if self.protection and self.protection.started:
                    identity=fields.get('采集帧身份') if status=='VALID' and isinstance(fields,dict) else None
                    if isinstance(identity,dict):
                        self.protection.observe_frame(identity.get('session'),identity.get('tick'),True,observed_at=identity.get('observed_at'),source_bounds=identity.get('bounds'))
                    else: self.protection.observe_frame(None,None,False)
                    _,protection_reason=self.protection.preflight('F1')
                    self.protection_label.config(text='半自动输入监控（F1示例）：'+protection_reason)
                labels={'VALID':'已连接','OBSERVING':'公开只读','WAITING':'等待心跳','DISCONNECTED':'未连接','STALE':'已过期','INVALID':'识别失败','SIMULATED':'模拟帧','UNSUPPORTED':'真实字段未接入','REPLAY':'帧序号倒退','INCOMPLETE':'区域不足'}
                self.ap_label.config(text='● AP '+labels.get(status,status),foreground='#16813b' if status=='VALID' else MUTED)
                self.status.config(text='AP：'+labels.get(status,status)+' | 协议：'+('Format 10' if 'Format 10' in reason else '未确认')+' | '+reason)
                shown={k:v for k,v in fields.items() if k not in ('动作目录','字段质量诊断')} if status in ('VALID','OBSERVING') and isinstance(fields,dict) else None
                self.observed_fields=shown if status in ('VALID','OBSERVING') else None
                self.update_current_class(status,fields)
                config_text,quality_text=observation_summary(status,fields,labels)
                self.config_label.config(text=config_text); self.quality_label.config(text=quality_text)
                self.diag_text.config(text=('公开字段：'+str(shown)+'；动作目录：'+str(len(fields.get('动作目录',[])))+'项') if shown is not None else ('观察状态：'+labels.get(status,status)+'；'+reason))
                self.update_maintenance_preview()
                actions=current_actions(status,fields)
                if status=='VALID' and isinstance(fields,dict): self.tick_maintenance(fields,actions)
                imported=self.draft.saved_imported or {}
                config=(imported.get('maintenance') or {}).get('MAGE') if isinstance(imported,dict) else None
                visual=self.observer.visual_observations if status=='VALID' else ()
                lines=describe_arcane(fields if status=='VALID' else None,actions,visual,config,self.maintenance_journal.exists(),time.monotonic(),self.maintenance_run.phase,self.maintenance_run.reason)
                self.arcane_label.config(text='\n'.join(lines))
                if actions!=self.observed_actions:
                    self.observed_actions=actions; self.refresh_library()
                    if self.selected_plan:
                        table=self.tables[self.selected_plan[0]]; old=table.selection(); self.refresh_rows()
                        if old and table.exists(old[0]): table.selection_set(old[0])
        except queue.Empty: pass
        self.root.after(200,self.poll_observe)
    def import_original(self):
        if self.draft.imported!=self.draft.saved_imported:
            choice=messagebox.askyesnocancel('未保存草稿','导入会替换当前草稿。选择“是”先保存，“否”放弃草稿，“取消”保留草稿。',parent=self.root)
            if choice is None: return
            if choice:
                try: self.draft.name=self.name.get(); self.draft.save()
                except (OSError,ValueError) as exc: messagebox.showerror('保存失败',str(exc)); return
        roots=game_roots(self.game_root)
        candidates=discover_configs(roots)
        if len(candidates)>1: messagebox.showinfo('发现多个账户','找到多个原版配置，请手动选择所需账户。',parent=self.root)
        path=str(candidates[0]) if len(candidates)==1 else filedialog.askopenfilename(title='选择原版 TEF_DB 文件',filetypes=[('Lua 配置','*.lua')])
        if not path: return
        try:
            data=read_tef_db(path)
            if not collections(data): raise ValueError('未找到可识别的职业方案')
            self.draft.imported=data; self.refresh_plans()
            messagebox.showinfo('导入完成','已导入原版配置草稿；请点击保存工作区。原文件不会被修改。')
        except (OSError,ValueError,TypeError,RecursionError) as exc: messagebox.showerror('导入失败',str(exc))
    def offer_migration(self):
        if self.draft.imported is None and not self.draft.error and messagebox.askyesno('首次使用','尚未保存方案。是否选择原版配置导入为实验草稿？原文件只读。',parent=self.root):
            self.import_original()
    def choose_game_root(self):
        path=filedialog.askdirectory(title='选择包含 WTF 的游戏客户端目录',parent=self.root)
        if not path: return
        if not (Path(path)/'WTF'/'Account').is_dir(): messagebox.showerror('目录无效','未找到 WTF/Account，请选择实际客户端目录。',parent=self.root); return
        self.game_root=path
        self.draft_status.config(text='目录设置待保存')
    def refresh_plans(self):
        all_plans=collections(self.draft.imported) if isinstance(self.draft.imported,dict) else []
        token=self.current_class if self.browse_class=='自动' else None if self.browse_class=='全部' else self.browse_class
        self.plans=class_plans(all_plans,token)
        self.tree.delete(*self.tree.get_children()); self.selected_plan=None
        for i,(kind,cls,scene,rows) in enumerate(self.plans):
            name=self.plan_name(kind,cls,scene)
            self.tree.insert('', 'end',iid=str(i),text=f'{kind} · {cls} · {name or scene} ({len(rows)})')
        self.refresh_library()
        for table in self.tables.values(): table.delete(*table.get_children())
        self.refresh_plan_status()
        target=self.last_plans.get(token) if token else None
        if isinstance(target,list) and len(target)==3:
            for i,p in enumerate(self.plans):
                if list(p[:3])==target:
                    self.tree.selection_set(str(i)); self.tree.see(str(i)); self.select_plan(); break
    def change_browse_class(self,event=None):
        value=self.class_choice.get()
        if value not in ('自动','全部',*CLASSES.values()): return
        self.browse_class=value; self.refresh_plans()
    def update_current_class(self,status,fields):
        token=public_class(status,fields)
        self.class_status.config(text='当前职业：'+(token or '未知'))
        if token is not None and token!=self.current_class:
            self.current_class=token
            if self.browse_class=='自动': self.refresh_plans()
        elif token is None and status!='VALID':
            self.current_class=None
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
        browse=self.current_class if self.browse_class=='自动' else None if self.browse_class=='全部' else self.browse_class
        actions=self.observed_actions if browse is None or (self.current_class and browse==self.current_class) else []
        observed_names={a['id']:a.get('name') for a in actions if a['kind'] in ('spell','macro') and a.get('name')}
        for entry in entries:
            if entry['name']=='名称未知' and entry['id'] in observed_names: entry['name']=observed_names[entry['id']]
        seen={(x['kind'],x['id']) for x in entries}
        for action in actions:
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
        self._selected_row_id=None; self.inspector.show(None)
        kind,cls,scene,rows=self.selected_plan
        self.last_plans[cls.split(':')[0]]=[kind,cls,scene]
        if kind=='列表循环': self.draft.imported['classProfiles'][cls].setdefault(scene,rows)
        elif kind=='优先级推荐': self.draft.imported['apl']['custom'][cls[:-5]].setdefault(scene,rows)
        elif kind=='增益与紧急':
            maintenance=self.draft.imported.get('maintenance')
            if maintenance is not None and not isinstance(maintenance,dict): messagebox.showerror('无法打开','增益配置格式未知，已保留原数据。'); return
        self.refresh_plan_status()
        self.tabs.select(self.pages[kind]); self.refresh_rows()
    def sync_tab_plan(self):
        """切换页签时只关联可唯一确定职业的方案，绝不更改运行方案。"""
        current=self.tabs.select()
        kind=next((name for name,page in self.pages.items() if str(page)==current),None)
        if not kind or kind=='技能组': return False
        if self.selected_plan and self.selected_plan[0]==kind: return True
        selected_class=self.selected_plan[1] if self.selected_plan else None
        if not selected_class and isinstance(self.observed_fields,dict):
            tokens={1:'WARRIOR',2:'PALADIN',3:'HUNTER',4:'ROGUE',5:'PRIEST',6:'DEATHKNIGHT',7:'SHAMAN',8:'MAGE',9:'WARLOCK',10:'MONK',11:'DRUID',12:'DEMONHUNTER',13:'EVOKER'}
            class_id=self.observed_fields.get('职业')
            token=tokens.get(class_id) if type(class_id) is int else None
            if token: selected_class=token+':base'
        candidates=[i for i,p in enumerate(self.plans) if p[0]==kind and (not selected_class or p[1]==selected_class)]
        if len(candidates)!=1: return False
        index=candidates[0]
        self.tree.selection_set(str(index)); self.tree.see(str(index)); self.select_plan()
        return True
    def on_tab_changed(self,event=None):
        if self.tabs.select()==str(self.pages['技能组']): return
        if not self.sync_tab_plan() and hasattr(self,'plan_status'):
            self.plan_status.config(text='请在左侧选择当前职业的对应方案')
    def require_active_plan(self):
        if self.active_plan() or self.sync_tab_plan(): return True
        messagebox.showinfo('请选择方案','请先在左侧选择当前职业的对应方案，再添加技能。',parent=self.root)
        return False
    def ensure_maintenance_config(self):
        if not self.selected_plan or self.selected_plan[0]!='增益与紧急': raise ValueError('请选择增益与紧急方案')
        _,cls,_,rows=self.selected_plan
        maintenance=self.draft.imported.setdefault('maintenance',{})
        if not isinstance(maintenance,dict): raise ValueError('增益配置格式未知')
        key=cls[:-5]
        if key not in maintenance: maintenance[key]={'enabled':False,'rows':rows}
        config=maintenance[key]
        if not isinstance(config,dict) or config.get('rows') is not rows or type(config.get('enabled')) is not bool:
            raise ValueError('增益配置已变化，请重新选择方案')
        return config
    def refresh_plan_status(self):
        if not self.selected_plan: self.plan_status.config(text='未选择方案'); return
        kind,_,scene,_=self.selected_plan
        if kind=='增益与紧急':
            class_name=self.selected_plan[1].split(':')[0]; config=(self.draft.imported.get('maintenance') or {}).get(class_name)
            if config is None:
                self.plan_status.config(text='尚未创建增益配置；添加后默认停用（仅草稿）'); return
            value=config.get('enabled') if isinstance(config,dict) else None
            self.plan_status.config(text=('维护已启用' if value is True else '维护已停用' if value is False else '维护启用状态未知')+'（仅草稿）'); self.update_maintenance_preview(); return
        if kind not in ('列表循环','优先级推荐'): return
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
        if kind=='增益与紧急':
            try: config=self.ensure_maintenance_config()
            except (ValueError,TypeError,AttributeError) as exc: messagebox.showerror('无法更改',str(exc)); return
            config['enabled']=not config['enabled']; self.refresh_plan_status(); return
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
    def update_maintenance_preview(self):
        if not self.selected_plan or self.selected_plan[0]!='增益与紧急': return
        kind,cls,_,rows=self.selected_plan; config=(self.draft.imported.get('maintenance') or {}).get(cls.split(':')[0],{})
        enabled=config.get('enabled') if isinstance(config,dict) else None
        fields=self.observed_fields or {}; state={}
        skill_state=fields.get('技能公开状态')
        if isinstance(skill_state,dict): state.update(skill_state)
        for source,key in (('战斗','combat'),('移动','moving')):
            value=fields.get(source)
            if type(value) is int and value in (0,1): state[key]=bool(value)
        state.update(cdm_state(fields.get("配置观察",()),time.monotonic(),expected_total=(fields.get("配置观察诊断") or {}).get("total")))
        result=preview_maintenance(rows,state,enabled)
        lines=[f"{entry.get('index')} · ID {entry.get('spellID','?')}："+('满足' if entry['result'] is True else '不满足' if entry['result'] is False else '未知')+' · '+entry['reason'] for entry in result['rows']]
        visual=self.observer.visual_observations if self.observed_fields is not None else ()
        observed_ids={row.get('spellID') for row in rows.values() if isinstance(row,dict)}
        display=[]
        event=fields.get('施法事件扩展')
        if isinstance(event,dict):
            display.append(f"最近施法事件：序号 {event.get('sequence','?')} · 类型 {event.get('kind','?')} · ID {event.get('spellID','?')}（非派发回执）")
        if isinstance(visual,(list,tuple)):
            for item in visual:
                if not isinstance(item,dict) or item.get('spellID') not in observed_ids or item.get('condition')!='presence': continue
                value=item.get('value'); label='存在' if value is True else '不存在' if value is False else '未知'
                display.append(f"光环 {item['spellID']}：{label}（{item.get('quality','UNKNOWN')}，仅观察）")
        self.diag_text.config(text='增益维护只读预览：'+result['reason']+'\n'+'\n'.join(lines+display))
    def refresh_rows(self):
        states={name:(table.selection(),table.yview()) for name,table in self.tables.items()}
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
            strategies=row.get('strategies') or {}; count=len(strategies) if isinstance(strategies,dict) else '?'
            table.insert('', 'end',iid=str(key),values=(f'{name} / {sid}','、'.join(keys) or '—','是' if row.get('enabled',True) else '否',f'{count} 组策略'),open=True)
            group=row.get('group')
            if isinstance(group,dict) and isinstance(group.get('steps'),dict):
                for index,step in group['steps'].items():
                    if type(index) is not int or not isinstance(step,dict): continue
                    childid=f'{key}.{index}'; summary=step.get('strategies') or {}
                    table.insert(str(key),'end',iid=childid,values=(f"{step.get('name','技能')} / {step.get('spellID','—')}",'—','是' if step.get('enabled',True) else '否',f'{len(summary) if isinstance(summary,dict) else "?"} 组策略'))
        selected,position=states[kind]
        if selected and table.exists(selected[0]): table.selection_set(selected[0])
        if position: table.yview_moveto(position[0])
    def active_row(self):
        if not self.active_plan(): return None
        table=self.tables[self.selected_plan[0]]; selected=table.selection()
        if not selected: return None
        key=selected[0]; rows=self.selected_plan[3]
        if '.' in key:
            parent,child=key.split('.',1)
            if parent.isdecimal() and child.isdecimal(): return (rows.get(int(parent),{}).get('group') or {}).get('steps',{}).get(int(child))
            return None
        return rows.get(int(key) if key.isdecimal() else key)
    def active_plan(self):
        return bool(self.selected_plan and self.tabs.select()==str(self.pages[self.selected_plan[0]]))
    def select_row(self,event=None):
        row=self.active_row()
        if row is not self._selected_row_id:
            self._selected_row_id=row; self.inspector.show(row)
    def commit_inspector(self,value):
        if not self.active_plan(): return
        table=self.tables[self.selected_plan[0]]; selected=table.selection()
        if not selected: return
        rows=self.selected_plan[3]; selected_id=selected[0]
        parts=selected_id.split('.')
        if any(not p.isdecimal() for p in parts) or len(parts)>2: return
        key=int(parts[0]); parent=rows.get(key); old=parent if len(parts)==1 else ((parent.get('group') or {}).get('steps') or {}).get(int(parts[1]))
        if old is not self.inspector.row: raise ValueError('当前条目已变化，请重新选择')
        if len(parts)==2:
            steps=copy.deepcopy(parent['group']['steps']); steps[int(parts[1])]=value
            updated=replace_group(parent,{},steps); value=updated['group']['steps'][int(parts[1])]
        else: updated=value
        self.checkpoint(); rows[key]=updated; self._selected_row_id=value; self.inspector.show(value); self.refresh_rows(); self.draft_status.config(text='草稿未保存')
    def checkpoint(self):
        if self.maintenance_run.phase=='ARMED': self.stop_maintenance()
        self.undo_stack.append((copy.deepcopy(self.draft.imported),self.name.get())); self.undo_stack=self.undo_stack[-100:]; self.redo_stack.clear()
    def _restore(self,source,destination):
        if not source: return
        if self.maintenance_run.phase=='ARMED': self.stop_maintenance()
        destination.append((copy.deepcopy(self.draft.imported),self.name.get())); self.draft.imported,name=source.pop(); self.name.set(name)
        plan=self.tree.selection(); row=self.tables[self.selected_plan[0]].selection() if self.selected_plan else ()
        self.refresh_plans()
        if plan and self.tree.exists(plan[0]):
            self.tree.selection_set(plan[0]); self.select_plan()
            table=self.tables[self.selected_plan[0]]
            if row and table.exists(row[0]): table.selection_set(row[0]); self.select_row()
        self.draft_status.config(text='草稿未保存')
    def undo(self): self._restore(self.undo_stack,self.redo_stack)
    def redo(self): self._restore(self.redo_stack,self.undo_stack)
    def _shortcut(self,action,guard=False):
        focus=self.root.focus_get()
        if guard and focus and focus.winfo_class() in ('Entry','TEntry','Text','TCombobox','Spinbox','TSpinbox'): return
        action(); return 'break'
    def copy_row(self):
        row=self.active_row()
        if row is None: return
        if self.selected_plan[0]=='增益与紧急': messagebox.showerror('无法复制','增益与紧急不支持重复技能ID。'); return
        rows=self.selected_plan[3]
        try:
            selection=self.tables[self.selected_plan[0]].selection()[0]
            if '.' in selection:
                parent_id,child_id=map(int,selection.split('.')); parent=rows[parent_id]; steps=copy.deepcopy(sequence(parent['group']['steps'],36))
                if len(steps)>=36: raise ValueError('技能组最多36步')
                steps[len(steps)+1]=copy.deepcopy(steps[child_id]); updated=replace_group(parent,{},steps)
                self.checkpoint(); rows[parent_id]=updated; self.refresh_rows(); self.draft_status.config(text='草稿未保存'); return
            sequence(rows,16)
            if len(rows)>=16: raise ValueError('方案已达到16项上限')
            self.checkpoint(); rows[len(rows)+1]=copy.deepcopy(row); self.refresh_rows(); self.draft_status.config(text='草稿未保存')
        except ValueError as exc: messagebox.showerror('无法复制',str(exc),parent=self.root)
    def table_press(self,event,table):
        self._drag_start=table.identify_row(event.y)
        if table.identify_column(event.x)=='#3' and self._drag_start:
            table.selection_set(self._drag_start); self.toggle_row(); self._drag_start=None; return 'break'
    def table_release(self,event,table):
        start=getattr(self,'_drag_start',None); self._drag_start=None; target=table.identify_row(event.y)
        if not start or not target or start==target or not start.isdecimal() or not target.isdecimal() or not self.active_plan(): return
        rows=self.selected_plan[3]
        try:
            sequence(rows,16); a=int(start); b=int(target)
            if a not in rows or b not in rows: return
            self.checkpoint(); items=list(rows.values()); item=items.pop(a-1); items.insert(b-1,item)
            rows.clear(); rows.update({i+1:row for i,row in enumerate(items)}); table.selection_set(start); self.refresh_rows(); table.selection_set(str(b)); self.select_row(); self.draft_status.config(text='草稿未保存')
        except ValueError as exc: messagebox.showerror('无法排序',str(exc),parent=self.root)
    def table_menu(self,event,table):
        key=table.identify_row(event.y)
        if not key: return
        table.selection_set(key); self.select_row(); menu=tk.Menu(table,tearoff=False)
        for title,command in (('启用／停用',self.toggle_row),('复制',self.copy_row),('删除',self.delete_row),('高级编辑',self.edit_row)): menu.add_command(label=title,command=command)
        menu.tk_popup(event.x_root,event.y_root)
    def edit_row(self, strategy=False):
        row=self.active_row()
        if not row:
            messagebox.showinfo('请选择条目','请先选择左侧方案，再选择要编辑的技能。',parent=self.root)
            return
        table=self.tables[self.selected_plan[0]]; selected=table.selection()
        if not selected: return
        if '.' in selected[0]:
            original=row; snapshot=copy.deepcopy(row)
            def save_step(value):
                if self.active_row() is not original or original!=snapshot: raise ValueError('条目已变化，请重新打开编辑器。')
                self.commit_inspector(value)
            try: RowEditor(self.root,row,True,save_step)
            except (ValueError,TypeError,KeyError) as exc: messagebox.showerror('无法编辑',str(exc))
            return
        if not selected[0].isdecimal(): return
        key=int(selected[0]); rows=self.selected_plan[3]; original=row; snapshot=copy.deepcopy(row)
        def save(value):
            if not self.selected_plan or self.selected_plan[3] is not rows: raise ValueError('目标方案已变化，请关闭编辑器并重新打开。')
            if rows.get(key) is not original or rows.get(key)!=snapshot: raise ValueError('条目已被其他操作修改，请关闭编辑器并重新打开。')
            self.checkpoint(); rows[key]=value; self._selected_row_id=value; self.inspector.show(value); self.refresh_rows(); table.selection_set(str(key)); self.draft_status.config(text='草稿未保存')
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
        if not self.require_active_plan(): return
        rows=self.selected_plan[3]
        try:
            sequence(rows,16)
            if len(rows)>=16: raise ValueError('方案已达到16项上限')
            sid=simpledialog.askinteger('添加技能','输入精确技能 ID：',minvalue=1,maxvalue=16777215,parent=self.root)
            if sid is None: return
            if sid==7268: raise ValueError('该技能ID不可用于方案')
            if self.selected_plan[0]=='增益与紧急' and any(isinstance(x,dict) and x.get('spellID')==sid for x in rows.values()): raise ValueError('增益与紧急不支持重复技能ID')
            if self.selected_plan[0]=='增益与紧急': self.ensure_maintenance_config(); row=self.maintenance_row(sid)
            elif self.selected_plan[0]=='列表循环':
                name=simpledialog.askstring('添加技能','输入技能名称（供显示）：',parent=self.root)
                if not name or len(name.encode('utf-8'))>128 or any(ord(c)<32 or c=='|' for c in name): raise ValueError('技能名称无效')
                row={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
            else: row={'spellID':sid,'enabled':True}
            rows[len(rows)+1]=row; self.refresh_rows()
        except ValueError as exc: messagebox.showerror('无法添加',str(exc))
    def toggle_row(self):
        row=self.active_row()
        if row is not None:
            selected=self.tables[self.selected_plan[0]].selection()[0]
            if '.' in selected:
                parent_id,child_id=map(int,selected.split('.')); rows=self.selected_plan[3]; parent=rows[parent_id]
                steps=copy.deepcopy(parent['group']['steps']); steps[child_id]['enabled']=not row.get('enabled',True)
                rows[parent_id]=replace_group(parent,{},steps); row=rows[parent_id]['group']['steps'][child_id]; self._selected_row_id=row
            else: row['enabled']=not row.get('enabled',True)
            self.inspector.show(row); self.refresh_rows()
    def move_row(self,delta):
        if not self.active_plan(): return
        table=self.tables[self.selected_plan[0]]; selection=table.selection()
        if not selection: return
        if '.' in selection[0]:
            parent_id,child_id=map(int,selection[0].split('.')); rows=self.selected_plan[3]; parent=rows[parent_id]
            try:
                steps=copy.deepcopy(sequence(parent['group']['steps'],36)); other=child_id+delta
                if other not in steps: return
                steps[child_id],steps[other]=steps[other],steps[child_id]; rows[parent_id]=replace_group(parent,{},steps)
                self.refresh_rows(); table.selection_set(f'{parent_id}.{other}'); self.select_row()
            except ValueError as exc: messagebox.showerror('无法排序',str(exc))
            return
        if not selection[0].isdecimal(): return
        rows=self.selected_plan[3]; key=int(selection[0]); other=key+delta
        if key not in rows or other not in rows: return
        rows[key],rows[other]=rows[other],rows[key]; self.refresh_rows(); table.selection_set(str(other))
    def delete_row(self):
        if not self.active_plan(): return
        table=self.tables[self.selected_plan[0]]; selection=table.selection()
        if not selection: return
        if '.' in selection[0]:
            parent_id,child_id=map(int,selection[0].split('.')); rows=self.selected_plan[3]; parent=rows[parent_id]
            try:
                steps=sequence(parent['group']['steps'],36)
                if len(steps)<=1: raise ValueError('技能组至少保留一个步骤')
                values=[copy.deepcopy(value) for key,value in steps.items() if key!=child_id]
                rows[parent_id]=replace_group(parent,{}, {i+1:value for i,value in enumerate(values)}); self.refresh_rows(); table.selection_set(str(parent_id)); self.select_row()
            except ValueError as exc: messagebox.showerror('无法删除',str(exc))
            return
        if not selection[0].isdecimal(): return
        rows=self.selected_plan[3]; key=int(selection[0])
        if any(type(k) is not int for k in rows) or sorted(rows)!=list(range(1,len(rows)+1)): messagebox.showerror('无法删除','列表索引异常，已保留原始数据。'); return
        del rows[key]
        for i in range(key+1,len(rows)+2): rows[i-1]=rows.pop(i)
        self.refresh_rows()
    def add_skill(self):
        if not self.require_active_plan(): return
        if not self.library.curselection():
            messagebox.showinfo('请选择技能','请先在左侧技能库选择条目，或使用“添加ID”。',parent=self.root); return
        item=self.library_entries[self.library.curselection()[0]]
        if item['kind']=='item': messagebox.showerror('无法添加','原版技能方案没有确认的物品条目格式，已保留物品身份。'); return
        match={'spellID':item['id'],'name':item['name']}
        rows=self.selected_plan[3]
        selected=self.tables[self.selected_plan[0]].selection()
        parent_key=int(selected[0].split('.')[0]) if selected and selected[0].split('.')[0].isdecimal() else None
        parent=rows.get(parent_key) if parent_key is not None else None
        if isinstance(parent,dict) and isinstance(parent.get('group'),dict):
            try:
                steps=copy.deepcopy(sequence(parent['group'].get('steps'),36))
                if len(steps)>=36: raise ValueError('技能组最多36步')
                name=match['name']; sid=match['spellID']
                if name=='名称未知': raise ValueError('技能名称未知，请先使用高级编辑器添加精确技能。')
                steps[len(steps)+1]={'name':name,'spellID':sid,'matchIDs':{1:sid},'repeatCount':1,'usagePolicy':'always','enabled':True}
                rows[parent_key]=replace_group(parent,{},steps); self.refresh_rows(); return
            except ValueError as exc: messagebox.showerror('无法添加组内技能',str(exc)); return
        if any(type(k) is not int for k in rows) or sorted(rows)!=list(range(1,len(rows)+1)) or len(rows)>=16:
            messagebox.showerror('无法添加','列表索引异常或已达到 16 项上限。'); return
        if self.selected_plan[0]=='增益与紧急':
            if any(isinstance(r,dict) and r.get('spellID')==match['spellID'] for r in rows.values()): messagebox.showerror('无法添加','增益与紧急不支持重复技能ID。'); return
            if match['spellID']==7268: messagebox.showerror('无法添加','该技能ID不可用于方案。'); return
            try: self.ensure_maintenance_config()
            except (ValueError,TypeError,AttributeError) as exc: messagebox.showerror('无法添加',str(exc)); return
            rows[len(rows)+1]=self.maintenance_row(match['spellID']); self.refresh_rows(); return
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
    @staticmethod
    def maintenance_row(spell_id):
        condition={'kind':'lossOfControl','control':'stun','value':True} if spell_id==1259718 else {'kind':'cdmBuff','value':False,'spellID':spell_id}
        return {'spellID':spell_id,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
    def toggle(self):
        if self.diag.winfo_manager(): self.diag.pack_forget()
        else: self.diag.pack(fill='x',before=self.bottom)
    def save(self):
        self.draft.name=self.name.get()
        self.draft.saved['browse_class']=self.browse_class; self.draft.saved['last_plans']=copy.deepcopy(self.last_plans); self.draft.saved['game_root']=self.game_root
        try: self.draft.save(); self.name.set(self.draft.name); self.draft_status.config(text='草稿已保存'); messagebox.showinfo('保存工作区','实验工作区和导入方案草稿已保存；原版配置未修改。')
        except (OSError, ValueError) as e: messagebox.showerror('保存失败',str(e))
    def cancel(self):
        if self.maintenance_run.phase=='ARMED': self.stop_maintenance()
        self.game_root=self.draft.saved.get('game_root'); self.browse_class=self.draft.saved.get('browse_class','自动'); self.class_choice.set(self.browse_class); self.last_plans=copy.deepcopy(self.draft.saved.get('last_plans',{}))
        self.draft.cancel(); self.name.set(self.draft.name); self.undo_stack.clear(); self.redo_stack.clear(); self._selected_row_id=None; self.inspector.show(None); self.refresh_plans(); self.draft_status.config(text='草稿已保存')

def _record_mutation(method):
    def wrapped(self,*args,**kwargs):
        if self.maintenance_run.phase=='ARMED': self.stop_maintenance()
        before=(copy.deepcopy(self.draft.imported),self.name.get())
        result=method(self,*args,**kwargs)
        if before!=(self.draft.imported,self.name.get()):
            self.undo_stack.append(before); self.undo_stack=self.undo_stack[-100:]; self.redo_stack.clear(); self.draft_status.config(text='草稿未保存')
        return result
    return wrapped

for _name in ('import_original','import_plan','rename_plan','toggle_plan','select_active_plan','add_group','add_id','toggle_row','move_row','delete_row','add_skill'):
    setattr(App,_name,_record_mutation(getattr(App,_name)))

def main():
    root=tk.Tk(); app=App(root)
    if '--smoke-test' in sys.argv:
        root.withdraw(); root.update_idletasks(); app.close(); return
    root.mainloop()
if __name__ == '__main__': main()
