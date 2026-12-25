"""TEK QT 预派发：提前量设置的离散范围与热更新。"""
import math
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_ROOT / 'tactic_echo_console'), str(_ROOT / 'tek_lab')]

from cast_tail_controller import (TAIL_LEAD, TAIL_LEAD_MAX, TAIL_LEAD_MIN,
                                   CastTailController, normalize_lead)
from qt_prototype.app_settings import DEFAULTS, normalize_settings

import pytest
pytest.importorskip('PySide6')
pytest.importorskip('win32api')
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_predispatch_lead_default_and_setting_range():
    assert DEFAULTS['predispatch_lead'] == 0.3
    assert normalize_lead(None) == 0.3
    assert normalize_lead(0.05) == 0.3
    assert normalize_lead(0.9) == 0.3
    assert normalize_lead(float('nan')) == 0.3
    for tenths in range(1, 6):
        expected = round(tenths / 10, 1)
        assert normalize_lead(expected) == expected
        assert normalize_settings({'predispatch_lead': expected})['predispatch_lead'] == expected
    assert normalize_settings({'predispatch_lead': 0.15})['predispatch_lead'] == 0.3
    assert normalize_settings({'predispatch_lead': 0.6})['predispatch_lead'] == 0.3
    assert TAIL_LEAD_MIN == 0.1 and TAIL_LEAD_MAX == 0.5 and TAIL_LEAD == 0.3


def test_dispatch_problem_continue_default_is_opt_out():
    assert DEFAULTS['continue_dispatch_on_problem'] is True
    assert normalize_settings({})['continue_dispatch_on_problem'] is True
    assert normalize_settings({'continue_dispatch_on_problem': False})['continue_dispatch_on_problem'] is False
    assert normalize_settings({'continue_dispatch_on_problem': 'false'})['continue_dispatch_on_problem'] is True


def test_cast_tail_controller_hot_switches_lead_without_crossing_boundary():
    controller = CastTailController(clock=lambda: 100.0, lead=0.2)
    assert controller.lead == 0.2
    assert controller.set_lead(0.5) == 0.5
    assert controller.set_lead(0.1) == 0.1
    assert controller.set_lead('0.4') == 0.3  # 字符串不是有效设置值，退回默认提前量
    assert controller.set_lead(0.45) == 0.3  # 只允许 0.1 步进的离散值，退回默认提前量
    assert math.isfinite(controller.lead)


def test_predispatch_key_keeps_tracking_after_origin_cast_fails(app, tmp_path):
    """同技能连续施法也能提前发键；前一条失败时仍接管预派发回执。"""
    import copy, time
    from types import SimpleNamespace
    import pytest
    from qt_prototype.workbench import Workbench
    from receipt_matcher import Attempt, ReceiptMatcher
    from test_qt_workspace import _set_known_active_skills

    w = Workbench(tmp_path, observe=False)
    class Dispatcher:
        def __init__(self): self.sent = []
        def recovery_pending(self): return False
        def dispatch(self, plan):
            self.sent.append(plan); return SimpleNamespace(sent=True, reason='fake_sent')
    class Protection:
        def __init__(self):
            self.started = True; self.dispatcher = Dispatcher()
            self.guard = SimpleNamespace(epoch=lambda: 1)
        def configure_semi_auto(self, key): return None
        def observe_frame(self, *args, **kwargs): return True
        def preflight(self, binding): return SimpleNamespace(foreground=SimpleNamespace(hwnd=7)), 'ok'
        def recheck(self, permit): return True, 'ok'
        def stop(self): self.started = False; return True, 'fake_stopped'
    class Journal:
        def __init__(self): self.active = None; self.resolved = []
        def unconfirmed_spell_ids(self): return set()
        def exists(self): return self.active is not None
        def seal(self, decision, request_id=None):
            self.active = request_id or 'sealed'; return True
        def mark_input_calling(self, request_id): return self.active == request_id
        def mark_input_outcome(self, request_id, outcome, reason): return self.active == request_id
        def resolve(self, request_id, status, receipt):
            if self.active != request_id: return False
            self.active = None; self.resolved.append(status); return True
        def defer_unconfirmed(self, request_id, reason, evidence): return False
        def clear(self): return True
    protection = Protection()
    w.protection = protection; w.maintenance_journal = Journal()
    w.observer = SimpleNamespace(thread=None, start=lambda: None, stop=lambda: None,
        latest=('OBSERVING', 'ok', None), stop_event=SimpleNamespace(is_set=lambda: False))
    w.priority_audit = w._session_log(tmp_path / 'predispatch-audit')
    rows = {1: {'spellID': 133, 'enabled': True}}
    saved = {'apl': {'custom': {'MAGE': {'single': rows}}},
             'enabledPlans': {'apl': {'single': True}}, 'selectedPlans': {'apl': 'single'}}
    w.workspace.data = copy.deepcopy(saved); w.workspace.saved = copy.deepcopy(saved)
    w.current_class = 'MAGE'; w.selected = ('优先级推荐', 'MAGE:base', 'single', rows)
    w.priority_config = ('MAGE', 'single', copy.deepcopy(rows), 'MAGE:base')
    w.dispatch_kind = 'priority'; w.priority_active = True
    w.priority_request_id = 'tail-request'; w.priority_receipt = ReceiptMatcher()
    assert w.priority_receipt.begin(Attempt('tail-request', 3, 7, 133, time.monotonic()))
    w.priority_receipt.cast_token = 71; w.priority_receipt.state = 'PENDING'
    w.priority_receipt.last_sequence = 7; w.priority_receipt_epoch = 1
    w.priority_receipt_state = ('PENDING', '等待公开施法事件')
    w.priority_run.arm_priority(rows, 'MAGE')
    run = w.priority_run
    run.phase = 'LOCKED'; run.attempted = True; run.attempted_spell_id = 133
    run.attempted_row_index = 1; run.external_call_started = True
    run.input_outcome = 'INTERFACE_ACCEPTED_GAME_PENDING'
    w.priority_input_sent = True; w.maintenance_journal.active = 'tail-request'
    stamp = time.monotonic()
    fields = {'采集帧身份': {'session': 3, 'tick': 41, 'observed_at': stamp,
                             'bounds': (0, 0, 100, 100)},
        '观察帧时间': stamp, '环境观察原始页': {0: 0, 10: 0}, '职业': 8,
        '玩家存活': 1, '战斗': 1, '施法': 1, '目标存在': 1, '目标代次': 9,
        '施法事件观察': {'序号': 8, '身份版本': 2,
                         '事件': [{'序号': 8, '类型': 3, '技能ID': 133, '施法身份': 71}]},
        '游戏派发控制': {'quality': 'VALID', 'permission': True, 'signal': True,
                         'mode': 'manual', 'intent': True, 'gate': 1, 'revision': 1},
        '当前精确技能资格': {133: True},
        '动作目录': [{'kind': 'spell', 'id': 133, 'key': 6, 'learned': True,
                      'public_state': {'usable': True, 'power_ok': True,
                                       'in_range': True, 'cooldown_ready': True}}],
        '生命周期观察': {'质量': 'PUBLIC', '停止宏': None,
            '当前施法': {'kind': 'cast', 'spellID': 133,
                         'startMS': int((stamp - 2) * 1000),
                         'endMS': int((stamp + 0.2) * 1000), 'quality': 'PUBLIC'}}}
    _set_known_active_skills(fields, fields['动作目录'])
    w.cast_history.active_cast = {'spellID': 133, 'castToken': 71, 'kind': 3, 'sequence': 8}
    w.cast_history.active_cast_known = True
    w.priority_owned_cast = {'spellID': 133, 'token': 71, 'session': 3}
    w.observer.latest = ('OBSERVING', 'ok', fields)
    w.tick_priority(fields, fields['动作目录'])
    assert w.cast_tail.serial == 1 and w.predispatch is not None
    assert len(protection.dispatcher.sent) == 1
    issued = w.predispatch['request_id']

    failed = copy.deepcopy(fields); failed['施法'] = 0
    failed['生命周期观察']['当前施法'] = {'kind': 'idle', 'spellID': None,
        'startMS': None, 'endMS': None, 'quality': 'PUBLIC'}
    stamp2 = time.monotonic()
    failed['采集帧身份'].update(tick=42, observed_at=stamp2)
    failed['观察帧时间'] = stamp2
    failed['施法事件观察'] = {'序号': 9, '身份版本': 2, '事件': [
        {'序号': 8, '类型': 3, '技能ID': 133, '施法身份': 71},
        {'序号': 9, '类型': 9, '技能ID': 133, '施法身份': 71}]}
    w.observer.latest = ('OBSERVING', 'ok', failed)
    w.tick_priority(failed, failed['动作目录'])
    assert w.maintenance_journal.resolved == ['FAILED']
    assert w.predispatch is None and w.priority_request_id == issued
    assert w.priority_run.attempted_spell_id == 133 and w.priority_run.phase == 'LOCKED'
    assert w.priority_input_sent

    done = copy.deepcopy(failed)
    done['施法事件观察'] = {'序号': 11, '身份版本': 2, '事件': [
        {'序号': 10, '类型': 3, '技能ID': 133, '施法身份': 72},
        {'序号': 11, '类型': 8, '技能ID': 133, '施法身份': 72}]}
    w.observer.latest = ('OBSERVING', 'ok', done)
    w.tick_priority(done, done['动作目录'])
    assert w.maintenance_journal.resolved == ['FAILED', 'SUCCEEDED'], (
        w.priority_status.text(), w.priority_receipt.state, w.priority_receipt.reason)
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_predispatch_group_uses_next_step_without_moving_real_cursor(app, tmp_path):
    """技能组尾窗候选来自状态副本，真实组游标仍停在已派发步骤。"""
    import copy, time
    from qt_prototype.workbench import Workbench
    from list_loop import ListLoopRun
    from test_qt_workspace import _set_known_active_skills

    w = Workbench(tmp_path, observe=False)
    rows = {1: {'name': 'G', 'rounds': 1, 'round': 1,
                'steps': {1: {'spellID': 143, 'enabled': True, 'repeatCount': 1},
                          2: {'spellID': 144, 'enabled': True, 'repeatCount': 1}},
                'maintain': False}}
    group = ListLoopRun()
    assert group.arm(rows, 'none')
    group.phase = 'ARMED'
    group.group_run = {'name': 'G', 'rounds': 1, 'round': 1, 'maintain': False,
        'steps': copy.deepcopy(rows[1]['steps']), 'parent_index': 1, 'step_index': 1,
        'step_successes': 0, 'successful_steps': 0, 'target_generation': 9,
        'event_sequence': 8, 'adopted_cast': None, 'trigger_key': None,
        'trigger': 'continuous', 'trigger_epoch': None}
    w.priority_group_run = group
    w.priority_group_step_index = 1
    w.priority_config = ('MAGE', 'single', rows, 'MAGE:base')
    actions = [{'kind': 'spell', 'id': sid, 'key': 6 + i, 'learned': True,
                'public_state': {'usable': True, 'power_ok': True,
                                 'in_range': True, 'cooldown_ready': True}}
               for i, sid in enumerate((143, 144))]
    w.actions = actions
    stamp = time.monotonic()
    fields = {'采集帧身份': {'session': 3, 'tick': 41, 'observed_at': stamp,
                            'bounds': (0, 0, 100, 100)},
              '观察帧时间': stamp, '环境观察原始页': {0: 0, 10: 0}, '职业': 8,
              '玩家存活': 1, '战斗': 1, '施法': 0, '目标存在': 1, '目标代次': 9,
              '施法事件观察': {'序号': 8, '身份版本': 2, '事件': []},
              '游戏派发控制': {'quality': 'VALID', 'permission': True, 'signal': True,
                               'mode': 'manual', 'intent': True, 'gate': 1, 'revision': 1},
              '动作目录': actions}
    _set_known_active_skills(fields, actions)
    candidate, row, info = w._tail_candidate({'candidate': {'group': True}}, fields, time.monotonic())
    assert isinstance(row, dict) and row.get('spellID') == 144
    assert isinstance(info, dict) and info.get('group') is True
    assert info.get('dispatch_index') == 2
    assert group.group_run['step_index'] == 1  # 真实游标未被副本模拟改写
    w.close()


def test_tail_candidate_self_chain_when_apl_has_no_next_hop(app, tmp_path):
    """读条技能自己接自己：APL 无下一跳时用当前公开读条技能行作候选。"""
    import time
    from qt_prototype.workbench import Workbench

    w = Workbench(tmp_path, observe=False)
    rows = {1: {'spellID': 133, 'enabled': True, 'behavior': {'trigger': 'continuous'}},
            2: {'spellID': 144, 'enabled': True, 'behavior': {'trigger': 'continuous'}}}
    w.priority_config = ('MAGE', 'single', rows, 'MAGE:base')
    stamp = time.monotonic()
    fields = {
        '采集帧身份': {'session': 3, 'tick': 41, 'observed_at': stamp},
        '生命周期观察': {'质量': 'PUBLIC', '停止宏': None,
            '当前施法': {'kind': 'cast', 'spellID': 133, 'startMS': int((stamp - 2) * 1000),
                         'endMS': int((stamp + 0.3) * 1000), 'quality': 'PUBLIC'}},
    }
    # APL 无候选：回退到当前读条技能 133 自己
    candidate, row, info = w._tail_candidate({'status': 'NO_CANDIDATE', 'candidate': None},
                                             fields, stamp)
    assert isinstance(candidate, dict) and candidate.get('spellID') == 133
    assert candidate.get('source') == 'cast_self_chain'
    assert isinstance(row, dict) and row.get('spellID') == 133
    assert isinstance(info, dict) and info.get('self_chain') is True and info.get('group') is False
    # APL 给出明确下一跳时不被自接续覆盖
    candidate2, row2, _ = w._tail_candidate(
        {'status': 'CANDIDATE', 'candidate': {'spellID': 144, 'index': 2}}, fields, stamp)
    assert candidate2.get('spellID') == 144 and row2.get('spellID') == 144
    w.close()


def test_prepare_cast_tail_self_chain_issues_own_spell(app, tmp_path):
    """APL 无下一跳时，尾窗真的提前发出当前读条技能自己（寒冰箭接寒冰箭）。"""
    import copy, time
    from types import SimpleNamespace
    from qt_prototype.workbench import Workbench
    from receipt_matcher import ReceiptMatcher
    from test_qt_workspace import _set_known_active_skills

    w = Workbench(tmp_path, observe=False)
    class Dispatcher:
        def __init__(self): self.sent = []
        def recovery_pending(self): return False
        def dispatch(self, plan):
            self.sent.append(plan); return SimpleNamespace(sent=True, reason='fake_sent')
    class Protection:
        def __init__(self):
            self.started = True; self.dispatcher = Dispatcher()
            self.guard = SimpleNamespace(epoch=lambda: 1)
        def configure_semi_auto(self, key): return None
        def observe_frame(self, *args, **kwargs): return True
        def preflight(self, binding): return SimpleNamespace(foreground=SimpleNamespace(hwnd=7)), 'ok'
        def recheck(self, permit): return True, 'ok'
        def stop(self): self.started = False; return True, 'fake_stopped'
    class Journal:
        def __init__(self): self.active = None
        def unconfirmed_spell_ids(self): return set()
        def exists(self): return self.active is not None
        def seal(self, decision, request_id=None): self.active = request_id or 'sealed'; return True
        def mark_input_calling(self, request_id): return self.active == request_id
        def mark_input_outcome(self, request_id, outcome, reason): return self.active == request_id
        def resolve(self, request_id, status, receipt):
            if self.active != request_id: return False
            self.active = None; return True
        def defer_unconfirmed(self, request_id, reason, evidence): return False
        def clear(self): return True
    protection = Protection()
    w.protection = protection; w.maintenance_journal = Journal()
    w.priority_audit = w._session_log(tmp_path / 'self-chain-audit')
    rows = {1: {'spellID': 133, 'enabled': True, 'behavior': {'trigger': 'continuous'}}}
    w.priority_config = ('MAGE', 'single', copy.deepcopy(rows), 'MAGE:base')
    w.dispatch_kind = 'priority'; w.priority_active = True
    w.priority_request_id = 'tail-self'; w.priority_receipt = ReceiptMatcher()
    w.priority_receipt.cast_token = 71
    w.priority_owned_cast = {'spellID': 133, 'token': 71, 'session': 3}
    stamp = time.monotonic()
    fields = {'采集帧身份': {'session': 3, 'tick': 41, 'observed_at': stamp,
                             'bounds': (0, 0, 100, 100)},
        '观察帧时间': stamp, '环境观察原始页': {0: 0, 10: 0}, '职业': 8,
        '玩家存活': 1, '战斗': 1, '施法': 1, '目标存在': 1, '目标代次': 9,
        '施法事件观察': {'序号': 8, '身份版本': 2,
                         '事件': [{'序号': 8, '类型': 3, '技能ID': 133, '施法身份': 71}]},
        '游戏派发控制': {'quality': 'VALID', 'permission': True, 'signal': True,
                         'mode': 'manual', 'intent': True, 'gate': 1, 'revision': 1},
        '当前精确技能资格': {133: True},
        '动作目录': [{'kind': 'spell', 'id': 133, 'key': 6, 'learned': True,
                      'public_state': {'usable': True, 'power_ok': True,
                                       'in_range': True, 'cooldown_ready': True}}],
        '生命周期观察': {'质量': 'PUBLIC', '停止宏': None,
            '当前施法': {'kind': 'cast', 'spellID': 133,
                         'startMS': int((stamp - 2) * 1000),
                         'endMS': int((stamp + 0.3) * 1000), 'quality': 'PUBLIC'}}}
    _set_known_active_skills(fields, fields['动作目录'])
    w.cast_history.active_cast = {'spellID': 133, 'castToken': 71, 'kind': 3, 'sequence': 8}
    w.cast_history.active_cast_known = True
    w.observer = SimpleNamespace(latest=('OBSERVING', 'ok', fields), thread=None,
        start=lambda: None, stop=lambda: None, stop_event=SimpleNamespace(is_set=lambda: False))
    # APL 完全无候选，尾窗内应回退到当前读条技能自己
    accepted = w._prepare_cast_tail(fields, {'status': 'NO_CANDIDATE', 'candidate': None}, stamp)
    assert accepted is True
    assert w.predispatch is not None and w.predispatch['spellID'] == 133
    assert len(protection.dispatcher.sent) == 1
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_promote_one_shot_predispatch_carries_trigger_quota(app, tmp_path):
    """一次性技能预派发提升为主尝试时带入触发身份，成功终态才能消费额度。"""
    import copy, time
    from types import SimpleNamespace
    from qt_prototype.workbench import Workbench
    from receipt_matcher import Attempt, ReceiptMatcher

    w = Workbench(tmp_path, observe=False)
    receipt = ReceiptMatcher()
    assert receipt.begin(Attempt('r1', 3, 7, 143, time.monotonic()))
    receipt.state = 'PENDING'; receipt.cast_token = 72
    run = SimpleNamespace(attempted_spell_id=143, phase='LOCKED')
    trigger = {'key': 'cond1', 'trigger': 'edge', 'index': 2, 'group': False, 'epoch': None}
    w.predispatch = {'receipt': receipt, 'run': run, 'request_id': 'r1',
        'receipt_epoch': 1, 'receipt_state': ('PENDING', 'ok'), 'row_index': 2,
        'group': False, 'info': {'group': False, 'index': 2, 'pending_trigger': copy.deepcopy(trigger)},
        'spellID': 143, 'candidate_index': 2, 'target': 9, 'generation': 1,
        'journal': SimpleNamespace(), 'decision_snapshot': None, 'serial': 1, 'origin_guid': '72',
        'origin_token': 71}
    w.priority_config = ('MAGE', 'single', {2: {'spellID': 143, 'enabled': True}}, 'MAGE:base')
    fields = {'目标代次': 9, '游戏派发控制': {'revision': 1}}
    # 让 transfer_in 返回 True 以走提升路径
    transferred = SimpleNamespace()
    transferred.active = 'r1'
    transferred.transfer_in = lambda journal, request_id: True
    transferred.resolve_transferred = lambda request_id: True
    w.maintenance_journal = transferred
    w.priority_audit = w._session_log(tmp_path / 'promote-trigger-audit')
    assert w._promote_predispatch(fields, time.monotonic()) is True
    assert w.priority_pending_trigger == trigger
    assert w.predispatch is None
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_cast_tail_handoff_preheats_then_fires_at_wake(app, tmp_path):
    """方案E：读条早期只预热冻结候选不发键，到精确 wakeAt 才发键。"""
    import copy, time
    from types import SimpleNamespace
    from qt_prototype.workbench import Workbench
    from receipt_matcher import ReceiptMatcher
    from test_qt_workspace import _set_known_active_skills

    w = Workbench(tmp_path, observe=False)
    class Dispatcher:
        def __init__(self): self.sent = []
        def recovery_pending(self): return False
        def dispatch(self, plan):
            self.sent.append(plan); return SimpleNamespace(sent=True, reason='fake_sent')
    class Protection:
        def __init__(self):
            self.started = True; self.dispatcher = Dispatcher()
            self.guard = SimpleNamespace(epoch=lambda: 1)
        def configure_semi_auto(self, key): return None
        def observe_frame(self, *args, **kwargs): return True
        def preflight(self, binding): return SimpleNamespace(foreground=SimpleNamespace(hwnd=7)), 'ok'
        def recheck(self, permit): return True, 'ok'
        def stop(self): self.started = False; return True, 'fake_stopped'
    class Journal:
        def __init__(self): self.active = None
        def unconfirmed_spell_ids(self): return set()
        def exists(self): return self.active is not None
        def seal(self, decision, request_id=None): self.active = request_id or 'sealed'; return True
        def mark_input_calling(self, request_id): return self.active == request_id
        def mark_input_outcome(self, request_id, outcome, reason): return self.active == request_id
        def resolve(self, request_id, status, receipt):
            if self.active != request_id: return False
            self.active = None; return True
        def defer_unconfirmed(self, request_id, reason, evidence): return False
        def clear(self): return True
    protection = Protection()
    w.protection = protection; w.maintenance_journal = Journal()
    w.priority_audit = w._session_log(tmp_path / 'handoff-audit')
    rows = {1: {'spellID': 133, 'enabled': True, 'behavior': {'trigger': 'continuous'}}}
    w.priority_config = ('MAGE', 'single', copy.deepcopy(rows), 'MAGE:base')
    w.dispatch_kind = 'priority'; w.priority_active = True
    w.priority_request_id = 'tail-handoff'; w.priority_receipt = ReceiptMatcher()
    w.priority_receipt.cast_token = 71
    w.priority_owned_cast = {'spellID': 133, 'token': 71, 'session': 3}
    stamp = time.monotonic()
    lead = w.cast_tail.lead
    def make_fields(now, end_offset):
        f = {'采集帧身份': {'session': 3, 'tick': 41, 'observed_at': now,
                             'bounds': (0, 0, 100, 100)},
            '观察帧时间': now, '环境观察原始页': {0: 0, 10: 0}, '职业': 8,
            '玩家存活': 1, '战斗': 1, '施法': 1, '目标存在': 1, '目标代次': 9,
            '施法事件观察': {'序号': 8, '身份版本': 2,
                             '事件': [{'序号': 8, '类型': 3, '技能ID': 133, '施法身份': 71}]},
            '游戏派发控制': {'quality': 'VALID', 'permission': True, 'signal': True,
                             'mode': 'manual', 'intent': True, 'gate': 1, 'revision': 1},
            '当前精确技能资格': {133: True},
            '动作目录': [{'kind': 'spell', 'id': 133, 'key': 6, 'learned': True,
                          'public_state': {'usable': True, 'power_ok': True,
                                           'in_range': True, 'cooldown_ready': True}}],
            '生命周期观察': {'质量': 'PUBLIC', '停止宏': None,
                '当前施法': {'kind': 'cast', 'spellID': 133,
                             'startMS': int((stamp - 2) * 1000),
                             'endMS': int((stamp + end_offset) * 1000), 'quality': 'PUBLIC'}}}
        _set_known_active_skills(f, f['动作目录'])
        return f
    w.cast_history.active_cast = {'spellID': 133, 'castToken': 71, 'kind': 3, 'sequence': 8}
    w.cast_history.active_cast_known = True
    selection = {'status': 'NO_CANDIDATE', 'candidate': None}
    # 读条早期（剩余远大于 lead）：只预热冻结候选，不发键
    early_fields = make_fields(stamp, 1.5)
    w.observer = SimpleNamespace(latest=('OBSERVING', 'ok', early_fields), thread=None,
        start=lambda: None, stop=lambda: None, stop_event=SimpleNamespace(is_set=lambda: False))
    assert w._prepare_cast_tail(early_fields, selection, stamp) is False
    assert w.priority_tail_handoff is not None
    assert w.priority_tail_handoff['candidate']['spellID'] == 133
    assert abs(w.priority_tail_handoff['wake_at'] - (stamp + 1.5 - lead)) < 0.01
    assert len(protection.dispatcher.sent) == 0
    # 同一读条身份、到 wakeAt：用冻结候选发键，不重算
    wake_fields = make_fields(w.priority_tail_handoff['wake_at'], 1.5)
    frozen = w.priority_tail_handoff['candidate']
    assert w._prepare_cast_tail(wake_fields, {'status': 'NO_CANDIDATE', 'candidate': None},
                                w.priority_tail_handoff['wake_at']) is True
    assert w.predispatch is not None and w.predispatch['spellID'] == 133
    assert len(protection.dispatcher.sent) == 1
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_cast_tail_handoff_invalidated_on_cast_identity_change(app, tmp_path):
    """方案E：读条身份变化（改速/打断重读）即废弃冻结候选并重算 wakeAt。"""
    import copy, time
    from qt_prototype.workbench import Workbench
    w = Workbench(tmp_path, observe=False)
    w.priority_owned_cast = {'spellID': 133, 'token': 71, 'session': 3}
    w.cast_history.active_cast = {'spellID': 133, 'castToken': 71, 'kind': 3, 'sequence': 8}
    w.cast_history.active_cast_known = True
    stamp = time.monotonic()
    def fields(end_ms):
        return {'采集帧身份': {'session': 3},
                '游戏派发控制': {'revision': 1}, '目标代次': 9,
                '生命周期观察': {'质量': 'PUBLIC', '停止宏': None,
                    '当前施法': {'kind': 'cast', 'spellID': 133,
                                 'startMS': int((stamp - 1) * 1000),
                                 'endMS': end_ms, 'quality': 'PUBLIC'}}}
    handoff = {'key': ('71', 'cast', 133, int((stamp - 1) * 1000), int((stamp + 1) * 1000), 1, 9),
               'candidate': {'spellID': 133}, 'wake_at': stamp + 1 - w.cast_tail.lead}
    w.priority_tail_handoff = dict(handoff)
    changed = fields(int((stamp + 2) * 1000))  # endMS 变化 = 读条改速/重读
    selection = {'status': 'NO_CANDIDATE', 'candidate': None}
    w._tail_candidate = lambda sel, f, n: ({'spellID': 133}, {'spellID': 133}, {'group': False, 'index': 1})
    result = w._sync_cast_tail_handoff(changed, selection, stamp)
    assert result is not None and result is not handoff
    assert abs(result['wake_at'] - (stamp + 2 - w.cast_tail.lead)) < 0.01
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_prepare_cast_tail_rejects_group_run(app, tmp_path):
    """方案C：技能组运行时不得进入尾窗预派发，步骤只由成功后推进。"""
    import time
    from qt_prototype.workbench import Workbench
    w = Workbench(tmp_path, observe=False)
    w.dispatch_kind = 'priority'; w.priority_active = True
    w.priority_config = ('MAGE', 'single', {1: {'spellID': 133}}, 'MAGE:base')
    w.priority_group_run = object()  # 技能组正在运行
    stamp = time.monotonic()
    fields = {'生命周期观察': {'质量': 'PUBLIC', '停止宏': None,
        '当前施法': {'kind': 'cast', 'spellID': 133, 'startMS': int((stamp - 1) * 1000),
                     'endMS': int((stamp + 0.3) * 1000), 'quality': 'PUBLIC'}}}
    # 门禁应在任何候选计算前直接拒绝
    assert w._prepare_cast_tail(fields, {'candidate': {'spellID': 133, 'index': 1}}, stamp) is False
    assert w.priority_tail_handoff is None
    w.workspace.saved = __import__('copy').deepcopy(w.workspace.data); w.close()


def test_promote_rejects_receipt_locked_to_origin_token(app, tmp_path):
    """方案D：预派发回执锁定到原施法 token 时拒绝接管主账本。"""
    import copy, time
    from types import SimpleNamespace
    from qt_prototype.workbench import Workbench
    from receipt_matcher import Attempt, ReceiptMatcher

    w = Workbench(tmp_path, observe=False)
    receipt = ReceiptMatcher()
    assert receipt.begin(Attempt('r1', 3, 7, 143, time.monotonic()))
    receipt.state = 'PENDING'; receipt.cast_token = 71  # == origin_token
    run = SimpleNamespace(attempted_spell_id=143, phase='LOCKED')
    w.predispatch = {'receipt': receipt, 'run': run, 'request_id': 'r1',
        'receipt_epoch': 1, 'receipt_state': ('PENDING', 'ok'), 'row_index': 2,
        'group': False, 'info': {'group': False, 'index': 2},
        'spellID': 143, 'candidate_index': 2, 'target': 9, 'generation': 1,
        'journal': SimpleNamespace(), 'decision_snapshot': None, 'serial': 1,
        'origin_guid': '71', 'origin_token': 71}
    w.priority_config = ('MAGE', 'single', {2: {'spellID': 143, 'enabled': True}}, 'MAGE:base')
    fields = {'目标代次': 9, '游戏派发控制': {'revision': 1}}
    transferred = SimpleNamespace(transfer_in=lambda journal, request_id: True)
    w.maintenance_journal = transferred
    w.priority_audit = w._session_log(tmp_path / 'promote-origin-audit')
    assert w._promote_predispatch(fields, time.monotonic()) is False
    assert w.predispatch is not None and w.predispatch.get('orphan') is True
    assert w.priority_run is not w.predispatch['run']
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()

