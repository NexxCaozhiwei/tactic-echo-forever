import json
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
import bridge
from diagnostics import SessionLog

def test_observer_persists_baseline_events_gaps_and_quality(tmp_path,monkeypatch):
    class Store:
        def __init__(self): self.last_error=None; self.fields={}; self.native_conditions={}
        def accept(self,obs,now): return 'VALID'
        def invalidate(self,*args): pass
    packets=iter([(0,0,0),(1,8,10157),(3,8,10157)])
    monkeypatch.setattr(bridge,'StateStore',Store)
    monkeypatch.setattr(bridge,'GDIMatrixCapture',lambda: SimpleNamespace(capture=lambda _:object()))
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    monkeypatch.setattr(bridge.ImageGrab,'grab',lambda **kw:object())
    def decode(*args):
        return SimpleNamespace(mode=1,layout_complete=True,session=7,tick=2,spell_event_quality='VALID',spell_event=next(packets),action_quality='INVALID')
    monkeypatch.setattr(bridge,'decode',decode)
    observer=bridge.Observer(); observer.log=SessionLog(tmp_path,max_bytes=1024*1024)
    calls=[]
    def wait(delay):
        assert 0<=delay<=0.020
        calls.append(delay)
        if len(calls)==3: observer.stop_event.set()
    monkeypatch.setattr(observer.stop_event,'wait',wait); observer.run()
    rows=[json.loads(line) for line in observer.log.path.read_text(encoding='utf8').splitlines()]
    events=[row for row in rows if row['event']=='spell_event']
    assert [row['status'] for row in events]==['BASELINE','EVENT','GAP']
    assert events[1]['spellID']==10157 and events[1]['kind']==8
    assert any(row['event']=='frame_quality' and row['status']=='VALID' for row in rows)
    assert rows[-1]['event']=='observe_stop'

def test_gdi_failure_uses_pillow_and_records_fallback(tmp_path,monkeypatch):
    class Store:
        def __init__(self): self.last_error=None; self.fields={}; self.native_conditions={}
        def accept(self,obs,now): return 'VALID'
        def invalidate(self,*args): pass
    class Broken:
        def capture(self,bounds): raise OSError('测试失败')
    calls=[]
    monkeypatch.setattr(bridge,'StateStore',Store); monkeypatch.setattr(bridge,'GDIMatrixCapture',Broken)
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    monkeypatch.setattr(bridge.ImageGrab,'grab',lambda **kw:calls.append(kw) or object())
    monkeypatch.setattr(bridge,'decode',lambda *args:SimpleNamespace(mode=1,layout_complete=True,session=7,tick=2,spell_event_quality='VALID',spell_event=(0,0,0),action_quality='INVALID'))
    observer=bridge.Observer(); observer.log=SessionLog(tmp_path)
    monkeypatch.setattr(observer.stop_event,'wait',lambda *_:observer.stop_event.set()); observer.run()
    rows=[json.loads(line) for line in observer.log.path.read_text(encoding='utf8').splitlines()]
    assert calls and any(row.get('backend')=='pillow' and row.get('reason')=='OSError' for row in rows)

def test_gdi_capture_returns_expected_size():
    from matrix_capture import GDIMatrixCapture
    image=GDIMatrixCapture().capture((0,0,96,105))
    assert image.size==(96,105) and image.mode=='RGB'

def test_gdi_pixels_keep_top_down_order_and_release_handles():
    import ctypes
    from matrix_capture import GDIMatrixCapture
    calls=[]
    class User:
        def GetDC(self,_): return 1
        def ReleaseDC(self,*args): calls.append('release')
    class GDI:
        def CreateCompatibleDC(self,*args): return 2
        def CreateCompatibleBitmap(self,*args): return 3
        def SelectObject(self,*args): return 4
        def BitBlt(self,*args): return True
        def GetDIBits(self,dc,bitmap,start,height,raw,info,mode):
            ctypes.memmove(raw,bytes([0,0,255,0,255,0,0,0]),8); return height
        def DeleteObject(self,*args): calls.append('bitmap')
        def DeleteDC(self,*args): calls.append('dc')
    capture=GDIMatrixCapture.__new__(GDIMatrixCapture); capture.user=User(); capture.gdi=GDI()
    image=capture.capture((0,0,1,2))
    assert image.getpixel((0,0))==(255,0,0) and image.getpixel((0,1))==(0,0,255)
    assert calls==['bitmap','dc','release']

def test_configured_cdm_log_preserves_raw_and_visual_status(tmp_path,monkeypatch):
    class Store:
        def __init__(self): self.last_error=None; self.fields={}; self.native_conditions={}
        def accept(self,obs,now): return 'VALID'
        def invalidate(self,*args): pass
    ticks=iter(range(1,5))
    monkeypatch.setattr(bridge,'StateStore',Store)
    monkeypatch.setattr(bridge,'GDIMatrixCapture',lambda:SimpleNamespace(capture=lambda _:object()))
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    def sample(*args):
        return SimpleNamespace(mode=1,layout_complete=True,session=7,tick=next(ticks),action_quality='INVALID',
            spell_event_quality='INVALID',configured_quality='VALID',configured_visual='MATCHED',
            configured_observation=(1,1,1,2,1,0,8,10157,199349,2,0))
    monkeypatch.setattr(bridge,'decode',sample)
    observer=bridge.Observer(); observer.log=SessionLog(tmp_path,max_bytes=100000)
    calls=[]
    def wait(_):
        calls.append(1)
        if len(calls)==4: observer.stop_event.set()
    monkeypatch.setattr(observer.stop_event,'wait',wait); observer.run()
    rows=[json.loads(line) for line in observer.log.path.read_text(encoding='utf8').splitlines()]
    records=[row for row in rows if row['event']=='configured_cdm']
    assert len(records)==2 and records[0]['value'] is None
    assert records[1]['cooldownID']==199349 and records[1]['spellID']==10157
    assert records[1]['visual']=='MATCHED' and records[1]['quality']=='NATIVE_VISUAL' and records[1]['value'] is True

def test_configured_aura_log_does_not_mislabel_flags_as_cdm_category(tmp_path,monkeypatch):
    class Store:
        def __init__(self): self.last_error=None; self.fields={}; self.native_conditions={}
        def accept(self,obs,now): return 'VALID'
        def invalidate(self,*args): pass
    ticks=iter(range(1,5))
    monkeypatch.setattr(bridge,'StateStore',Store)
    monkeypatch.setattr(bridge,'GDIMatrixCapture',lambda:SimpleNamespace(capture=lambda _:object()))
    monkeypatch.setattr(bridge,'game_window',lambda:(0,0,1000,1000))
    monkeypatch.setattr(bridge,'decode',lambda *args:SimpleNamespace(mode=1,layout_complete=True,session=7,tick=next(ticks),action_quality='INVALID',spell_event_quality='INVALID',configured_quality='VALID',configured_visual='MATCHED',configured_observation=(1,1,1,1,1,0,9,10157,0,0,0)))
    observer=bridge.Observer(); observer.log=SessionLog(tmp_path,max_bytes=100000)
    calls=[]
    def wait(_):
        calls.append(1)
        if len(calls)==4: observer.stop_event.set()
    monkeypatch.setattr(observer.stop_event,'wait',wait); observer.run()
    rows=[json.loads(line) for line in observer.log.path.read_text(encoding='utf8').splitlines()]
    records=[row for row in rows if row['event']=='configured_aura']
    assert len(records)==2 and records[-1]['value'] is True and records[-1]['quality']=='NATIVE_VISUAL'
    assert records[-1]['category'] is None and records[-1]['cooldownID'] is None
