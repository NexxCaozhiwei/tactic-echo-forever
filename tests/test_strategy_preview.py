import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))
from strategy_preview import preview_row, public_state


def base_fields(now=10.0):
    return {
        '观察帧时间': now,
        '战斗': 1,
        '移动': 0,
        '环境观察原始页': {0: 2, 2: 12 * 64 + 12, 3: 2 * 64 + 2, 4: 1 * 64 + 1, 10: 0},
        'CDM观察': [],
        '动作目录': [],
    }


def test_preview_uses_public_combat_target_count_and_control_only():
    state = public_state(base_fields(), 10.1)
    assert state['combat'] is True
    assert state['moving'] is False
    assert state['target_type'] == 'enemy'
    assert state['enemy_count'] == 2
    assert state['nearby_enemies'][5] == {'state': 'PUBLIC_BOUNDS', 'lower': 1, 'upper': 1}
    assert state['control_probe']['complete'] is True
    assert state['distance'] == 12 and 'distance_low' not in state


def test_preview_reports_strategy_condition_result_without_claiming_dispatch():
    row = {'spellID': 10157, 'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'combat', 'value': False}}}}}
    result, reason = preview_row(row, base_fields(), 10.1)
    assert result is False
    assert reason == '使用策略未满足'


def test_public_preview_consumes_public_cdm_but_keeps_native_visual_outside_its_mode():
    fields = base_fields()
    fields['CDM观察'] = [
        {'slot': 1, 'enabled': True, 'category': 2, 'spellID': 10157, 'cooldownID': 199349,
         'value': False, 'source': 'PUBLIC', 'quality': 'PUBLIC'},
        {'slot': 2, 'enabled': True, 'category': 2, 'spellID': 22783, 'cooldownID': 123456,
         'value': False, 'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY'},
    ]
    state = public_state(fields, 10.1)
    assert state['cdm_buff'][10157] is False
    assert 22783 not in state['cdm_buff']
    row = {'spellID': 22783, 'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'cdmBuff', 'value': False, 'spellID': 22783}}}}}
    result, _ = preview_row(row, fields, 10.1)
    assert result is None

def test_native_visual_aura_condition_is_separate_from_public_cdm_condition():
    from strategy_validation import clean_condition
    fields=base_fields()
    fields['光环观察']=[{'index':1,'enabled':True,'spellID':10157,'condition':'presence',
                       'unit':'player','filter':'HELPFUL','reason_code':9,'value':False,
                       'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':10.0}]
    aura={'kind':'auraPresence','value':False,'spellID':10157}
    cdm={'kind':'cdmBuff','value':False,'spellID':10157}
    assert clean_condition(aura)==aura and clean_condition(cdm)==cdm
    aura_row={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:aura}}}}
    result,reason=preview_row(aura_row,fields,10.1,mode='public')
    assert result is None and '仅供观察' in reason
    result,reason=preview_row(aura_row,fields,10.1,mode='priority')
    assert result is True and 'NATIVE_VISUAL' in reason
    both_row={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:aura,2:cdm}}}}
    assert preview_row(both_row,fields,10.1)[0] is None


def test_single_row_preview_preserves_public_exact_cdm_identity():
    fields=base_fields()
    fields['CDM观察']=[{'slot':1,'enabled':True,'category':2,'spellID':None,'cooldownID':199349,
                        'value':False,'source':'PUBLIC','quality':'PUBLIC'}]
    fields['配置观察质量']='VALID'; fields['配置观察诊断']={'revision':2,'total':1}
    fields['配置观察']=[{'index':1,'revision':2,'kind':'cdm','enabled':True,'flags':2,
                        'spellID':None,'cooldownID':199349,'value':False,'quality':'PUBLIC','observed_at':10.0}]
    row={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{
        'kind':'cdmBuff','value':False,'cooldownID':199349,'cdmCategory':2}}}}}
    state=public_state(fields,10.1)
    assert state['cdm_identity'][(2,199349)] is False
    assert preview_row(row,fields,10.1)==(True,'策略满足；仍需资格、优先级与运行门禁')


def test_preview_rejects_stale_frames():
    result, reason = preview_row({'spellID': 1}, base_fields(9.0), 10.0)
    assert result is None and '新鲜' in reason


def test_public_action_qualification_feeds_strategy_conditions():
    fields=base_fields()
    fields['动作目录']=[{'kind':'spell','id':10157,'learned':True,'public_state':{
        'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]
    state=public_state(fields,10.1)
    assert state['learned'][10157] is True
    assert state['usable'][10157] is True and state['power_ok'][10157] is True
    assert state['in_range'][10157] is True and state['cooldown_active'][10157] is False
    for kind,value in (('usable',True),('range',True),('cooldown',False),('learned',True)):
        row={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':kind,'value':value}}}}}
        assert preview_row(row,fields,10.1)==(True,'策略满足；仍需资格、优先级与运行门禁')


def test_action_qualification_duplicates_with_unknown_or_conflict_remain_unknown():
    fields=base_fields()
    fields['动作目录']=[
        {'kind':'spell','id':10157,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}},
        {'kind':'spell','id':10157,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':None,'cooldown_ready':True}},
    ]
    state=public_state(fields,10.1)
    assert state['usable'][10157] is True
    assert state['in_range'][10157] is None
    assert state['cooldown_active'][10157] is False
    row={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'range','value':True}}}}}
    result,reason=preview_row(row,fields,10.1)
    # 公开范围原值仍为 UNKNOWN；既有约束允许未知资格不否决，但不改写字段本身。
    assert result is True and '未知按约束放行' in reason
    fields['动作目录'][1]['public_state']['usable']=False
    assert public_state(fields,10.1)['usable'][10157] is None


def test_exact_distance_and_full_public_target_details_are_decoded():
    fields=base_fields()
    fields['环境观察原始页'].update({1:2*256+7*16+1*4+0,11:60,12:5*64+1*16+0*4+1,13:8*16+1*4+0})
    state=public_state(fields,10.1)
    assert state['distance']==12
    assert state['target_type']=='enemy'
    assert state['target_details']=={
        'classification':'elite','creature_type':'humanoid','is_player':True,'dead':False,
        'level':60,'reaction':5,'player_controlled':True,'pvp':False,'tap_denied':True,
        'class_id':8,'other_players_pet':True,'wild_battle_pet':False,
    }


def test_neutral_target_and_loss_of_control_use_three_valued_logic():
    from maintenance_preview import condition
    fields=base_fields()
    fields['环境观察原始页'][0]=4
    fields['环境观察原始页'][10]=0
    state=public_state(fields,10.1)
    assert state['target_type']=='neutral'
    assert condition({'kind':'targetType','target':'neutral'}, {'spellID':10157}, state)[0] is True
    row={'spellID':10157}
    assert condition({'kind':'lossOfControl','control':'any','value':False},row,state)[0] is True
    state['control_probe']={'types':{'STUN':None,'CONFUSE':False,'FEAR':False},'complete':False}
    assert condition({'kind':'lossOfControl','control':'any','value':True},row,state)[0] is None
    state['control_probe']={'types':{'STUN':True,'CONFUSE':False,'FEAR':False},'complete':False}
    assert condition({'kind':'lossOfControl','control':'any','value':True},row,state)[0] is True
