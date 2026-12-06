import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from maintenance_preview import evaluate_row, preview, aura_candidate

def row(mode,kind,value=False):
    return {'spellID':10157,'strategies':{1:{'mode':mode,'conditions':{1:{'kind':kind,'value':value}}}}}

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

def test_native_aura_candidate_is_exact_fresh_and_not_cdm():
    visual=[{'spellID':10157,'condition':'presence','value':False,'quality':'NATIVE_VISUAL','observed_at':10.0}]
    actions=[{'kind':'spell','id':10157,'key':17}]
    assert aura_candidate(10157,visual,actions,10.2)['key']==17
    assert aura_candidate(10157,visual,actions,10.6)['result'] is None
    assert aura_candidate(10157,visual,[{'kind':'macro','id':10157,'key':17}],10.2)['result'] is None
    assert aura_candidate(10157,visual,actions+[{'kind':'spell','id':10157,'key':18}],10.2)['result'] is None
    assert aura_candidate(10157,[dict(visual[0],quality='UNKNOWN')],actions,10.2)['result'] is None
    assert aura_candidate(10157,visual,[{'kind':'spell','id':10157,'key':21}],10.2)['result'] is None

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
    assert evaluate_row(row('use','cdmBuff'),cdm_state([dict(record,value=True,quality='NATIVE_VISUAL')],10.2))[0] is False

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

def test_legacy_cdm_condition_can_resolve_unlinked_exact_cooldown_id():
    from maintenance_preview import cdm_state
    record={'kind':'cdm','index':1,'flags':2,'cooldownID':400647,'spellID':None,'enabled':True,
            'value':True,'quality':'PUBLIC','observed_at':10.0}
    state=cdm_state([record],10.2,expected_total=1)
    action={'spellID':1240047,'strategies':{1:{'mode':'use','conditions':{1:{
        'kind':'cdmBuff','value':True,'spellID':400647}}}}}
    assert evaluate_row(action,state)[0] is True
