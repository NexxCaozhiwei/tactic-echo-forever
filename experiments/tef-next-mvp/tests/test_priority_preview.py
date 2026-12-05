import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from priority_preview import preview_priority, reset_combat_usage_on_entry
from trigger_policy import TriggerPolicyState


def fields(actions, pages=None):
    return {'观察帧时间':5.0,'战斗':1,'移动':0,
            '环境观察原始页':pages or {0:2,2:12*64+12,3:0,10:0},
            '动作目录':actions,'CDM观察':[]}


def spell(sid,key,**qualification):
    public={'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}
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


def test_priority_preview_blocks_lower_candidate_when_higher_row_is_unknown():
    rows={1:{'spellID':101,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','spellID':999,'value':False}}}}},
          2:{'spellID':102}}
    result=preview_priority(rows,fields([spell(101,1),spell(102,2)]),5.1)
    assert result['candidate'] is None, result
    assert result['status']=='UNKNOWN' and '更高优先级' in result['reason']
    assert result['rows'][0]['result'] is None
    assert result['rows'][0]['reason']


def test_priority_preview_does_not_guess_duplicate_actions_or_key_conflicts():
    rows={1:{'spellID':101},2:{'spellID':102}}
    result=preview_priority(rows,fields([spell(101,1),spell(101,2),spell(102,1)]),5.1)
    assert result['status']=='UNKNOWN' and result['candidate'] is None
    assert '重复' in result['rows'][0]['reason']
    assert '冲突' in result['rows'][1]['reason']


def test_priority_preview_requires_target_identity_for_group_and_accepts_edge_trigger():
    rows={1:{'spellID':101,'group':{'name':'G','rounds':1,'steps':{1:{'spellID':101}},
                                     'maintain':False,'adoptCurrentCast':False,'exit':'next'}},
          2:{'spellID':102,'behavior':{'trigger':'edge'}}}
    observed=fields([spell(101,1),spell(102,2)])
    observed.update({'采集帧身份':{'session':1},'施法事件观察':{'身份版本':2,'序号':1,'事件':[]}})
    result=preview_priority(rows,observed,5.1)
    assert result['status']=='UNKNOWN' and result['candidate'] is None
    assert '目标代次未知' in result['rows'][0]['reason']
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

def test_priority_preview_consumes_repeat_count_only_from_confirmed_progress():
    rows={1:{'spellID':101,'repeatCount':2},2:{'spellID':102,'repeatCount':1}}
    actions=[spell(101,1),spell(102,2)]
    first=preview_priority(rows,fields(actions),5.1)
    assert first['candidate']['index']==1
    after_one=preview_priority(rows,fields(actions),5.1,runtime_state={'priority_usage_counts':{1:1}})
    assert after_one['candidate']['index']==1
    after_two=preview_priority(rows,fields(actions),5.1,runtime_state={'priority_usage_counts':{1:2}})
    assert after_two['candidate']['index']==2
    assert after_two['rows'][0]['reason']=='本方案使用次数已完成'
    invalid=preview_priority(rows,fields(actions),5.1,runtime_state={'priority_usage_counts':{1:-1}})
    assert invalid['candidate'] is None and invalid['status']=='UNKNOWN' and invalid['rows'][0]['result'] is None

def test_priority_preview_obeys_unavailable_skip_and_waits_when_it_is_off():
    rows={1:{'spellID':101,'skipUnavailable':False},2:{'spellID':102}}
    actions=[spell(101,1,usable=False),spell(102,2)]
    blocked=preview_priority(rows,fields(actions),5.1)
    assert blocked['candidate'] is None and blocked['status']=='BLOCKED'
    assert '未启用不可用跳过' in blocked['rows'][0]['reason']
    rows[1]['skipUnavailable']=True
    skipped=preview_priority(rows,fields(actions),5.1)
    assert skipped['candidate']['index']==2
    assert '已按不可用跳过' in skipped['rows'][0]['reason']

def test_priority_preview_keeps_target_usage_unknown_without_exact_target_identity():
    rows={1:{'spellID':101,'usagePolicy':'target'},2:{'spellID':102}}
    result=preview_priority(rows,fields([spell(101,1),spell(102,2)]),5.1)
    assert result['candidate'] is None and result['status']=='UNKNOWN'
    assert '精确目标身份' in result['rows'][0]['reason']


def test_combat_usage_waits_outside_combat_then_uses_repeat_count_inside_combat():
    rows={1:{'spellID':101,'usagePolicy':'combat','repeatCount':2},2:{'spellID':102}}
    actions=[spell(101,1),spell(102,2)]
    outside=fields(actions); outside['战斗']=0
    waiting=preview_priority(rows,outside,5.1)
    assert waiting['candidate']['index']==2
    assert waiting['rows'][0]['result'] is False
    assert '等待进入战斗' in waiting['rows'][0]['reason']
    inside=fields(actions); inside['战斗']=1
    first=preview_priority(rows,inside,5.1,runtime_state={'priority_usage_counts':{1:1}})
    assert first['candidate']['index']==1
    second=preview_priority(rows,inside,5.1,runtime_state={'priority_usage_counts':{1:2}})
    assert second['candidate']['index']==2


def test_combat_usage_unknown_blocks_lower_priority_candidate():
    rows={1:{'spellID':101,'usagePolicy':'combat'},2:{'spellID':102}}
    observed=fields([spell(101,1),spell(102,2)]); observed['战斗']=255
    result=preview_priority(rows,observed,5.1)
    assert result['candidate'] is None and result['status']=='UNKNOWN'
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


def test_priority_preview_treats_public_cooldown_as_unavailable():
    rows={1:{'spellID':101,'skipUnavailable':False},2:{'spellID':102}}
    actions=[spell(101,1,cooldown_ready=False),spell(102,2)]
    result=preview_priority(rows,fields(actions),5.1)
    assert result['status']=='BLOCKED' and result['candidate'] is None
    rows[1]['skipUnavailable']=True
    result=preview_priority(rows,fields(actions),5.1)
    assert result['status']=='CANDIDATE' and result['candidate']['index']==2


def test_priority_preview_keeps_missing_cooldown_state_unknown():
    action={'kind':'spell','id':101,'key':1,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True}}
    result=preview_priority({1:{'spellID':101}},fields([action]),5.1)
    assert result['status']=='UNKNOWN' and result['candidate'] is None
