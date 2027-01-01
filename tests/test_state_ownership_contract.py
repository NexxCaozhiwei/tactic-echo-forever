"""R8 状态所有权契约（ARCH-02）：八状态域单一权威，只读快照不回写。

固化 `docs/audits/2026-12-10/STATE_OWNERSHIP.md` 的可判定规则；无运行影响。
新增/修改状态时须同步更新事实源文档与本测试。
"""
import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
tek = root / 'tactic_echo_console'
sys.path[:0] = [str(tek), str(root / 'tek_lab')]

WORKBENCH = (root / 'tactic_echo_console' / 'qt_prototype' / 'workbench.py').read_text(encoding='utf8')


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
    service_src = Path(root / 'tactic_echo_console' / 'dispatch_readiness.py').read_text(encoding='utf-8')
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


def test_receipt_interpretation_is_read_only_and_workbench_keeps_orchestration():
    """契约4：回执解释纯函数只读，Workbench 仍是唯一编排权威。"""
    from receipt_matcher import Attempt, ReceiptMatcher, interpret_observation

    matcher = ReceiptMatcher()
    assert matcher.begin(Attempt('所有权', 7, 10, 10157, 100.0))
    assert matcher.observe(7, [{'status': 'EVENT', 'sequence': 11, 'kind': 3,
                                'spellID': 10157, 'castToken': 5}], True, True, 2, 11) == []
    matches = matcher.observe(7, [{'status': 'EVENT', 'sequence': 12, 'kind': 8,
                                   'spellID': 10157, 'castToken': 5}], True, True, 2, 12)
    before = (matcher.state, matcher.pending, matcher.cast_token, matcher.last_sequence,
              matcher.failure_code, tuple(matcher.last_events))
    detail = interpret_observation(matches, matcher)
    assert detail.terminal == 'SUCCEEDED'
    assert detail.resolved_request_id == '所有权'
    assert (matcher.state, matcher.pending, matcher.cast_token, matcher.last_sequence,
            matcher.failure_code, tuple(matcher.last_events)) == before

    src = (tek / 'receipt_matcher.py').read_text(encoding='utf-8')
    body = src.split('def interpret_observation', 1)[1].split('class ReceiptMatcher', 1)[0]
    for forbidden in ('receipt.state=', 'receipt.pending=', 'receipt.cast_token=', '.reset(', '.begin('):
        assert forbidden not in body
    workbench = WORKBENCH
    for tick in ('def tick_priority', 'def tick_sequence'):
        section = workbench.split(tick, 1)[1].split('\n    def ', 1)[0]
        assert 'interpret_observation(' in section


def test_lifecycle_diagnostics_do_not_become_gate_or_takeover():
    """契约5：生命周期诊断只读展示，不把其他技能事件变成接管或自动暂停。"""
    src = (tek / 'qt_prototype' / 'workbench.py').read_text(encoding='utf-8')
    method = src.split('def update_lifecycle_notice', 1)[1].split('def _hud_game_mode', 1)[0]
    assert "'diagnostics'" in method and 'reader()' in method
    assert 'foreign_cast_observed' in method and '不自动暂停运行意图' in method
    # 阶段四后停止宏改由第十版 AP 的公开生命周期页发现；诊断仍是只读投影。
    assert '停止宏' in method and '抢占停止宏' in method and '读条尾部' in method and 'takeover' in method
    for forbidden in ('pause_priority(', 'stop_priority(', 'persist_', '.resolve(', '.clear('):
        assert forbidden not in method
    capabilities = (tek / 'condition_capabilities.py').read_text(encoding='utf-8')
    assert 'interpret_observation' not in capabilities


def test_dispel_observation_has_single_authority_and_read_only_consumers():
    """契约6：可驱散观察由游戏端写入、桌面只读解码；来源与入口边界不得扩大。"""
    ownership = (root / 'docs' / 'audits' / '2026-12-10' / 'STATE_OWNERSHIP.md').read_text(encoding='utf-8')
    assert '可驱散观察（自身／目标二态）' in ownership
    assert '游戏端 `Format10Dispel` 唯一写入原生视觉格' in ownership

    dispel = (root / 'Tactic Echo Forever' / 'Format10Dispel.lua').read_text(encoding='utf-8')
    assert 'unit="player"' in dispel and 'unit="target"' in dispel
    assert 'container:SetUnit(slot.unit)' in dispel
    assert 'includeDispelTypes' in dispel and 'NATIVE_VISUAL' in dispel
    assert "source='PUBLIC'" not in dispel

    from condition_capabilities import CONDITION_CAPABILITIES, observation_source_allowed
    assert observation_source_allowed('selfDispellable', 'NATIVE_VISUAL', 'maintenance')
    assert observation_source_allowed('selfDispellable', 'NATIVE_VISUAL', 'priority')
    assert observation_source_allowed('targetDispellable', 'NATIVE_VISUAL', 'priority')
    assert not observation_source_allowed('targetDispellable', 'NATIVE_VISUAL', 'maintenance')
    assert not observation_source_allowed('selfDispellable', 'PUBLIC', 'maintenance')
    assert CONDITION_CAPABILITIES['targetDispellable']['source_modes']['NATIVE_VISUAL'] == (
        'public', 'priority', 'list'
    )

    for name in ('maintenance_preview.py', 'strategy_preview.py'):
        src = (tek / name).read_text(encoding='utf-8')
        assert "fields['可驱散观察']=" not in src


def test_post_cast_throttle_timestamp_is_local_input_pacing_only():
    """契约7：发键节流时间戳仅由输入结果回调写入，不成为观察真值或账本状态。"""
    ownership = (root / 'docs' / 'audits' / '2026-12-10' / 'STATE_OWNERSHIP.md').read_text(encoding='utf-8')
    assert '发键节流时间戳（本机输入节奏参数）' in ownership
    assert '_last_input_call_at' in WORKBENCH
    assert WORKBENCH.count('_last_input_call_at=') == 4  # 初始化 + 三处输入结果回调
    assert '_last_input_call_at=time.monotonic()' in WORKBENCH
    assert 'last_input_call_at=self._last_input_call_at' in WORKBENCH
    assert "fields['_last_input_call_at']" not in WORKBENCH
    dispatch = (tek / 'maintenance_dispatch.py').read_text(encoding='utf-8')
    body = dispatch.split('def attempt_once(', 1)[1].split('\ndef ', 1)[0].split('):', 1)[1]
    assert 'last_input_call_at' in body and 'min_cast_interval' in body
    assert 'last_input_call_at=' not in body  # 只读参数，不回写
