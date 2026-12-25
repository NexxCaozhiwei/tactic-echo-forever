import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from maintenance_preview import evaluate_row, preview, aura_presence_state

def row(mode,kind,value=False):
    condition={'kind':kind,'value':value}
    if kind in ('cdmBuff','cdmCooldown'): condition['spellID']=10157
    return {'spellID':10157,'strategies':{1:{'mode':mode,'conditions':{1:condition}}}}

def test_cdm_missing_is_unknown_not_absent():
    result,reason=evaluate_row(row('use','cdmBuff'),{})
    assert result is None and '未知' in reason
    assert evaluate_row(row('use','cdmBuff'),{'cdm_buff':{10157:False}})[0] is True
    assert evaluate_row(row('use','cdmBuff'),{'cdm_buff':{10157:True}})[0] is False

def test_unrelated_aura_visual_cannot_satisfy_cdm():
    assert evaluate_row(row('use','cdmBuff'),{'光环10157':False})[0] is None
    assert evaluate_row(row('use','cdmBuff'),{'光环可视观察':[{'spellID':10157,'value':False,'quality':'NATIVE_VISUAL'}]})[0] is None

def test_skip_unknown_blocks_and_disabled_does_not_preview():
    assert evaluate_row(row('skip','cdmBuff'),{})[0] is None
    assert preview({1:row('use','cdmBuff')},{},False)['status']=='DISABLED'

def test_unsupported_internal_cd_never_assumed_ready():
    r={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'internalCooldown','threshold':5}}}}}
    assert evaluate_row(r,{})[0] is None

def test_invalid_range_condition_cannot_become_unconditional():
    r={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'enemies'}}}}}
    result,reason=evaluate_row(r,{'enemy_count':1})
    assert result is None and '无效' in reason

def test_unknown_strategy_fields_never_become_eligible():
    r=row('use','combat',True); r['strategies'][1]['future']=1
    assert evaluate_row(r,{'combat':True})[0] is None

def test_native_aura_observation_keeps_readonly_quality_and_freshness():
    visual=[{'spellID':25780,'condition':'presence','unit':'player','filter':'HELPFUL','enabled':True,
             'reason_code':9,'value':False,'source':'NATIVE_VISUAL',
             'quality':'OBSERVATION_ONLY','observed_at':10.0}]
    observed=aura_presence_state(visual,10.2)[25780]
    assert observed['value'] is False and observed['source']=='NATIVE_VISUAL'
    assert observed['quality']=='OBSERVATION_ONLY'
    assert aura_presence_state(visual,10.6)[25780]['value'] is None

def test_cdm_strategy_uses_fresh_exact_unambiguous_observation():
    from maintenance_preview import cdm_state
    record={'kind':'cdm','flags':2,'cooldownID':199349,'spellID':10157,'enabled':True,'value':False,'quality':'PUBLIC','observed_at':10.0}
    state=cdm_state([record],10.2)
    assert evaluate_row(row('use','cdmBuff'),state)[0] is True
    assert evaluate_row(row('use','cdmBuff'),cdm_state([record],10.6))[0] is None
    assert evaluate_row(row('use','cdmBuff'),cdm_state([record,dict(record,cooldownID=199350)],10.2))[0] is None
    assert evaluate_row(row('use','cdmBuff'),cdm_state([dict(record,cooldownID=199350,quality='NATIVE_VISUAL')],10.2))[0] is None
    assert evaluate_row(row('use','cdmBuff'),cdm_state([dict(record,quality='NATIVE_VISUAL')],10.2))[0] is None
    assert evaluate_row(row('use','cdmBuff'),cdm_state([dict(record,quality='UNKNOWN')],10.2))[0] is None
    assert evaluate_row(row('use','cdmBuff'),cdm_state([dict(record,enabled=False)],10.2))[0] is None
    assert evaluate_row(row('use','cdmBuff'),cdm_state([dict(record,value=True,quality='NATIVE_VISUAL')],10.2))[0] is None
    native=cdm_state([dict(record,value=True,quality='NATIVE_VISUAL',reason=8)],10.2,allow_native_visual=True)
    assert evaluate_row(row('use','cdmBuff'),native)[0] is False

def test_cdm_cooldown_identity_is_independent_from_dispatched_spell():
    from maintenance_preview import cdm_state
    record={'kind':'cdm','index':1,'flags':2,'cooldownID':400647,'spellID':None,'enabled':True,
            'value':True,'quality':'PUBLIC','observed_at':10.0}
    state=cdm_state([record],10.2,expected_total=1)
    condition={'kind':'cdmBuff','value':True,'cooldownID':400647,'cdmCategory':2}
    first={'spellID':1240047,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
    second={'spellID':1239700,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
    assert evaluate_row(first,state)[0] is True
    assert evaluate_row(second,state)[0] is True

def test_tooltip_spellid_resolves_to_exact_cdm_pair_for_strategy():
    from maintenance_preview import cdm_state
    record={'kind':'cdm','index':1,'flags':2,'cooldownID':200289,'spellID':25780,'enabled':True,
            'value':False,'quality':'NATIVE_VISUAL','reason':8,'observed_at':10.0}
    state=cdm_state([record],10.2,expected_total=1,allow_native_visual=True)
    condition={'kind':'cdmBuff','value':False,'cdmSpellID':25780,'cdmCategory':2,'cooldownID':200289}
    first={'spellID':20163,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
    second={'spellID':20164,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
    assert state['cdm_identity_spell'][(2,200289)]==25780
    assert evaluate_row(first,state)[0] is True
    assert evaluate_row(second,state)[0] is True
    wrong_pair={**condition,'cooldownID':200273}
    assert evaluate_row({'spellID':20163,'strategies':{1:{'mode':'use','conditions':{1:wrong_pair}}}},state)[0] is None

def test_tooltip_spellid_only_is_resolved_only_when_unique_in_current_cdm_page():
    from maintenance_preview import cdm_state
    one={'kind':'cdm','index':1,'flags':2,'cooldownID':200289,'spellID':25780,'enabled':True,
         'value':False,'quality':'PUBLIC','observed_at':10.0}
    condition={'kind':'cdmBuff','value':False,'cdmSpellID':25780}
    action={'spellID':20163,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
    assert evaluate_row(action,cdm_state([one],10.2))[0] is True
    duplicate=dict(one,index=2,cooldownID=200300)
    result,reason=evaluate_row(action,cdm_state([one,duplicate],10.2))
    assert result is None and '多个' in reason

def test_legacy_cdm_condition_can_resolve_unlinked_exact_cooldown_id():
    from maintenance_preview import cdm_state
    record={'kind':'cdm','index':1,'flags':2,'cooldownID':400647,'spellID':None,'enabled':True,
            'value':True,'quality':'PUBLIC','observed_at':10.0}
    state=cdm_state([record],10.2,expected_total=1)
    action={'spellID':1240047,'strategies':{1:{'mode':'use','conditions':{1:{
        'kind':'cdmBuff','value':True,'spellID':400647}}}}}
    assert evaluate_row(action,state)[0] is True

def _group(mode,*conditions):
    return {'mode':mode,'conditions':{i+1:c for i,c in enumerate(conditions)}}

def test_use_strategy_groups_combine_or_while_group_conditions_stay_and():
    combat={'kind':'combat','value':True}
    r={'spellID':10157,'strategies':{
        1:_group('use',combat,{'kind':'moving','value':True}),
        2:_group('use',combat,{'kind':'cdmBuff','value':False,'spellID':10157}),
        3:_group('use',combat,{'kind':'cdmBuff','value':True,'spellID':10157}),
    }}
    # 规则1 因 moving=False 失败，规则2 失败，规则3 成功 → 组间 OR 通过。
    assert evaluate_row(r,{'combat':True,'moving':False,'cdm_buff':{10157:True}})==(True,'策略满足；仍需资格、优先级与运行门禁')
    # 没有确定 True、存在 UNKNOWN 时保持未知，不得当成满足或拒绝。
    assert evaluate_row(r,{'combat':True,'moving':False,'cdm_buff':{}})[0] is None
    # 全部确定为 False 才拒绝；无 True 而有 UNKNOWN 时保持未知。
    both={'spellID':10157,'strategies':{
        1:_group('use',combat,{'kind':'moving','value':True}),
        2:_group('use',combat,{'kind':'cdmBuff','value':False,'spellID':10157}),
    }}
    assert evaluate_row(both,{'combat':True,'moving':True,'cdm_buff':{10157:True}})[0] is True
    assert evaluate_row(both,{'combat':True,'moving':True,'cdm_buff':{}})[0] is True
    assert evaluate_row(both,{'combat':True,'moving':False,'cdm_buff':{}})[0] is None
    assert evaluate_row(both,{'combat':True,'moving':False,'cdm_buff':{10157:True}})==(False,'使用策略未满足')
    assert evaluate_row({'spellID':10157},{'combat':True})[0] is True

def test_skip_unknown_still_blocks_when_use_or_is_true_and_skip_stays_or():
    r={'spellID':10157,'strategies':{
        1:_group('use',{'kind':'combat','value':True}),
        2:_group('skip',{'kind':'cdmBuff','value':True,'spellID':10157}),
        3:_group('skip',{'kind':'moving','value':True}),
    }}
    assert evaluate_row(r,{'combat':True,'cdm_buff':{10157:False},'moving':False})[0] is True
    assert evaluate_row(r,{'combat':True,'cdm_buff':{10157:False},'moving':True})==(False,'跳过策略满足')
    assert evaluate_row(r,{'combat':True,'cdm_buff':{},'moving':False})[0] is None
