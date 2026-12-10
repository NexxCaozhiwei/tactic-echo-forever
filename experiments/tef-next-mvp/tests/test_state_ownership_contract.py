"""R8 状态所有权契约（ARCH-02）：八状态域单一权威，只读快照不回写。

固化 `docs/audits/2026-12-10/STATE_OWNERSHIP.md` 的可判定规则；无运行影响。
新增/修改状态时须同步更新事实源文档与本测试。
"""
import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
tek = root / 'tek_next'
sys.path[:0] = [str(tek), str(root / 'tek_lab')]

WORKBENCH = (root / 'tek_next' / 'qt_prototype' / 'workbench.py').read_text(encoding='utf8')


def test_gate_reads_journal_without_writing_and_ignores_issue_count():
    """契约1：派发就绪只调用 journal.exists()，不写/清账本；问题数不进门禁。"""
    # journal_exists 是 _poll_once 传入的本帧只读副本；门控路径只有 exists() 读取。
    readiness = WORKBENCH.split('def _dispatch_start_readiness')[1].split('def _dispatch_game_gate')[0]
    assert 'journal.exists()' in readiness
    for forbidden in ('.seal(', '.clear(', '.resolve(', '.defer_unconfirmed(', '.acknowledge_unconfirmed('):
        assert forbidden not in readiness
    # 问题收集是诊断副本，不参与派发就绪判定。
    for forbidden in ('issue_collector.counts()', 'counts()[0]'):
        assert forbidden not in readiness


def test_game_gate_reads_only_public_control_fields():
    """契约2：游戏门禁只读 latest_fields 的公开控制区，不改写本地意图。"""
    # 门禁领域判断已抽到 dispatch_readiness 服务；workbench 只做只读委托。
    service_src = Path(root / 'tek_next' / 'dispatch_readiness.py').read_text(encoding='utf-8')
    assert 'def dispatch_game_gate' in service_src
    for field in ('permission', 'signal', 'intent', 'mode', 'gate'):
        assert f"control.get('{field}')" in service_src
    gate = WORKBENCH.split('def _dispatch_game_gate')[1].split('def sync_dispatch_toggle')[0]
    assert 'dispatch_game_gate' in gate and 'self.latest_fields' in gate  # 只读委托，不改写
    for forbidden in ('self.latest_fields=', "control['intent']=", "fields['游戏派发控制']="):
        assert forbidden not in gate


def test_hud_recommendation_snapshot_is_read_only():
    """契约3：HUD 推荐是只读独立快照，refresh 不回写配置/意图/账本。"""
    from hud_recommendation import HudRecommendation

    hr = HudRecommendation()
    fields = {'观察帧时间': 100.0}
    rows = {1: {'spellID': 1, 'enabled': True}}
    result = hr.refresh(fields, 101.0, 'ctx', rows, {}, {}, 'ns')  # now-stamp=1.0 > 0.5：观察过期
    assert result['status'] == 'UNKNOWN' and hr.key is None and hr.report is None
    # refresh 只更新自身 key/time/report，不写工作区/账本（源码级确认无回写调用）。
    src = __import__('pathlib').Path(tek / 'hud_recommendation.py').read_text(encoding='utf-8')
    for forbidden in ('workspace', 'journal', 'maintenance_journal', 'issue_collector'):
        assert forbidden not in src


def test_issue_snapshot_scope_declares_no_control_authority(tmp_path):
    """问题库快照 scope 明确只读，不修改运行意图与权威账本（与 R4 契约衔接）。"""
    from issue_collector import IssueCollector
    c = IssueCollector(tmp_path / 'issues.json')
    snap = c.snapshot()
    assert '诊断归档' in snap['scope'] and '不修改或结清' in snap['scope']
