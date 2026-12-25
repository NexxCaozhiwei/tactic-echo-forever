import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))

from condition_capabilities import is_mode_value_supported
from list_loop import ListLoopRun
from priority_preview import preview_priority
from strategy_preview import preview_row, public_state
from strategy_validation import clean_condition
from trigger_policy import TriggerPolicyState, selection_identity


def _action(spell_id=133):
    return {'kind': 'spell', 'id': spell_id, 'key': 1, 'learned': True,
            'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                             'cooldown_ready': True}}


def _row(condition):
    return {'spellID': 133, 'strategies': {1: {'mode': 'use', 'conditions': {1: condition}}}}


def _fields(*, enemy_page=6 * 64 + 24, generation=7):
    return {
        '观察帧时间': 10.0, '职业': 8, '战斗': 1, '移动': 0,
        '环境观察原始页': {0: 2, 2: 12 * 64 + 12, 3: enemy_page, 10: 0},
        '动作目录': [_action()],
        '技能属性目录': {133: {'spellID': 133, 'source': 'C_SpellBook', 'passive': False}},
        '采集帧身份': {'session': 1, 'tick': 1, 'observed_at': 10.0, 'bounds': (0, 0, 100, 100)},
        '施法事件观察': {'身份版本': 2, '序号': 1, '事件': []},
        '目标代次': generation,
    }


def _band(index, count):
    return {'区间': (index * 100 // count, (index + 1) * 100 // count),
            '来源': 'NATIVE_VISUAL', '质量': 'OBSERVATION_ONLY'}


def _bands_input():
    return {'自身生命': _band(6, 10), '当前资源': _band(4, 10),
            '法力': _band(1, 10), '目标生命': _band(8, 10)}


def _cast_input(**overrides):
    result = {'自身状态': '空闲', '目标状态': '施法', '目标可打断': True,
              '自身总时长': None, '自身剩余': None,
              '目标总时长': (1.5, 2.0), '目标剩余': (0.3, 0.5),
              '来源': 'NATIVE_VISUAL', '质量': 'OBSERVATION_ONLY'}
    result.update(overrides)
    return result


def test_extended_condition_validation_accepts_float_seconds_and_rejects_invalid():
    assert clean_condition({'kind': 'health', 'min': 0, 'max': 100}) == {'kind': 'health', 'min': 0, 'max': 100}
    assert clean_condition({'kind': 'targetCastDuration', 'min': 0.5, 'max': 2.5}) == {
        'kind': 'targetCastDuration', 'min': 0.5, 'max': 2.5}
    for bad in ({'kind': 'health', 'min': 0, 'max': 101},
                {'kind': 'health', 'min': 60, 'max': 50},
                {'kind': 'targetCastDuration', 'min': 0, 'max': 11},
                {'kind': 'enemies', 'min': 0, 'max': 41},
                {'kind': 'targetCastDuration', 'op': 'gt', 'threshold': 1}):
        with pytest.raises(ValueError):
            clean_condition(bad)
    assert is_mode_value_supported('trigger', 'target', 'priority')
    assert is_mode_value_supported('trigger', 'target', 'list')
    assert not is_mode_value_supported('trigger', 'target', 'maintenance')


def test_resource_band_conditions_use_conservative_interval_semantics():
    fields = _fields()
    fields['生命和资源观察'] = _bands_input()
    state = public_state(fields, 10.1, mode='priority')
    assert state['allow_native_bands'] is True
    assert state['bands']['health'] == {'low': 60, 'high': 70, 'count': 10, 'upper_exclusive': True,
                                        'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY'}
    assert public_state(fields, 10.1, mode='maintenance')['allow_native_bands'] is False

    result, reason = preview_row(_row({'kind': 'health', 'min': 60, 'max': 85}), fields, 10.1, mode='priority')
    assert result is True and '档位来源 NATIVE_VISUAL／OBSERVATION_ONLY' in reason
    result, reason = preview_row(_row({'kind': 'health', 'min': 65, 'max': 85}), fields, 10.1, mode='priority')
    assert result is None and '公开状态未知' in reason
    assert preview_row(_row({'kind': 'health', 'min': 81, 'max': 100}), fields, 10.1, mode='priority')[0] is False
    result, reason = preview_row(_row({'kind': 'health', 'min': 60, 'max': 85}), fields, 10.1, mode='public')
    assert result is None and '当前模式未接入' in reason
    result, reason = preview_row(_row({'kind': 'resource', 'min': 40, 'max': 60}), fields, 10.1, mode='list')
    assert result is True and '档位来源 NATIVE_VISUAL／OBSERVATION_ONLY' in reason
    assert preview_row(_row({'kind': 'targetHealth', 'min': 80, 'max': 100}), fields, 10.1, mode='priority')[0] is True
    # 来源或质量不合规时保持未知
    fields['生命和资源观察']['法力'] = {'区间': (20, 40), '来源': 'PUBLIC', '质量': 'PUBLIC'}
    result, reason = preview_row(_row({'kind': 'mana', 'min': 0, 'max': 100}), fields, 10.1, mode='priority')
    assert result is None and '公开状态未知：mana' in reason
    # 同一状态在优先级入口也可消费
    fields['生命和资源观察']['法力'] = _band(1, 10)
    priority = preview_priority({1: _row({'kind': 'targetHealth', 'min': 80, 'max': 100})}, fields, 10.1)
    assert priority['status'] == 'CANDIDATE' and priority['candidate']['index'] == 1


def test_target_cast_conditions_keep_native_visual_source_and_interval_semantics():
    fields = _fields()
    fields['施法观察'] = _cast_input()
    result, reason = preview_row(_row({'kind': 'targetCasting', 'value': True}), fields, 10.1, mode='priority')
    assert result is True and '施法来源 NATIVE_VISUAL／OBSERVATION_ONLY' in reason
    assert preview_row(_row({'kind': 'targetCasting', 'value': False}), fields, 10.1, mode='priority')[0] is False
    assert preview_row(_row({'kind': 'targetInterruptible', 'value': False}), fields, 10.1, mode='priority')[0] is False
    result, reason = preview_row(_row({'kind': 'targetCastDuration', 'min': 1.5, 'max': 2.0}), fields, 10.1, mode='priority')
    assert result is True and '施法来源 NATIVE_VISUAL／OBSERVATION_ONLY' in reason
    result, reason = preview_row(_row({'kind': 'targetCastDuration', 'min': 1.8, 'max': 3}), fields, 10.1, mode='priority')
    assert result is None and '公开状态未知' in reason
    assert preview_row(_row({'kind': 'targetCastRemaining', 'min': 0.2, 'max': 0.5}), fields, 10.1, mode='list')[0] is True
    fields['施法观察'] = _cast_input(目标状态='引导', 目标可打断=None, 目标剩余=(0.1, 0.2))
    assert preview_row(_row({'kind': 'targetCasting', 'value': True}), fields, 10.1, mode='priority')[0] is True
    assert preview_row(_row({'kind': 'targetInterruptible', 'value': True}), fields, 10.1, mode='priority')[0] is None
    assert preview_row(_row({'kind': 'targetCastRemaining', 'min': 0.1, 'max': 0.2}), fields, 10.1, mode='priority')[0] is True
    fields['施法观察'] = _cast_input(目标状态='未知', 目标可打断=False)
    assert preview_row(_row({'kind': 'targetCasting', 'value': False}), fields, 10.1, mode='priority')[0] is None
    result, reason = preview_row(_row({'kind': 'targetCasting', 'value': True}), fields, 10.1, mode='maintenance')
    assert result is None and '当前模式未接入' in reason


def test_enemies_interval_count_compares_bounds_conservatively():
    fields = _fields(enemy_page=1 * 64 + 3)
    state = public_state(fields, 10.1, mode='priority')
    assert state['enemy_bounds'] == {'state': 'PUBLIC_BOUNDS', 'lower': 1, 'upper': 3}
    assert state['enemy_count'] is None
    result, reason = preview_row(_row({'kind': 'enemies', 'min': 2, 'max': 4}), fields, 10.1, mode='priority')
    assert result is None and '公开状态未知' in reason
    assert preview_row(_row({'kind': 'enemies', 'min': 1, 'max': 3}), fields, 10.1, mode='priority')[0] is True
    assert preview_row(_row({'kind': 'enemies', 'min': 4}), fields, 10.1, mode='priority')[0] is False
    assert preview_row(_row({'kind': 'enemies', 'max': 0}), fields, 10.1, mode='priority')[0] is False

    exact = _fields(enemy_page=2 * 64 + 2)
    state = public_state(exact, 10.1, mode='priority')
    assert state['enemy_count'] == 2 and state['enemy_bounds']['lower'] == 2
    assert preview_row(_row({'kind': 'enemies', 'min': 2, 'max': 2}), exact, 10.1, mode='priority')[0] is True
    assert preview_row(_row({'kind': 'enemies', 'min': 3}), exact, 10.1, mode='priority')[0] is False


def test_trigger_policy_target_requires_selection_identity_and_consumes_exactly_once():
    policy = TriggerPolicyState()
    assert selection_identity(7) == 'SELECTION:7' and selection_identity(None) is None
    unknown, reason = policy.check(('row', 1), 'target', True, target=None)
    assert unknown is None and '目标选择周期未知' in reason
    assert policy.check(('row', 1), 'target', True, target='SELECTION:7')[0] is True
    assert policy.succeeded(('row', 1), 'target', target='SELECTION:7') is True
    spent, reason = policy.check(('row', 1), 'target', True, target='SELECTION:7')
    assert spent is False and '精确成功回执消耗' in reason
    assert policy.check(('row', 1), 'target', True, target='SELECTION:8')[0] is True
    assert policy.succeeded(('row', 1), 'target', target=None) is False
    assert policy.check(('row', 2), 'target', None, target='SELECTION:7')[0] is None


def test_list_loop_target_trigger_uses_public_selection_cycle():
    row = {'spellID': 133, 'behavior': {'trigger': 'target'}}
    runner = ListLoopRun()
    assert runner.arm({1: row}, 'normal')
    fields = _fields(generation=7)
    first = runner.prepare(fields, fields['动作目录'], 10.1)
    assert first['status'] == 'CANDIDATE', first
    assert first['candidate']['trigger'] == 'target'
    assert first['candidate']['trigger_target'] == 'SELECTION:7'
    assert runner.succeeded(1)
    assert runner.trigger_policy.target_consumed == {'SELECTION:7': {('row', 1)}}
    spent = runner.prepare(fields, fields['动作目录'], 10.2)
    assert spent['status'] != 'CANDIDATE'
    fields['目标代次'] = 8
    again = runner.prepare(fields, fields['动作目录'], 10.3)
    assert again['status'] == 'CANDIDATE', again
    assert again['candidate']['trigger_target'] == 'SELECTION:8'
