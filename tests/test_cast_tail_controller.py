"""读条尾部派发控制器的离线测试；假时钟，不调用输入器。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))
from cast_tail_controller import CastTailController, TAIL_SERIAL_MAX


def fields(*, kind='cast', spell=133, end_ms=10500, observed=10.0, quality='PUBLIC'):
    cast = None
    if kind in ('cast', 'channel'):
        cast = {'kind': kind, 'spellID': spell, 'startMS': 9000,
                'endMS': end_ms, 'quality': 'PUBLIC'}
    return {
        '生命周期观察': {'质量': quality, '停止宏': None, '当前施法': cast},
        '采集帧身份': {'observed_at': observed, 'session': 1},
        '目标代次': 9,
    }


BASE = dict(candidate_spell=143, candidate_row={'spellID': 143},
            generation=1, target=9, dispatched_guid='71', now=10.4)


def test_tail_window_accepts_public_remaining_time():
    c = CastTailController()
    decision = c.tick(fields(end_ms=10600), **BASE)
    assert decision is not None
    assert decision.origin_spell == 133 and decision.candidate_spell == 143
    assert abs(decision.remaining - 0.2) < 1e-6
    assert decision.serial == 1 and decision.target == 9


def test_tail_window_rejects_outside_window_and_unknown_identity():
    c = CastTailController()
    assert c.tick(fields(end_ms=11000), **BASE) is None
    assert '窗口' in c.last_reason
    assert c.tick(fields(end_ms=10500, quality='UNKNOWN'), **BASE) is None
    assert '公开' in c.last_reason
    assert c.tick(fields(end_ms=10500, observed=9.0), **BASE) is None
    assert c.last_reason == '观察帧过期'


def test_same_origin_adopts_only_one_tail_candidate():
    c = CastTailController()
    assert c.tick(fields(end_ms=10600), **BASE) is not None
    assert c.tick(fields(end_ms=10600), **BASE) is None
    assert '最多采纳一次' in c.last_reason
    c.reset_session()
    assert c.tick(fields(end_ms=10600), **BASE) is not None


def test_tail_allows_same_spell_continuous_queue():
    c = CastTailController()
    decision = c.tick(fields(end_ms=10600), **dict(BASE, candidate_spell=133,
        candidate_row={'spellID': 133}))
    assert decision is not None
    assert decision.origin_spell == 133 and decision.candidate_spell == 133


def test_tail_rejects_candidate_identity_and_unknown_trigger():
    c = CastTailController()
    assert c.tick(fields(end_ms=10600), **dict(BASE, dispatched_guid=None)) is None
    assert c.tick(fields(end_ms=10600), **dict(BASE, candidate_spell=133,
        candidate_row={'spellID': 143})) is None
    assert c.tick(fields(end_ms=10600), **dict(BASE,
        candidate_row={'spellID': 143, 'behavior': {'trigger': 'unknown'}})) is None
    assert c.tick(fields(end_ms=10600), **dict(BASE,
        candidate_row={'spellID': 144})) is None


def test_tail_allows_one_shot_trigger_with_quota_checked_downstream():
    """边沿/每战斗技能可作为尾部候选；额度由 attempt_once 内的策略复核。"""
    for trigger in ('edge', 'combat'):
        c = CastTailController()
        decision = c.tick(fields(end_ms=10600), **dict(BASE,
            candidate_row={'spellID': 143, 'behavior': {'trigger': trigger}}))
        assert decision is not None and decision.candidate_spell == 143


def test_tail_serial_cap_is_respected():
    c = CastTailController()
    c.serial = TAIL_SERIAL_MAX
    assert c.tick(fields(end_ms=10600), **BASE) is None
    assert '上限' in c.last_reason
