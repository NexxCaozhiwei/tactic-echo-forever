"""R4 存储职责契约（第二阶段）：问题数≠故障数、历史未知仍未知、归档不解锁。

固化审计验证 8/9：容量滚动仍收数、持久化损坏保守阻断。
纯契约回放；不改任何字段语义、状态机或门禁行为。
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from issue_collector import IssueCollector, MAX_ISSUES
from maintenance_journal import PendingJournal, MAX_LIVE_REVIEWS


def _unknown_issue(index):
    return {'event': 'probe_attempt_unconfirmed', 'reason': f'回执未知 {index}', 'request_id': f'r{index}'}


def test_issue_count_is_not_fault_count(tmp_path):
    c = IssueCollector(tmp_path / 'issues.json')
    # INFO 级公开失败照实入库，但不计入“问题数”。
    assert c.ingest({'event': 'probe_attempt_resolved', 'outcome': 'FAILED', 'request_id': 'g1'}) is True
    assert c.counts() == (0, 0)
    # 等待类同样是 INFO，不改变问题数。
    assert c.ingest({'event': 'probe_attempt_no_start_timeout'}) is True
    assert c.counts() == (0, 0)
    # 只有非 INFO 且未归档的条目才计数。
    assert c.ingest(_unknown_issue(1)) is True
    assert c.counts()[0] == 1
    warning_id = next(i['issue_id'] for i in c.data['issues'].values() if i['category'] == 'RECEIPT_UNKNOWN')
    assert c.archive(warning_id) is True
    assert c.counts() == (0, 0)
    assert '不修改或结清' in c.snapshot()['scope']


def test_unconfirmed_stays_unknown_and_never_locks(tmp_path):
    j = PendingJournal(tmp_path / 'journal.json')
    decision = SimpleNamespace(spell_id=2495, row_index=0, token='t', session=7, tick=1,
                               observed_at=1, control_revision=1, source='maintenance', event_baseline=None)
    assert j.seal(decision, 'req-1') is True
    assert j.mark_input_calling('req-1') is True
    assert j.mark_input_outcome('req-1', 'INTERFACE_ACCEPTED_GAME_PENDING', '等待公开事件') is True
    assert j.exists() is True  # 输入调用可能发生 → 门禁保守阻断
    assert j.defer_unconfirmed('req-1', '回执未知', {}) is True
    assert j.exists() is False  # 转为独立未知证据，不再占用在途槽
    assert j.state() == 'CLEAR'
    live = j.unconfirmed()
    assert len(live) == 1 and live[0]['status'] == 'UNCONFIRMED'
    assert j.acknowledge_unconfirmed('req-1') is True
    data = j._read()
    records = list(data['history']) + ([data['active']] if isinstance(data.get('active'), dict) else [])
    reviewed = [r for r in records if r.get('request_id') == 'req-1']
    assert reviewed and reviewed[-1]['status'] == 'REVIEWED_UNKNOWN'
    assert all(r.get('status') != 'SUCCEEDED' for r in records)  # 历史未知永不变成功
    assert j.exists() is False


def test_archived_reviews_do_not_unlock_but_stay_visible(tmp_path):
    path = tmp_path / 'journal.json'
    reviews = [{'request_id': f'r{i}', 'status': 'UNCONFIRMED', 'stage': 'REVIEW_RECORDED',
                'spellID': 2495, 'input_outcome': 'INTERFACE_ACCEPTED_GAME_PENDING',
                'reason': f'未知 {i}'} for i in range(MAX_LIVE_REVIEWS + 2)]
    path.write_text(json.dumps({'version': 2, 'history': reviews, 'active': None}, ensure_ascii=False), encoding='utf8')
    j = PendingJournal(path)
    assert j.exists() is False
    # 写回时触发溢出：超出在线上限的未确认记录完整转存独立归档。
    bounded = j._bounded_history(reviews)
    assert j._replace({'version': 2, 'history': bounded, 'active': None}) is True
    assert j.capacity()['archived_reviews'] == 2
    assert j.exists() is False  # 归档不解锁
    assert j.state() == 'CLEAR'
    visible = {r['request_id'] for r in j.unconfirmed()}
    assert {r['request_id'] for r in reviews}.issubset(visible)  # 但证据完整可见


def test_issue_capacity_rolls_out_and_keeps_accepting(tmp_path):
    c = IssueCollector(tmp_path / 'issues.json')
    for i in range(MAX_ISSUES + 5):
        c.ingest(_unknown_issue(i), persist=False)
    capacity = c.capacity()
    assert capacity['issues'] == MAX_ISSUES
    assert capacity['rolled_out'] == 5
    assert capacity['rolled'] is True
    assert c.counts()[0] == MAX_ISSUES  # 满后仍继续收数


def test_archive_write_failure_refuses_new_issue_without_dropping(tmp_path):
    c = IssueCollector(tmp_path / 'issues.json')
    c.archive_path = tmp_path  # 指向目录，归档写入必然失败
    for i in range(MAX_ISSUES + 1):
        c.ingest(_unknown_issue(i), persist=False)
    assert c.capacity()['issues'] == MAX_ISSUES  # 不腾位、不丢数据
    assert c.archive_error
    assert c.capacity()['rolled_out'] == 0


def test_corrupt_storage_degrades_to_blocking_not_success(tmp_path):
    (tmp_path / 'issues.json').write_text('{不是JSON', encoding='utf8')
    c = IssueCollector(tmp_path / 'issues.json')
    assert c.error and '不可读' in c.snapshot()['storage_error']
    assert c.snapshot()['issues'] == []
    (tmp_path / 'journal.json').write_text('{不是JSON', encoding='utf8')
    j = PendingJournal(tmp_path / 'journal.json')
    assert j.state() == 'UNREADABLE'
    assert j.exists() is True  # 账本损坏时保守阻断，不放行
