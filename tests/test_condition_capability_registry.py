import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))

from condition_capabilities import (CONDITION_CAPABILITIES, creatable_kinds, kind_status,
                                    observation_source_allowed)
from list_loop import ListLoopRun
from maintenance_preview import evaluate_row
from priority_preview import preview_priority
from maintenance_diagnostics import trace_maintenance
from strategy_preview import preview_row, public_state
from strategy_validation import KINDS, clean_condition


def _action(spell_id=25780):
    return {'kind':'spell','id':spell_id,'key':1,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,
                            'loss_control_clear':True}}


def _fields(*, native=False, with_configuration=True):
    action=_action()
    observed={'slot':1,'enabled':True,'category':2,'spellID':25780,'cooldownID':200289,
              'value':False,'source':'PUBLIC' if not native else 'NATIVE_VISUAL',
              'quality':'PUBLIC' if not native else 'OBSERVATION_ONLY',
              'reason':0 if not native else 8,'observed_at':10.0}
    result={'观察帧时间':10.0,'职业':8,'战斗':1,'移动':0,
            '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},
            '动作目录':[action],'CDM观察':[observed],
            '技能属性目录':{25780:{'spellID':25780,'source':'C_SpellBook','passive':False}},
            '采集帧身份':{'session':9,'tick':1,'observed_at':10.0},
            '目标代次':1,'施法事件观察':{'身份版本':2,'序号':1,'事件':[]},
            '当前精确技能资格':{25780:True}}
    if with_configuration:
        config={'index':1,'revision':3,'kind':'cdm','enabled':True,'flags':2,
                'spellID':25780,'cooldownID':200289,'value':observed['value'],
                'quality':observed['quality'],'reason':observed['reason'],'observed_at':10.0}
        result.update({'配置观察质量':'VALID','配置观察诊断':{'revision':3,'total':1},'配置观察':[config]})
    return result


def _row(condition):
    return {'spellID':25780,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}


def test_registry_is_the_validator_and_ui_capability_source():
    assert KINDS==set(CONDITION_CAPABILITIES)
    creatable=set(creatable_kinds('priority','MAGE'))
    assert 'arcaneBlastStacks' not in creatable
    assert 'comboPoints' not in creatable
    assert 'cdmStacks' not in creatable
    assert set(CONDITION_CAPABILITIES['nearbyEnemies']['radius_options'])=={5,10,20,25,30,35}
    assert creatable_kinds('maintenance','MAGE').count('auraPresence')==0
    assert CONDITION_CAPABILITIES['comboPoints']['classes']==('ROGUE',)
    assert CONDITION_CAPABILITIES['arcaneBlastStacks']['classes']==('MAGE',)
    assert CONDITION_CAPABILITIES['auraPresence'].get('values') is None
    assert CONDITION_CAPABILITIES['enemies']['status']=='PUBLIC'
    for kind in ('health','resource','mana','targetHealth','targetCasting',
                 'targetInterruptible','targetCastDuration','targetCastRemaining'):
        assert kind in creatable_kinds('priority','MAGE')
        assert kind in creatable_kinds('list','MAGE')
        assert kind not in creatable_kinds('public','MAGE')
        assert kind not in creatable_kinds('maintenance','MAGE')
    assert observation_source_allowed('cdmBuff','NATIVE_VISUAL','priority')
    assert observation_source_allowed('cdmCooldown','NATIVE_VISUAL','list')
    assert observation_source_allowed('auraPresence','NATIVE_VISUAL','priority')
    assert not observation_source_allowed('auraPresence','NATIVE_VISUAL','maintenance')
    assert not observation_source_allowed('auraPresence','NATIVE_VISUAL','public')
    assert observation_source_allowed('cdmBuff','PUBLIC','maintenance')
    assert CONDITION_CAPABILITIES['comboPoints']['status']=='PUBLIC'
    for mode in ('public','priority','list','maintenance'):
        assert 'comboPoints' in creatable_kinds(mode,'ROGUE')
        assert 'comboPoints' not in creatable_kinds(mode,'MAGE')
    assert kind_status('comboPoints','priority',None)[0]=='CLASS_UNKNOWN'
    assert kind_status('comboPoints','priority','MAGE')[0]=='NOT_APPLICABLE'
    assert 'comboPoints' not in creatable_kinds('priority',None)


def test_unmapped_class_numeric_conditions_remain_unknown_even_if_a_caller_supplies_values():
    for condition,extra in (
        ({'kind':'arcaneBlastStacks','min':1},{'arcane_blast_stacks':3,'class_token':'MAGE'}),
        ({'kind':'cdmStacks','min':1,'spellID':25780},{'cdm_stacks':3}),
    ):
        cleaned=clean_condition(condition)
        result,reason=evaluate_row(_row(cleaned),extra)
        assert result is None
        assert '没有接入' in reason or '没有当前可用' in reason


def test_class_limited_condition_requires_public_class_identity():
    observation={'value':3,'source':'PUBLIC','quality':'PUBLIC','class_token':'ROGUE'}
    result,reason=evaluate_row(_row({'kind':'comboPoints','min':1}),
                               {'combo_point_observation':observation})
    assert result is None and '职业身份未知' in reason
    result,reason=evaluate_row(_row({'kind':'comboPoints','min':1}),
                               {'combo_point_observation':observation,'class_token':'ROGUE'})
    assert result is True and '连击点来源 PUBLIC' in reason


def test_numeric_spell_id_is_normalized_to_int():
    condition={'kind':'learned','value':True,'spellID':10157.0}
    cleaned=clean_condition(condition)
    assert type(cleaned['spellID']) is int and cleaned['spellID']==10157


def test_ranged_enemies_ignores_spell_id_before_alias_normalization():
    condition={'kind':'rangedEnemies','min':1,'max':3,'spellID':0}
    cleaned=clean_condition(condition)
    assert cleaned['kind']=='nearbyEnemies' and 'spellID' not in cleaned


def test_legacy_forty_yard_condition_is_preserved_but_never_inferred():
    condition={'kind':'nearbyEnemies','radius':40,'min':1}
    assert clean_condition(condition)==condition
    result,reason=evaluate_row(_row(condition),{'nearby_enemies':{40:{'state':'PUBLIC_BOUNDS','lower':2,'upper':2}}})
    assert result is None and '公开观察未提供 40 码半径计数' in reason


def test_cdm_strategy_requires_matching_enabled_tefn_configuration_page():
    condition={'kind':'cdmBuff','value':False,'cdmSpellID':25780,'cdmCategory':2,'cooldownID':200289}
    row=_row(condition)
    fields=_fields()
    assert preview_row(row,fields,10.1,mode='priority')[0] is True
    missing=_fields(with_configuration=False)
    result,reason=preview_row(row,missing,10.1,mode='priority')
    assert result is None and 'TEFN 观察配置分页' in reason
    disabled=_fields()
    disabled['配置观察'][0]['enabled']=False
    result,reason=preview_row(row,disabled,10.1,mode='priority')
    assert result is None and '已停用' in reason


def test_same_public_state_and_strategy_agree_across_priority_list_and_single_row_previews():
    condition={'kind':'cdmBuff','value':False,'cdmSpellID':25780,'cdmCategory':2,'cooldownID':200289}
    row=_row(condition); fields=_fields(); now=10.1
    single=preview_row(row,fields,now,mode='priority')
    priority=preview_priority({1:row},fields,now)
    assert single[0] is True
    assert priority['rows'][0]['result'] is single[0]
    maintenance=trace_maintenance({'enabled':True,'rows':{1:row}},'MAGE',fields,now)
    assert maintenance['rows'][0]['strategy_result'] is single[0]
    loop=ListLoopRun()
    assert loop.arm({1:row},'none')
    listed=loop.prepare(fields,fields['动作目录'],now)
    assert listed['status']=='CANDIDATE',listed
    assert listed['candidate']['spellID']==priority['candidate']['spellID']==25780


def test_native_visual_cdm_is_mode_scoped_and_keeps_its_quality():
    condition={'kind':'cdmBuff','value':False,'cdmSpellID':25780,'cdmCategory':2,'cooldownID':200289}
    row=_row(condition); fields=_fields(native=True)
    public=public_state(fields,10.1,mode='maintenance')
    assert public['cdm_identity']=={}
    priority=public_state(fields,10.1,mode='priority')
    assert priority['cdm_identity'][(2,200289)] is False
    assert priority['cdm_identity_quality'][(2,200289)]=='NATIVE_VISUAL'
    result,reason=preview_row(row,fields,10.1,mode='maintenance')
    assert result is None and '未知' in reason


def test_native_visual_aura_matches_priority_and_list_but_not_public_or_maintenance():
    condition={'kind':'auraPresence','value':False,'spellID':10157}
    row=_row(condition)
    fields=_fields()
    fields['光环观察']=[{'index':1,'enabled':True,'spellID':10157,'condition':'presence',
        'unit':'player','filter':'HELPFUL','reason_code':9,'value':False,
        'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':10.0}]
    public=preview_row(row,fields,10.1,mode='public')
    assert public[0] is None
    priority=preview_row(row,fields,10.1,mode='priority')
    assert priority[0] is True and 'NATIVE_VISUAL' in priority[1]
    apl=preview_priority({1:row},fields,10.1)
    assert apl['rows'][0]['result'] is True
    runner=ListLoopRun()
    assert runner.arm({1:row},'none')
    listed=runner.prepare(fields,fields['动作目录'],10.1)
    assert listed['status']=='CANDIDATE',listed
    maintenance=trace_maintenance({'enabled':True,'rows':{1:row}},'MAGE',fields,10.1)
    assert maintenance['rows'][0]['strategy_result'] is None
    assert '当前模式不消费' in maintenance['rows'][0]['strategy_reason']


def test_unconfigured_aura_identity_stays_unknown_but_exact_configured_identity_is_usable():
    row=_row({'kind':'auraPresence','value':False,'spellID':999999})
    fields=_fields()
    result,reason=preview_row(row,fields,10.1,mode='priority')
    assert result is None and '没有唯一且启用的观察槽' in reason
    fields['光环观察']=[{'index':1,'enabled':True,'spellID':999999,'condition':'presence',
        'unit':'player','filter':'HELPFUL','reason_code':9,'value':False,
        'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':10.0}]
    result,reason=preview_row(row,fields,10.1,mode='priority')
    assert result is True and 'NATIVE_VISUAL' in reason
