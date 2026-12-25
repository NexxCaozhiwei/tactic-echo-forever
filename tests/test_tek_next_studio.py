import importlib.util
import json
from pathlib import Path
import tkinter as tk
import pytest

spec = importlib.util.spec_from_file_location('next_studio', Path(__file__).parents[1] / 'tactic_echo_console' / 'studio.py')
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)

def test_draft_save_cancel_and_unknown_fields(tmp_path):
    path=tmp_path/'workspace.json'
    path.write_text(json.dumps({'version':1,'workspace_name':'原名','future':{'x':1}}), encoding='utf-8')
    d=studio.Draft(path); d.name='新名'; d.save()
    assert json.loads(path.read_text(encoding='utf-8'))['future']=={'x':1}
    d.name='未保存'; d.cancel(); assert d.name=='新名'

def test_legacy_tk_attempt_uses_durable_call_and_outcome_callbacks(tmp_path,tk_session,monkeypatch):
    from types import SimpleNamespace
    from dispatch_outcome import INPUT_ACCEPTED_GAME_PENDING
    from maintenance_journal import PendingJournal

    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'workspace.json')
        config={'enabled':True,'rows':{1:{'spellID':10157}}}
        app.draft.imported={'maintenance':{'MAGE':config}}
        app.draft.saved['imported']=studio.encode(app.draft.imported)
        app.maintenance_config=config
        assert app.maintenance_run.arm(config,'MAGE')
        app.protection=SimpleNamespace(started=True)
        app.maintenance_journal=PendingJournal(tmp_path/'pending.json')
        app.maintenance_audit=studio.SessionLog(tmp_path/'audit')
        app.maintenance_request_id='tk-request'

        def fake_attempt(run,*args,**kwargs):
            decision=SimpleNamespace(spell_id=10157,token=6,session=1,tick=2,observed_at=1.0,
                control_revision=1,row_index=1,source='maintenance',event_baseline=4)
            assert kwargs['audit'](decision) if 'audit' in kwargs else args[-1](decision)
            assert kwargs['before_send'](decision) is True
            run.attempted=True; run.attempted_spell_id=10157; run.attempted_row_index=1
            run.external_call_started=True; run.input_outcome=INPUT_ACCEPTED_GAME_PENDING
            run.input_outcome_persisted=kwargs['after_input_call'](INPUT_ACCEPTED_GAME_PENDING,'input_sent')
            return True,'接口已接受'

        monkeypatch.setattr(studio,'attempt_once',fake_attempt)
        app.tick_maintenance({},[])
        snapshot=app.maintenance_journal.snapshot()
        assert snapshot['state']=='INPUT_UNKNOWN'
        assert snapshot['input_outcome']==INPUT_ACCEPTED_GAME_PENDING
        assert '待公开回执' in app.maintenance_status.cget('text')
        events=[json.loads(line)['event'] for line in app.maintenance_audit.path.read_text(encoding='utf-8').splitlines()]
        assert 'maintenance_input_calling' in events and 'maintenance_input_outcome' in events
    finally:
        root.destroy()

def test_invalid_file_is_not_overwritten(tmp_path):
    path=tmp_path/'workspace.json'; path.write_text('{',encoding='utf-8')
    d=studio.Draft(path); d.name='新名'
    with pytest.raises(ValueError): d.save()
    assert path.read_text(encoding='utf-8')=='{'

def test_invalid_imported_workspace_is_not_overwritten(tmp_path):
    path=tmp_path/'data.json'
    original='{"version":1,"workspace_name":"保留","imported":{"__table__":[[1,1],[1,2]]}}'
    path.write_text(original,encoding='utf-8')
    d=studio.Draft(path)
    assert d.error and d.imported is None
    with pytest.raises(ValueError): d.save()
    assert path.read_text(encoding='utf-8')==original

def test_reject_invalid_name(tmp_path):
    d=studio.Draft(tmp_path/'data.json'); d.name='  '
    with pytest.raises(ValueError): d.save()
    assert not d.path.exists()

def test_window_and_diagnostics(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json'); root.update_idletasks()
        assert not app.diag.winfo_ismapped()
        style=studio.ttk.Style(root)
        assert style.lookup('TNotebook.Tab','background',('selected',))=='#dceafe'
        assert style.lookup('TNotebook.Tab','padding',('selected',)) != style.lookup('TNotebook.Tab','padding',())
        app.toggle(); root.update_idletasks()
        assert app.diag.winfo_manager() == 'pack'
        app.toggle(); assert not app.diag.winfo_manager()
        app.name.set('未保存'); app.cancel(); assert app.name.get() == '我的工作区'
    finally: root.destroy()

def test_auto_class_switch_preserves_drafts_and_disconnect(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'classProfiles':{'MAGE:base':{'single':{1:{'name':'草稿','spellID':133}}},'PALADIN:base':{'single':{}}}}
        app.refresh_plans(); app.update_current_class('VALID',{'职业':8})
        assert all(p[1]=='MAGE:base' for p in app.plans)
        app.update_current_class('DISCONNECTED',None)
        assert app.draft.imported['classProfiles']['MAGE:base']['single'][1]['name']=='草稿'
        app.update_current_class('VALID',{'职业':2})
        assert all(p[1]=='PALADIN:base' for p in app.plans)
        app.update_current_class('VALID',{'职业':8})
        assert app.draft.imported['classProfiles']['MAGE:base']['single'][1]['name']=='草稿'
    finally: root.destroy()

def test_inactive_group_tab_cannot_mutate_selected_plan(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'classProfiles':{'MAGE:base':{'single':{1:{'name':'火球','spellID':133,'matchIDs':{1:133}}}}}}
        app.refresh_plans(); app.tree.selection_set('0'); app.select_plan(); root.update_idletasks()
        table=app.tables['列表循环']; table.selection_set('1')
        app.tabs.select(app.pages['技能组']); root.update_idletasks()
        app.toggle_row(); app.delete_row()
        assert app.draft.imported['classProfiles']['MAGE:base']['single'][1].get('enabled') is None
    finally: root.destroy()

def test_plan_enable_and_selection_only_modify_draft(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'classProfiles':{'MAGE:base':{'single':{},'multi':{}}},'future':{'keep':True}}
        app.refresh_plans(); app.tree.selection_set('1'); app.select_plan(); root.update_idletasks()
        app.toggle_plan(); app.select_active_plan()
        assert app.draft.imported['enabledPlans']['manual']['multi'] is True
        assert app.draft.imported['selectedPlans']['manual']=='multi'
        app.draft.save(); assert studio.Draft(app.draft.path).imported['future']=={'keep':True}
    finally: root.destroy()

def test_inspector_edits_undo_redo_and_keeps_unknown_fields(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{1:{'spellID':133,'future':'保留','strategies':{1:{'mode':'use','conditions':{1:{'kind':'usable','value':True,'future':9}}}}}}}}}}
        app.refresh_plans(); app.tree.selection_set('0'); app.select_plan(); root.update_idletasks()
        table=app.tables['优先级推荐']; table.selection_set('1'); app.select_row()
        app.inspector.update_condition(1,1,'value',False)
        assert app.active_row()['strategies'][1]['conditions'][1]=={'kind':'usable','value':False,'future':9}
        app.undo(); assert app.active_row()['strategies'][1]['conditions'][1]['value'] is True
        app.redo(); assert app.active_row()['strategies'][1]['conditions'][1]['value'] is False
        assert app.active_row()['future']=='保留'
    finally: root.destroy()

def test_refresh_rows_keeps_inspector_instance_and_selection(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json'); app.draft.imported={'apl':{'custom':{'MAGE':{'single':{1:{'spellID':133}}}}}}
        app.refresh_plans(); app.tree.selection_set('0'); app.select_plan(); root.update_idletasks()
        table=app.tables['优先级推荐']; table.selection_set('1'); app.select_row(); child=app.inspector.content.winfo_children()[0]
        app.refresh_rows(); app.select_row()
        assert table.selection()==('1',) and child.winfo_exists()
    finally: root.destroy()

def test_group_steps_can_be_selected_reordered_and_undone(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json')
        steps={1:{'name':'一','spellID':133,'matchIDs':{1:133}},2:{'name':'二','spellID':116,'matchIDs':{1:116}}}
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{1:{'spellID':133,'group':{'name':'组合','steps':steps}}}}}}}
        app.refresh_plans(); app.tree.selection_set('0'); app.select_plan(); root.update_idletasks()
        table=app.tables['优先级推荐']; table.selection_set('1.2'); app.select_row(); assert app.active_row()['spellID']==116
        app.move_row(-1); assert app.selected_plan[3][1]['spellID']==116
        app.undo(); assert app.selected_plan[3][1]['spellID']==133
    finally: root.destroy()

def test_maintenance_preview_labels_visual_observation_without_using_it(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'maintenance':{'MAGE':{'enabled':True,'rows':{1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','value':False}}}}}}}}}
        app.refresh_plans(); app.tree.selection_set('0'); app.select_plan()
        app.observed_fields={}; app.observer.visual_observations=({'spellID':10157,'condition':'presence','value':False,'quality':'NATIVE_VISUAL'},)
        app.update_maintenance_preview(); text=app.diag_text.cget('text')
        assert 'CDM 条件观察身份未知' in text and '光环 10157：不存在（NATIVE_VISUAL，仅观察）' in text
    finally: root.destroy()

def test_observed_skill_can_be_added_but_item_is_not_converted(tmp_path,tk_session,monkeypatch):
    root=tk.Toplevel(tk_session); root.withdraw(); errors=[]
    monkeypatch.setattr(studio.messagebox,'showerror',lambda *a,**k:errors.append(a))
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{}}}}}
        app.refresh_plans(); app.tree.selection_set('0'); app.select_plan(); root.update_idletasks()
        app.observed_actions=[{'kind':'spell','id':133,'name':'火球','key':5},{'kind':'item','id':133,'name':'物品','key':6}]
        app.refresh_library(); app.library.selection_set(0); app.add_skill()
        rows=app.draft.imported['apl']['custom']['MAGE']['single']; assert rows[1]['spellID']==133
        app.refresh_rows(); values=app.tables['优先级推荐'].item('1','values')
        assert values[1]=='1'
        app.library.selection_clear(0,'end'); app.library.selection_set(1); app.add_skill()
        assert len(rows)==1 and errors
    finally: root.destroy()

def test_maintenance_adds_observed_skill_or_id_and_rejects_duplicates(tmp_path,tk_session,monkeypatch):
    root=tk.Toplevel(tk_session); root.withdraw(); errors=[]
    monkeypatch.setattr(studio.messagebox,'showerror',lambda *args,**kwargs:errors.append(args))
    monkeypatch.setattr(studio.simpledialog,'askinteger',lambda *args,**kwargs:22783)
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{}}}}}; app.refresh_plans()
        index=next(i for i,plan in enumerate(app.plans) if plan[0]=='增益与紧急')
        app.tree.selection_set(str(index)); app.select_plan(); root.update_idletasks()
        app.observed_actions=[{'kind':'spell','id':10157,'name':'奥术智慧','key':17}]
        app.refresh_library(); app.library.selection_set(0); app.add_skill(); app.add_skill(); app.add_id()
        rows=app.draft.imported['maintenance']['MAGE']['rows']
        assert len(rows)==2 and errors
        assert rows[1]['strategies'][1]['conditions'][1]=={'kind':'cdmBuff','value':False,'spellID':10157}
        assert rows[2]['spellID']==22783 and app.draft.imported['maintenance']['MAGE']['enabled'] is False
        app.draft.save(); assert studio.Draft(app.draft.path).imported['maintenance']['MAGE']['rows']==rows
    finally: root.destroy()

def test_apl_strategy_entry_opens_strategy_tab(tmp_path,tk_session,monkeypatch):
    root=tk.Toplevel(tk_session); root.withdraw()
    opened=[]
    class Tabs:
        def select(self, index): opened.append(index)
    class Editor:
        def __init__(self, *args, **kwargs): self.tabs=Tabs()
    monkeypatch.setattr(studio,'RowEditor',Editor)
    try:
        app=studio.App(root,tmp_path/'data.json')
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{1:{'spellID':133}}}}}}
        app.refresh_plans(); app.tree.selection_set('0'); app.select_plan(); root.update_idletasks()
        app.tables['优先级推荐'].selection_set('1')
        app.edit_row(strategy=True)
        assert opened==[1]
    finally: root.destroy()

def test_import_preserves_lua_numeric_keys_and_unknown_fields(tmp_path):
    path=tmp_path/'TEF.lua'
    path.write_text('TEF_DB = {classProfiles={ ["MAGE:base"]={single={{name="火球术",spellID=133, future={ [3]="保留" }}}}}, apl={custom={}}}',encoding='utf-8')
    db=studio.read_tef_db(path); plans=studio.collections(db)
    assert studio.library(plans)[0]['spellID']==133
    draft=studio.Draft(tmp_path/'workspace.json'); draft.imported=db; draft.save()
    reloaded=studio.Draft(draft.path)
    assert reloaded.imported==db
    assert reloaded.imported['classProfiles']['MAGE:base']['single'][1]['future'][3]=='保留'


def test_import_rejects_executable_lua(tmp_path):
    path=tmp_path/'bad.lua'; path.write_text('TEF_DB = { x = os.execute("bad") }',encoding='utf-8')
    with pytest.raises(ValueError): studio.read_tef_db(path)


def test_observer_exposes_only_public_fields(monkeypatch):
    import bridge
    from types import SimpleNamespace
    class Store:
        def __init__(self):
            self.last_error=None
            self.fields={'公开':SimpleNamespace(value=42,quality='PUBLIC'), '染色':SimpleNamespace(value=8,quality='NATIVE_VISUAL'), '未知':SimpleNamespace(value=None,quality='UNKNOWN')}
        def accept(self,obs,now): return 'VALID'
        def invalidate(self,*args): pass
    monkeypatch.setattr(bridge,'StateStore',Store)
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    monkeypatch.setattr(bridge.ImageGrab,'grab',lambda **kw:object())
    monkeypatch.setattr(bridge,'decode',lambda image,s:SimpleNamespace(mode=1,layout_complete=True))
    o=bridge.Observer(); monkeypatch.setattr(o.stop_event,'wait',lambda *_:o.stop_event.set())
    o.run(); status,reason,fields=o.events.get_nowait(); assert status=='VALID' and '基础帧有效' in reason and fields['公开']==42
    quality=fields.pop('字段质量诊断'); assert fields=={'公开':42}
    assert quality['染色']['quality']=='NATIVE_VISUAL' and 'value' not in quality['染色']


def test_observer_rejects_simulation_and_truncated(monkeypatch):
    import bridge
    from types import SimpleNamespace
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    monkeypatch.setattr(bridge.ImageGrab,'grab',lambda **kw:object())
    for frame,expected in [(SimpleNamespace(mode=0,layout_complete=True),'SIMULATED'),(SimpleNamespace(mode=1,layout_complete=False),'INCOMPLETE')]:
        monkeypatch.setattr(bridge,'decode',lambda image,s:frame)
        o=bridge.Observer(); monkeypatch.setattr(o.stop_event,'wait',lambda *_:o.stop_event.set())
        o.run(); status,_,fields=o.events.get_nowait(); assert status==expected and fields is None

def test_observer_action_directory_does_not_export_visual_status(monkeypatch):
    import bridge
    from types import SimpleNamespace
    class Store:
        def __init__(self): self.last_error=None; self.fields={}
        def accept(self,obs,now): return 'VALID'
        def invalidate(self,*args): pass
    monkeypatch.setattr(bridge,'StateStore',Store)
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    monkeypatch.setattr(bridge.ImageGrab,'grab',lambda **kw:object())
    frame=SimpleNamespace(mode=1,layout_complete=True,action_quality='VALID',name_quality='EMPTY',environment_quality='VALID',batch=(1,),session=1,name_fragment=(),action_buttons=((123,17,('秘密视觉',True,False,True),False,True),))
    monkeypatch.setattr(bridge,'decode',lambda image,s:frame)
    o=bridge.Observer(); monkeypatch.setattr(o.stop_event,'wait',lambda *_:o.stop_event.set())
    o.run(); _,_,fields=o.events.get_nowait()
    assert fields['动作目录']==[{'button':1,'id':123,'key':17,'kind':'item','name':None}]
    assert '秘密视觉' not in str(fields)

def test_background_window_detection_and_ambiguity(monkeypatch):
    import bridge
    class Query:
        def __call__(self,handle,flags,buf,length): buf.value=r'C:\\Games\\Wow.exe'; return 1
    class Kernel: QueryFullProcessImageNameW=Query()
    class Windll: kernel32=Kernel()
    class Process:
        def __int__(self): return 1
        def Close(self): pass
    monkeypatch.setattr(bridge.ctypes,'windll',Windll())
    monkeypatch.setattr(bridge.win32gui,'IsWindowVisible',lambda h:True)
    monkeypatch.setattr(bridge.win32gui,'IsIconic',lambda h:False)
    monkeypatch.setattr(bridge.win32process,'GetWindowThreadProcessId',lambda h:(1,2))
    monkeypatch.setattr(bridge.win32api,'OpenProcess',lambda *args:Process())
    monkeypatch.setattr(bridge.win32gui,'ClientToScreen',lambda h,xy:(20,30))
    monkeypatch.setattr(bridge.win32gui,'GetClientRect',lambda h:(0,0,800,600))
    monkeypatch.setattr(bridge.win32gui,'GetWindowRect',lambda h:(10,15,830,650))
    monkeypatch.setattr(bridge.win32gui,'GetWindowText',lambda h:'魔兽世界')
    monkeypatch.setattr(bridge.win32gui,'GetClassName',lambda h:'waApplication Window')
    monkeypatch.setattr(bridge.win32gui,'EnumWindows',lambda cb,_:cb(1,None))
    assert bridge.game_window()==(20,30,820,630)
    monkeypatch.setattr(bridge.win32gui,'IsIconic',lambda h:True)
    assert bridge.game_window() is None
    record=bridge.game_window(include_minimized=True,details=True)
    assert record['hwnd']==1 and record['minimized'] is True
    assert record['window_title']=='魔兽世界' and record['window_class']=='waApplication Window'
    assert record['process_path'].endswith('Wow.exe') and record['pid']==2
    assert record['client_bounds']==(20,30,820,630) and record['window_bounds']==(10,15,830,650)
    monkeypatch.setattr(bridge.win32gui,'IsIconic',lambda h:False)
    def two(cb,_): cb(1,None); cb(2,None)
    monkeypatch.setattr(bridge.win32gui,'EnumWindows',two)
    with pytest.raises(ValueError,match='多个游戏窗口'): bridge.game_window()

def test_switching_to_maintenance_tab_selects_current_class_and_adds_id(tmp_path,tk_session,monkeypatch):
    root=tk.Toplevel(tk_session); root.withdraw()
    monkeypatch.setattr(studio.simpledialog,'askinteger',lambda *args,**kwargs:10157)
    try:
        app=studio.App(root,tmp_path/'workspace.json')
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{}}}},'classProfiles':{'WARRIOR:base':{'single':{}}}}
        app.refresh_plans()
        index=next(i for i,p in enumerate(app.plans) if p[:3]==('优先级推荐','MAGE:base','single'))
        app.tree.selection_set(str(index)); app.select_plan()
        app.tabs.select(app.pages['增益与紧急'])
        app.add_id()
        assert app.selected_plan[:2]==('增益与紧急','MAGE:base')
        assert app.draft.imported['maintenance']['MAGE']['rows'][1]['spellID']==10157
        assert 'WARRIOR' not in app.draft.imported['maintenance']
    finally: root.destroy()

def test_add_without_unambiguous_class_shows_guidance(tmp_path,tk_session,monkeypatch):
    root=tk.Toplevel(tk_session); root.withdraw(); messages=[]
    monkeypatch.setattr(studio.messagebox,'showinfo',lambda *a,**k:messages.append(a))
    try:
        app=studio.App(root,tmp_path/'workspace.json')
        app.draft.imported={'classProfiles':{'MAGE:base':{'single':{}},'WARRIOR:base':{'single':{}}}}
        app.refresh_plans(); app.tabs.select(app.pages['增益与紧急']); app.add_id()
        assert messages and '左侧' in messages[-1][1]
        assert app.draft.imported.get('maintenance') is None
    finally: root.destroy()

def test_selecting_maintenance_does_not_create_unsaved_configuration(tmp_path,tk_session):
    root=tk.Toplevel(tk_session); root.withdraw()
    try:
        app=studio.App(root,tmp_path/'workspace.json')
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{}}}}}; app.refresh_plans()
        index=next(i for i,p in enumerate(app.plans) if p[:2]==('增益与紧急','MAGE:base'))
        app.tree.selection_set(str(index)); app.select_plan()
        assert 'maintenance' not in app.draft.imported
    finally: root.destroy()

def test_notebook_tab_change_updates_selected_maintenance_plan(tmp_path,tk_session):
    root=tk.Toplevel(tk_session)
    try:
        app=studio.App(root,tmp_path/'workspace.json')
        app.draft.imported={'apl':{'custom':{'MAGE':{'single':{}}}}}; app.refresh_plans()
        index=next(i for i,p in enumerate(app.plans) if p[:3]==('优先级推荐','MAGE:base','single'))
        app.tree.selection_set(str(index)); app.select_plan(); root.update()
        app.tabs.select(app.pages['增益与紧急']); root.update()
        assert app.selected_plan[:2]==('增益与紧急','MAGE:base')
        assert 'maintenance' not in app.draft.imported
    finally: root.destroy()

def test_adding_without_library_selection_shows_help(tmp_path,tk_session,monkeypatch):
    root=tk.Toplevel(tk_session); root.withdraw(); messages=[]
    monkeypatch.setattr(studio.messagebox,'showinfo',lambda *a,**k:messages.append(a))
    try:
        app=studio.App(root,tmp_path/'workspace.json')
        app.draft.imported={'maintenance':{'MAGE':{'enabled':False,'rows':{}}}}; app.refresh_plans()
        app.tree.selection_set('0'); app.select_plan(); app.add_skill()
        assert messages and '技能库' in messages[-1][1]
        assert app.draft.imported['maintenance']['MAGE']['rows']=={}
    finally: root.destroy()
