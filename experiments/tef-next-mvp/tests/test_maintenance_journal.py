from pathlib import Path
import json
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from maintenance_journal import PendingJournal

def decision():
    return SimpleNamespace(spell_id=10157,token=6,session=3,tick=12,observed_at=10.0,
        control_revision=4,row_index=2,source='priority',event_baseline=81)

def test_sealed_identity_survives_new_instance_and_requires_exact_terminal(tmp_path):
    path=tmp_path/'pending.json'; a=PendingJournal(path)
    assert a.seal(decision(),'request-1') and a.exists()
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['version']==2 and saved['active']['source']=='priority'
    assert saved['active']['event_baseline']==81 and saved['active']['request_id']=='request-1'
    b=PendingJournal(path); assert b.exists() and b.seal(decision(),'request-2')
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['history'][-1]['request_id']=='request-1' and saved['history'][-1]['status']=='PENDING'
    assert saved['active']['request_id']=='request-2' and saved['active']['status']=='PENDING'
    assert not b.resolve('wrong-id','SUCCEEDED',{'status':'OBSERVED_SUCCEEDED'})
    assert not b.resolve('request-1','SUCCEEDED',{'status':'OBSERVED_SUCCEEDED'})
    assert b.resolve('request-2','SUCCEEDED',{'status':'OBSERVED_SUCCEEDED','sequence':82,'spellID':10157,'castToken':5,'kind':8})
    assert not b.exists() and path.exists()
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['active']['status']=='SUCCEEDED' and saved['active']['receipt']['castToken']==5
    c=PendingJournal(path); assert not c.exists() and c.seal(decision(),'request-2')
    assert c.exists() and not c.resolve('request-2','AMBIGUOUS',{})
    assert c.clear() and not c.exists()

def test_corrupt_or_legacy_pending_journal_does_not_block_new_record(tmp_path):
    path=tmp_path/'pending.json'; journal=PendingJournal(path)
    path.write_text('{bad json',encoding='utf-8')
    assert not journal.exists() and journal.seal(decision(),'new') and journal.exists()
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['active']['request_id']=='new'
    assert saved['history']==[{'status':'UNREADABLE_PREVIOUS_RECORD','source':'journal_recovery'}]
    journal.clear()
    path.write_text(json.dumps({'version':1,'spellID':10157}),encoding='utf-8')
    assert journal.exists() and journal.seal(decision(),'new')
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['history'][0]['status']=='PENDING' and saved['active']['request_id']=='new'
    assert journal.resolve('new','SUCCEEDED',{'status':'OBSERVED_SUCCEEDED'})

def test_failed_initial_write_cannot_be_mistaken_for_a_clean_state(tmp_path,monkeypatch):
    import maintenance_journal
    path=tmp_path/'pending.json'; journal=PendingJournal(path)
    def fail(_): raise OSError('模拟落盘失败')
    monkeypatch.setattr(maintenance_journal.os,'fsync',fail)
    assert not journal.seal(decision(),'request-1') and journal.exists()
    monkeypatch.undo()
    recovered=PendingJournal(path)
    assert recovered.seal(decision(),'request-2') and recovered.exists()
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['history'][0]['request_id']=='request-1'
    assert saved['history'][0]['status']=='PENDING'
    assert saved['active']['request_id']=='request-2'
