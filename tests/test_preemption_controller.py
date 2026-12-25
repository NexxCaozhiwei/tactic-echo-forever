"""自动抢占控制器离线测试；假输入器，不发送真实 SendInput。"""
import sys
from types import SimpleNamespace
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))
from preemption_controller import (PreemptionController, read_lifecycle,
                                    PENDING_WINDOW, TAIL_PROTECT, FOLLOWUP_WINDOW, STOP_SERIAL_MAX)


def fields(token=5, slot=1, macro=7, kind='cast', spell=133, start=1000, end=11000,
           observed=10.0, generation=3, target=9, quality='PUBLIC'):
    stop = {'token': token, 'slot': slot, 'macroID': macro, 'quality': 'PUBLIC'} if token else None
    cast = None
    if kind in ('cast', 'channel'):
        cast = {'kind': kind, 'spellID': spell, 'startMS': start, 'endMS': end, 'quality': 'PUBLIC'}
    elif kind:
        cast = {'kind': kind, 'spellID': None, 'startMS': None, 'endMS': None, 'quality': 'PUBLIC'}
    return {
        '生命周期观察': {'质量': quality, '停止宏': stop, '当前施法': cast},
        '采集帧身份': {'observed_at': observed, 'session': 1},
        '目标代次': target,
        '游戏派发控制': {'revision': generation},
    }


def with_time(f, now):
    """让帧随 now 保持新鲜；读条起止时间仍是固定的公开数值。"""
    f = dict(f)
    f['采集帧身份'] = dict(f['采集帧身份'], observed_at=now)
    return f


def tick_until(c, f, now, **kwargs):
    decision = None
    for step in range(30):
        t = now + step * 0.1
        decision = c.tick(with_time(f, t), now=t, **kwargs)
        if decision:
            return decision
    return None


BASE = dict(stop_allowed=True, channel_allowed=False, candidate_spell=143,
            candidate_row={'spellID': 143}, generation=3, dispatched_guid='guid-a')


def test_read_lifecycle_rejects_stale_and_degraded():
    stop, cast, err = read_lifecycle(fields(observed=10.0), 10.4)
    assert err is None and stop.token == 5 and cast.spell_id == 133
    _s, _c, err = read_lifecycle(fields(observed=10.0), 10.6)
    assert err == '观察帧过期'
    _s, _c, err = read_lifecycle(fields(quality='UNKNOWN'), 10.0)
    assert err == '生命周期公开观察不可用'


def test_preemption_seals_on_first_valid_candidate():
    c = PreemptionController(clock=lambda: 10.0)
    f = fields()
    decision = c.tick(f, now=10.0, **BASE)
    assert decision is not None                          # 候选成立即封存，无确认窗
    assert decision.binding == '1' and decision.stop_slot == 1
    assert decision.origin_guid == 'guid-a' and decision.origin_spell == 133
    # pending 等待窗仍为 0.5s：窗内不重复发键
    assert c.tick(f, now=10.0 + PENDING_WINDOW - 0.01, **BASE) is None
    assert '等待原施法结束' in c.last_reason
    expired_at = 10.0 + PENDING_WINDOW + 0.01
    assert c.tick(with_time(f, expired_at), now=expired_at, **BASE) is None
    assert '停止等待窗过期' in c.last_reason


def test_tail_protection_blocks_near_end():
    # 剩余 end/1000-now = 5.0-4.95 = 0.05 < 0.15
    c = PreemptionController(clock=lambda: 4.95)
    f = with_time(fields(end=5000), 4.95)
    assert c.tick(f, now=4.95, **BASE) is None
    assert '剩余不足' in c.last_reason


def test_channel_requires_channel_allowed_and_same_guid_once():
    c = PreemptionController(clock=lambda: 10.0)
    f = fields(kind='channel', spell=10201)
    assert c.tick(f, now=10.0, **BASE) is None
    assert '引导抢占未开启' in c.last_reason
    kw = {**BASE, 'channel_allowed': True}
    decision = tick_until(c, f, 10.0, **kw)
    assert decision is not None and decision.channel is True
    # 同一次原施法不再发第二次
    c.pending = None
    assert c.tick(with_time(f, 11.0), now=11.0, **kw) is None
    assert '最多一次' in c.last_reason


def test_followup_window_and_target_change():
    c = PreemptionController(clock=lambda: 10.0)
    decision = tick_until(c, fields(), 10.0, **BASE)
    assert decision is not None
    assert c.send_stop(decision, _protection(True))[0] is True
    ended = with_time(fields(kind='idle'), 10.6)
    sid = c.resolve_origin_end(ended, now=10.6)
    assert sid == 143
    assert c.followup_candidate(with_time(fields(kind='idle', target=99), 10.7), now=10.7) is None
    # 超时
    c2 = PreemptionController(clock=lambda: 10.0)
    decision2 = tick_until(c2, fields(), 10.0, **BASE)
    assert c2.send_stop(decision2, _protection(True))[0] is True
    c2.resolve_origin_end(with_time(fields(kind='idle'), 10.6), now=10.6)
    timeout = 10.6 + FOLLOWUP_WINDOW + 0.01
    assert c2.followup_candidate(with_time(fields(kind='idle'), timeout), now=timeout) is None


def test_no_stop_binding_blocks_everything():
    c = PreemptionController(clock=lambda: 10.0)
    assert c.tick(fields(token=0), now=10.0, **BASE) is None
    assert '停止宏' in c.last_reason
    assert c.tick(fields(token=5, quality='UNKNOWN'), now=10.0, **BASE) is None


def _protection(sent):
    return SimpleNamespace(
        preflight=lambda binding:(object(),'ok'),
        recheck=lambda permit:(True,'ok'),
        dispatcher=SimpleNamespace(dispatch=lambda plan:SimpleNamespace(sent=sent,reason='fake')))


def test_send_stop_marks_authorized_before_followup():
    c=PreemptionController(clock=lambda:10.0)
    decision=tick_until(c,fields(),10.0,**BASE)
    assert decision is not None
    sent,reason=c.send_stop(decision,_protection(True))
    assert sent is True and c.pending['authorized'] is True and c.authorized_guid=='guid-a'
    assert c.resolve_origin_end(with_time(fields(kind='idle'),10.7),now=10.7)==143


def test_failed_stop_does_not_enter_followup():
    c=PreemptionController(clock=lambda:10.0)
    decision=tick_until(c,fields(),10.0,**BASE)
    assert decision is not None
    sent,reason=c.send_stop(decision,_protection(False))
    assert sent is False and c.pending is None and c.authorized_guid is None
    assert c.resolve_origin_end(with_time(fields(kind='idle'),10.7),now=10.7) is None


def test_serial_cap_is_respected():
    c = PreemptionController(clock=lambda: 10.0)
    c.serial = STOP_SERIAL_MAX
    assert tick_until(c, fields(), 10.0, **BASE) is None
    assert '上限' in c.last_reason
