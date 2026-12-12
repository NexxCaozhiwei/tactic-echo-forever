"""TEK QT 预派发：提前量设置的离散范围与热更新。"""
import math
import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_ROOT / 'tek_next'), str(_ROOT / 'tek_lab')]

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
    assert DEFAULTS['predispatch_lead'] == 0.2
    assert normalize_lead(None) == 0.2
    assert normalize_lead(0.05) == 0.2
    assert normalize_lead(0.9) == 0.2
    assert normalize_lead(float('nan')) == 0.2
    for tenths in range(1, 6):
        expected = round(tenths / 10, 1)
        assert normalize_lead(expected) == expected
        assert normalize_settings({'predispatch_lead': expected})['predispatch_lead'] == expected
    assert normalize_settings({'predispatch_lead': 0.15})['predispatch_lead'] == 0.2
    assert normalize_settings({'predispatch_lead': 0.6})['predispatch_lead'] == 0.2
    assert TAIL_LEAD_MIN == 0.1 and TAIL_LEAD_MAX == 0.5 and TAIL_LEAD == 0.2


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
    assert controller.set_lead('0.4') == 0.2  # 字符串不是有效设置值
    assert controller.set_lead(0.45) == 0.2  # 只允许 0.1 步进的离散值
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
