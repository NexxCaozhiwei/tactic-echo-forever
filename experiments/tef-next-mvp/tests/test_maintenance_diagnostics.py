import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tek_next'))
from maintenance_diagnostics import trace_maintenance


def fields():
    return {
        '观察帧时间': 10.0,
        '战斗': 0,
        '移动': 0,
        '环境观察原始页': {0: 0},
        'CDM观察': [{
            'slot': 1, 'enabled': True, 'category': 2, 'spellID': 10157,
            'cooldownID': 199349, 'value': False, 'source': 'PUBLIC', 'quality': 'PUBLIC',
        }],
        '动作目录': [{'kind': 'spell', 'id': 10157, 'key': 6, 'learned': True}],
    }


def test_trace_separates_strategy_success_from_unavailable_input_evidence():
    config = {'enabled': True, 'rows': {1: {
        'spellID': 10157,
        'strategies': {1: {'mode': 'use', 'conditions': {1: {
            'kind': 'cdmBuff', 'spellID': 10157, 'value': False,
        }}}},
    }}}
    report = trace_maintenance(config, 'MAGE', fields(), 10.1)
    assert report['status'] == 'UNKNOWN'
    row = report['rows'][0]
    assert row['status'] == 'UNKNOWN'
    assert row['action_count'] == 1 and row['learned'] is True
    assert '资格未知' in row['reason']
    assert '帧会话' in row['reason']
    assert report['strategy_status'] == 'PREVIEW'


def test_trace_keeps_native_visual_cdm_out_of_strategy_state():
    config = {'enabled': True, 'rows': {1: {
        'spellID': 10157,
        'strategies': {1: {'mode': 'use', 'conditions': {1: {
            'kind': 'cdmBuff', 'spellID': 10157, 'value': False,
        }}}},
    }}}
    observed = fields()
    observed['CDM观察'][0].update(source='NATIVE_VISUAL', quality='OBSERVATION_ONLY', value=False)
    report = trace_maintenance(config, 'MAGE', observed, 10.1)
    assert report['rows'][0]['status'] == 'UNKNOWN'
    assert '公开状态未知' in report['rows'][0]['reason']
