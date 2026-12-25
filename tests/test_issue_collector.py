import sys,json,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from issue_collector import IssueCollector,IssueLog,classify_event
from diagnostics import SessionLog

def failure(request='r',stamp='2026-12-09T01:00:00Z'):
    return {'event':'priority_attempt_unconfirmed','spellID':6603,'reason':'缺少精确回执',
            'request_id':request,'time_utc':stamp,'session_id':'s','ap_session':7,'ap_tick':10}

def test_dedupe_counts_restart_and_archive_do_not_modify_attempt(tmp_path):
    pending=tmp_path/'pending.json';pending.write_text('原始未决记录',encoding='utf8')
    c=IssueCollector(tmp_path/'issues.json');event=failure()
    assert c.ingest(event,{'class':'PALADIN','plan':'single'},'priority-audit/test.jsonl')
    assert not c.ingest(event)
    assert c.ingest(failure('r2','2026-12-09T01:01:00Z'))
    assert c.counts()==(1,2)
    c=IssueCollector(tmp_path/'issues.json');item=c.snapshot()['issues'][0]
    assert item['occurrence_count']==2 and item['class']=='PALADIN'
    assert c.archive(item['issue_id']) and c.counts()==(0,0)
    assert pending.read_text(encoding='utf8')=='原始未决记录'
    assert c.snapshot()['issues'][0]['resolved'] is False

def test_waits_are_not_faults_and_game_failure_is_information(tmp_path):
    c=IssueCollector(tmp_path/'issues.json')
    for reason in ('技能冷却中','目标范围外','资源不足','使用策略未满足','游戏不在前台'):
        assert not c.ingest({'event':'priority_waiting','reason':reason})
    c.ingest({'event':'priority_attempt_resolved','outcome':'FAILED','request_id':'r','spellID':1})
    assert c.counts()==(0,0)
    assert c.snapshot()['issues'][0]['category']=='GAME_FAILURE'

def test_live_adapter_history_replay_and_export_are_idempotent(tmp_path):
    c=IssueCollector(tmp_path/'issues.json')
    log=IssueLog(SessionLog(tmp_path/'priority-audit'),c,lambda:{'class':'MAGE','plan':'single'},tmp_path)
    assert log.write('priority_attempt_unconfirmed',spellID=10157,reason='超时',request_id='r')
    assert c.counts()==(1,1)
    c.import_logs(tmp_path);c.import_logs(tmp_path)
    assert c.counts()==(1,1)
    from qt_prototype.diagnostics_bundle import export_diagnostic_bundle
    output,manifest=export_diagnostic_bundle(tmp_path,{}, {'问题收集':c.snapshot()},tmp_path/'sample.zip')
    with zipfile.ZipFile(output) as archive:
        assert 'issues.json' in archive.namelist()
        assert json.loads(archive.read('issues.json'))['issues'][0]['request_id']=='r'
        assert any(name.startswith('logs/priority-audit/') for name in archive.namelist())

def test_corrupt_or_unwritable_issue_store_preserves_original(tmp_path):
    path=tmp_path/'issues.json';path.write_text('broken',encoding='utf8')
    c=IssueCollector(path);assert c.error
    c.ingest(failure());assert path.read_text(encoding='utf8')=='broken'
    blocked=tmp_path/'file';blocked.write_text('x')
    c=IssueCollector(blocked/'issues.json');c.ingest(failure())
    assert c.error and c.snapshot()['issues']


def test_repeated_logs_for_same_request_are_one_occurrence(tmp_path):
    c=IssueCollector(tmp_path/'issues.json')
    c.ingest(failure('r','2026-12-09T01:00:00Z'))
    c.ingest(failure('r','2026-12-09T01:00:01Z'))
    assert c.counts()==(1,1)
    assert c.snapshot()['issues'][0]['log_record_count']==2

def test_audit_terminal_is_not_proof_of_journal_settlement(tmp_path):
    c=IssueCollector(tmp_path/'issues.json')
    c.ingest(failure())
    c.ingest({'event':'priority_attempt_resolved','outcome':'FAILED','request_id':'r','spellID':6603})
    assert all(not row['resolved'] for row in c.snapshot()['issues'])
    c.mark_resolved('r')
    assert all(row['resolved'] for row in c.snapshot()['issues'])
    assert all(row['resolved'] for row in IssueCollector(tmp_path/'issues.json').snapshot()['issues'])

def test_settled_configuration_record_does_not_claim_configuration_fixed(tmp_path):
    c=IssueCollector(tmp_path/'issues.json')
    c.ingest({'event':'priority_attempt_rejected_not_sent','request_id':'r','reason':'绑定格式错误'})
    c.mark_resolved('r')
    row=c.snapshot()['issues'][0]
    assert row['input_result_settled'] and not row['resolved']

def test_invalid_dedupe_schema_is_a_diagnostic_error_not_a_startup_crash(tmp_path):
    path=tmp_path/'issues.json'
    original=json.dumps({'version':1,'issues':{},'seen':[{}],'resolved_requests':[]})
    path.write_text(original,encoding='utf8')
    c=IssueCollector(path)
    assert c.error and c.ingest(failure())
    assert path.read_text(encoding='utf8')==original

def test_collector_faults_never_escape_to_runtime_chain(tmp_path):
    c=IssueCollector(tmp_path/'issues.json')
    # 事件含不可序列化结构：内部 TypeError 被拦下，运行链路不受影响。
    assert c.ingest({**failure(),'spellID':{1,2}}) is False
    assert c.faults==1
    # 结清与归档入口的异常同样不外逸。
    def boom(*args,**kwargs):raise TypeError('坏记录')
    c._mark_resolved=boom; c.mark_resolved('r'); assert c.faults==2
    c._archive=boom; assert c.archive('x') is False and c.faults==3
    # 写盘序列化失败只降级为内存诊断，不抛异常。
    broken=IssueCollector(tmp_path/'broken.json')
    broken.data['issues']['坏记录']={'bad':{1,2}}
    assert broken._flush() is False and broken.error
    assert broken.ingest(failure()) is True
    assert broken.snapshot()['storage_error']
    # 正常库继续可用：坏数据只影响它自己的库。
    assert c.ingest(failure()) is True
    assert c.counts()==(1,1)


def test_capacity_rolls_oldest_issue_into_archive_instead_of_refusing(tmp_path,monkeypatch):
    """到达上限后继续记录新问题：最旧的一条转存独立归档，而不是拒绝新记录。"""
    import issue_collector as module
    monkeypatch.setattr(module,'MAX_ISSUES',3)
    c=IssueCollector(tmp_path/'issues.json')
    for i in range(5):
        assert c.ingest({**failure(f'r{i}'),'reason':f'第{i}种未知回执'}),i
    assert len(c.data['issues'])==3
    archived=[json.loads(line) for line in c.archive_path.read_text(encoding='utf8').splitlines() if line.strip()]
    assert len(archived)==2 and c.capacity()['rolled_out']==2
    assert c.capacity()['issues_limit']==3 and c.capacity()['archive_error'] is None
    assert all(item['issue_id'] for item in archived)
    assert c.snapshot()['capacity']['rolled_out']==2

def test_user_archived_items_are_rolled_out_before_unarchived(tmp_path,monkeypatch):
    """用户已归档的条目优先滚出归档文件，把在线名额让给仍未处理的问题。"""
    import issue_collector as module
    monkeypatch.setattr(module,'MAX_ISSUES',2)
    c=IssueCollector(tmp_path/'issues.json')
    assert c.ingest({**failure('a'),'reason':'原因甲','time_utc':'2026-12-09T01:00:00Z'})
    assert c.ingest({**failure('b'),'reason':'原因乙','time_utc':'2026-12-09T02:00:00Z'})
    first=min(c.data['issues'].values(),key=lambda i:i['last_seen'])
    assert c.archive(first['issue_id'])
    assert c.ingest({**failure('c'),'reason':'原因丙','time_utc':'2026-12-09T03:00:00Z'})
    rolled=[json.loads(line) for line in c.archive_path.read_text(encoding='utf8').splitlines() if line.strip()]
    assert [item['issue_id'] for item in rolled]==[first['issue_id']]
    assert first['issue_id'] not in c.data['issues']

def test_event_identities_roll_when_seen_capacity_is_reached(tmp_path,monkeypatch):
    """事件身份到达上限后按加入顺序滚动，同一问题仍能累计新事件。"""
    import issue_collector as module
    monkeypatch.setattr(module,'MAX_SEEN',2)
    c=IssueCollector(tmp_path/'issues.json')
    for i in range(4):
        assert c.ingest({**failure(f'r{i}'),'time_utc':f'2026-12-09T01:0{i}:00Z'})
    assert len(c.seen)==2 and len(c.data['seen'])==2
    assert c.capacity()['trimmed_events']==2
    assert c.counts()==(1,4)

def test_archive_write_failure_refuses_the_new_record_instead_of_dropping_old(tmp_path,monkeypatch):
    """归档写失败时不静默丢弃旧诊断，退回拒绝新记录的保守行为。"""
    import issue_collector as module
    monkeypatch.setattr(module,'MAX_ISSUES',1)
    c=IssueCollector(tmp_path/'issues.json')
    assert c.ingest({**failure('a'),'reason':'原因甲'})
    monkeypatch.setattr(c,'_append_archive',lambda item:False)
    assert c.ingest({**failure('b'),'reason':'原因乙'}) is False
    assert len(c.data['issues'])==1 and c.snapshot()['truncated'] is True
    assert not c.archive_path.exists()
