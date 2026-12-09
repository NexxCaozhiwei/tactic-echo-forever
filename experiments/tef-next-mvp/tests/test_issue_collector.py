import sys,json,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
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
