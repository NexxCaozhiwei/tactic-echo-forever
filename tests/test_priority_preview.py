import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from priority_preview import (preview_priority, reset_combat_usage_on_entry,
                              reconcile_group_consumed_target, record_finished_group_previews,
                              observe_priority_edges)
from trigger_policy import TriggerPolicyState
from list_loop import ListLoopRun


def fields(actions, pages=None):
    return {'观察帧时间':5.0,'战斗':1,'移动':0,
            '环境观察原始页':pages or {0:2,2:12*64+12,3:0,10:0},
            '动作目录':actions,'CDM观察':[],
            '技能属性目录':{action['id']:{'spellID':action['id'],'source':'C_SpellBook','passive':False}
                for action in actions if isinstance(action,dict) and action.get('kind') in ('spell','macro')
                and type(action.get('id')) is int}}


def spell(sid,key,**qualification):
    # 本测试以合成逐技能 LOC 正值隔离被测策略；真实 Format 10 当前不发送此字段。
    public={'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,
            'loss_control_clear':True}
    public.update(qualification)
    return {'kind':'spell','id':sid,'key':key,'learned':True,'public_state':public}


def test_priority_preview_selects_first_explicitly_satisfied_spell():
    rows={1:{'spellID':101,'enabled':False},
          2:{'spellID':102,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}},
          3:{'spellID':103,'enabled':True}}
    result=preview_priority(rows,fields([spell(102,2),spell(103,3)]),5.1)
    assert result['status']=='CANDIDATE', result
    assert result['candidate']=={'index':2,'spellID':102,'key':2,'binding':'E'}
    assert [row['result'] for row in result['rows']]==[False,True,True]


def test_priority_preview_continues_to_lower_candidate_when_higher_row_is_unknown():
    rows={1:{'spellID':101,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','spellID':999,'value':False}}}}},
          2:{'spellID':102}}
    result=preview_priority(rows,fields([spell(101,1),spell(102,2)]),5.1)
    assert result['candidate']['index']==2, result
    assert result['status']=='CANDIDATE'
    assert result['rows'][0]['result'] is None
    assert result['rows'][0]['reason']

def test_priority_preview_reconsiders_failed_rows_from_priority_top():
    rows={1:{'spellID':101},2:{'spellID':102},3:{'spellID':103}}
    result=preview_priority(rows,fields([spell(101,1),spell(102,2),spell(103,3)]),5.1,
                            runtime_state={'priority_failed_rows':[1]})
    assert result['status']=='CANDIDATE'
    assert result['candidate']['index']==1 and result['candidate']['spellID']==101
    assert result['rows'][0]['result'] is True

def test_priority_preview_uses_cdm_observation_by_exact_identity_not_action_spell():
    condition={'kind':'cdmBuff','value':True,'cooldownID':400647,'cdmCategory':2}
    rows={1:{'spellID':1240047,'strategies':{1:{'mode':'use','conditions':{1:condition}}}},
          2:{'spellID':1239700,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}}
    observed=fields([spell(1240047,1),spell(1239700,2)])
    observed.update({'配置观察质量':'VALID','配置观察诊断':{'revision':3,'total':1},
        '配置观察':[{'kind':'cdm','index':1,'revision':3,'flags':2,'cooldownID':400647,
                      'spellID':None,'enabled':True,'value':True,'quality':'PUBLIC','observed_at':5.0}]})
    result=preview_priority(rows,observed,5.1)
    assert result['status']=='CANDIDATE',result
    assert result['candidate']['index']==1 and result['candidate']['spellID']==1240047
    assert [row['result'] for row in result['rows']]==[True,True]


def test_priority_accepts_only_explicitly_native_reason8_cdm_observation():
    from strategy_preview import public_state
    condition={'kind':'cdmBuff','value':False,'cooldownID':400647,'cdmCategory':2}
    rows={1:{'spellID':1240047,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}}
    observed=fields([spell(1240047,1)])
    observed.update({'配置观察质量':'VALID','配置观察诊断':{'revision':3,'total':1},
        '配置观察':[{'kind':'cdm','index':1,'revision':3,'flags':2,'cooldownID':400647,
                      'spellID':None,'enabled':True,'value':False,'quality':'OBSERVATION_ONLY',
                      'reason':8,'observed_at':5.0}]})

    # 普通公开状态消费者不接收观察级染色；优先级入口按能力表读取并保留 NATIVE_VISUAL 来源。
    assert public_state(observed,5.1)['cdm_identity']=={}
    native_state=public_state(observed,5.1,mode='priority')
    assert native_state['cdm_identity_quality']=={(2,400647):'NATIVE_VISUAL'}
    assert observed['配置观察'][0]['quality']=='OBSERVATION_ONLY'
    result=preview_priority(rows,observed,5.1)
    assert result['status']=='CANDIDATE',result
    assert result['rows'][0]['result'] is True
    assert 'NATIVE_VISUAL' in result['rows'][0]['reason']

    # 身份失败的 reason 6 即使像素数据里残留 False，也必须继续未知。
    observed['配置观察'][0].update(quality='UNKNOWN',reason=6)
    result=preview_priority(rows,observed,5.1)
    assert result['candidate'] is None
    assert result['rows'][0]['result'] is None
    assert '原因码 6' in result['rows'][0]['reason']


def test_single_and_full_priority_preview_share_public_exact_cdm_identity():
    from strategy_preview import preview_row
    condition={'kind':'cdmBuff','value':False,'cooldownID':199349,'cdmCategory':2}
    row={'spellID':101,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}
    observed=fields([spell(101,1)])
    observed['CDM观察']=[{'slot':1,'enabled':True,'category':2,'spellID':None,'cooldownID':199349,
                          'value':False,'source':'PUBLIC','quality':'PUBLIC'}]
    observed['配置观察质量']='VALID'; observed['配置观察诊断']={'revision':2,'total':1}
    observed['配置观察']=[{'index':1,'revision':2,'kind':'cdm','enabled':True,'flags':2,
                           'spellID':None,'cooldownID':199349,'value':False,'quality':'PUBLIC','observed_at':5.0}]
    assert preview_row(row,observed,5.1)==(True,'策略满足；仍需资格、优先级与运行门禁')
    result=preview_priority({1:row},observed,5.1)
    assert result['status']=='CANDIDATE' and result['candidate']['index']==1


def test_priority_preview_does_not_guess_duplicate_actions_or_key_conflicts():
    rows={1:{'spellID':101},2:{'spellID':102}}
    result=preview_priority(rows,fields([spell(101,1),spell(101,2),spell(102,1)]),5.1)
    assert result['status']=='UNKNOWN' and result['candidate'] is None
    assert '重复技能身份' in result['rows'][0]['action_identity_note']
    assert '冲突' in result['rows'][1]['reason']


def test_priority_preview_preserves_unknown_group_diagnostic_then_checks_lower_edge_trigger():
    rows={1:{'spellID':101,'group':{'name':'G','rounds':1,'steps':{1:{'spellID':101}},
                                     'maintain':False,'adoptCurrentCast':False,'exit':'next'}},
          2:{'spellID':102,'behavior':{'trigger':'edge'}}}
    observed=fields([spell(101,1),spell(102,2)])
    observed.update({'采集帧身份':{'session':1},'施法事件观察':{'身份版本':2,'序号':1,'事件':[]}})
    result=preview_priority(rows,observed,5.1)
    assert result['status']=='CANDIDATE' and result['candidate']['index']==2
    assert '目标代次未知' in result['rows'][0]['reason']
    assert result['rows'][0]['result'] is None
    assert result['rows'][1]['result'] is True

def test_priority_preview_selects_group_waiting_for_matching_adopted_cast():
    group={'name':'沿用首步','rounds':1,'steps':{1:{'spellID':101},2:{'spellID':102}},
           'maintain':False,'adoptCurrentCast':True,'exit':'next'}
    rows={1:{'spellID':101,'group':group,'behavior':{'trigger':'edge'},
             'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}}
    observed=fields([spell(101,1),spell(102,2)])
    observed.update({'采集帧身份':{'session':1},'施法事件观察':{'身份版本':2,'序号':5,'事件':[
        {'序号':5,'类型':4,'技能ID':101,'施法身份':51}]},'目标代次':9})
    runtime={'current_cast':{'known':True,'active':{
        'spellID':101,'castToken':51,'kind':4,'sequence':5}}}
    result=preview_priority(rows,observed,5.1,runtime_state=runtime)
    assert result['status']=='CANDIDATE' and result['candidate']['group'] is True
    assert result['candidate']['index']==1 and 'group_dispatch' in result['candidate']
    assert result['rows'][0]['result'] is True
    assert '等待公开成功或失败回执' in result['rows'][0]['reason']


def test_priority_group_preview_uses_a_clone_of_the_active_inner_step():
    import copy
    group={'name':'当前步骤预览','rounds':1,'steps':{1:{'spellID':101},2:{'spellID':102}},
           'maintain':False,'adoptCurrentCast':False,'exit':'next'}
    parent={'spellID':101,'group':group,'usagePolicy':'combat'}
    rows={1:parent}
    group_row=copy.deepcopy(parent); group_row['repeatCount']=1; group_row['usagePolicy']='always'
    runner=ListLoopRun(); assert runner.arm({1:group_row})
    observed=fields([spell(101,1),spell(102,2)])
    observed.update({'采集帧身份':{'session':1,'tick':1,'observed_at':5.0},
        '施法事件观察':{'身份版本':2,'序号':1,'事件':[]},'目标代次':9})
    first=runner.prepare(observed,observed['动作目录'],5.1)
    assert first['candidate']['spellID']==101
    assert runner.succeeded(1) and runner.group_run['step_index']==2
    before=copy.deepcopy(runner.group_run)

    report=preview_priority(rows,observed,5.1,runtime_state={
        'priority_group_run':runner,'priority_group_index':1})
    assert report['candidate']['group'] is True
    assert report['candidate']['spellID']==102
    assert report['candidate']['group_dispatch']['dispatch_index']==2
    assert runner.group_run==before
    assert runner.group_run['step_index']==2


def test_group_consumption_resets_only_on_a_new_known_target_generation():
    consumed={2}
    assert reconcile_group_consumed_target(consumed,None,None) is None
    assert consumed=={2}
    assert reconcile_group_consumed_target(consumed,9,9)==9
    assert consumed=={2}
    assert reconcile_group_consumed_target(consumed,9,10)==10
    assert consumed==set()


def test_consumed_behaviorless_group_reopens_only_after_parent_strategy_is_false():
    rows={1:{'spellID':101,'group':{'name':'组','rounds':1,'steps':{1:{'spellID':101}}},
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}}
    consumed={1}; policy=TriggerPolicyState(); actions=[spell(101,1)]
    true_fields=fields(actions); true_fields['战斗']=1
    observe_priority_edges(rows,true_fields,5.1,policy,{'group_consumed':consumed})
    assert consumed=={1}

    unknown_fields=fields(actions); unknown_fields['战斗']=2
    observe_priority_edges(rows,unknown_fields,5.2,policy,{'group_consumed':consumed})
    assert consumed=={1}

    false_fields=fields(actions); false_fields['战斗']=0
    observe_priority_edges(rows,false_fields,5.3,policy,{'group_consumed':consumed})
    assert consumed==set()

    # 原版 CleanRows 会把显式空 behavior 清洗为默认 continuous 表；
    # 因而 Admission 绕过无行为组的 consumed 清除路径。
    explicit_behavior={1:{**rows[1],'behavior':{}}}
    consumed={1}
    observe_priority_edges(explicit_behavior,false_fields,5.4,policy,{'group_consumed':consumed})
    assert consumed=={1}


def test_priority_runtime_records_explicitly_exhausted_group_without_success_quota():
    group={'name':'全部明确跳过','rounds':1,'steps':{
        1:{'spellID':101,'skipUnavailable':True},2:{'spellID':102,'skipUnavailable':True}},
        'maintain':False,'adoptCurrentCast':False,'exit':'next'}
    rows={1:{'spellID':101,'group':group,
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}}
    skipped=[spell(101,1),spell(102,2)]
    skipped[0]['learned']=False; skipped[1]['learned']=False
    observed=fields(skipped)
    observed.update({'采集帧身份':{'session':1,'tick':1,'observed_at':5.0},
        '施法事件观察':{'身份版本':2,'序号':1,'事件':[]},'目标代次':9})
    report=preview_priority(rows,observed,5.1)
    assert report['candidate'] is None
    terminal=report['rows'][0].get('group_terminal')
    assert terminal['finished'] is True and terminal['completed'] is False
    consumed=set()
    assert record_finished_group_previews(report,consumed)==(1,)
    assert consumed=={1}
    assert terminal['successful_steps']==0 and terminal['policy_consumed'] is False


def test_priority_edge_consumes_only_after_exact_success_and_rearms_on_false():
    policy=TriggerPolicyState()
    rows={1:{'spellID':101,'behavior':{'trigger':'edge'},
             'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}},
          2:{'spellID':102}}
    actions=[spell(101,1),spell(102,2)]
    live=fields(actions)
    first=preview_priority(rows,live,5.1,trigger_policy=policy,observe_triggers=True)
    assert first['candidate']['index']==1
    key=first['candidate']['trigger_key']
    assert policy.succeeded(key,'edge')
    consumed=preview_priority(rows,live,5.2,trigger_policy=policy,observe_triggers=True)
    assert consumed['candidate']['index']==2
    assert '已由精确成功回执消耗' in consumed['rows'][0]['reason']
    false_frame=fields(actions); false_frame['战斗']=0
    preview_priority(rows,false_frame,5.3,trigger_policy=policy,observe_triggers=True)
    rearmed=preview_priority(rows,live,5.4,trigger_policy=policy,observe_triggers=True)
    assert rearmed['candidate']['index']==1


def test_priority_edge_unknown_does_not_rearm_consumed_trigger():
    policy=TriggerPolicyState()
    rows={1:{'spellID':101,'behavior':{'trigger':'edge'},
             'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}}
    actions=[spell(101,1)]
    live=fields(actions)
    first=preview_priority(rows,live,5.1,trigger_policy=policy,observe_triggers=True)
    assert policy.succeeded(first['candidate']['trigger_key'],'edge')
    unknown_frame=fields(actions); unknown_frame['战斗']=2
    unknown=preview_priority(rows,unknown_frame,5.2,trigger_policy=policy,observe_triggers=True)
    assert unknown['status']=='UNKNOWN'
    still_consumed=preview_priority(rows,live,5.3,trigger_policy=policy,observe_triggers=True)
    assert still_consumed['candidate'] is None
    assert still_consumed['rows'][0]['result'] is False


def test_priority_combat_trigger_waits_outside_combat_and_is_one_per_epoch():
    policy=TriggerPolicyState()
    rows={1:{'spellID':101,'behavior':{'trigger':'combat'}}}
    actions=[spell(101,1)]
    out=fields(actions); out['战斗']=0
    waiting=preview_priority(rows,out,5.1,trigger_policy=policy,observe_triggers=True)
    assert waiting['candidate'] is None and '等待进入战斗' in waiting['rows'][0]['reason']
    live=fields(actions); live['战斗']=1
    first=preview_priority(rows,live,5.2,trigger_policy=policy,observe_triggers=True)
    assert first['candidate']['index']==1 and first['candidate']['trigger_epoch']==1
    assert policy.succeeded(first['candidate']['trigger_key'],'combat',epoch=first['candidate']['trigger_epoch'])
    spent=preview_priority(rows,live,5.3,trigger_policy=policy,observe_triggers=True)
    assert spent['candidate'] is None and spent['rows'][0]['result'] is False
    out['观察帧时间']=5.4
    preview_priority(rows,out,5.4,trigger_policy=policy,observe_triggers=True)
    live['观察帧时间']=5.5
    second=preview_priority(rows,live,5.5,trigger_policy=policy,observe_triggers=True)
    assert second['candidate']['index']==1 and second['candidate']['trigger_epoch']==2


def test_priority_target_trigger_uses_public_selection_cycle_not_entity_guid():
    rows={1:{'spellID':101,'behavior':{'trigger':'target'}}}
    observed=fields([spell(101,1)]); observed['目标代次']=11
    policy=TriggerPolicyState()
    first=preview_priority(rows,observed,5.1,trigger_policy=policy)
    assert first['status']=='CANDIDATE'
    assert first['candidate']['trigger']=='target'
    assert first['candidate']['trigger_target']=='SELECTION:11'
    key=first['candidate']['trigger_key']
    assert policy.succeeded(key,'target',target=first['candidate']['trigger_target'])
    spent=preview_priority(rows,observed,5.1,trigger_policy=policy)
    assert spent['candidate'] is None and spent['status']=='NO_CANDIDATE'
    assert '已由精确成功回执消耗' in spent['rows'][0]['reason']
    next_cycle=dict(observed); next_cycle['目标代次']=12
    again=preview_priority(rows,next_cycle,5.1,trigger_policy=policy)
    assert again['status']=='CANDIDATE' and again['candidate']['trigger_target']=='SELECTION:12'
    # 代次只标记选择周期，不能识别回到旧目标实体；不伪造成目标 GUID 身份。


def test_priority_target_trigger_stays_unknown_without_selection_generation():
    rows={1:{'spellID':101,'behavior':{'trigger':'target'}}}
    observed=fields([spell(101,1)])
    result=preview_priority(rows,observed,5.1,trigger_policy=TriggerPolicyState())
    assert result['candidate'] is None and result['status']=='UNKNOWN'
    assert result['rows'][0]['result'] is None
    assert '目标选择周期未知' in result['rows'][0]['reason']


def test_priority_observation_edges_use_explicit_priority_mode(monkeypatch):
    import priority_preview as module
    seen={}
    def state_builder(fields_value,now,**kwargs):
        seen.update(kwargs); return {'combat':True}
    monkeypatch.setattr(module,'public_state',state_builder)
    policy=TriggerPolicyState()
    module.observe_priority_edges({},fields([]),5.1,policy)
    assert seen=={'mode':'priority'}


def test_native_visual_aura_can_rearm_an_edge_trigger():
    rows={1:{'spellID':101,'behavior':{'trigger':'edge'},
        'strategies':{1:{'mode':'use','conditions':{1:{
            'kind':'auraPresence','value':True,'spellID':1459}}}}}}
    live=fields([spell(101,1)])
    live['光环观察']=[{'index':1,'enabled':True,'spellID':1459,'condition':'presence',
        'unit':'player','filter':'HELPFUL','reason_code':9,'value':True,
        'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':5.0}]
    policy=TriggerPolicyState()
    first=preview_priority(rows,live,5.1,trigger_policy=policy,observe_triggers=True)
    assert first['candidate']['index']==1
    assert policy.succeeded(('priority',1),'edge')
    absent=dict(live); absent['观察帧时间']=5.2
    absent['光环观察']=[dict(live['光环观察'][0],value=False,observed_at=5.2)]
    from priority_preview import observe_priority_edges
    observe_priority_edges(rows,absent,5.3,policy)
    returned=dict(live); returned['观察帧时间']=5.4
    returned['光环观察']=[dict(live['光环观察'][0],observed_at=5.4)]
    again=preview_priority(rows,returned,5.5,trigger_policy=policy,observe_triggers=True)
    assert again['candidate']['index']==1,again


def test_native_visual_cdm_skip_strategy_falls_through_and_use_preview_matches():
    rows={1:{'spellID':101,'strategies':{1:{'mode':'skip','conditions':{1:{
        'kind':'cdmBuff','value':False,'cdmCategory':2,'cooldownID':400647}}}}},
          2:{'spellID':102}}
    live=fields([spell(101,1),spell(102,2)])
    live.update({'配置观察质量':'VALID','配置观察诊断':{'revision':2,'total':1},
        '配置观察':[{'index':1,'revision':2,'kind':'cdm','flags':2,'cooldownID':400647,
            'spellID':None,'enabled':True,'value':False,'quality':'OBSERVATION_ONLY',
            'reason':8,'observed_at':5.0}]})
    skipped=preview_priority(rows,live,5.1)
    assert skipped['candidate']['index']==2
    assert skipped['rows'][0]['result'] is False
    assert 'NATIVE_VISUAL' in skipped['rows'][0]['reason']
    live['观察帧时间']=5.2
    live['配置观察'][0]['observed_at']=5.2
    live['配置观察'][0]['value']=True
    usable=preview_priority(rows,live,5.3)
    assert usable['candidate']['index']==1


def test_priority_skill_group_parent_and_step_conditions_accept_verified_native_aura():
    aura={'kind':'auraPresence','value':False,'spellID':1459}
    step={'spellID':101,'strategies':{1:{'mode':'use','conditions':{1:dict(aura)}}}}
    group={'name':'光环条件组','rounds':1,'maintain':False,'adoptCurrentCast':False,
           'exit':'next','steps':{1:step}}
    rows={1:{'spellID':101,'group':group,
             'strategies':{1:{'mode':'use','conditions':{1:dict(aura)}}}}}
    observed=fields([spell(101,1)])
    observed.update({'目标代次':0,'施法事件观察':{'身份版本':2,'序号':7,'事件':[]},
        '采集帧身份':{'session':4,'tick':1,'observed_at':5.0},
        '光环观察':[{'index':1,'enabled':True,'spellID':1459,'condition':'presence',
            'unit':'player','filter':'HELPFUL','reason_code':9,'value':False,
            'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':5.0}]})
    result=preview_priority(rows,observed,5.1)
    assert result['status']=='CANDIDATE',result
    assert result['candidate']['group'] is True
    assert result['candidate']['spellID']==101


def test_consumed_default_group_waits_until_its_conditions_are_false():
    rows={1:{'spellID':101,'group':{'name':'组','rounds':1,'steps':{1:{'spellID':101}}},
             'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}}
    actions=[spell(101,1)]
    live=fields(actions)
    consumed={1}
    blocked=preview_priority(rows,live,5.1,runtime_state={'group_consumed':consumed})
    assert blocked['candidate'] is None and blocked['rows'][0]['result'] is False
    assert '当前目标完成' in blocked['rows'][0]['reason']
    false=fields(actions); false['战斗']=0
    module=__import__('priority_preview')
    module.observe_priority_edges(rows,false,5.2,TriggerPolicyState(),{'group_consumed':consumed})
    assert consumed==set()


def test_combat_spell_scope_shares_one_success_quota_between_rows():
    policy=TriggerPolicyState()
    rows={1:{'spellID':101,'behavior':{'trigger':'combat','scope':'spell'}},
          2:{'spellID':101,'behavior':{'trigger':'combat','scope':'spell'}}}
    actions=[spell(101,1)]
    live=fields(actions)
    first=preview_priority(rows,live,5.1,trigger_policy=policy,observe_triggers=True)
    assert first['candidate']['index']==1
    assert first['candidate']['trigger_key']==('priority-spell',101)
    assert policy.succeeded(first['candidate']['trigger_key'],'combat',epoch=first['candidate']['trigger_epoch'])
    second=preview_priority(rows,live,5.2,trigger_policy=policy,observe_triggers=True)
    assert second['candidate'] is None and second['status']=='NO_CANDIDATE'
    assert '本战斗触发已由精确成功回执消耗' in second['rows'][1]['reason']


def test_priority_trigger_history_isolated_by_source_class_and_plan_namespace():
    policy=TriggerPolicyState()
    rows={1:{'spellID':101,'behavior':{'trigger':'edge'},
             'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}}
    observed=fields([spell(101,1)])
    mage_single=('MAGE','single','apl')
    mage_multi=('MAGE','multi','apl')
    paladin_single=('PALADIN','single','apl')
    first=preview_priority(rows,observed,5.1,trigger_policy=policy,
                          trigger_namespace=mage_single,observe_triggers=True)
    key=first['candidate']['trigger_key']
    assert key==('priority','MAGE','single','apl',1)
    assert policy.succeeded(key,'edge')
    assert preview_priority(rows,observed,5.2,trigger_policy=policy,
                            trigger_namespace=mage_single)['candidate'] is None
    assert preview_priority(rows,observed,5.3,trigger_policy=policy,
                            trigger_namespace=mage_multi)['candidate']['index']==1
    assert preview_priority(rows,observed,5.4,trigger_policy=policy,
                            trigger_namespace=paladin_single)['candidate']['index']==1


def test_spell_scope_shares_only_inside_its_source_class_and_plan():
    policy=TriggerPolicyState()
    rows={1:{'spellID':101,'behavior':{'trigger':'combat','scope':'spell'}},
          2:{'spellID':101,'behavior':{'trigger':'combat','scope':'spell'}}}
    observed=fields([spell(101,1)])
    namespace=('MAGE','single','apl')
    first=preview_priority(rows,observed,5.1,trigger_policy=policy,
                           trigger_namespace=namespace)
    key=first['candidate']['trigger_key']
    assert key==('priority-spell','MAGE','single','apl',101,'combat')
    assert policy.succeeded(key,'combat',epoch=first['candidate']['trigger_epoch'])
    assert preview_priority(rows,observed,5.2,trigger_policy=policy,
                            trigger_namespace=namespace)['candidate'] is None
    assert preview_priority(rows,observed,5.3,trigger_policy=policy,
                            trigger_namespace=('MAGE','multi','apl'))['candidate']['index']==1


def test_priority_preview_selects_a_valid_skill_group_and_exposes_first_step():
    rows={1:{'spellID':101,'group':{'name':'爆发组','rounds':1,'maintain':False,'adoptCurrentCast':False,
        'exit':'next','steps':{1:{'spellID':101},2:{'spellID':102}}}},
        2:{'spellID':103}}
    observed=fields([spell(101,1),spell(102,2),spell(103,3)])
    observed.update({'目标代次':0,'施法事件观察':{'身份版本':2,'序号':7,'事件':[]},
                     '采集帧身份':{'session':4}})
    result=preview_priority(rows,observed,5.1)
    assert result['status']=='CANDIDATE', result
    assert result['candidate']['group'] is True
    assert result['candidate']['index']==1 and result['candidate']['spellID']==101
    assert result['candidate']['group_dispatch']['dispatch_index']==1
    assert result['candidate']['group_dispatch']['event_sequence']==7

def test_priority_preview_ordinary_apl_rechecks_successful_rows_without_sequence_repeat_limit():
    rows={1:{'spellID':101,'repeatCount':1},2:{'spellID':102,'repeatCount':1}}
    actions=[spell(101,1),spell(102,2)]
    first=preview_priority(rows,fields(actions),5.1)
    assert first['candidate']['index']==1
    after_success=preview_priority(rows,fields(actions),5.1,runtime_state={'priority_usage_counts':{1:1}})
    assert after_success['candidate']['index']==1
    assert after_success['rows'][0]['result'] is True


def test_priority_apl_ignores_fixed_list_repeat_and_usage_fields():
    rows={1:{'spellID':101,'repeatCount':2,'usagePolicy':'combat'},2:{'spellID':102}}
    observed=fields([spell(101,1),spell(102,2)]); observed['战斗']=1
    after_one=preview_priority(rows,observed,5.1,runtime_state={'priority_usage_counts':{1:1}})
    assert after_one['candidate']['index']==1
    after_two=preview_priority(rows,observed,5.1,runtime_state={'priority_usage_counts':{1:2}})
    assert after_two['candidate']['index']==1
    assert after_two['rows'][0]['result'] is True
    rows[1]['usagePolicy']='target'
    target=preview_priority(rows,fields([spell(101,1),spell(102,2)]),5.1)
    assert target['candidate']['index']==1


def test_fixed_list_recheck_keeps_target_and_combat_usage_fields():
    rows={1:{'spellID':101,'repeatCount':2,'usagePolicy':'combat'},2:{'spellID':102}}
    observed=fields([spell(101,1),spell(102,2)]); observed['战斗']=1
    after_one=preview_priority(rows,observed,5.1,runtime_state={'priority_usage_counts':{1:1}},
                               selection_mode='list')
    assert after_one['candidate']['index']==1
    after_two=preview_priority(rows,observed,5.1,runtime_state={'priority_usage_counts':{1:2}},
                                selection_mode='list')
    assert after_two['candidate']['index']==2
    assert after_two['rows'][0]['reason']=='本方案使用次数已完成'

def test_priority_preview_continues_after_known_unavailability_regardless_of_sequence_skip_flag():
    rows={1:{'spellID':101,'skipUnavailable':False},2:{'spellID':102}}
    actions=[spell(101,1,usable=False),spell(102,2)]
    without_sequence_skip=preview_priority(rows,fields(actions),5.1)
    assert without_sequence_skip['candidate']['index']==2
    assert without_sequence_skip['rows'][0]['result'] is False
    assert '技能当前不可用' in without_sequence_skip['rows'][0]['reason']
    rows[1]['skipUnavailable']=True
    with_sequence_skip=preview_priority(rows,fields(actions),5.1)
    assert with_sequence_skip['candidate']['index']==2

def test_priority_preview_falls_through_when_group_step_is_waiting_on_cooldown():
    group={'name':'冷却组','rounds':1,'steps':{1:{'spellID':101,'skipUnavailable':False}},
           'maintain':False,'adoptCurrentCast':False,'exit':'next'}
    rows={1:{'spellID':101,'group':group},2:{'spellID':102}}
    actions=[spell(101,1,cooldown_ready=False),spell(102,2)]
    observed=fields(actions)
    observed.update({'采集帧身份':{'session':1,'tick':1,'observed_at':5.0},
                     '施法事件观察':{'身份版本':2,'序号':1,'事件':[]},'目标代次':1})
    result=preview_priority(rows,observed,5.1)
    assert result['status']=='CANDIDATE' and result['candidate']['index']==2
    assert result['rows'][0]['result'] is False
    assert '技能不可用且未启用跳过' in result['rows'][0]['reason']

def test_priority_preview_keeps_target_usage_unknown_without_exact_target_identity():
    rows={1:{'spellID':101,'usagePolicy':'target'},2:{'spellID':102}}
    result=preview_priority(rows,fields([spell(101,1),spell(102,2)]),5.1)
    assert result['candidate']['index']==1 and result['status']=='CANDIDATE'
    fixed=preview_priority(rows,fields([spell(101,1),spell(102,2)]),5.1,selection_mode='list')
    assert fixed['candidate']['index']==2 and fixed['status']=='CANDIDATE'
    assert fixed['rows'][0]['result'] is None
    assert '精确目标身份' in fixed['rows'][0]['reason']


def test_combat_usage_waits_outside_combat_then_uses_repeat_count_inside_combat():
    rows={1:{'spellID':101,'usagePolicy':'combat','repeatCount':2},2:{'spellID':102}}
    actions=[spell(101,1),spell(102,2)]
    outside=fields(actions); outside['战斗']=0
    waiting=preview_priority(rows,outside,5.1,selection_mode='list')
    assert waiting['candidate']['index']==2
    assert waiting['rows'][0]['result'] is False
    assert '等待进入战斗' in waiting['rows'][0]['reason']
    inside=fields(actions); inside['战斗']=1
    first=preview_priority(rows,inside,5.1,runtime_state={'priority_usage_counts':{1:1}},
                           selection_mode='list')
    assert first['candidate']['index']==1
    second=preview_priority(rows,inside,5.1,runtime_state={'priority_usage_counts':{1:2}},
                            selection_mode='list')
    assert second['candidate']['index']==2


def test_combat_usage_unknown_is_diagnosed_and_lower_priority_is_checked():
    rows={1:{'spellID':101,'usagePolicy':'combat'},2:{'spellID':102}}
    observed=fields([spell(101,1),spell(102,2)]); observed['战斗']=255
    result=preview_priority(rows,observed,5.1,selection_mode='list')
    assert result['candidate']['index']==2 and result['status']=='CANDIDATE'
    assert result['rows'][0]['result'] is None
    assert '战斗状态未知' in result['rows'][0]['reason']


def test_combat_entry_resets_only_combat_scoped_usage_counts():
    rows={1:{'spellID':101,'usagePolicy':'combat'},2:{'spellID':102,'usagePolicy':'always'}}
    before={1:3,2:4}
    assert reset_combat_usage_on_entry(rows,before,False,True)=={2:4}
    assert reset_combat_usage_on_entry(rows,before,None,True)==before
    assert reset_combat_usage_on_entry(rows,before,True,True)==before


def test_priority_preview_rejects_stale_or_malformed_observation():
    assert preview_priority({1:{'spellID':101}},fields([spell(101,1)]),5.6)['candidate'] is None
    assert preview_priority({1:{'spellID':101}},fields([spell(101,1)]),4.0)['status']=='UNKNOWN'
    assert preview_priority([],fields([]),5.1)['status']=='UNKNOWN'


def test_priority_preview_skips_known_cooldown_and_keeps_lower_priority_candidate():
    rows={1:{'spellID':101,'skipUnavailable':False},2:{'spellID':102}}
    actions=[spell(101,1,cooldown_ready=False),spell(102,2)]
    result=preview_priority(rows,fields(actions),5.1)
    assert result['status']=='CANDIDATE' and result['candidate']['index']==2
    assert result['rows'][0]['result'] is False
    assert '冷却中' in result['rows'][0]['reason']


def test_priority_preview_allows_unknown_cooldown_without_legacy_flag():
    action={'kind':'spell','id':101,'key':1,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True}}
    # 2026-12-10 策略：只有明确冷却中阻断，UNKNOWN 放行；requireReady 不控制该门禁。
    result=preview_priority({1:{'spellID':101}},fields([action]),5.1)
    assert result['status']=='CANDIDATE' and result['candidate']['index']==1
    explicit=preview_priority({1:{'spellID':101,'requireReady':True}},fields([action]),5.1)
    assert explicit['status']=='CANDIDATE' and explicit['candidate']['index']==1


def test_explicit_cooldown_strategy_requires_public_cooldown_value():
    row={'spellID':101,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'cooldown','value':False}}}}}
    active=preview_priority({1:row},fields([spell(101,1,cooldown_ready=False)]),5.1)
    assert active['status']=='NO_CANDIDATE' and active['rows'][0]['result'] is False
    missing=spell(101,1); missing.pop('public_state')
    missing['public_state']={'usable':True,'power_ok':True,'in_range':True}
    unknown=preview_priority({1:row},fields([missing]),5.1)
    assert unknown['status']=='UNKNOWN' and unknown['rows'][0]['result'] is None


def test_priority_range_unknown_without_target_passes_but_retains_raw_unknown():
    rows={1:{'spellID':101},2:{'spellID':102}}
    observed=fields([spell(101,1,in_range=None),spell(102,2)])
    observed['环境观察原始页'][0]=0
    result=preview_priority(rows,observed,5.1)
    assert result['candidate']['index']==1 and result['rows'][0]['result'] is True
    assert result['rows'][0]['range_eligibility']=='UNKNOWN'
    assert result['rows'][0]['raw_in_range'] is None
    assert '范围' not in result['rows'][0]['reason']


def test_invalid_original_apl_row_is_not_a_candidate():
    result=preview_priority({1:{'spellID':101,'invalid':'CUSTOM_CONDITION_INVALID'},
                             2:{'spellID':102}},fields([spell(101,1),spell(102,2)]),5.1)
    assert result['candidate']['index']==2
    assert result['rows'][0]['result'] is False

def test_legacy_activity_condition_uses_public_cooldown_state():
    cooling={1:{'spellID':101,'activity':'active'}}
    ready={1:{'spellID':101,'activity':'inactive'}}
    active_result=preview_priority(cooling,fields([spell(101,1,cooldown_ready=False)]),5.1)
    inactive_result=preview_priority(ready,fields([spell(101,1,cooldown_ready=True)]),5.1)
    assert active_result['status']=='NO_CANDIDATE'
    assert inactive_result['status']=='CANDIDATE' and inactive_result['candidate']['spellID']==101
    assert active_result['rows'][0]['result'] is False
    assert '冷却中' in active_result['rows'][0]['reason']
    assert inactive_result['rows'][0]['result'] is True
    assert preview_priority(cooling,fields([spell(101,1,cooldown_ready=True)]),5.1)['status']=='NO_CANDIDATE'
    assert preview_priority(ready,fields([spell(101,1,cooldown_ready=False)]),5.1)['status']=='NO_CANDIDATE'


def test_unconfirmed_history_does_not_veto_current_apl_candidate():
    rows={1:{'spellID':101},2:{'spellID':102}}
    observed=fields([spell(101,1),spell(102,2)])
    result=preview_priority(rows,observed,5.1,runtime_state={'unconfirmed_spell_ids':{101}})
    assert result['candidate']['spellID']==101
    assert result['rows'][0]['result'] is True
    assert rows[1]['spellID']==101 and 'enabled' not in rows[1]

def test_group_with_unconfirmed_history_still_checks_live_parent_and_steps():
    rows={1:{'spellID':101,'group':{'name':'组','steps':{1:{'spellID':101},2:{'spellID':102}},'rounds':1}},2:{'spellID':103}}
    observed=fields([spell(101,1),spell(102,2),spell(103,3)])
    observed.update({'目标代次':7,'采集帧身份':{'session':1,'tick':1},'施法事件观察':{'身份版本':2,'序号':1,'事件':[]}})
    result=preview_priority(rows,observed,5.1,runtime_state={'unconfirmed_spell_ids':{102}})
    assert result['candidate']['spellID']==101 and result['candidate']['group']
    assert not result['rows'][0].get('group_terminal')


def test_auto_attack_follows_apl_row_order_even_when_target_selected():
    """选中敌对存活目标且不进战斗时，6603 不再被提前到 APL 首位。"""
    rows={1:{'spellID':101},2:{'spellID':6603}}
    actions=[spell(101,1),spell(6603,2)]
    for combat in (0,1):
        observed=fields(actions)
        observed.update({'战斗':combat,'目标存在':1,'目标敌对':1,'目标存活':1,'自动攻击状态':False})
        result=preview_priority(rows,observed,5.1)
        assert result['status']=='CANDIDATE'
        assert result['candidate']['spellID']==101
        assert result['rows'][0]['result'] is True
        assert result['rows'][1]['result'] is True
    # 明确把 6603 放在首位时仍按行序推荐；已确认开启则保留避免重复切换。
    first=preview_priority({1:{'spellID':6603},2:{'spellID':101}},observed,5.1)
    assert first['candidate']['spellID']==6603
    observed['自动攻击状态']=True
    confirmed=preview_priority({1:{'spellID':6603},2:{'spellID':101}},observed,5.1)
    assert confirmed['candidate']['spellID']==101
    assert '已公开确认启动；避免重复切换' in confirmed['rows'][0]['reason']


def test_list_unknown_input_does_not_skip_or_advance_step():
    run=ListLoopRun();assert run.arm({1:{'spellID':101,'skipUnavailable':True},2:{'spellID':102}})
    observed=fields([spell(101,1),spell(102,2)])
    observed.update({'目标代次':7,'采集帧身份':{'session':1,'tick':1},'施法事件观察':{'身份版本':2,'序号':1,'事件':[]}})
    report=run.prepare(observed,observed['动作目录'],5.1,{'unconfirmed_spell_ids':{101}})
    assert report['status']=='CANDIDATE' and run.index==1
