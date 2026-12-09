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


def test_unknown_receipt_is_retained_without_global_lock_or_success(tmp_path):
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'old') and j.mark_input_calling('old')
    assert j.mark_input_outcome('old','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    sid=j.snapshot()['spellID']
    assert j.defer_unconfirmed('old','人工变化，没有匹配起手',{'receipt_failure_code':'UNSTARTED_TERMINAL_UNATTRIBUTABLE'})
    assert not j.exists() and j.unconfirmed_spell_ids()=={sid}
    assert j.unconfirmed()[0]['status']=='UNCONFIRMED'
    assert j.seal(decision(),'same-skill')
    assert j.resolve_not_called('same-skill','本测试未调用输入器')
    other=decision();other.spell_id=10220
    assert j.seal(other,'next')
    restored=PendingJournal(j.path)
    assert restored.unconfirmed_spell_ids()=={sid}
    assert restored.acknowledge_unconfirmed('old')
    assert not restored.unconfirmed()
    data=json.loads(j.path.read_text(encoding='utf8'))
    assert next(r for r in data['history'] if r.get('request_id')=='old')['status']=='REVIEWED_UNKNOWN'
    assert data['active']['request_id']=='next'

def test_review_storage_failure_and_interface_errors_keep_global_protection(tmp_path,monkeypatch):
    for outcome in ('INTERFACE_PARTIAL_RESULT_UNKNOWN','INTERFACE_EXCEPTION_RESULT_UNKNOWN','INTERFACE_ACCEPTED_GAME_PENDING'):
        j=PendingJournal(tmp_path/outcome)
        assert j.seal(decision(),'r') and j.mark_input_calling('r')
        assert j.mark_input_outcome('r',outcome,'test')
        original=j.path.read_bytes()
        monkeypatch.setattr(j,'_replace',lambda data:False)
        assert not j.defer_unconfirmed('r','未知',{})
        assert j.exists() and j.path.read_bytes()==original

def test_unconfirmed_records_survive_normal_history_rotation(tmp_path):
    import maintenance_journal as module
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'old') and j.mark_input_calling('old')
    assert j.mark_input_outcome('old','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert j.defer_unconfirmed('old','未知',{})
    data=j._read()
    history=[data['active']]+[{'status':'SUCCEEDED','request_id':str(i)} for i in range(module.MAX_HISTORY+2)]
    kept=j._bounded_history(history)
    assert kept[0]['request_id']=='old' and len(kept)==module.MAX_HISTORY+1


def test_clearing_another_lock_does_not_erase_independent_unknown_records(tmp_path):
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'old') and j.mark_input_calling('old')
    assert j.mark_input_outcome('old','INTERFACE_ACCEPTED_GAME_PENDING','sent')
    assert j.defer_unconfirmed('old','未知',{})
    other=decision();other.spell_id=10220
    assert j.seal(other,'new') and j.mark_input_calling('new')
    assert j.clear()
    assert j.path.exists() and j.unconfirmed()[0]['request_id']=='old'
    assert j.snapshot()['state']=='CLEAR'
