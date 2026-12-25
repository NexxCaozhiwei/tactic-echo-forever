"""普通读条队列窗口只读对照，不发送输入。"""
import sys
from pathlib import Path
import pytest
from lupa.lua51 import LuaRuntime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from offline_queue import cast_queue_candidate, channel_tail_allowed, preempt_origin, preempt_cast_matches, preempt_candidate, PreemptionSimulation, waiting_preempt_receipt, promote_queued_attempt, select_apl_preparation, adopted_cast_interleaving, followup_preempt_target_boundary

@pytest.mark.parametrize('now,combat,channel,expected',[(2.9,True,False,2),(2.7,True,False,None),(3.0,True,False,None),(2.9,False,False,None),(2.9,True,True,None)])
def test_cast_tail_window_matches_original(now,combat,channel,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitCastingInfo() return 'spell',nil,nil,1000,3000,nil,nil,nil,205 end
      function UnitChannelInfo() if channel_active then return 'channel' end end
      function GetTime() return test_now end
      function InCombatLockdown() return test_combat end''')
    lua.globals().test_now=now; lua.globals().test_combat=combat; lua.globals().channel_active=channel
    tef=lua.eval('''{UI={settingsOpen=false},APL={IsActive=function() return false end,
      Custom={HasInternalCooldown=function() return false end,UsesArcaneBlastStacks=function() return false end}},
      engine={generation=1,index=1,receiptSerial=0,stepCasts=0,running=true,completed=false,
      db={dispatch={castQueue=true}},steps={{spellID=205,repeatCount=1},{spellID=143,repeatCount=1}},
      UsageEligibility=function() return true end,IsArcaneBlast=function() return false end}}''')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.enabled=True; d.continuous=True; d.initiation=lua.table_from({'spellID':205,'guid':'cast'})
    d.HasCurrentInitiation=lua.eval('function() return true end'); d.TimingWindow=lua.eval('function() return 0.2,{} end'); d.QueueStepAllowed=lua.eval('function() return true end')
    result=d.CastQueueWindow(d); original=result[0] if isinstance(result,tuple) else result
    state={'queue_enabled':True,'continuous':True,'enabled':True,'initiation_valid':True,'running':True,'combat':combat,'settings_closed':True,'channel_absent':not channel,'maintenance':False,'completed':False,'group':False,'steps':[{'spellID':205,'repeatCount':1},{'spellID':143,'repeatCount':1}],'index':1,'step_casts':0,'initiation_spell':205,'cast_spell':205,'cast_start':1,'cast_end':3,'now':now,'client_window':.4,'lead':.2,'apl':False,'arcane_stack_dependency':False,'next_step_allowed':True,'next_usage_allowed':True,'identity_unchanged':True}
    assert original==cast_queue_candidate(state)==expected

@pytest.mark.parametrize('repeat_count,index,group,round_number,rounds,expected',[(2,1,False,0,0,1),(1,2,True,1,2,1),(1,2,True,2,2,None)])
def test_repeat_and_group_boundary_match_original(repeat_count,index,group,round_number,rounds,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitCastingInfo() return 'spell',nil,nil,1000,3000,nil,nil,nil,cast_id end
      function UnitChannelInfo() return nil end
      function GetTime() return 2.9 end
      function InCombatLockdown() return true end''')
    sid=205 if index==1 else 143; lua.globals().cast_id=sid
    tef=lua.eval('''{UI={settingsOpen=false},APL={IsActive=function() return false end,
      Custom={HasInternalCooldown=function() return false end,UsesArcaneBlastStacks=function() return false end}},
      engine={generation=1,index=1,receiptSerial=0,stepCasts=0,running=true,completed=false,usageTargetSerial=0,
      db={dispatch={castQueue=true,groupQueue=true}},steps={{spellID=205,repeatCount=1},{spellID=143,repeatCount=1}},
      UsageEligibility=function() return true end,IsArcaneBlast=function() return false end}}''')
    e=tef.engine; e.index=index; e.steps[index].repeatCount=repeat_count
    if group: e.groupRun=lua.table_from({'targetSerial':0,'round':round_number,'group':lua.table_from({'maintain':False,'rounds':rounds})})
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.enabled=True; d.continuous=True; d.initiation=lua.table_from({'spellID':sid,'guid':'cast'})
    d.HasCurrentInitiation=lua.eval('function() return true end'); d.TimingWindow=lua.eval('function() return 0.2,{} end'); d.QueueStepAllowed=lua.eval('function() return true end')
    result=d.CastQueueWindow(d); original=result[0] if isinstance(result,tuple) else result
    steps=[{'spellID':205,'repeatCount':1},{'spellID':143,'repeatCount':1}]; steps[index-1]['repeatCount']=repeat_count
    state={'queue_enabled':True,'continuous':True,'enabled':True,'initiation_valid':True,'running':True,'combat':True,'settings_closed':True,'channel_absent':True,'maintenance':False,'completed':False,'group':group,'group_target_matches':True,'group_maintain':False,'group_keep_allowed':True,'group_round':round_number,'group_rounds':rounds,'steps':steps,'index':index,'step_casts':0,'initiation_spell':sid,'cast_spell':sid,'cast_start':1,'cast_end':3,'now':2.9,'client_window':.4,'lead':.2,'apl':False,'next_internal_cd':False,'arcane_stack_dependency':False,'next_step_allowed':True,'next_usage_allowed':True,'identity_unchanged':True}
    assert original==cast_queue_candidate(state)==expected

@pytest.mark.parametrize('now,combat,receipt_start,expected',[(2.9,True,1,True),(2.7,True,1,False),(3,True,1,False),(2.9,False,1,False),(2.9,True,1.1,False)])
def test_channel_tail_matches_original(now,combat,receipt_start,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitCastingInfo() return nil end
      function UnitChannelInfo() return 'channel',nil,nil,1000,3000,nil,nil,205 end
      function InCombatLockdown() return combat end''')
    lua.globals().combat=combat; lua.globals().now=now
    tef=lua.eval('''{UI={settingsOpen=false},Runtime={intent=true},APL={State={Time=function() return now end}},
      engine={generation=1,index=1,receiptSerial=0,completed=false,
      db={dispatch={channelTail=true,castQueue=true}},steps={{spellID=143,repeatCount=1}}}}''')
    tef.Runtime.e=tef.engine
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.channelReceipt=lua.table_from({'engine':tef.engine,'generation':1,'serial':0,'startMS':receipt_start*1000,'at':1.5,'spellID':205})
    d.HasCurrentInitiation=lua.eval('function() return false end'); d.TimingWindow=lua.eval('function() return 0.2,{} end'); d.QueueStepAllowed=lua.eval('function() return true end')
    state={'tail_enabled':True,'queue_enabled':True,'intent':True,'same_runtime':True,'settings_closed':True,'combat':combat,'receipt_identity_valid':True,'cast_absent':True,'channel_fields_public':True,'next_step_allowed':True,'maintenance':False,'initiation_present':False,'group':False,'completed':False,'channel_start':1,'channel_end':3,'now':now,'receipt_at':1.5,'receipt_start':receipt_start,'channel_spell':205,'receipt_spell':205,'client_window':.4,'lead':.2}
    assert d.ChannelTailAllowed(d) is channel_tail_allowed(state) is expected

def test_existing_apl_queue_candidate_matches_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitCastingInfo() return 'spell',nil,nil,1000,3000,nil,nil,nil,205 end
      function UnitChannelInfo() return nil end
      function GetTime() return 2.9 end
      function InCombatLockdown() return true end''')
    tef=lua.eval('''{UI={settingsOpen=false},APL={IsActive=function() return true end,
      Custom={HasInternalCooldown=function() return false end,UsesArcaneBlastStacks=function() return false end}},
      engine={generation=1,index=1,receiptSerial=0,stepCasts=0,running=true,completed=false,
      db={dispatch={castQueue=true}},steps={{spellID=205,repeatCount=1}},
      UsageEligibility=function() return true end,IsArcaneBlast=function() return false end}}''')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.enabled=True; d.continuous=True; d.initiation=lua.table_from({'spellID':205,'guid':'cast'})
    d.castQueue=lua.table_from({'source':'apl','step':lua.table_from({'spellID':143,'repeatCount':1})})
    d.HasCurrentInitiation=lua.eval('function() return true end'); d.TimingWindow=lua.eval('function() return 0.2,{} end'); d.QueueStepAllowed=lua.eval('function() return true end')
    result=d.CastQueueWindow(d); original=result[0] if isinstance(result,tuple) else result
    state={'queue_enabled':True,'continuous':True,'enabled':True,'initiation_valid':True,'running':True,'combat':True,'settings_closed':True,'channel_absent':True,'maintenance':False,'completed':False,'group':False,'steps':[{'spellID':205,'repeatCount':1}],'index':1,'step_casts':0,'initiation_spell':205,'cast_spell':205,'cast_start':1,'cast_end':3,'now':2.9,'client_window':.4,'lead':.2,'apl':True,'apl_preparation_valid':True,'apl_step':{'spellID':143,'repeatCount':1},'arcane_stack_dependency':False,'next_step_allowed':True,'next_usage_allowed':True,'identity_unchanged':True}
    assert original==cast_queue_candidate(state)==1
    state['apl_preparation_valid']=None
    assert cast_queue_candidate(state) is None

@pytest.mark.parametrize('sampled,target_after,expected',[(2.89,'target','CACHED'),(2.8,'target','NEW'),(2.8,'other',None)])
def test_apl_queue_cache_or_resample_matches_original(sampled,target_after,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitCastingInfo() return 'spell',nil,nil,1000,3000,nil,nil,nil,205 end
      function UnitChannelInfo() return nil end
      function GetTime() return 2.9 end
      function InCombatLockdown() return true end
      target_calls=0; function next_target() target_calls=target_calls+1; if target_calls==1 then return 'target' else return target_after end end''')
    lua.globals().target_after=target_after
    tef=lua.eval('''{UI={settingsOpen=false},ConditionSampleInterval=.05,APL={State={revision=0},
      IsActive=function() return true end,QueueTargetIdentity=function() return next_target() end,
      PrepareQueueCandidate=function() return {spellID=143,name='new'}, {sampledAt=2.9,revision=0},{} end,
      Custom={HasInternalCooldown=function() return false end,UsesArcaneBlastStacks=function() return false end}},
      engine={generation=1,index=1,receiptSerial=0,stepCasts=0,running=true,completed=false,
      db={dispatch={castQueue=true}},steps={{spellID=205,repeatCount=1}},
      UsageEligibility=function() return true end,IsArcaneBlast=function() return false end}}''')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.enabled=True; d.continuous=True; d.initiation=lua.table_from({'spellID':205,'guid':'cast'})
    snap=lua.table_from({'sampledAt':sampled,'revision':0}); cached=lua.table_from({'engine':tef.engine,'generation':1,'receiptSerial':0,'originGUID':'cast','snapshot':snap,'step':lua.table_from({'spellID':143,'name':'cached','repeatCount':1})})
    d.aplQueuePreparation=cached; d.HasCurrentInitiation=lua.eval('function() return true end'); d.TimingWindow=lua.eval('function() return 0.2,{} end'); d.QueueStepAllowed=lua.eval('function() return true end')
    result=d.CastQueueWindow(d); actual_index=result[0] if isinstance(result,tuple) else result
    state={'now':2.9,'generation':1,'receipt_serial':0,'revision':0,'origin_guid':'cast','sample_interval':.05,'cached':{'same_engine':True,'generation':1,'receipt_serial':0,'origin_guid':'cast','sampled_at':sampled,'revision':0},'new_candidate':{'spellID':143},'target_before':'target','target_after':target_after}
    decision=select_apl_preparation(state)
    assert (decision[0] if decision else None)==expected
    assert (actual_index is not None)==(expected is not None)
    if actual_index is not None: assert d.queueAPLPreparation.step.name==('cached' if expected=='CACHED' else 'new')

@pytest.mark.parametrize('protected,current,dispatched,expected',[(False,True,True,True),(False,True,False,False),(True,True,True,False),(False,False,True,False)])
def test_preempt_origin_requires_owned_initiation(protected,current,dispatched,expected):
    lua=LuaRuntime(unpack_returned_tuples=True); tef=lua.eval('{Safety={},engine={generation=7}}')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Dispatch.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    d=tef.Dispatch; d.HasCurrentInitiation=lua.eval('function() return current end'); lua.globals().current=current
    d.initiation=lua.table_from({'guid':'cast','spellID':205,'dispatched':dispatched})
    if protected: d.preemptProtected=lua.table_from({'engine':tef.engine})
    actual=d.PreemptOrigin(d)
    snapshot={'protected_current':protected,'generation':7,'current_initiation':current,'initiation':{'guid':'cast','spellID':205,'dispatched':dispatched},'channel_lock':False}
    result=preempt_origin(snapshot)
    assert (actual is not None)==(result is not None)==expected
    if expected: assert {k:actual[k] for k in result}==result

@pytest.mark.parametrize('lock,dispatched,generation,expected',[(True,True,7,True),(False,True,7,False),(True,False,7,False),(True,True,6,False)])
def test_preempt_origin_for_owned_channel_matches_original(lock,dispatched,generation,expected):
    lua=LuaRuntime(unpack_returned_tuples=True); tef=lua.eval('{Safety={},engine={generation=7}}')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Dispatch.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    d=tef.Dispatch; d.HasCurrentInitiation=lua.eval('function() return false end'); d.channelInputLock=lock
    d.channelStart=lua.table_from({'engine':tef.engine,'guid':'channel','spellID':205,'generation':generation,'dispatched':dispatched,'startMS':1000})
    actual=d.PreemptOrigin(d)
    state={'protected_current':False,'generation':7,'current_initiation':False,'channel_lock':lock,'channel':{'same_engine':True,'guid':'channel','spellID':205,'generation':generation,'dispatched':dispatched,'startMS':1000}}
    result=preempt_origin(state)
    assert (actual is not None)==(result is not None)==expected
    if expected: assert {k:actual[k] for k in result}==result

@pytest.mark.parametrize('now,cast_id,start,expected',[(2,205,1000,True),(3,205,1000,False),(2,143,1000,False),(2,205,1100,False)])
def test_preempt_cast_identity_and_time_match_original(now,cast_id,start,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitCastingInfo() return 'spell',nil,nil,cast_start,3000,nil,nil,nil,cast_id end''')
    lua.globals().cast_start=start; lua.globals().cast_id=cast_id; lua.globals().now=now
    tef=lua.eval('{APL={State={Time=function() return now end}}}')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    origin={'spellID':205,'channel':False,'startMS':1000}; cast={'public':True,'name':'spell','startMS':start,'endMS':3000,'spellID':cast_id}
    assert tef.Dispatch.PreemptCast(tef.Dispatch,lua.table_from(origin)) is preempt_cast_matches(origin,cast,now) is expected

@pytest.mark.parametrize('now,spell,start,expected',[(2,205,1000,True),(2,205,1100,False),(2,143,1000,False),(3,205,1000,False)])
def test_preempt_channel_identity_and_time_match_original(now,spell,start,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitChannelInfo() return 'channel',nil,nil,cast_start,3000,nil,nil,cast_id end''')
    lua.globals().cast_start=start; lua.globals().cast_id=spell; lua.globals().now=now
    tef=lua.eval('{APL={State={Time=function() return now end}}}')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    origin={'spellID':205,'channel':True,'startMS':1000}; cast={'public':True,'name':'channel','startMS':start,'endMS':3000,'spellID':spell}
    assert tef.Dispatch.PreemptCast(tef.Dispatch,lua.table_from(origin)) is preempt_cast_matches(origin,cast,now) is expected

@pytest.mark.parametrize('channel,channel_enabled,sid,evidence,expected',[(False,False,143,True,143),(True,False,143,True,None),(True,True,143,True,143),(False,True,205,True,None),(False,True,6603,True,None),(False,True,143,False,None)])
def test_preempt_candidate_public_gates_match_original(channel,channel_enabled,sid,evidence,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('function issecretvalue(v) return false end; function InCombatLockdown() return true end')
    tef=lua.eval('''{UI={settingsOpen=false},Transport={enabled=true},ConditionSampleInterval=0.05,
      APL={IsActive=function() return true end,QueueTargetIdentity=function() return 'target' end,
      State={revision=0,Time=function() return 10 end},
      Evaluate=function() return candidate end,
      Custom={Rows=function() return rows end,ObservePreemptPolicies=function() end}},
      Runtime={intent=true,CombatAllowed=function() return true end},
      engine={generation=1,index=1,receiptSerial=0,running=true,classToken='MAGE',
      db={dispatch={signal=true},apl={template='custom'}}}}''')
    tef.Runtime.e=tef.engine
    row=lua.table_from({'enabled':True,'behavior':lua.table_from({'preempt':True,'preemptChannel':channel_enabled})})
    lua.globals().rows=lua.table_from({1:row}); lua.globals().candidate=lua.table_from({'spellID':sid,'customIndex':1})
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.enabled=True; d.preemptSample=lua.table_from({'sampledAt':10,'generation':1,'receiptSerial':0,'revision':0,'engine':tef.engine})
    d.InputIdle=lua.eval('function() return true end'); d.ContinuousEvidence=lua.eval('function() return evidence end'); lua.globals().evidence=evidence
    d.ResolveCached=lua.eval('function() return {} end'); d.VerifyCurrent=lua.eval('function() return true end')
    result=d.PreemptCandidate(d,lua.table_from({'spellID':205,'channel':channel})); candidate=result[0] if isinstance(result,tuple) else result
    snapshot={k:True for k in ('same_runtime','intent','running','enabled','transport_enabled','signal_enabled','settings_closed','input_idle','apl_active','combat_allowed','target_valid','sample_valid','candidate_valid','evidence_valid','binding_valid')}
    snapshot.update(group_active=False,maintenance=False,template='custom',candidate={'spellID':sid},row={'behavior':{'preempt':True,'preemptChannel':channel_enabled}},evidence_valid=evidence)
    assert (candidate['spellID'] if candidate else None)==preempt_candidate(snapshot,{'spellID':205,'channel':channel})==expected

@pytest.mark.parametrize('skip,unavailable,expected',[(False,None,143),(True,False,143),(True,True,None),(True,None,None)])
def test_group_preemption_first_step_policy_matches_original(skip,unavailable,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('function issecretvalue(v) return false end; function InCombatLockdown() return true end')
    lua.globals().unavailable=unavailable
    tef=lua.eval('''{UI={settingsOpen=false},Transport={enabled=true},ConditionSampleInterval=.05,
      SkillGroups={FirstEnabled=function() return first end},
      APL={IsActive=function() return true end,QueueTargetIdentity=function() return 'target' end,
      State={revision=0,Time=function() return 10 end},Evaluate=function() return candidate end,
      Custom={Rows=function() return rows end,ObservePreemptPolicies=function() end}},
      Runtime={intent=true,CombatAllowed=function() return true end},
      engine={generation=1,index=1,receiptSerial=0,running=true,classToken='MAGE',db={dispatch={signal=true},apl={template='custom'}}}}''')
    tef.Runtime.e=tef.engine
    lua.globals().first=lua.table_from({'spellID':143,'skipUnavailable':skip})
    row=lua.table_from({'enabled':True,'group':lua.table(),'behavior':lua.table_from({'preempt':True})})
    lua.globals().rows=lua.table_from({1:row}); lua.globals().candidate=lua.table_from({'spellID':143,'customIndex':1})
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.enabled=True; d.preemptSample=lua.table_from({'sampledAt':10,'generation':1,'receiptSerial':0,'revision':0,'engine':tef.engine})
    d.InputIdle=lua.eval('function() return true end'); d.ContinuousEvidence=lua.eval('function() return true end'); d.CheckStepPolicy=lua.eval('function() return true end'); d.Unavailable=lua.eval('function() return unavailable end')
    d.ResolveCached=lua.eval('function() return {} end'); d.VerifyCurrent=lua.eval('function() return true end')
    result=d.PreemptCandidate(d,lua.table_from({'spellID':205,'channel':False})); candidate=result[0] if isinstance(result,tuple) else result
    snapshot={k:True for k in ('same_runtime','intent','running','enabled','transport_enabled','signal_enabled','settings_closed','input_idle','apl_active','combat_allowed','target_valid','sample_valid','candidate_valid','evidence_valid','binding_valid','first_step_identity_valid','first_step_policy_valid')}
    snapshot.update(group_active=False,maintenance=False,template='custom',candidate={'spellID':143},row={'behavior':{'preempt':True},'group':{}},first_step_skip_unavailable=skip,first_step_available=(unavailable is False))
    assert (candidate['spellID'] if candidate else None)==preempt_candidate(snapshot,{'spellID':205,'channel':False})==expected

@pytest.mark.parametrize('remaining,queue,now,expected',[(.3,False,10,True),(.15,False,10,False),(.3,True,10,False),(.3,False,None,False)])
def test_preemption_lifecycle_admission_matches_original_without_input(remaining,queue,now,expected):
    lua=LuaRuntime(unpack_returned_tuples=True); lua.globals().now=now; lua.globals().remaining=remaining
    tef=lua.eval('''{Safety={},UI={settingsOpen=false},Transport={stopSerial=0},
      APL={State={Time=function() return now end},QueueTargetIdentity=function() return 'target' end},
      Runtime={intent=true,RequiresSemiAuto=function() return false end},
      engine={generation=7,running=true,db={dispatch={stopMacroSlot=1}},Log=function() end}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Dispatch.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    d=tef.Dispatch; d.enabled=True; d.castQueue=lua.table() if queue else None
    lua.globals().origin=lua.table_from({'guid':'cast','spellID':205,'generation':7})
    lua.globals().entry=lua.table(); lua.globals().binding=lua.table_from({'slot':1})
    d.PreemptOrigin=lua.eval('function() return origin end'); d.PreemptCast=lua.eval('function(self,o) o.remaining=remaining; return true end')
    d.PreemptCandidate=lua.eval("function() return {spellID=143},'target',entry end")
    d.StopMacroBindings=lua.eval('function() return {binding} end'); d.Cancel=lua.eval('function() end'); d.TraceQueue=lua.eval('function() end')
    model=PreemptionSimulation()
    state={'semi_auto_ready':True,'origin':{'guid':'cast','spellID':205,'generation':7,'remaining':remaining},'candidate':{'spellID':143},'stop_macro_configured':True,'cast_valid':True,'candidate_valid':True,'runtime_valid':True,'macro_unique':True,'queue_present':queue,'now':now,'generation':7,'target':'target','entry':'entry','binding':'binding'}
    assert d.PreemptTick(d) is model.tick(state) is expected
    if expected:
        assert tef.Transport.stopSerial==model.serial==1
        lua.globals().now=10.5; state['now']=10.5
        assert d.PreemptTick(d) is model.tick(state) is False
        lua.globals().now=10.6; state['now']=10.6
        assert d.PreemptTick(d) is model.tick(state) is False

@pytest.mark.parametrize('now,target,remaining,published,expected',[(10.1,'target',.3,False,True),(10.5,'target',.3,False,False),(10.1,'changed',.3,False,False),(10.1,'target',.15,False,False),(10.1,'target',.15,True,True)])
def test_preemption_packet_recheck_matches_original_without_input(now,target,remaining,published,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('function issecretvalue(v) return false end; function InCombatLockdown() return true end')
    lua.globals().now=now; lua.globals().target=target; lua.globals().remaining=remaining
    tef=lua.eval('''{UI={settingsOpen=false},APL={State={Time=function() return now end}},Runtime={intent=true},
      engine={generation=7,running=true,db={dispatch={stopMacroSlot=1}},Log=function() end}}''')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.enabled=True; lua.globals().entry=lua.table()
    lua.globals().binding=lua.table_from({'slot':1,'token':6,'macroID':1,'body':'/stopcasting'})
    origin=lua.table_from({'guid':'cast','spellID':205,'generation':7})
    d.preemption=lua.table_from({'origin':origin,'spellID':143,'generation':7,'target':'target','entry':lua.globals().entry,'binding':lua.globals().binding,'at':10,'sequence':1,'published':published})
    d.PreemptCandidate=lua.eval("function() return {spellID=143},target,entry end")
    d.VerifyStopMacro=lua.eval('function() return binding end'); d.PreemptCast=lua.eval('function(self,o) o.remaining=remaining; return true end'); d.TraceQueue=lua.eval('function() end')
    result=d.PreemptPacket(d); token=result[0] if isinstance(result,tuple) else result
    model=PreemptionSimulation(); model.pending={'origin':{'guid':'cast'},'spellID':143,'generation':7,'target':'target','entry':'entry','binding':'binding','at':10,'sequence':1,'published':published}
    snapshot={'now':now,'remaining':remaining,'generation':7,'target':target,'entry':'entry','spellID':143,'binding':'binding','cast_valid':True,'candidate_valid':True,'binding_valid':True,'runtime_valid':True}
    assert (token is not None) is model.packet_valid(snapshot) is expected

@pytest.mark.parametrize('unit,spell,guid,authorized,expected',[('player',205,'cast',True,True),('player',205,'other',True,False),('target',205,'cast',True,False),('player',143,'cast',True,False),('player',205,'cast',False,False),('player',205,None,True,True)])
def test_channel_stop_followup_requires_authorized_identity(unit,spell,guid,authorized,expected):
    lua=LuaRuntime(unpack_returned_tuples=True); lua.execute('function issecretvalue(v) return false end')
    tef=lua.eval('''{UI={settingsOpen=false},APL={State={Time=function() return 11 end}},
      SkillGroups={ObserveStart=function() return false end},Runtime={intent=true},
      engine={generation=7,index=1,seen={},seenCount=0,Log=function() end}}''')
    tef.Runtime.e=tef.engine
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.WaitingPreemptReceipt=lua.eval('function() return false end'); d.TraceQueue=lua.eval('function() end'); d.Cancel=lua.eval('function() end')
    d.channelStart=lua.table_from({'guid':'cast','spellID':205}); d.channelInputLock=True
    d.preemption=lua.table_from({'origin':lua.table_from({'guid':'cast','spellID':205,'channel':True}),'authorized':authorized,'at':10,'sequence':1})
    model=PreemptionSimulation(); model.pending={'origin':{'guid':'cast','spellID':205,'channel':True},'authorized':authorized,'at':10,'sequence':1}
    d.Event(d,'UNIT_SPELLCAST_CHANNEL_STOP',unit,spell,guid)
    result=model.observe_channel_end(unit,spell,guid,11,fallback_guid_matches=True)
    assert (d.preemptFollowup is not None) is result is expected

@pytest.mark.parametrize('now,target,allowed,expected',[(10.1,'target',True,143),(10.75,'target',True,None),(10.1,'other',True,None),(10.1,'target',False,None)])
def test_preemption_followup_rechecks_time_target_and_policy(now,target,allowed,expected):
    lua=LuaRuntime(unpack_returned_tuples=True); lua.globals().target=target; lua.globals().allowed=allowed
    tef=lua.eval('''{Safety={},APL={QueueTargetIdentity=function() return target end,
      Custom={Rows=function() return rows end,Check=function() return allowed end}}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Dispatch.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    row=lua.table_from({'spellID':143}); lua.globals().rows=lua.table_from({1:row})
    d=tef.Dispatch; d.TraceQueue=lua.eval('function() end')
    d.preemptFollowup=lua.table_from({'at':10,'target':'target','entry':row,'spellID':143,'origin':lua.table_from({'guid':'cast'}),'sequence':1})
    state=lua.table_from({'sampledAt':now,'actions':lua.table_from({'custom_1':lua.table_from({'name':'spell'})})})
    result=d.PreemptFollowupCandidate(d,lua.table(),state); actual=result['spellID'] if result else None
    model=PreemptionSimulation(); model.followup={'at':10,'target':'target','entry':'entry','spellID':143}
    snapshot={'now':now,'target':target,'entry_match':True,'spellID':143,'strategy_allowed':allowed,'group':False}
    assert actual==model.followup_candidate(snapshot)==expected

@pytest.mark.parametrize('now,generation,index,serial,target,settings,expected',[(10.1,7,1,4,'target',False,True),(10.75,7,1,4,'target',False,False),(10.1,8,1,4,'target',False,False),(10.1,7,2,4,'target',False,False),(10.1,7,1,5,'target',False,False),(10.1,7,1,4,'other',False,False),(10.1,7,1,4,'target',True,False)])
def test_preemption_followup_receipt_wait_matches_original(now,generation,index,serial,target,settings,expected):
    lua=LuaRuntime(unpack_returned_tuples=True); lua.globals().now=now; lua.globals().target=target
    tef=lua.eval('''{Safety={},UI={settingsOpen=false},APL={State={Time=function() return now end},
      QueueTargetIdentity=function() return target end},Runtime={intent=true},
      engine={generation=7,index=1,receiptSerial=4,running=true,Log=function() end}}''')
    tef.Runtime.e=tef.engine; tef.engine.generation=generation; tef.engine.index=index; tef.engine.receiptSerial=serial; tef.UI.settingsOpen=settings
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Dispatch.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    pending=lua.table_from({'generation':7,'index':1,'receiptSerial':4,'binding':lua.table_from({'spellID':143})})
    d=tef.Dispatch; d.preemptReceipt=lua.table_from({'pending':pending,'at':10,'target':'target'}); d.Cancel=lua.eval('function() end')
    state={'same_runtime':True,'intent':True,'settings_closed':not settings,'running':True,'same_generation':generation==7,'same_index':index==1,'same_serial':serial==4,'same_target':target=='target','now':now,'at':10}
    assert d.WaitingPreemptReceipt(d) is waiting_preempt_receipt(state) is expected

@pytest.mark.parametrize('guid,failed,generation,expected',[('next',False,7,True),('next',True,7,False),(None,False,7,False),('next',False,8,False)])
def test_queued_attempt_promotes_only_after_exact_origin_success(guid,failed,generation,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('{Safety={},engine={generation=7,index=2,receiptSerial=5,completed=false,associations={},seen={},Log=function() end}}')
    tef.engine.generation=generation
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Dispatch.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    d=tef.Dispatch; d.Cancel=lua.eval('function() end'); d.TraceQueue=lua.eval('function() end'); d.DropCastQueue=lua.eval('function(self) self.castQueue=nil end')
    if guid is not None: tef.engine.associations[guid]=lua.table_from({'failed':failed})
    d.castQueue=lua.table_from({'originGUID':'origin','generation':7,'nextIndex':2,'receiptSerial':4,'guid':guid,'spellID':143,'published':True})
    d.SequenceSucceeded(d,'origin')
    state={'generation':generation,'index':2,'receipt_serial':5,'completed':False,'associations':{guid:{'failed':failed}} if guid else {},'seen':set()}
    queue={'origin_guid':'origin','generation':7,'next_index':2,'receipt_serial':4,'guid':guid,'spellID':143,'published':True}
    assert (d.initiation is not None) is promote_queued_attempt(state,queue,'origin') is expected
    if expected: assert d.initiation.guid==state['initiation']['guid']==guid

@pytest.mark.parametrize('authorized,expected',[(True,'FOLLOWUP'),(False,'INTENTIONAL_WITHOUT_FOLLOWUP')])
def test_intentional_cast_interruption_requires_exact_authorized_origin(authorized,expected):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('function issecretvalue(v) return false end; function IsPlayerMoving() return false end')
    tef=lua.eval('''{UI={settingsOpen=false},APL={State={Time=function() return 11 end}},
      SkillGroups={ObserveStart=function() return false end},Runtime={intent=true,Suspend=function(self,reason) self.lastReason=reason end,DeferRetry=function(self) self.retried=true end},
      engine={generation=7,index=1,receiptSerial=0,seen={},seenCount=0,associationCount=1,
      associations={cast={generation=7,index=1,spellID=205,receiptSerial=0}},
      steps={{spellID=205,matches={[205]=true}}},Log=function() end}}''')
    tef.Runtime.e=tef.engine
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.continuous=True; d.initiation=lua.table_from({'guid':'cast','spellID':205})
    d.HasCurrentInitiation=lua.eval('function() return true end'); d.WaitingPreemptReceipt=lua.eval('function() return false end'); d.OrdinaryContinuous=lua.eval('function() return false end'); d.TraceQueue=lua.eval('function() end')
    d.preemption=lua.table_from({'origin':lua.table_from({'guid':'cast','spellID':205}),'authorized':authorized,'at':10,'sequence':1})
    model=PreemptionSimulation(); model.pending={'origin':{'guid':'cast','spellID':205},'authorized':authorized,'at':10,'sequence':1}
    d.Event(d,'UNIT_SPELLCAST_INTERRUPTED','player',205,'cast')
    result=model.observe_cast_failure({'owned':True,'intent':True,'unit':'player','failure':True,'step_matches':True,'guid':'cast','association_valid':True,'identity_capacity_available':True,'spellID':205,'now':11})
    assert result==expected and (d.preemptFollowup is not None)==(result=='FOLLOWUP')
    assert tef.Runtime.lastReason=='PREEMPT_ORIGIN_INTERRUPTED' and tef.Runtime.retried is None

def test_apl_queue_promotes_candidate_and_updates_snapshot_after_success():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},APL={State={revision=9}},Engine={Validate=function(rows) return rows end},
      engine={generation=7,index=1,receiptSerial=5,completed=false,associations={next={}},seen={},Log=function() end}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Dispatch.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    d=tef.Dispatch; d.Cancel=lua.eval('function() end'); d.TraceQueue=lua.eval('function() end'); d.DropCastQueue=lua.eval('function(self) self.castQueue=nil end')
    snap=lua.table(); step=lua.table_from({'spellID':143}); candidate=lua.table_from({'spellID':143})
    d.castQueue=lua.table_from({'source':'apl','originGUID':'origin','generation':7,'nextIndex':1,'receiptSerial':4,'guid':'next','spellID':143,'published':True,'step':step,'candidate':candidate,'snapshot':snap})
    d.SequenceSucceeded(d,'origin')
    state={'generation':7,'index':1,'receipt_serial':5,'revision':9,'completed':False,'associations':{'next':{}},'seen':set()}
    queue={'source':'apl','origin_guid':'origin','generation':7,'next_index':1,'receipt_serial':4,'guid':'next','spellID':143,'published':True,'step':{'spellID':143},'candidate':{'spellID':143},'snapshot':{}}
    assert promote_queued_attempt(state,queue,'origin')
    assert tef.engine.steps[1].spellID==state['steps'][0]['spellID']==143
    assert snap.generation==queue['snapshot']['generation']==7 and snap.receiptSerial==queue['snapshot']['receiptSerial']==5 and snap.revision==queue['snapshot']['revision']==9

def test_queued_success_before_origin_is_retired_like_original():
    from offline_lifecycle import OfflineLifecycle
    lua=LuaRuntime(unpack_returned_tuples=True); lua.execute('function issecretvalue(v) return false end')
    tef=lua.eval('''{UI={settingsOpen=false},APL={State={Time=function() return 10 end},Custom={PolicyStamp=function() return 'stable' end}},
      SkillGroups={ObserveStart=function() return false end},Runtime={intent=true,requestSerial=2},
      engine={generation=7,index=1,receiptSerial=0,seen={},seenCount=0,associations={},associationCount=0,attemptSerial=0,
      steps={{spellID=205,repeatCount=1,matches={[205]=true}},{spellID=143,repeatCount=1,matches={[143]=true}}},Log=function() end}}''')
    tef.Runtime.e=tef.engine
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.continuous=True; d.initiation=lua.table_from({'guid':'origin','spellID':205})
    d.castQueue=lua.table_from({'generation':7,'index':1,'receiptSerial':0,'nextIndex':2,'spellID':143,'originGUID':'origin','request':2})
    d.WaitingPreemptReceipt=lua.eval('function() return false end'); d.HasCurrentInitiation=lua.eval('function() return true end'); d.OrdinaryContinuous=lua.eval('function() return false end'); d.ObserveDeliveryInitiation=lua.eval('function() end'); d.TraceQueue=lua.eval('function() end'); d.Cancel=lua.eval('function() end')
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143}]); run.start(); origin=run.offer(205); run.sent(origin,'origin'); run.reserve_queue(origin,2,143,window_open=True)
    d.Event(d,'UNIT_SPELLCAST_SENT','player',143,'next'); assert run.queued_start(143,'next')
    d.Event(d,'UNIT_SPELLCAST_SUCCEEDED','player',143,'next'); assert run.queued_early_result(143,'next')
    assert d.castQueue is None and 'next' in run.seen_guids and tef.engine.seen['next']=='retired'
    assert tef.engine.index==run.index==1


def _adopt_state(**changes):
    state={k:True for k in ('intent','running','same_runtime','settings_closed','not_maintenance',
                            'identity_valid','adopt_enabled','first_step_valid','preempt_cast_valid',
                            'combat_allowed','association_valid')}
    state.update(observed_guid='cast',observed_spell=205,observed_generation=7,
                 first_step_spell=205,generation=7,target='target',observed_target='target',
                 target_serial=0,observed_target_serial=0,sealed=False)
    state.update(changes)
    return state

@pytest.mark.parametrize('changes,expected',[
    ({},{'guid':'cast','spellID':205,'generation':7}),
    ({'queued_cast':True},None),
    ({'preemption':True},None),
    ({'target_change_pending':True},None),
    ({'observed_target':'other'},None),
    ({'observed_generation':8},None),
    ({'first_step_spell':143},None),
    ({'seen_observed_cast':True},None),
])
def test_adopted_cast_interleaving_stays_offline_and_blocks_queued_cast(changes,expected):
    """沿用公开起手不得与排队/抢占交错；只产生离线身份，无输入请求。"""
    assert adopted_cast_interleaving(_adopt_state(**changes))==expected

@pytest.mark.parametrize('changes,expected',[
    ({},143),
    ({'target':'changed'},'TARGET_CHANGED'),
    ({'generation':8},'GENERATION_CHANGED'),
    ({'binding':'other'},'BINDING_CHANGED'),
    ({'strategy_allowed':False},'STRATEGY_BLOCKED'),
    ({'now':10.75},None),
])
def test_followup_preempt_target_boundary_stays_offline(changes,expected):
    """followup 与目标变化交叠时只返回只读原因，不重发停止或候选。"""
    followup={'guid':'follow','spellID':143,'at':10,'target':'target',
              'generation':7,'entry':'entry','binding':'binding'}
    state={'followup':followup,'now':10.1,'target':'target','generation':7,
           'entry':'entry','binding':'binding','strategy_allowed':True}
    state.update(changes)
    assert followup_preempt_target_boundary(state)==expected

def test_new_offline_boundaries_are_not_imported_by_product_code():
    tek=Path(__file__).resolve().parents[1]/'tactic_echo_console'
    sources=[p for p in tek.rglob('*.py') if 'qt_prototype' not in p.parts]
    for path in sources:
        text=path.read_text(encoding='utf-8')
        if path.name=='offline_queue.py': continue
        assert 'offline_queue' not in text
