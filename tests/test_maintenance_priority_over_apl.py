import copy
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')
_ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_ROOT / 'tactic_echo_console'), str(_ROOT / 'tek_lab')]

from PySide6.QtWidgets import QApplication

from qt_prototype.workbench import Workbench
from qt_prototype.app_settings import DEFAULTS, normalize_settings


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def _fields(stamp, *, combat=1, action_25780_public=None, action_133_public=None):
    a133 = {'kind': 'spell', 'id': 133, 'key': 6, 'learned': True,
            'public_state': action_133_public if action_133_public is not None else
            {'usable': True, 'power_ok': True, 'in_range': True, 'cooldown_ready': True, 'loss_control_clear': True}}
    a25780 = {'kind': 'spell', 'id': 25780, 'key': 7, 'learned': True,
              'public_state': action_25780_public if action_25780_public is not None else
              {'usable': True, 'power_ok': True, 'in_range': True, 'cooldown_ready': True, 'loss_control_clear': True}}
    return {
        '采集帧身份': {'session': 3, 'tick': 1, 'observed_at': stamp, 'bounds': (0, 0, 100, 100)},
        '观察帧时间': stamp, '环境观察原始页': {0: 0, 10: 0},
        '职业': 4, '玩家存活': 1, '战斗': combat, '施法': 0, '目标存在': 0,
        '施法事件观察': {'序号': 7, '事件': [], '身份版本': 2},
        '游戏派发控制': {'quality': 'VALID', 'permission': True, 'signal': True,
                       'mode': 'manual', 'intent': True, 'gate': 1, 'revision': 1},
        '动作目录': [a133, a25780],
        '当前精确技能资格': {133: True, 25780: True},
        '技能属性目录': {
            133: {'source': 'C_SpellBook', 'spellID': 133, 'passive': False},
            25780: {'source': 'C_SpellBook', 'spellID': 25780, 'passive': False},
        },
    }


class _Dispatcher:
    def __init__(self):
        self.sent = []
    def recovery_pending(self):
        return False
    def dispatch(self, plan):
        self.sent.append(plan)
        return SimpleNamespace(sent=True, reason='fake_sent')


class _Protection:
    def __init__(self):
        self.started = False
        self.sent = []
        self.guard = SimpleNamespace(epoch=lambda: 1)
        self.dispatcher = self
    def recovery_pending(self):
        return False
    def dispatch(self, plan):
        self.sent.append(plan)
        return SimpleNamespace(sent=True, reason='fake_sent')
    def start(self):
        self.started = True
        return True
    def stop(self):
        self.started = False
        return True, 'fake_stopped'
    def observe_frame(self, *args, **kwargs):
        return True
    def preflight(self, binding):
        return SimpleNamespace(foreground=SimpleNamespace(hwnd=7)), 'fake_preflight'
    def recheck(self, permit):
        return True, 'fake_recheck'


class _Lease:
    def acquire(self):
        return True
    def close(self):
        pass


class _Journal:
    def __init__(self):
        self.active = None
        self.deferred = []
        self.resolved = []
    def unconfirmed_spell_ids(self):
        return {d['request_id'] for d in self.deferred}
    def exists(self):
        return self.active is not None
    def seal(self, decision, request_id=None):
        self.active = request_id or 'attempt'
        return True
    def mark_input_calling(self, request_id):
        return self.active == request_id
    def mark_input_outcome(self, request_id, outcome, reason):
        return self.active == request_id
    def resolve(self, request_id, status, receipt):
        if self.active != request_id:
            return False
        self.active = None
        self.resolved.append(status)
        return True
    def defer_unconfirmed(self, request_id, reason, evidence):
        self.deferred.append({'request_id': request_id, 'reason': reason})
        if self.active == request_id:
            self.active = None
        return True
    def clear(self):
        return True


def _setup_common(tmp_path, monkeypatch, *, kind='priority', maintenance_rows=None, saved_maintenance_enabled=True):
    import qt_prototype.workbench as module
    from maintenance_journal import PendingJournal
    maintenance_rows = maintenance_rows or {1: {'spellID': 25780, 'enabled': True}}
    w = Workbench(tmp_path, observe=False)
    protection = _Protection()
    journal = _Journal()
    w.protection = protection
    w.maintenance_journal = journal
    w.observer = SimpleNamespace(thread=None, start=lambda: None, stop=lambda: None,
                                 latest=('OBSERVING', 'ok', None))
    levels = {'maintenance': {'ROGUE': {'enabled': saved_maintenance_enabled, 'rows': maintenance_rows}}}
    if kind == 'priority':
        rows = {1: {'spellID': 133, 'enabled': True, 'behavior': {'trigger': 'continuous'}}}
        levels.update({'apl': {'custom': {'ROGUE': {'single': rows}}},
                       'selectedPlans': {'apl': 'single'}, 'enabledPlans': {'apl': {'single': True}}})
    else:
        rows = {1: {'spellID': 133, 'enabled': True}}
        levels.update({'classProfiles': {'ROGUE:base': {'single': rows}}, 'loopMode': 'normal',
                       'selectedPlans': {'manual': 'single'}, 'enabledPlans': {'manual': {'single': True}}})
    w.workspace.data = copy.deepcopy(levels)
    w.workspace.saved = copy.deepcopy(levels)
    w.current_class = 'ROGUE'; w.browse = 'ROGUE'
    w.refresh_plans()
    label = '优先级推荐' if kind == 'priority' else '列表循环'
    index = next(i for i, plan in enumerate(w.plans) if plan[0] == label)
    w.plan_tree.setCurrentIndex(w.plan_model.index(index, 0))
    assert w.selected and w.selected[0] == label
    w.workspace.saved = copy.deepcopy(w.workspace.data)
    w.maintenance_priority_check.setChecked(True)
    return w, protection, journal


def _fresh(w, fields, **kwargs):
    stamp = time.monotonic()
    new_fields = _fields(stamp, **kwargs)
    if w.observer is not None:
        w.observer.latest = ('OBSERVING', 'ok', new_fields)
    return new_fields


def _cast_events(fields, spell_id, *, sequence=8, cast_token=91):
    start = {'序号': sequence, '类型': 3, '技能ID': spell_id, '施法身份': cast_token}
    success = {'序号': sequence + 1, '类型': 8, '技能ID': spell_id, '施法身份': cast_token}
    fields['施法事件观察'] = {'序号': sequence + 1, '身份版本': 2, '事件': [start, success]}


def test_maintenance_priority_settings_default_and_normalize():
    assert DEFAULTS['maintenance_priority_over_apl'] is False
    assert normalize_settings({})['maintenance_priority_over_apl'] is False
    assert normalize_settings({'maintenance_priority_over_apl': True})['maintenance_priority_over_apl'] is True
    assert normalize_settings({'maintenance_priority_over_apl': 'true'})['maintenance_priority_over_apl'] is False


def test_global_maintenance_preempts_priority_apl_and_returns_control(app, tmp_path):
    w, protection, journal = _setup_common(tmp_path, None, kind='priority')
    stamp = time.monotonic(); fields = _fields(stamp)
    w.observer.latest = ('OBSERVING', 'ok', fields)
    w.arm_priority_once()
    assert w.priority_active and w.maintenance_layer_active
    w.tick_maintenance(fields, fields['动作目录'])
    assert w.maintenance_run.phase == 'LOCKED' and w.maintenance_input_sent
    assert w.maintenance_run.attempted_spell_id == 25780
    assert len(protection.sent) == 1
    w.tick_priority(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and not w.priority_run.attempted
    assert '增益维护优先' in w.priority_status.text()
    # 维护成功回执结清后，同帧回到APL并由APL发出下一跳
    stamp = time.monotonic(); receipt_fields = _fields(stamp)
    _cast_events(receipt_fields, 25780)
    w.observer.latest = ('OBSERVING', 'ok', receipt_fields)
    w.tick_maintenance(receipt_fields, receipt_fields['动作目录'])
    assert w.maintenance_layer_active and w.maintenance_run.phase == 'ARMED' and not w.maintenance_input_sent
    assert '750' in w.maintenance_status.text()
    w.tick_priority(receipt_fields, receipt_fields['动作目录'])
    assert len(protection.sent) == 2
    assert w.priority_run.attempted_spell_id == 133
    assert journal.active == w.priority_request_id
    w.stop_priority('测试结束')
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_global_maintenance_unknown_does_not_block_apl(app, tmp_path):
    maintenance_rows = {1: {'spellID': 25780, 'enabled': True,
        'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'auraPresence', 'value': True, 'spellID': 555}}}}}}
    w, protection, journal = _setup_common(tmp_path, None, kind='priority', maintenance_rows=maintenance_rows)
    stamp = time.monotonic(); fields = _fields(stamp)
    w.observer.latest = ('OBSERVING', 'ok', fields)
    w.arm_priority_once()
    w.tick_maintenance(fields, fields['动作目录'])
    assert w.maintenance_run.phase == 'ARMED' and not w.maintenance_layer_blocking
    assert '继续APL' in w.maintenance_status.text()
    w.tick_priority(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and w.priority_run.attempted_spell_id == 133
    w.stop_priority('测试结束')
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_global_maintenance_waits_for_inflight_apl_receipt_then_preempts(app, tmp_path):
    w, protection, journal = _setup_common(tmp_path, None, kind='priority')
    w.maintenance_priority_check.setChecked(False)
    stamp = time.monotonic(); fields = _fields(stamp)
    w.observer.latest = ('OBSERVING', 'ok', fields)
    w.arm_priority_once()
    assert w.priority_active and not w.maintenance_layer_active
    w.tick_priority(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and w.priority_run.attempted_spell_id == 133
    assert w.priority_input_sent
    # APL输入在途时开启增益优先：维护不得打断在途尝试
    w.maintenance_priority_check.setChecked(True)
    assert w.maintenance_layer_pending_start and not w.maintenance_layer_active
    w.tick_maintenance(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and not w.maintenance_run.attempted
    assert w.maintenance_layer_pending_start
    # APL精确成功回执结清后再评估：下一次机会由增益抢占
    stamp = time.monotonic(); receipt_fields = _fields(stamp)
    _cast_events(receipt_fields, 133)
    w.observer.latest = ('OBSERVING', 'ok', receipt_fields)
    w.tick_priority(receipt_fields, receipt_fields['动作目录'])
    assert w.priority_active and w.priority_run.phase == 'ARMED'
    w.priority_retry_at = time.monotonic() - 0.1
    w.tick_maintenance(receipt_fields, receipt_fields['动作目录'])
    assert w.maintenance_layer_active and not w.maintenance_layer_pending_start
    assert len(protection.sent) == 2
    assert w.maintenance_run.attempted_spell_id == 25780
    w.tick_priority(receipt_fields, receipt_fields['动作目录'])
    assert len(protection.sent) == 2
    w.stop_priority('测试结束')
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_global_maintenance_preempts_list_loop(app, tmp_path):
    w, protection, journal = _setup_common(tmp_path, None, kind='list')
    stamp = time.monotonic(); fields = _fields(stamp)
    w.observer.latest = ('OBSERVING', 'ok', fields)
    w.arm_sequence()
    assert w.priority_active and w.maintenance_layer_active
    w.tick_maintenance(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and w.maintenance_run.attempted_spell_id == 25780
    w.tick_sequence(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and not w.priority_run.attempted
    assert '增益维护优先' in w.sequence_status.text()
    stamp = time.monotonic(); receipt_fields = _fields(stamp)
    _cast_events(receipt_fields, 25780)
    w.observer.latest = ('OBSERVING', 'ok', receipt_fields)
    w.tick_maintenance(receipt_fields, receipt_fields['动作目录'])
    w.tick_sequence(receipt_fields, receipt_fields['动作目录'])
    assert len(protection.sent) == 2 and w.priority_run.attempted_spell_id == 133
    w.stop_priority('测试结束')
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_global_maintenance_item_preempts_and_defers_unknown(app, tmp_path):
    maintenance_rows = {1: {'kind': 'item', 'spellID': 50001, 'enabled': True}}
    w, protection, journal = _setup_common(tmp_path, None, kind='priority', maintenance_rows=maintenance_rows)
    stamp = time.monotonic(); fields = _fields(stamp)
    fields['动作目录'].append({'kind': 'item', 'id': 50001, 'key': 8,
        'public_state': {'usable': True, 'power_ok': True, 'in_range': True, 'cooldown_ready': True}})
    w.observer.latest = ('OBSERVING', 'ok', fields)
    w.arm_priority_once()
    w.tick_maintenance(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and w.maintenance_run.attempted_action_kind == 'item'
    assert w.maintenance_run.phase == 'LOCKED' and w.maintenance_input_sent
    first_request = w.maintenance_request_id
    # 物品无公开施法回执：下一帧独立留证，解除对APL的占用后由APL接续
    stamp = time.monotonic(); next_fields = _fields(stamp)
    next_fields['动作目录'] = fields['动作目录']
    w.observer.latest = ('OBSERVING', 'ok', next_fields)
    w.tick_maintenance(next_fields, next_fields['动作目录'])
    assert journal.deferred and journal.deferred[0]['request_id'] == first_request
    assert w.maintenance_layer_active and w.maintenance_run.phase == 'ARMED'
    assert not w.maintenance_layer_attempt
    assert w.maintenance_retry_at is not None
    w.tick_priority(next_fields, next_fields['动作目录'])
    assert len(protection.sent) == 2 and w.priority_run.attempted_spell_id == 133
    w.stop_priority('测试结束')
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()


def test_global_maintenance_auto_mode_stays_active_out_of_combat(app, tmp_path):
    w, protection, journal = _setup_common(tmp_path, None, kind='priority')
    stamp = time.monotonic(); fields = _fields(stamp, combat=0)
    w.observer.latest = ('OBSERVING', 'ok', fields)
    w.dispatch_mode = 'auto'; w.auto_last_combat = None; w.auto_paused = False
    w._drive_auto_mode(fields)
    assert w.auto_last_combat == 0
    w._drive_auto_mode(fields)
    assert w.priority_active and w.maintenance_layer_active
    w._drive_auto_mode(fields)
    assert w.priority_active and w.maintenance_layer_active
    w.tick_maintenance(fields, fields['动作目录'])
    assert len(protection.sent) == 1 and w.maintenance_run.attempted_spell_id == 25780
    w.tick_priority(fields, fields['动作目录'])
    assert len(protection.sent) == 1
    w.stop_priority('测试结束')
    w.workspace.saved = copy.deepcopy(w.workspace.data); w.close()
