import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))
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
        '配置观察质量': 'VALID',
        '配置观察诊断': {'revision': 1, 'total': 1},
        '配置观察': [{
            'index': 1, 'revision': 1, 'kind': 'cdm', 'enabled': True,
            'flags': 2, 'spellID': 10157, 'cooldownID': 199349,
        }],
        '动作目录': [{'kind': 'spell', 'id': 10157, 'key': 6, 'learned': True,
                      'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                                       'cooldown_ready': True}}],
        '技能属性目录': {10157: {'spellID': 10157, 'source': 'C_SpellBook', 'passive': False}},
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
    assert '身份未知' in row['reason']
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

def test_trace_reports_first_fitting_priority_and_unknown_higher_row_blocks():
    observed=fields(); observed['采集帧身份']={'session':1,'tick':1,'observed_at':10.0}
    observed['当前精确技能资格']={10157:True}
    config={'enabled':True,'rows':{
        1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','spellID':10157,'value':True}}}}},
        2:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','spellID':10157,'value':False}}}}},
    }}
    report=trace_maintenance(config,'MAGE',observed,10.1)
    assert report['priority']=={'status':'CANDIDATE','index':2,'spellID':10157,
        'reason':'按列表优先级选中首个明确满足的条目；仍须通过输入保护门禁'}
    observed['CDM观察'][0].update(value=None,quality='UNKNOWN')
    report=trace_maintenance(config,'MAGE',observed,10.1)
    assert report['priority']['status']=='UNKNOWN' and report['priority']['index']==1
    assert '不能安全跳过' in report['priority']['reason']

def test_trace_keeps_native_aura_observation_out_of_strategy_state():
    observed=fields(); observed['采集帧身份']={'session':1,'tick':1,'observed_at':10.0}
    observed['当前精确技能资格']={10157:True}
    observed['光环观察']=[{'spellID':10157,'condition':'presence','value':False,
                         'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':10.0}]
    config={'enabled':True,'rows':{1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'auraPresence','spellID':10157,'value':False}}}}}}}
    report=trace_maintenance(config,'MAGE',observed,10.1)
    assert report['rows'][0]['strategy_result'] is None
    assert '仅供观察' in report['rows'][0]['strategy_reason']
    assert report['priority']['status']=='UNKNOWN'
    assert '不能安全跳过' in report['priority']['reason']

def test_trace_uses_same_local_cast_history_as_maintenance_preview():
    observed=fields(); observed['观察帧时间']=10.0
    config={'enabled':True,'rows':{1:{'spellID':10157,'strategies':{
        1:{'mode':'use','conditions':{1:{'kind':'internalCooldown','threshold':3}}}}}}}
    unknown=trace_maintenance(config,'MAGE',observed,10.1)
    assert unknown['rows'][0]['strategy_result'] is None
    ready=trace_maintenance(config,'MAGE',observed,10.1,
                            runtime_state={'internal_cooldown_ready':{(10157,3):True}})
    assert ready['rows'][0]['strategy_result'] is True


def test_trace_supports_item_rows_for_all_classes():
    observed=fields()
    observed['采集帧身份']={'session':1,'tick':1,'observed_at':10.0}
    observed['动作目录']=[{'kind':'item','id':50001,'key':7,
        'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]
    config={'enabled':True,'rows':{1:{'kind':'item','spellID':50001,'strategies':{
        1:{'mode':'use','conditions':{1:{'kind':'usable','value':True}}}}}}}
    report=trace_maintenance(config,'ROGUE',observed,10.1)
    assert report['rows'][0]['status']=='READY_FOR_GATES'
    assert report['rows'][0]['qualification_components']['usable'] is True
    assert report['priority']['status']=='CANDIDATE'
