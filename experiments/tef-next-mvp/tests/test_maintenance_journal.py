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
    assert a.seal(decision(),'request-1') and a.state()=='PREPARED' and not a.exists()
    assert a.mark_input_calling('request-1') and a.exists()
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['version']==2 and saved['active']['source']=='priority'
    assert saved['active']['stage']=='INPUT_CALLING'
    assert saved['active']['event_baseline']==81 and saved['active']['request_id']=='request-1'
    b=PendingJournal(path); assert b.exists() and not b.seal(decision(),'request-2')
    assert b.resolve('request-1','SUCCEEDED',{'status':'OBSERVED_SUCCEEDED'})
    assert not b.exists() and b.seal(decision(),'request-2')
    assert b.mark_input_calling('request-2')
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['history'][-1]['request_id']=='request-1' and saved['history'][-1]['status']=='SUCCEEDED'
    assert saved['active']['request_id']=='request-2' and saved['active']['status']=='PENDING'
    assert not b.resolve('wrong-id','SUCCEEDED',{'status':'OBSERVED_SUCCEEDED'})
    assert not b.resolve('request-1','SUCCEEDED',{'status':'OBSERVED_SUCCEEDED'})
    assert b.resolve('request-2','FAILED',{'status':'OBSERVED_FAILED','sequence':82,'spellID':10157,'castToken':5,'kind':9,
                                            'basis':'PUBLIC_FAILED_TERMINAL_WITHOUT_START'})
    assert not b.exists() and path.exists()
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['active']['status']=='FAILED' and saved['active']['receipt']['castToken']==5
    assert saved['active']['receipt']['basis']=='PUBLIC_FAILED_TERMINAL_WITHOUT_START'
    c=PendingJournal(path); assert not c.exists() and c.seal(decision(),'request-3')
    assert not c.exists() and not c.resolve('request-3','AMBIGUOUS',{})
    assert c.clear() and not c.exists()

def test_corrupt_or_legacy_pending_journal_requires_manual_review(tmp_path):
    path=tmp_path/'pending.json'; journal=PendingJournal(path)
    path.write_text('{bad json',encoding='utf-8')
    assert journal.state()=='UNREADABLE' and journal.exists()
    assert not journal.seal(decision(),'new')
    assert journal.clear() and not journal.exists()
    path.write_text(json.dumps({'version':1,'spellID':10157}),encoding='utf-8')
    assert journal.exists() and journal.state()=='INPUT_UNKNOWN'
    assert not journal.seal(decision(),'new')

def test_prepared_record_is_known_not_sent_but_calling_stage_blocks(tmp_path):
    path=tmp_path/'pending.json'; journal=PendingJournal(path)
    assert journal.seal(decision(),'prepared') and journal.state()=='PREPARED' and not journal.exists()
    assert journal.seal(decision(),'replacement')
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['history'][0]['status']=='NOT_SENT'
    assert saved['active']['request_id']=='replacement'
    assert journal.mark_input_calling('replacement') and journal.exists()
    assert not journal.seal(decision(),'blocked')

def test_unknown_record_cannot_be_superseded_by_priority_reassessment(tmp_path):
    path=tmp_path/'pending.json'; journal=PendingJournal(path)
    assert journal.seal(decision(),'request-1')
    assert journal.mark_input_calling('request-1')
    assert journal.exists()
    assert not journal.seal(decision(),'request-2')
    saved=json.loads(path.read_text(encoding='utf-8'))
    assert saved['history']==[]
    assert saved['active']['request_id']=='request-1' and saved['active']['status']=='PENDING'
    assert saved['active']['stage']=='INPUT_CALLING' and journal.exists()

def test_pending_record_with_terminal_stage_fails_closed(tmp_path):
    path=tmp_path/'pending.json'
    path.write_text(json.dumps({'version':2,'history':[],'active':{
        'status':'PENDING','stage':'RESOLVED','request_id':'broken'}}),encoding='utf-8')
    journal=PendingJournal(path)
    assert journal.state()=='UNREADABLE'
    assert journal.exists()
    assert not journal.seal(decision(),'new')

def test_failed_initial_write_cannot_be_mistaken_for_a_clean_state(tmp_path,monkeypatch):
    import maintenance_journal
    path=tmp_path/'pending.json'; journal=PendingJournal(path)
    def fail(_): raise OSError('模拟落盘失败')
    monkeypatch.setattr(maintenance_journal.os,'fsync',fail)
    assert not journal.seal(decision(),'request-1')
    monkeypatch.undo()
    recovered=PendingJournal(path)
    assert recovered.state() in ('PREPARED','UNREADABLE')
    if recovered.state()=='PREPARED':
        assert recovered.seal(decision(),'request-2') and recovered.state()=='PREPARED'
        saved=json.loads(path.read_text(encoding='utf-8'))
        assert saved['history'][0]['request_id']=='request-1'
        assert saved['history'][0]['status']=='NOT_SENT'
        assert saved['active']['request_id']=='request-2'
    else:
        assert recovered.exists() and not recovered.seal(decision(),'request-2')


def test_only_proven_native_rejection_can_be_settled_without_game_receipt(tmp_path):
    for outcome in ('INTERFACE_REJECTED_BEFORE_NATIVE_CALL','INTERFACE_ACCEPTED_GAME_PENDING',
                    'INTERFACE_PARTIAL_RESULT_UNKNOWN','INTERFACE_EXCEPTION_RESULT_UNKNOWN'):
        j=PendingJournal(tmp_path/(outcome+'.json'))
        assert j.seal(decision(),'request') and j.mark_input_calling('request')
        assert j.mark_input_outcome('request',outcome,'unsupported_key:TEST')
        assert j.resolve_rejected_before_native('request','unsupported_key:TEST') is (outcome=='INTERFACE_REJECTED_BEFORE_NATIVE_CALL')
        assert j.exists() is (outcome!='INTERFACE_REJECTED_BEFORE_NATIVE_CALL')
