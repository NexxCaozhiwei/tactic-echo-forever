"""使用合成状态调用仓库中原版 Lua 策略条件；不连接输入。"""
from pathlib import Path
import itertools
import sys
import pytest
from lupa.lua51 import LuaRuntime

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from maintenance_preview import condition, evaluate_row
from strategy_validation import clean_condition, clean_strategies, clean_behavior, upgrade_legacy
from offline_lifecycle import OfflinePolicy, OfflineLifecycle
from offline_priority import select, check
from priority_preview import preview_priority
from strategy_preview import preview_row
from profile_validation import clean_profile
from custom_validation import clean_custom_rows

ROOT=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'

@pytest.fixture
def original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.table_from({'APL':lua.table(),'Safety':lua.table()})
    lua.globals().tef_test=tef
    lua.execute('function issecretvalue(value) return false end')
    load_module=lua.eval('function(src, tef) local f,e=loadstring(src); assert(f,e); f(nil,tef) end')
    load_module((ROOT/'Tactic Echo Forever/Safety.lua').read_text(encoding='utf-8'),tef)
    load_module((ROOT/'Tactic Echo Forever/APL/State.lua').read_text(encoding='utf-8'),tef)
    load_module((ROOT/'Tactic Echo Forever/APL/Conditions.lua').read_text(encoding='utf-8'),tef)
    load_module((ROOT/'Tactic Echo Forever/Research.lua').read_text(encoding='utf-8'),tef)
    load_module((ROOT/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8'),tef)
    load_module((ROOT/'Tactic Echo Forever/Profiles.lua').read_text(encoding='utf-8'),tef)
    lua.eval('function(src, tef) local f,e=loadstring(src); assert(f,e); f(nil,tef) end')((ROOT/'Tactic Echo Forever/APL/PublicConditions.lua').read_text(encoding='utf-8'),tef)
    loader=lua.eval('function(src, tef) local f,e=loadstring(src); assert(f,e); f(nil,tef); return tef.APL.Custom end')
    custom=loader((ROOT/'Tactic Echo Forever/APL/Custom.lua').read_text(encoding='utf-8'),tef)
    return lua,custom

@pytest.mark.parametrize('kind', ['combat','moving','usable','cooldown','cdmBuff','cdmCooldown'])
@pytest.mark.parametrize('value', [True,False,None])
def test_public_conditions_match_original(kind,value,original):
    lua,custom=original
    action={'usable':value,'power_ok':True,'active':value,'strategyCDM':lua.table_from({'buff:10157':lua.table_from({'value':value}),'cooldown:10157':lua.table_from({'value':value})})}
    state=lua.table_from({'combat':lua.table_from({'in_combat':value}),'moving':value,'actions':lua.table_from({'custom_1':lua.table_from(action)})})
    row=lua.table_from({'spellID':10157}); c=lua.table_from({'kind':kind,'value':True,'spellID':10157})
    actual=custom.StrategyCondition(custom,state,row,1,c)
    python_state={'combat':value,'moving':value,'usable':{10157:value},'power_ok':{10157:True},'cooldown_active':{10157:value},'cdm_buff':{10157:value},'cdm_cooldown':{10157:value}}
    assert condition({'kind':kind,'value':True,'spellID':10157},{'spellID':10157},python_state)[0] is actual

@pytest.mark.parametrize('usable,power,expected',[(True,None,None),(True,False,False),(None,False,False),(True,True,True)])
def test_usable_requires_original_power_semantics(usable,power,expected,original):
    lua,custom=original
    state=lua.table_from({'actions':lua.table_from({'custom_1':lua.table_from({'usable':usable,'power_ok':power})})})
    row=lua.table_from({'spellID':10157}); c=lua.table_from({'kind':'usable','value':True})
    actual=custom.StrategyCondition(custom,state,row,1,c)
    assert actual is expected
    assert condition({'kind':'usable','value':True},{'spellID':10157},{'usable':{10157:usable},'power_ok':{10157:power}})[0] is expected

@pytest.mark.parametrize('mode',['use','skip'])
@pytest.mark.parametrize('combat',[True,False,None])
@pytest.mark.parametrize('moving',[True,False,None])
def test_strategy_combination_matches_original(mode,combat,moving,original):
    lua,custom=original
    custom.ConditionView=lua.eval('function() return "synthetic" end')
    strategies={1:{'mode':mode,'conditions':{1:{'kind':'combat','value':True},2:{'kind':'moving','value':True}}}}
    row={'spellID':10157,'strategies':strategies}
    lrow=lua.table_from(row,recursive=True)
    state=lua.table_from({'actions':lua.table_from({}),'combat':lua.table_from({'in_combat':combat}),'moving':moving})
    original_result,_=custom.CheckStrategies(custom,state,lrow,1)
    assert evaluate_row(row,{'combat':combat,'moving':moving})[0] is original_result


@pytest.mark.parametrize('values',itertools.product((True,False,None),repeat=4))
def test_multiple_use_groups_or_and_skip_stays_original_unknown_semantics(values,original):
    """TEFN 主动偏离原版 2.5.0：使用策略组间由 AND 改为 OR。

    组内条件仍为 AND，跳过策略仍为 OR 且优先，未知资格放行约束不变。
    仍调用原版 Lua 作单向下界对照：跳过与原版一致、原版 AND 满足时 OR 必满足。
    """
    lua,custom=original
    custom.ConditionView=lua.eval('function() return "synthetic" end')
    combat,moving,usable,in_range=values
    row={'spellID':10157,'strategies':{
        1:{'mode':'use','conditions':{1:{'kind':'combat','value':True},2:{'kind':'moving','value':True}}},
        2:{'mode':'use','conditions':{1:{'kind':'usable','value':True}}},
        3:{'mode':'skip','conditions':{1:{'kind':'range','value':True}}},
    }}
    action={'usable':usable,'power_ok':True,'in_range':in_range}
    state=lua.table_from({'actions':lua.table_from({'custom_1':lua.table_from(action)}),
                          'combat':lua.table_from({'in_combat':combat}),'moving':moving})
    original_result,_=custom.CheckStrategies(custom,state,lua.table_from(row,recursive=True),1)
    python_state={'combat':combat,'moving':moving,'usable':{10157:usable},
                  'power_ok':{10157:True},'in_range':{10157:in_range}}
    actual=evaluate_row(row,python_state)[0]
    # 独立于 evaluate_row 的 OR 语义期望：组内 AND、组间 OR、跳过优先且未知不授权。
    group1=False if False in (combat,moving) else None if None in (combat,moving) else True
    group2=False if usable is False else True  # usable UNKNOWN 按约束放行
    skip=True if in_range is True else False   # range UNKNOWN 按约束放行
    expected=False if skip is True else True if True in (group1,group2) else None if None in (group1,group2) else False
    assert actual is expected
    if in_range is True: assert original_result is False
    if original_result is True: assert actual is True

@pytest.mark.parametrize('kind',['range','learned','succeeded'])
@pytest.mark.parametrize('value',[True,False,None])
def test_additional_boolean_conditions_match_original(kind,value,original):
    lua,custom=original
    state=lua.table_from({'actions':lua.table_from({'custom_1':lua.table_from({'in_range':value})}),'otherKnown':lua.table_from({10157:value}),'succeeded':lua.table_from({10157:value})})
    row=lua.table_from({'spellID':10157}); c=lua.table_from({'kind':kind,'value':True,'spellID':10157})
    actual=custom.StrategyCondition(custom,state,row,1,c)
    py={'in_range':{10157:value},'learned':{10157:value},'succeeded':{10157:value}}
    assert condition({'kind':kind,'value':True,'spellID':10157},{'spellID':10157},py)[0] is actual

@pytest.mark.parametrize('kind,value',[('enemies',0),('enemies',3),('enemies',None)])
def test_bounded_public_counts_match_original(kind,value,original):
    lua,custom=original
    state=lua.table_from({'actions':lua.table(),'enemy_count':value,'classToken':'ROGUE','comboPointProbe':lua.table_from({'value':value})})
    row=lua.table_from({'spellID':10157}); c=lua.table_from({'kind':kind,'min':1,'max':5})
    actual=custom.StrategyCondition(custom,state,row,1,c)
    assert condition({'kind':kind,'min':1,'max':5},{'spellID':10157},{'enemy_count':value,'combo_points':value,'class_token':'ROGUE'})[0] is actual

@pytest.mark.parametrize('kind,value',[('comboPoints',0),('comboPoints',3),('comboPoints',11),('comboPoints',None)])
def test_unmapped_combo_points_do_not_inherit_original_value_without_public_ap_source(kind,value,original):
    lua,custom=original
    state=lua.table_from({'actions':lua.table(),'classToken':'ROGUE',
                          'comboPointProbe':lua.table_from({'value':value})})
    legacy=custom.StrategyCondition(custom,state,lua.table_from({'spellID':10157}),1,
                                    lua.table_from({'kind':'comboPoints','min':1,'max':5}))
    result,reason=condition({'kind':'comboPoints','min':1,'max':5},{'spellID':10157},
                            {'combo_points':value,'class_token':'ROGUE'})
    assert result is None and '公开状态未知：comboPoints' in reason
    if type(value) is int and 0<=value<=10:
        assert type(legacy) is bool  # 原版有运行时 API；离线差分不注入公开观察记录，仍保持 UNKNOWN

@pytest.mark.parametrize('target',['enemy','friendly',None,False])
def test_target_type_matches_original(target,original):
    lua,custom=original
    state=lua.table_from({'actions':lua.table(),'targetType':target})
    actual=custom.StrategyCondition(custom,state,lua.table_from({'spellID':10157}),1,lua.table_from({'kind':'targetType','target':'enemy'}))
    assert condition({'kind':'targetType','target':'enemy'},{'spellID':10157},{'target_type':target})[0] is actual

@pytest.mark.parametrize('op',['lt','le','eq','ne','ge','gt'])
@pytest.mark.parametrize('distance,low,high',[(10,None,None),(None,5,15),(None,10,15),(None,0,5),(None,None,None)])
def test_distance_bounds_match_original(op,distance,low,high,original):
    lua,custom=original
    state=lua.table_from({'actions':lua.table(),'distance':distance,'distanceLow':low,'distanceHigh':high})
    c=lua.table_from({'kind':'distance','op':op,'threshold':10})
    actual=custom.StrategyCondition(custom,state,lua.table_from({'spellID':10157}),1,c)
    assert condition({'kind':'distance','op':op,'threshold':10},{'spellID':10157},{'distance':distance,'distance_low':low,'distance_high':high})[0] is actual

@pytest.mark.parametrize('value',[None,0,2,4])
def test_unmapped_arcane_stacks_do_not_inherit_original_value_without_public_ap_source(value,original):
    lua,custom=original
    engine=lua.table_from({'ArcaneBlastStacks':lua.eval('function(self) return self.value end'),'value':value})
    state=lua.table_from({'actions':lua.table(),'engine':engine})
    c=lua.table_from({'kind':'arcaneBlastStacks','min':1,'max':3})
    actual=custom.StrategyCondition(custom,state,lua.table_from({'spellID':10157}),1,c)
    result,reason=condition({'kind':'arcaneBlastStacks','min':1,'max':3},{'spellID':10157},
                            {'arcane_blast_stacks':value,'class_token':'MAGE'})
    assert result is None and '没有接入公开 AP 字段' in reason
    if value in (0,2,4):
        assert type(actual) is bool  # 原版有运行时 API；当前 Format 10 尚无公开字段映射

@pytest.mark.parametrize('mode',['use','skip'])
@pytest.mark.parametrize('ready',[True,False,None])
def test_internal_cooldown_is_global_and_matches_original(mode,ready,original):
    lua,custom=original
    custom.ConditionView=lua.eval('function() return "synthetic" end')
    row={'spellID':10157,'strategies':{1:{'mode':mode,'conditions':{1:{'kind':'internalCooldown','threshold':3}}},2:{'mode':'use','conditions':{1:{'kind':'internalCooldown','threshold':8}}}}}
    engine=lua.table_from({'value':ready,'InternalCooldownReady':lua.eval('function(self,id,threshold) assert(threshold==8); return self.value end')})
    state=lua.table_from({'actions':lua.table(),'engine':engine})
    actual,_=custom.CheckStrategies(custom,state,lua.table_from(row,recursive=True),1)
    result,_=evaluate_row(row,{'internal_cooldown_ready':{(10157,8):ready}})
    assert result is actual

@pytest.mark.parametrize('kind',['nearbyEnemies','rangedEnemies'])
@pytest.mark.parametrize('low,high',[(0,0),(1,2),(1,4),(3,4),(None,None)])
def test_enemy_bounds_match_original(kind,low,high,original):
    lua,custom=original
    record={'state':'PUBLIC_BOUNDS','lower':low,'upper':high}
    state=lua.table_from({'actions':lua.table(),'nearbyEnemies':lua.table_from({10:lua.table_from(record)})})
    c={'kind':kind,'min':2,'max':3,'radius':10}
    actual=custom.StrategyCondition(custom,state,lua.table_from({'spellID':10157}),1,lua.table_from(c))
    result,_=evaluate_row({'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:c}}}},
                          {'nearby_enemies':{10:record}})
    assert result is actual

@pytest.mark.parametrize('control',['any','stun','fear','confuse'])
@pytest.mark.parametrize('types,complete',[({},True),({},False),({'STUN':True},True),({'FEAR':True},False)])
def test_control_match_matches_original(control,types,complete,original):
    lua,custom=original
    probe={'types':types,'complete':complete}
    state=lua.table_from({'actions':lua.table(),'controlProbe':lua.table_from(probe,recursive=True)})
    c={'kind':'lossOfControl','control':control,'value':True}
    actual=custom.StrategyCondition(custom,state,lua.table_from({'spellID':10157}),1,lua.table_from(c))
    assert condition(c,{'spellID':10157},{'control_probe':probe})[0] is actual

@pytest.mark.parametrize('raw',[
    {'kind':'combat','value':True}, {'kind':'combat'}, {'kind':'combat','value':1},
    {'kind':'distance','op':'lt','threshold':20}, {'kind':'distance','min':5,'max':3},
    {'kind':'nearbyEnemies','min':1,'radius':10}, {'kind':'nearbyEnemies','min':1},
    {'kind':'rangedEnemies','min':1,'spellID':10157}, {'kind':'lossOfControl','value':True,'control':'stun'},
    {'kind':'internalCooldown','threshold':0}, {'kind':'internalCooldown','threshold':3},
    {'kind':'learned','value':False,'spellID':2147483647}, {'kind':'learned','value':False,'spellID':2147483648},
    {'kind':'cdmStacks','min':3}, {'kind':'targetType','target':'friendly'}, {'kind':'targetType','target':'neutral'}, {'kind':'targetType','target':'bogus'},
    {'kind':'combat','value':True,'future':1},
])
def test_condition_cleaning_matches_original(raw,original):
    lua,custom=original
    rows=lua.table_from({1:{'mode':'use','conditions':{1:raw}}},recursive=True)
    result=custom.CleanStrategies(rows)
    cleaned=result[0] if isinstance(result,tuple) else result
    try: py=clean_condition(raw)
    except ValueError: py=None
    assert (cleaned is None)==(py is None)
    if py is not None:
        actual=cleaned[1]['conditions'][1]
        assert {k:actual[k] for k in py}==py

@pytest.mark.parametrize('row',[
    {'spellID':10157,'moving':'yes','activity':'inactive','distanceOp':'ge','distanceValue':10,'cdmKind':'buff','cdmState':'inactive','cdmSpellID':10157,'experimentalEnemies':True,'enemyMin':0,'enemyMax':3},
    {'spellID':10157,'moving':'any','activity':'any','distanceOp':'any','cdmKind':'none','strategies':{}},
    {'spellID':10157,'moving':'no','strategies':{i:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}} for i in range(1,9)}},
])
def test_legacy_upgrade_matches_original_without_mutating_input(row,original):
    import copy
    lua,custom=original; before=copy.deepcopy(row)
    original_row=custom.UpgradeStrategies(custom,lua.table_from(row,recursive=True))
    actual=upgrade_legacy(row)
    assert row==before
    def plain(v):
        if hasattr(v,'items'): return {k:plain(x) for k,x in v.items()}
        return v
    assert plain(original_row)==actual

@pytest.mark.parametrize('strategies',[
    None, {}, {1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}},
    {1:{'mode':'skip','conditions':{1:{'kind':'rangedEnemies','min':1}}}},
    {1:{'mode':'use','conditions':{}}}, {1:{'mode':'invalid','conditions':{1:{'kind':'combat','value':True}}}},
    {1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}},'future':1}},
    {i:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}} for i in range(1,10)},
])
def test_complete_strategy_cleaning_matches_original(strategies,original):
    lua,custom=original
    original_input=lua.table_from(strategies,recursive=True) if strategies is not None else None
    result=custom.CleanStrategies(original_input)
    raw=result[0] if isinstance(result,tuple) else result
    def plain(v):
        if hasattr(v,'items'): return {k:plain(x) for k,x in v.items()}
        return v
    try: py=clean_strategies(strategies)
    except ValueError: py=None
    assert plain(raw)==py

@pytest.mark.parametrize('row',[
    {}, {'behavior':{}}, {'behavior':{'trigger':'edge','scope':'entry'}},
    {'behavior':{'trigger':'edge','scope':'spell'}}, {'behavior':{'scope':'spell'},'group':{}},
    {'behavior':{'trigger':'target','scope':'spell','preemptChannel':True}},
    {'behavior':{'preempt':True,'preemptChannel':True,'emergency':True,'after':'exit'}},
    {'behavior':{'preempt':'yes'}}, {'behavior':{'future':1}}, {'behavior':{'trigger':'invalid'}},
])
def test_behavior_cleaning_matches_original(row,original):
    lua,custom=original
    raw=custom.CleanBehavior(lua.table_from(row,recursive=True))
    raw=raw[0] if isinstance(raw,tuple) else raw
    try: py=clean_behavior(row)
    except ValueError: py=None
    assert ({k:v for k,v in raw.items()} if raw is not None else None)==py

@pytest.mark.parametrize('trigger',['edge','combat','target'])
def test_policy_trigger_consumption_matches_original(trigger,original):
    lua,custom=original; tef=lua.globals().tef_test
    tef.APL.State.Boolean=lua.eval('function() return combat_live end')
    engine=lua.eval('{generation=1,index=1,receiptSerial=0,UsageTargetIdentity=function(self) return self.target end,target="GUID:one"}')
    row=lua.table_from({'spellID':10157,'behavior':lua.table_from({'trigger':trigger,'scope':'entry'})})
    model=OfflinePolicy(); key=model.key('row','entry','manual','MAGE','single',10157,trigger)
    lua.globals().combat_live=True; custom.LifecycleContext(custom,engine); model.context(True)
    def allowed():
        r=custom.PolicyAllowed(custom,engine,row,False)
        return r[0] if isinstance(r,tuple) else r
    assert allowed() is model.allowed(key,trigger,10157,live_combat=True,target='GUID:one') is True
    custom.PolicySucceeded(custom,engine,row,None); model.succeeded(key,trigger,target='GUID:one')
    assert allowed() is model.allowed(key,trigger,10157,live_combat=True,target='GUID:one') is False
    if trigger=='combat':
        lua.globals().combat_live=None; context=custom.LifecycleContext(custom,engine); model.context(None)
        assert context.epoch==model.epoch==1
        lua.globals().combat_live=False; custom.LifecycleContext(custom,engine); model.context(False)
        lua.globals().combat_live=True; custom.LifecycleContext(custom,engine); model.context(True)
        assert allowed() is model.allowed(key,trigger,10157,live_combat=True,target='GUID:one') is True
    elif trigger=='target':
        engine.target='GUID:two'
        assert allowed() is model.allowed(key,trigger,10157,live_combat=True,target='GUID:two') is True
    else:
        tef.Runtime=lua.table_from({'e':engine,'intent':True})
        custom.CheckStrategies=lua.eval('function() return false end')
        custom.ObservePolicy(custom,engine,row,lua.table(),1); model.observe_edge(key,False)
        assert allowed() is model.allowed(key,trigger,10157,live_combat=True,target='GUID:one') is True

def test_spell_scope_shares_consumption_and_readonly_never_rearms(original):
    lua,custom=original; tef=lua.globals().tef_test
    tef.Recommendation=lua.eval('{BaseSource=function() return "manual" end}')
    engine=lua.eval('{classToken="MAGE",scene="single",generation=1,receiptSerial=0}')
    behavior=lua.table_from({'trigger':'edge','scope':'spell'})
    row1=lua.table_from({'spellID':10157,'behavior':behavior}); row2=lua.table_from({'spellID':10157,'behavior':behavior})
    model=OfflinePolicy(); key=model.key('row1','spell','manual','MAGE','single',10157,'edge')
    assert key==model.key('row2','spell','manual','MAGE','single',10157,'edge')
    custom.PolicySucceeded(custom,engine,row1,None); model.succeeded(key,'edge')
    assert custom.PolicyAllowed(custom,engine,row2,False)[0] is model.allowed(key,'edge',10157) is False
    tef.Runtime=lua.table_from({'e':engine,'intent':True}); custom.CheckStrategies=lua.eval('function() return false end')
    custom.ObservePolicy(custom,engine,row2,lua.table_from({'readOnly':True}),1); model.observe_edge(key,False,read_only=True)
    assert custom.PolicyAllowed(custom,engine,row2,False)[0] is model.allowed(key,'edge',10157) is False


def test_original_policy_record_scope_matches_class_scene_source_and_row_identity(original):
    lua,custom=original; tef=lua.globals().tef_test
    tef.Recommendation=lua.eval('{source="manual",BaseSource=function(self) return self.source end}')
    engine=lua.eval('{classToken="MAGE",scene="single",policyRecords={},policyRecordCount=0}')
    behavior=lua.table_from({'trigger':'combat','scope':'spell'})
    row1=lua.table_from({'spellID':10157,'behavior':behavior})
    row2=lua.table_from({'spellID':10157,'behavior':behavior})
    custom.PolicyRecord(custom,engine,row1,True)
    first=lua.eval('function(t) local key=next(t); return key end')(engine.policyRecords)
    assert first=='manual:MAGE:single:10157:combat'
    custom.PolicyRecord(custom,engine,row2,True)
    assert engine.policyRecordCount==1

    engine.scene='multi'
    custom.PolicyRecord(custom,engine,row2,True)
    second=lua.eval('function(t,first) local key=next(t); if key==first then key=next(t,key) end; return key end')(engine.policyRecords,first)
    assert second=='manual:MAGE:multi:10157:combat'
    engine.scene='single'; engine.classToken='PALADIN'
    custom.PolicyRecord(custom,engine,row2,True)
    assert engine.policyRecords['manual:PALADIN:single:10157:combat'] is not None
    tef.Recommendation.source='apl'
    engine.classToken='MAGE'
    custom.PolicyRecord(custom,engine,row2,True)
    assert engine.policyRecords['apl:MAGE:single:10157:combat'] is not None

    # 条目范围按稳定源行身份区分；相同行号不参与原版 key。
    engine.policyRecords=lua.table(); engine.policyRecordCount=0
    custom.PolicyIdentities[row1]=lua.table_from({'source':'row-a'})
    custom.PolicyIdentities[row2]=lua.table_from({'source':'row-b'})
    row1.behavior=lua.table_from({'trigger':'edge','scope':'entry'})
    row2.behavior=row1.behavior
    custom.PolicyRecord(custom,engine,row1,True); custom.PolicyRecord(custom,engine,row2,True)
    assert engine.policyRecordCount==2

def test_policy_capacity_and_unknown_target_match_original(original):
    lua,custom=original
    engine=lua.eval('{policyRecordCount=256,UsageTargetIdentity=function(self) return self.target end}')
    row=lua.table_from({'spellID':10157,'behavior':lua.table_from({'trigger':'target','scope':'entry'})})
    model=OfflinePolicy(); key=('entry','row')
    for i in range(256): model.records[('entry',str(i))]={}
    result=custom.PolicyAllowed(custom,engine,row,False)
    assert result[0] is model.allowed(key,'target',10157,target='GUID:new') is None
    engine.policyRecordCount=0; model.records.clear()
    result=custom.PolicyAllowed(custom,engine,row,False)
    assert result[0] is model.allowed(key,'target',10157,target=None) is None

@pytest.mark.parametrize('first_known,second_known,combat',[(None,True,True),(False,True,True),(True,True,True),(True,False,None),(False,False,True)])
def test_priority_candidate_selection_matches_original(first_known,second_known,combat,original):
    lua,custom=original
    rows={1:{'spellID':10157,'enabled':True,'moving':'any','activity':'any','distanceOp':'any','cdmKind':'none','strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}},2:{'spellID':10220,'enabled':True,'moving':'any','activity':'any','distanceOp':'any','cdmKind':'none','strategies':{}}}
    def action(sid,known): return {'spellID':sid,'known':known,'usable':True,'power_ok':True,'in_range':True,'loss_control_clear':True}
    actions={1:action(10157,first_known),2:action(10220,second_known)}
    state=lua.table_from({'maintenanceRows':lua.table_from(rows,recursive=True),'actions':lua.table_from({'custom_1':lua.table_from(actions[1]),'custom_2':lua.table_from(actions[2])}),'combat':lua.table_from({'in_combat':combat})})
    candidate,_,trace=custom.Evaluate(custom,state,lua.table_from({'custom':lua.table()}),'MAGE')
    actual,results=select(rows,actions,{'combat':combat})
    assert (candidate['spellID'] if candidate else None)==(actual['spellID'] if actual else None)
    assert [trace[i]['result'] for i in (1,2)]==['TRUE' if v is True else 'FALSE' if v is False else 'UNKNOWN' for _,v in results]


@pytest.mark.parametrize('enabled',[None,True,False,'invalid'])
def test_default_enabled_and_invalid_enabled_match_original_clean_rows(enabled,original):
    lua,custom=original
    raw={'spellID':10157}
    if enabled is not None: raw['enabled']=enabled
    cleaned=custom.CleanRows(lua.table_from({1:raw},recursive=True))[1]
    action={'spellID':10157,'known':True,'usable':True,'power_ok':True,
            'in_range':True,'loss_control_clear':True}
    state=lua.table_from({'actions':lua.table_from({'custom_1':lua.table_from(action)})})
    original_result=custom.Check(custom,state,cleaned,1)[0]
    assert check(raw,action,{}) is original_result


@pytest.mark.parametrize('values',itertools.product((True,False,None),repeat=6))
def test_strategy_and_default_qualification_three_state_precedence_matches_original(values,original):
    lua,custom=original
    strategy_combat,known,usable,power_ok,in_range,loss_control_clear=values
    raw={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'combat','value':True}}}}}
    cleaned=custom.CleanRows(lua.table_from({1:raw},recursive=True))[1]
    action={'spellID':10157,'known':known,'usable':usable,'power_ok':power_ok,
            'in_range':in_range,'loss_control_clear':loss_control_clear}
    state=lua.table_from({'actions':lua.table_from({'custom_1':lua.table_from(action)}),
                          'combat':lua.table_from({'in_combat':strategy_combat})})
    original_result=custom.Check(custom,state,cleaned,1)[0]
    actual=check(raw,action,{'combat':strategy_combat})
    if (original_result is None and actual is True and strategy_combat is True
            and known is True and loss_control_clear is not False
            and (usable is None or power_ok is None or in_range is None or loss_control_clear is None)):
        # TEFN三项未知资格及未接入逐技能失控不否决；原版Lua仍记录UNKNOWN。
        assert actual is True
    else:
        assert actual is original_result


def test_single_strategy_preview_matches_original_condition_while_full_apl_checks_qualification(original):
    lua,custom=original
    raw={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'combat','value':True}}}}}
    cleaned=custom.CleanRows(lua.table_from({1:raw},recursive=True))[1]
    action={'spellID':10157,'known':False,'usable':True,'power_ok':True,
            'in_range':True,'loss_control_clear':True}
    lua_state=lua.table_from({'maintenanceRows':lua.table_from({1:cleaned}),
        'actions':lua.table_from({'custom_1':lua.table_from(action)}),
        'combat':lua.table_from({'in_combat':True}),'moving':False,'readOnly':True})
    original_strategy=custom.CheckStrategies(custom,lua_state,cleaned,1)[0]
    original_candidate=custom.Evaluate(custom,lua_state,lua.table_from({'custom':lua.table()}),'MAGE')[0]

    observed={'观察帧时间':5.0,'战斗':1,'移动':0,
        '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},'CDM观察':[],
        '技能属性目录':{10157:{'spellID':10157,'source':'C_SpellBook','passive':False}},
        '动作目录':[{'kind':'spell','id':10157,'key':1,'learned':False,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,
                            'loss_control_clear':True}}]}
    single_result,_=preview_row(raw,observed,5.1,mode='priority')
    full_result=preview_priority({1:raw},observed,5.1)
    assert single_result is original_strategy is True
    assert original_candidate is None
    assert full_result['candidate'] is None and full_result['rows'][0]['result'] is False


@pytest.mark.parametrize('combat,wire',[ (True,1),(False,0),(None,255) ])
def test_full_priority_preview_selects_first_true_after_false_or_unknown_like_original(combat,wire,original):
    lua,custom=original
    raw_rows={1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
                    1:{'kind':'combat','value':True}}}}},
              2:{'spellID':10220}}
    cleaned=custom.CleanRows(lua.table_from(raw_rows,recursive=True))
    actions={1:{'spellID':10157,'known':True,'usable':True,'power_ok':True,
                'in_range':True,'loss_control_clear':True},
             2:{'spellID':10220,'known':True,'usable':True,'power_ok':True,
                'in_range':True,'loss_control_clear':True}}
    lua_state=lua.table_from({'maintenanceRows':cleaned,
        'actions':lua.table_from({'custom_1':lua.table_from(actions[1]),'custom_2':lua.table_from(actions[2])}),
        'combat':lua.table_from({'in_combat':combat})})
    original_candidate=custom.Evaluate(custom,lua_state,lua.table_from({'custom':lua.table()}),'MAGE')[0]
    observed={'观察帧时间':5.0,'战斗':wire,'移动':0,
        '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},'CDM观察':[],
        '技能属性目录':{sid:{'spellID':sid,'source':'C_SpellBook','passive':False}
            for sid in (10157,10220)},
        '动作目录':[
            {'kind':'spell','id':10157,'key':1,'learned':True,
             'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,
                             'loss_control_clear':True}},
            {'kind':'spell','id':10220,'key':2,'learned':True,
             'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,
                             'loss_control_clear':True}},
        ]}
    report=preview_priority(raw_rows,observed,5.1)
    assert report['candidate']['spellID']==original_candidate['spellID']
    assert report['candidate']['index']==original_candidate['customIndex']


def test_priority_apl_ignores_fixed_list_fields_and_original_custom_readiness_flag(original):
    lua,custom=original
    # repeatCount/usagePolicy 不属于 Custom.lua 的普通 APL 行；仅比较其去除列表字段后的原版行。
    raw={'spellID':10157,'enabled':True,'requireReady':True}
    cleaned=custom.CleanRows(lua.table_from({1:raw},recursive=True))[1]
    action={'spellID':10157,'known':True,'usable':True,'power_ok':True,
            'in_range':True,'loss_control_clear':True,'ready':False}
    state=lua.table_from({'maintenanceRows':lua.table_from({1:cleaned}),
        'actions':lua.table_from({'custom_1':lua.table_from(action)}),'combat':lua.table_from({'in_combat':True}),
        'moving':False,'readOnly':True})
    original_candidate=custom.Evaluate(custom,state,lua.table_from({'custom':lua.table()}),'MAGE')[0]
    observed={'观察帧时间':5.0,'战斗':1,'移动':0,
        '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},'CDM观察':[],
        '技能属性目录':{10157:{'spellID':10157,'source':'C_SpellBook','passive':False}},
        '动作目录':[{'kind':'spell','id':10157,'key':1,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,
                            'loss_control_clear':True}}]}
    for policy,count in (('always',1),('combat',1),('combat',2),('target',99)):
        row={**raw,'usagePolicy':policy,'repeatCount':count}
        original_shared_row=custom.CleanRows(lua.table_from({1:row},recursive=True))[1]
        assert original_shared_row['invalid']=='CUSTOM_CONDITION_UNSUPPORTED'
        report=preview_priority({1:row},observed,5.1,runtime_state={'priority_usage_counts':{1:count}})
        assert (report['candidate']['spellID'] if report['candidate'] else None)==(original_candidate and original_candidate['spellID'])
        assert report['status']=='CANDIDATE'


def test_ordinary_apl_ignores_fixed_sequence_repeat_count_like_original(original):
    lua,custom=original
    row={'name':'奥术智慧','spellID':10157,'enabled':True,'repeatCount':1,
         'matchIDs':{1:10157},'moving':'any','activity':'any','distanceOp':'any','cdmKind':'none'}
    action={'spellID':10157,'known':True,'usable':True,'power_ok':True,'in_range':True,
            'loss_control_clear':True}
    lua_row=lua.table_from(row,recursive=True)
    state=lua.table_from({'maintenanceRows':lua.table_from({1:lua_row}),
        'actions':lua.table_from({'custom_1':lua.table_from(action)}),'combat':lua.table_from({'in_combat':True}),
        'moving':False,'readOnly':True})
    candidate,_,trace=custom.Evaluate(custom,state,lua.table_from({'custom':lua.table()}),'MAGE')
    offline,offline_trace=select({1:row},{1:action},{'combat':True,'moving':False})
    assert candidate['spellID']==offline['spellID']==10157
    assert trace[1]['result']=='TRUE' and offline_trace==[(1,True)]

@pytest.mark.parametrize('consumed',[True,False])
def test_group_priority_admission_matches_original(consumed,original):
    lua,custom=original; tef=lua.globals().tef_test
    row={'spellID':10157,'enabled':True,'moving':'any','activity':'any','distanceOp':'any','cdmKind':'none','group':{'steps':{1:{'spellID':10157,'enabled':True}}},'strategies':{}}
    action={'spellID':10157,'known':True,'usable':True,'power_ok':True,'in_range':True,'loss_control_clear':True}
    lrow=lua.table_from(row,recursive=True); lrows=lua.table_from({1:lrow}); table=lua.table()
    if consumed: table[lrow]=True
    tef.engine=lua.table_from({'groupConsumed':table})
    state=lua.table_from({'maintenanceRows':lrows,'actions':lua.table_from({'custom_1':lua.table_from(action)}),'readOnly':True})
    candidate,_,_=custom.Evaluate(custom,state,lua.table_from({'custom':lua.table()}),'MAGE')
    actual,_=select({1:row},{1:action},{'group_consumed':{1} if consumed else set(),'read_only':True})
    assert (candidate['spellID'] if candidate else None)==(actual['spellID'] if actual else None)

@pytest.mark.parametrize('combat,read_only',[(True,False),(False,False),(None,False),(False,True)])
def test_group_consumption_rearms_only_on_explicit_false(combat,read_only,original):
    lua,custom=original; tef=lua.globals().tef_test
    row={'spellID':10157,'enabled':True,'group':{'steps':{1:{'spellID':10157}}},
         'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}
    lrow=lua.table_from(row,recursive=True); consumed=lua.table(); consumed[lrow]=True
    tef.engine=lua.table_from({'groupConsumed':consumed})
    state=lua.table_from({'readOnly':read_only,'combat':lua.table_from({'in_combat':combat}),'actions':lua.table()})
    py_consumed={1}; py_state={'group_consumed':py_consumed,'read_only':read_only,'combat':combat}
    original_result=tef.SkillGroups.Admission(tef.SkillGroups,state,lrow,1)
    actual=check(row,{},py_state,1)
    assert actual is original_result is False
    assert (1 in py_consumed) == bool(consumed[lrow])

@pytest.mark.parametrize('serial,target,phase,settings,maintenance',[
    (3,'target-a',None,False,False),(4,'target-a',None,False,False),
    (3,'target-b',None,False,False),(3,None,None,False,False),
    (4,'target-b','progress',False,False),(4,'target-b',None,True,False),
    (4,'target-b',None,False,True)])
def test_group_consumption_context_matches_original(serial,target,phase,settings,maintenance,original):
    lua,_=original; tef=lua.globals().tef_test
    lua.globals().synthetic_target=target
    lua.execute('function UnitGUID(unit) return synthetic_target end')
    tef.UI=lua.table_from({'settingsOpen':settings})
    tef.Recommendation=lua.table_from({'BaseSource':lua.eval('function() return "manual" end')})
    tef.SkillGroups.AdoptCurrentCast=lua.eval('function() return false end')
    consumed=lua.table_from({'row':True})
    engine=lua.table_from({'groupConsumed':consumed,'groupConsumedSerial':3,'groupConsumedTarget':'target-a',
                           'usageTargetSerial':serial,'maintenanceActive':maintenance})
    run=OfflineLifecycle(); run.group_consumed=True; run.group_consumed_serial=3; run.group_consumed_target='target-a'
    tef.SkillGroups.Refresh(tef.SkillGroups,engine,phase)
    run.observe_group_context(serial,target,phase=phase,settings_open=settings,maintenance=maintenance)
    assert bool(engine.groupConsumed['row']) is run.group_consumed
    assert engine.groupConsumedSerial==run.group_consumed_serial
    assert engine.groupConsumedTarget==run.group_consumed_target

def test_priority_respects_consumed_edge_policy(original):
    lua,custom=original
    behavior={'trigger':'edge','scope':'entry'}
    row={'spellID':10157,'enabled':True,'moving':'any','activity':'any','distanceOp':'any','cdmKind':'none','strategies':{},'behavior':behavior}
    action={'spellID':10157,'known':True,'usable':True,'power_ok':True,'in_range':True,'loss_control_clear':True}
    lrow=lua.table_from(row,recursive=True); engine=lua.table(); custom.PolicySucceeded(custom,engine,lrow,None)
    state=lua.table_from({'maintenanceRows':lua.table_from({1:lrow}),'actions':lua.table_from({'custom_1':lua.table_from(action)}),'engine':engine,'readOnly':True})
    candidate,_,_=custom.Evaluate(custom,state,lua.table_from({'custom':lua.table()}),'MAGE')
    policy=OfflinePolicy(); key=policy.key(1,'entry','manual','MAGE','single',10157,'edge'); policy.succeeded(key,'edge')
    actual,_=select({1:row},{1:action},{'engine_available':True,'policy':policy,'source':'manual','class_token':'MAGE','scene':'single','read_only':True})
    assert candidate is None and actual is None

@pytest.mark.parametrize('rows',[
    {}, {1:{'name':'spell','spellID':10157,'matchIDs':{1:10157}}},
    {1:{'name':'attack','spellID':6603,'matchIDs':{1:6603},'repeatCount':9,'skipUnavailable':True}},
    {1:{'name':'pending','spellID':0,'matchIDs':{},'unverified':True}},
    {1:{'name':'bad','spellID':7268,'matchIDs':{1:7268}}},
    {1:{'name':'spell','spellID':10157,'matchIDs':{1:10157},'enabled':'bad'}},
    {1:{'group':{'name':'group','rounds':2,'steps':{1:{'name':'a','spellID':133,'matchIDs':{1:133}}}}}},
    {1:{'group':{'name':'empty','steps':{}}}},
    {1:{'group':{'name':'bad|name','steps':{}}}},
    {1:{'group':{'name':'nested','steps':{1:{'group':{'name':'inner','steps':{}}}}}}},
])
def test_profile_and_group_cleaning_matches_original(rows,original):
    lua,_=original; profiles=lua.globals().tef_test.Profiles
    source=lua.table_from(rows,recursive=True)
    actual=profiles.Clean(profiles,source)
    def plain(v):
        if hasattr(v,'items'): return {k:plain(x) for k,x in v.items()}
        return v
    try: expected=clean_profile(rows)
    except (ValueError,TypeError): expected=None
    assert plain(actual)==expected

@pytest.mark.parametrize('rows',[
    None, {}, {1:{'spellID':10157}}, {1:{'spellID':10157,'enabled':False,'moving':'yes','activity':'inactive'}},
    {1:{'spellID':10157,'future':1}}, {1:{'spellID':10157,'distanceOp':'ge','distanceValue':20}},
    {1:{'spellID':10157,'enemyMin':5,'enemyMax':2,'experimentalEnemies':True}},
    {1:{'spellID':10157,'cdmKind':'buff','cdmState':'active','cdmSpellID':199349}},
    {1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}},
    {1:{'spellID':10157,'behavior':{'trigger':'edge','scope':'spell'}}},
    {1:{'group':{'name':'group','steps':{1:{'name':'a','spellID':133,'matchIDs':{1:133}}}}}},
    {1:{'group':{'name':'empty','steps':{}}}}, {1:{'group':{'name':'bad|name','steps':{}}}},
    {1:{'spellID':True}}, {1:{'spellID':10157,'targetMode':'bad'}}, {1:{'spellID':10157,'enabled':'bad'}},
    {1:{'spellID':10157,'distanceOp':'ge','distanceValue':-1}}, {1:{'spellID':10157,'manaOp':'ge'}},
    {1:{'spellID':10157,'cdmSpellID':2147483648}}, {1:{'spellID':10157,'invalid':'old'}},
    {1:{'spellID':10157,'group':False}}, {1:{'group':{'name':'badstep','steps':{1:'bad'}}}},
    {1:{'spellID':10157,'future':1,'distanceOp':'ge'}},
    {i:{'spellID':10157} for i in range(1,18)},
])
def test_custom_rows_cleaning_matches_original(rows,original):
    lua,custom=original
    original_input=lua.table_from(rows,recursive=True) if rows is not None else None
    actual=custom.CleanRows(original_input)
    def plain(v):
        if hasattr(v,'items'): return {k:plain(x) for k,x in v.items()}
        return v
    assert plain(actual)==clean_custom_rows(rows)
