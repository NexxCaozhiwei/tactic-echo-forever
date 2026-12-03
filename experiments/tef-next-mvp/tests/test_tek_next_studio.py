import importlib.util
import json
from pathlib import Path
import tkinter as tk
import pytest

spec = importlib.util.spec_from_file_location('next_studio', Path(__file__).parents[1] / 'tek_next' / 'studio.py')
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)

def test_draft_save_cancel_and_unknown_fields(tmp_path):
    path=tmp_path/'workspace.json'
    path.write_text(json.dumps({'version':1,'workspace_name':'原名','future':{'x':1}}), encoding='utf-8')
    d=studio.Draft(path); d.name='新名'; d.save()
    assert json.loads(path.read_text(encoding='utf-8'))['future']=={'x':1}
    d.name='未保存'; d.cancel(); assert d.name=='新名'

def test_invalid_file_is_not_overwritten(tmp_path):
    path=tmp_path/'workspace.json'; path.write_text('{',encoding='utf-8')
    d=studio.Draft(path); d.name='新名'
    with pytest.raises(ValueError): d.save()
    assert path.read_text(encoding='utf-8')=='{'

def test_reject_invalid_name(tmp_path):
    d=studio.Draft(tmp_path/'data.json'); d.name='  '
    with pytest.raises(ValueError): d.save()
    assert not d.path.exists()

def test_window_and_diagnostics(tmp_path):
    root=tk.Tk(); root.withdraw()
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
    o.run(); assert o.events.get_nowait()==('VALID','',{'公开':42})


def test_observer_rejects_simulation_and_truncated(monkeypatch):
    import bridge
    from types import SimpleNamespace
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    monkeypatch.setattr(bridge.ImageGrab,'grab',lambda **kw:object())
    for frame,expected in [(SimpleNamespace(mode=0,layout_complete=True),'SIMULATED'),(SimpleNamespace(mode=1,layout_complete=False),'INVALID')]:
        monkeypatch.setattr(bridge,'decode',lambda image,s:frame)
        o=bridge.Observer(); monkeypatch.setattr(o.stop_event,'wait',lambda *_:o.stop_event.set())
        o.run(); status,_,fields=o.events.get_nowait(); assert status==expected and fields is None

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
    monkeypatch.setattr(bridge.win32gui,'EnumWindows',lambda cb,_:cb(1,None))
    assert bridge.game_window()==(20,30,820,630)
    def two(cb,_): cb(1,None); cb(2,None)
    monkeypatch.setattr(bridge.win32gui,'EnumWindows',two)
    with pytest.raises(ValueError,match='多个游戏窗口'): bridge.game_window()
