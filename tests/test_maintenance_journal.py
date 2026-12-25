from pathlib import Path
import json
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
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

def test_public_receipt_auto_settles_deferred_record(tmp_path):
    """公开终态已能判定时，误留证记录自动结清，不再要求人工核查。"""
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'old') and j.mark_input_calling('old')
    assert j.mark_input_outcome('old','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert j.defer_unconfirmed('old','非运行态误留证',{'basis':'AUTO_DEFER_NONRUNNING'})
    assert j.has_deferred('old')
    receipt={'status':'OBSERVED_SUCCEEDED','sequence':82,'spellID':10157,'castToken':5,'kind':8,
             'basis':'MATCHED_CASTGUID_TERMINAL'}
    assert j.resolve_deferred('old','SUCCEEDED',receipt)
    assert not j.has_deferred('old') and not j.exists() and j.snapshot()['state']=='CLEAR'
    saved=json.loads(j.path.read_text(encoding='utf8'))
    assert saved['active']['status']=='SUCCEEDED' and saved['active']['auto_resolved'] is True
    assert not j.resolve_deferred('old','FAILED',receipt)
    assert not j.resolve_deferred('missing','SUCCEEDED',receipt)

    assert j.seal(decision(),'next') and j.mark_input_calling('next')
    assert j.mark_input_outcome('next','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert j.defer_unconfirmed('next','误留证',{'basis':'AUTO_DEFER_NONRUNNING'})
    other=decision();other.spell_id=10220
    assert j.seal(other,'new-active')
    assert j.has_deferred('next')
    assert j.resolve_deferred('next','FAILED',{'status':'OBSERVED_FAILED','sequence':84,'spellID':10157,
        'castToken':6,'kind':9,'basis':'PUBLIC_FAILED_TERMINAL_WITHOUT_START'})
    assert not j.has_deferred('next')
    saved=json.loads(j.path.read_text(encoding='utf8'))
    assert next(r for r in saved['history'] if r.get('request_id')=='next')['status']=='FAILED'
    assert saved['active']['request_id']=='new-active'


def test_persist_receipt_resolution_backfills_deferred_record(tmp_path):
    from dispatch_records import persist_receipt_resolution
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'r') and j.mark_input_calling('r')
    assert j.mark_input_outcome('r','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert j.defer_unconfirmed('r','误留证',{'basis':'AUTO_DEFER_NONRUNNING'})
    audit=SimpleNamespace(write=lambda *args,**kwargs:True)
    receipt={'status':'OBSERVED_SUCCEEDED','sequence':88,'spellID':10157,'castToken':7,'kind':8,
             'basis':'MATCHED_CASTGUID_TERMINAL'}
    assert persist_receipt_resolution(j,audit,'r','SUCCEEDED',receipt,'priority_attempt_resolved')
    assert not j.has_deferred('r') and not j.exists()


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


def test_input_calling_without_outcome_can_be_deferred_to_release_global_lock(tmp_path):
    """非运行态残留的 INPUT_CALLING（接口结果未落盘）必须能独立留证释放。

    否则 _auto_defer_stale_pending 每帧放行、这里每帧拒绝，全局锁永久卡在
    “等待输入回执”，下次启动不可派发。留证不认定成功、可被公开回执结清。
    """
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'stuck') and j.mark_input_calling('stuck')
    assert j.exists() and j.state()=='INPUT_CALLING'
    assert j.defer_unconfirmed('stuck','非运行态未知输入自动留证',{'basis':'AUTO_DEFER_NONRUNNING'})
    assert not j.exists()
    # 留证记录无 input_outcome，但带 AUTO_DEFER_NONRUNNING 标记；账本必须仍可读，
    # 否则 _parse 判 UNREADABLE → exists() 再次为真 → 全局锁又卡死。
    assert j.state()=='CLEAR'
    reopened=PendingJournal(j.path)
    assert reopened.state()=='CLEAR' and not reopened.exists()
    record=reopened.unconfirmed()[0]
    assert record['status']=='UNCONFIRMED' and record['stage']=='REVIEW_RECORDED'
    assert record['spellID']>0
    # 留证记录仍可被后续公开终态结清，语义与 INPUT_UNKNOWN 留证一致。
    receipt={'status':'OBSERVED_SUCCEEDED','sequence':90,'spellID':record['spellID'],
             'castToken':9,'kind':8,'basis':'MATCHED_CASTGUID_TERMINAL'}
    assert j.resolve_deferred('stuck','SUCCEEDED',receipt)
    assert not j.has_deferred('stuck')


def test_input_calling_with_outcome_is_not_deferred_as_unknown(tmp_path):
    """已带 input_outcome 的 INPUT_CALLING 属异常中间态，不按未知留证处理。"""
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'r') and j.mark_input_calling('r')
    data=j._read(); data['active']['input_outcome']='INTERFACE_ACCEPTED_GAME_PENDING'
    assert j._replace(data)
    assert not j.defer_unconfirmed('r','误留证',{})
    assert j.exists() and j.state()=='INPUT_CALLING'


def test_polling_does_not_reread_unchanged_journal_but_notices_external_change(tmp_path,monkeypatch):
    """高频轮询只在文件变化时读盘；外部写入必须立即被看到，不能被缓存掩盖。"""
    path=tmp_path/'pending.json'; j=PendingJournal(path)
    assert j.seal(decision(),'poll-1') and j.mark_input_calling('poll-1')
    reads=[]
    original=Path.read_text
    def counting(self,*args,**kwargs):
        reads.append(str(self)); return original(self,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',counting)
    for _ in range(50):
        assert j.exists() is True
        assert j.state()=='INPUT_CALLING'
        assert j.snapshot()['request_id']=='poll-1'
    assert reads==[],'文件未变化时不应再次读盘解析'
    # 外部进程改写记录：必须被下一次轮询发现
    path.write_text(json.dumps({'version':2,'history':[],'active':None}),encoding='utf-8')
    assert j.exists() is False and j.state()=='CLEAR' and len(reads)==1
    # 本进程写入后同样立即生效，且不需要回读
    assert j.seal(decision(),'poll-2') and j.mark_input_calling('poll-2')
    sent=len(reads)
    assert j.exists() is True and j.state()=='INPUT_CALLING'
    assert len(reads)==sent,'本进程写入后不应回读自身写入'
    assert j.clear() and j.exists() is False and not path.exists()


def test_cache_age_is_bounded_even_when_metadata_is_unchanged(tmp_path,monkeypatch):
    """元数据未变也有兜底复核，避免外部写入被长期漏看。"""
    import maintenance_journal as module
    j=PendingJournal(tmp_path/'pending.json')
    assert j.seal(decision(),'age-1') and j.exists() is False
    monkeypatch.setattr(module,'CACHE_MAX_AGE',0.0)
    reads=[]
    original=Path.read_text
    def counting(self,*args,**kwargs):
        reads.append(str(self)); return original(self,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',counting)
    assert j.state()=='PREPARED'
    assert len(reads)==1,'超过兜底间隔必须重新解析'


def _defer_unknowns(journal,count):
    """连续制造 count 条未确认记录，全部走真实写入路径。"""
    for index in range(count):
        identifier=f'u{index}'
        assert journal.seal(decision(),identifier)
        assert journal.mark_input_calling(identifier)
        assert journal.mark_input_outcome(identifier,'INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
        assert journal.defer_unconfirmed(identifier,'回执未知',{'basis':'test'})
    return count


def test_review_records_roll_to_separate_archive_and_stay_complete(tmp_path,monkeypatch):
    """未确认记录超出在线上限后转存独立归档，在线账本保持有界且历史不丢失。"""
    import maintenance_journal as module
    monkeypatch.setattr(module,'MAX_LIVE_REVIEWS',2)
    j=PendingJournal(tmp_path/'pending.json')
    _defer_unknowns(j,5)
    live=[r for r in j._read()['history'] if r['status']=='UNCONFIRMED']
    assert len(live)==2
    rolled=[json.loads(line) for line in j.archive_path.read_text(encoding='utf8').splitlines() if line.strip()]
    assert [r['request_id'] for r in rolled]==['u0','u1']
    assert len(j.unconfirmed())==5
    assert set(j.unconfirmed_spell_ids())=={j.snapshot().get('spellID') or live[0]['spellID']}
    capacity=j.capacity()
    assert capacity['live_reviews_limit']==2 and capacity['archived_reviews']==2
    assert capacity['archive_error'] is None and capacity['archive_path'].endswith('.reviews.jsonl')

def test_archived_review_can_still_be_acknowledged(tmp_path,monkeypatch):
    """已轮转到归档的未知记录仍可被人工标注已核查。"""
    import maintenance_journal as module
    monkeypatch.setattr(module,'MAX_LIVE_REVIEWS',1)
    j=PendingJournal(tmp_path/'pending.json')
    _defer_unknowns(j,3)
    assert j.acknowledge_unconfirmed('u0')
    rolled=[json.loads(line) for line in j.archive_path.read_text(encoding='utf8').splitlines() if line.strip()]
    assert rolled[0]['status']=='REVIEWED_UNKNOWN'
    assert [r['request_id'] for r in j.unconfirmed()]==['u1','u2']
    assert j.capacity()['archived_reviews']==1

def test_ledger_stays_bounded_while_review_archive_grows(tmp_path,monkeypatch):
    """大量未确认记录只让归档变大，在线账本大小不随之增长。"""
    import maintenance_journal as module
    monkeypatch.setattr(module,'MAX_LIVE_REVIEWS',2)
    j=PendingJournal(tmp_path/'pending.json')
    _defer_unknowns(j,4)
    small=j.path.stat().st_size
    _defer_unknowns(j,40)
    large=j.path.stat().st_size
    assert large<small*3,'在线账本不应随未确认记录数量持续变大'
    assert j.archive_path.stat().st_size>20*small/2
