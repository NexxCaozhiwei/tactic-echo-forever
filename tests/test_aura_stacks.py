"""通用光环层数聚合、求值与能力表测试（NATIVE_VISUAL 保持观察标签）。"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tactic_echo_console'))
sys.path.insert(0, str(ROOT / 'tactic_echo_console' / 'qt_prototype'))
sys.path.insert(0, str(ROOT))

from maintenance_preview import aura_stack_state, evaluate_row, condition
from condition_capabilities import CONDITION_CAPABILITIES, creatable_kinds, observation_source_allowed
from strategy_validation import clean_condition
from strategy_preview import public_state
import pytest

try:
    from PySide6.QtWidgets import QApplication
    @pytest.fixture(scope='module')
    def app():
        return QApplication.instance() or QApplication([])
except ImportError:  # 无 Qt 环境时相关测试跳过而非报错
    @pytest.fixture(scope='module')
    def app():
        pytest.skip('PySide6 未安装')

SID = 400573


def threshold_obs(thresholds, values, *, sid=SID, now=10.0, filter='HARMFUL',
                  condition='threshold', source='NATIVE_VISUAL', quality='OBSERVATION_ONLY'):
    rows = []
    for threshold, value in zip(thresholds, values):
        rows.append({'spellID': sid, 'threshold': threshold, 'condition': condition,
                     'unit': 'player', 'filter': filter, 'enabled': True,
                     'reason_code': 9, 'value': value, 'source': source,
                     'quality': quality, 'observed_at': now})
    return rows


def eval_row(stack_condition, stacks_records, *, extra_state=None):
    state = {'evaluation_mode': 'priority', 'allow_native_aura': True,
             'aura_stacks': stacks_records, 'aura_presence': {}}
    if extra_state:
        state.update(extra_state)
    row = {'spellID': 99999, 'strategies': {1: {'mode': 'use', 'conditions': {1: stack_condition}}}}
    return evaluate_row(row, state)


def test_stack_state_contiguous_prefix():
    for values, expected in (([True, True, False, False], 2),
                             ([True, True, True, True], 4),
                             ([False, False, False, False], 0),
                             ([True, False, False, False], 1)):
        record = aura_stack_state(threshold_obs([1, 2, 3, 4], values), 10.2)[SID]
        assert record['value'] == expected
        assert record['source'] == 'NATIVE_VISUAL'
        assert record['quality'] == 'OBSERVATION_ONLY'


def test_stack_state_missing_low_threshold_is_unknown():
    records = aura_stack_state(threshold_obs([3], [True]), 10.2)
    assert records[SID]['value'] is None
    assert '连续' in records[SID]['reason']


def test_stack_state_disordered_is_unknown():
    records = aura_stack_state(threshold_obs([1, 2, 3, 4], [True, False, True, False]), 10.2)
    assert records[SID]['value'] is None
    assert '顺序' in records[SID]['reason']


def test_stack_state_duplicate_threshold_is_unknown():
    records = aura_stack_state(threshold_obs([1, 2, 2], [True, True, False]), 10.2)
    assert records[SID]['value'] is None
    assert '重复' in records[SID]['reason']


def test_stack_state_mixed_filter_is_unknown():
    rows = threshold_obs([1, 2], [True, True])
    rows[1]['filter'] = 'HELPFUL'
    records = aura_stack_state(rows, 10.2)
    assert records[SID]['value'] is None
    assert '过滤' in records[SID]['reason']


def test_stack_state_unknown_value_and_stale_are_unknown():
    rows = threshold_obs([1, 2], [True, None])
    assert aura_stack_state(rows, 10.2)[SID]['value'] is None
    assert aura_stack_state(threshold_obs([1, 2], [True, True]), 10.6)[SID]['value'] is None


def test_stack_state_rejects_wrong_source_quality_and_empty():
    # 来源或质量不符的记录被整体过滤，结果中不存在该 spellID（求值时为 UNKNOWN）。
    assert aura_stack_state(threshold_obs([1, 2], [True, True], source='PUBLIC'), 10.2).get(SID) is None
    assert aura_stack_state(threshold_obs([1, 2], [True, True], quality='PUBLIC'), 10.2).get(SID) is None
    assert aura_stack_state([], 10.2) == {}
    assert aura_stack_state(None, 10.2) == {}


def test_ability_parameters_unrestricted():
    cap = CONDITION_CAPABILITIES['auraPresence']
    assert 'min' in cap['parameters'] and 'max' in cap['parameters']
    assert cap['classes'] is None
    assert cap['modes'] == ('priority', 'list')
    assert observation_source_allowed('auraPresence', 'NATIVE_VISUAL', 'priority')
    assert 'auraPresence' in creatable_kinds('priority', 'WARRIOR')
    assert 'auraPresence' in creatable_kinds('priority', 'MAGE')


def test_clean_condition_stack_and_presence():
    stack = clean_condition({'kind': 'auraPresence', 'spellID': SID, 'min': 3, 'max': 3})
    assert stack == {'kind': 'auraPresence', 'min': 3, 'max': 3, 'spellID': SID}
    presence = clean_condition({'kind': 'auraPresence', 'spellID': SID, 'value': True})
    assert presence == {'kind': 'auraPresence', 'value': True, 'spellID': SID}
    try:
        clean_condition({'kind': 'auraPresence', 'spellID': SID, 'min': 4, 'max': 2})
    except ValueError:
        pass
    else:
        assert False, '倒置范围应被拒绝'


def test_eval_stack_exact_range_and_unknown():
    stacks = aura_stack_state(threshold_obs([1, 2, 3, 4], [True, True, True, False]), 10.2)
    assert eval_row({'kind': 'auraPresence', 'spellID': SID, 'min': 3, 'max': 3}, stacks)[0] is True
    assert eval_row({'kind': 'auraPresence', 'spellID': SID, 'min': 4, 'max': 4}, stacks)[0] is False
    assert eval_row({'kind': 'auraPresence', 'spellID': SID, 'min': 2, 'max': 4}, stacks)[0] is True
    unknown = aura_stack_state(threshold_obs([3], [True]), 10.2)
    assert eval_row({'kind': 'auraPresence', 'spellID': SID, 'min': 3, 'max': 3}, unknown)[0] is None


def test_eval_presence_legacy_if_no_range():
    presence = {SID: {'value': True, 'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY', 'reason': ''}}
    assert eval_row({'kind': 'auraPresence', 'spellID': SID, 'value': True}, {},
                    extra_state={'aura_presence': presence})[0] is True


def test_eval_blocked_without_native_authorization():
    stacks = aura_stack_state(threshold_obs([1, 2, 3], [True, True, True]), 10.2)
    result, reason = condition({'kind': 'auraPresence', 'spellID': SID, 'min': 3, 'max': 3}, {}, {
        'evaluation_mode': 'priority', 'allow_native_aura': False, 'aura_stacks': stacks})
    assert result is None and '授权' in reason


def test_public_state_exposes_aura_stacks():
    fields = {'观察帧时间': 10.0, '光环观察': threshold_obs([1, 2, 3], [True, True, False])}
    state = public_state(fields, 10.1, mode='priority')
    assert state['aura_stacks'][SID]['value'] == 2


def test_qt_dialog_saves_stack_and_presence_modes(app):
    from qt_prototype.condition_dialog import ConditionDialog
    dialog = ConditionDialog(None, mode='priority', class_token='MAGE')
    dialog.kind.setCurrentIndex(dialog.kind.findData('auraPresence'))
    dialog.identity.setText(str(SID))
    dialog.minimum.setText('3'); dialog.maximum.setText('4')
    dialog.accept_checked()
    assert dialog.result_condition == {'kind': 'auraPresence', 'spellID': SID, 'min': 3, 'max': 4}
    presence = ConditionDialog(None, mode='priority', class_token='MAGE')
    presence.kind.setCurrentIndex(presence.kind.findData('auraPresence'))
    presence.value.setCurrentIndex(presence.value.findData(True))
    presence.identity.setText(str(SID))
    presence.accept_checked()
    assert presence.result_condition == {'kind': 'auraPresence', 'spellID': SID, 'value': True}


def test_qt_inline_stack_existing_config(app):
    from qt_prototype.inline_condition import InlineCondition
    saved = []
    editor = InlineCondition({'kind': 'auraPresence', 'spellID': SID, 'min': 2, 'max': 4},
                             saved.append, mode='priority', class_token='MAGE')
    assert not editor.minimum.isHidden() and not editor.maximum.isHidden()
    assert editor.minimum.text() == '2' and editor.maximum.text() == '4'
    editor.minimum.setText('3'); editor.apply()
    assert saved == [{'kind': 'auraPresence', 'spellID': SID, 'min': 3, 'max': 4}]
