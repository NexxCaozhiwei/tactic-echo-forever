"""仅在无游戏和假 Dispatch 下对照原版 Runtime 的意图边界。"""
import sys
from pathlib import Path
from lupa.lua51 import LuaRuntime
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from offline_lifecycle import OfflineLifecycle, OfflineRetry, OfflineCooldowns, OfflineUsage, timing_phase, retry_decision, timing_window, combat_allowed, dispatch_fault_action
from list_loop import ListLoopRun


def _skill_group_frame(now,tick):
    actions=[{'kind':'spell','id':101,'key':1,'learned':True,'public_state':{
        'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}},
        {'kind':'spell','id':202,'key':2,'learned':True,'public_state':{
        'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}]
    return {'观察帧时间':now,'战斗':1,'移动':0,'环境观察原始页':{0:0,10:0},
        '技能属性目录':{101:{'source':'C_SpellBook','spellID':101,'passive':False},
                        202:{'source':'C_SpellBook','spellID':202,'passive':False}},
        '目标代次':7,'采集帧身份':{'session':3,'tick':tick,'observed_at':now},
        '施法事件观察':{'身份版本':2,'序号':tick,'事件':[]},
        '当前精确技能资格':{101:True,202:True},'动作目录':actions}

def test_suspend_preserves_and_stop_clears_intent_as_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={}, Dispatch={StopContinuous=function() end,Cancel=function() end,
      BlockDetail=function() return nil end,PolicyEvidence=function() return nil end}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime
    runtime.e=lua.eval('''{running=true,generation=1,index=1,receiptSerial=0,steps={},groupConsumed={},
      db={diagnostics={}},Pause=function(self) self.running=false end,Log=function() end}''')
    runtime.intent=True; runtime.state='running'
    runtime.PlayIntentSound=lua.eval('function() end')
    run=OfflineLifecycle(); run.start()
    tef.engine=runtime.e
    assert runtime.PreparePlanSave(runtime,runtime.e,False) is True
    run.save_plan()
    assert runtime.intent is run.intent is True
    runtime.e.running=True
    runtime.Suspend(runtime,'UNKNOWN_TEST'); run.suspend('UNKNOWN_TEST')
    assert runtime.intent is run.intent is True and runtime.state=='blocked'
    runtime.Stop(runtime,'RUNTIME_MANUAL_PAUSE'); run.stop()
    assert runtime.intent is run.intent is False and runtime.state=='paused'

def test_finished_group_restores_manual_parent_position_as_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,Custom={}},
      Profiles={},Dispatch={}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('''{generation=1,index=2,stepCasts=1,completed=true,running=false,
      Invalidate=function(self) self.generation=self.generation+1 end,
      LoopsParent=function() return false end,Log=function() end,
      groupRun={source='manual',steps={{spellID=10157},{spellID=10220}},index=1,count=0,completed=false,running=true}}''')
    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_FINISHED',True)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157,'repeatCount':1},{'spellID':10220,'repeatCount':1}]); run.start()
    assert run.begin_group([{'spellID':133,'repeatCount':1}],1)
    attempt=run.offer(133); run.sent(attempt,str(attempt.request)); run.receipt(attempt,True,str(attempt.request)); assert run.progress_group(target_valid=True)
    assert engine.index==run.index==2 and engine.stepCasts==run.step_casts==0
    assert engine.completed is run.completed is False

def test_group_save_restores_parent_count_without_advancing():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,Custom={}},Profiles={},Dispatch={}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('''{generation=1,Invalidate=function(self) self.generation=self.generation+1 end,Log=function() end,
      groupRun={source='manual',steps={{spellID=10157},{spellID=10220}},index=1,count=1,completed=false,running=true}}''')
    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_PLAN_SAVED',False)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157,'repeatCount':2},{'spellID':10220,'repeatCount':1}]); run.start()
    first=run.offer(10157); run.sent(first,str(first.request)); run.receipt(first,True,str(first.request))
    assert run.begin_group([{'spellID':133,'repeatCount':1}],1)
    run.save_plan()
    assert engine.index==run.index==1 and engine.stepCasts==run.step_casts==1

def test_apl_group_completion_marks_consumed_without_parent_advance():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,Custom={}},Profiles={},Dispatch={}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('''{generation=1,Invalidate=function(self) self.generation=self.generation+1 end,Log=function() end,
      groupRun={source='apl',row={},steps={{spellID=10157},{spellID=10220}},index=1,count=1,completed=false,running=true}}''')
    row=engine.groupRun.row
    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_FINISHED',True)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157,'repeatCount':2},{'spellID':10220,'repeatCount':1}]); run.start()
    first=run.offer(10157); run.sent(first,str(first.request)); run.receipt(first,True,str(first.request))
    assert run.begin_group([{'spellID':133,'repeatCount':1}],1,source='apl')
    attempt=run.offer(133); run.sent(attempt,str(attempt.request)); run.receipt(attempt,True,str(attempt.request)); assert run.progress_group(target_valid=True)
    assert engine.index==run.index==1 and engine.stepCasts==run.step_casts==1
    assert engine.groupConsumed[row] is run.group_consumed is True

def test_group_edge_policy_consumes_only_at_successful_completion():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,
      Custom={PolicyStamp=function() return 'stable' end,PolicySucceeded=function(self,e) e.policySucceeded=true end}},Profiles={},Dispatch={}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('''{generation=1,Invalidate=function(self) self.generation=self.generation+1 end,Log=function() end,
      LoopsParent=function() return false end,
      groupRun={source='manual',row={},policyStamp='stable',successful=true,steps={{spellID=10157},{spellID=10220}},index=1,count=0,completed=false,running=true}}''')
    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_FINISHED',True)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157},{'spellID':10220}]); run.start(); key=('entry','group')
    assert run.begin_group([{'spellID':133},{'spellID':116}],1,policy={'trigger':'edge','key':key})
    first=run.offer(133); run.sent(first,'g1'); run.receipt(first,True,'g1')
    assert run.policy.allowed(key,'edge',10157) is True
    second=run.offer(116); run.sent(second,'g2'); run.receipt(second,True,'g2'); assert run.progress_group(target_valid=True)
    assert engine.policySucceeded is True and run.policy.allowed(key,'edge',10157) is False


def test_multiround_apl_group_consumption_and_parent_edge_match_original_lua():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,
      Custom={PolicyStamp=function() return 'stable' end,
        PolicySucceeded=function(self,e) e.policySucceeded=true end}},Profiles={},Dispatch={}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('''(function()
      local row={spellID=101,behavior={trigger='edge'}}
      return {generation=1,Invalidate=function(self) self.generation=self.generation+1 end,
        Log=function() end,LoopsParent=function() return false end,
        groupConsumed={},groupRun={source='apl',row=row,policyStamp='stable',successful=false,
          round=2,steps={{spellID=101},{spellID=202}},index=2,count=0,completed=false,running=true},row=row}
      end)()''')
    parent={'spellID':101,'behavior':{'trigger':'edge'},
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}},
        'group':{'name':'两轮边沿组','rounds':2,'steps':{1:{'spellID':101},2:{'spellID':202}},
            'maintain':False,'adoptCurrentCast':False,'exit':'next'}}
    run=ListLoopRun(); assert run.arm({1:parent},'none')
    for tick,spell_id in enumerate((101,202,101,202),1):
        frame=_skill_group_frame(100.0+tick/10,tick)
        report=run.prepare(frame,frame['动作目录'],100.0+tick/10)
        assert report['status']=='CANDIDATE' and report['candidate']['spellID']==spell_id,report
        assert run.succeeded(report['candidate']['dispatch_index'])
        if tick==2:
            assert run.group_run['round']==2
            assert not run.last_group_terminal
            assert engine.groupConsumed[engine.row] is None and engine.policySucceeded is None
        if tick<4:
            assert ('group-entry',1) not in run.trigger_policy.consumed
    assert run.last_group_terminal['finished'] is True
    assert run.last_group_terminal['completed'] is True
    assert ('group-entry',1) in run.trigger_policy.consumed

    engine.groupRun.successful=True
    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_FINISHED',True)
    assert engine.groupConsumed[engine.row] is True
    assert engine.policySucceeded is True
    assert run.last_group_terminal['policy_consumed'] is True


def test_cancelled_group_restores_parent_without_group_or_policy_consumption():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,
      Custom={PolicyStamp=function() return 'stable' end,
        PolicySucceeded=function(self,e) e.policySucceeded=true end}},Profiles={},Dispatch={}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    row=lua.table()
    engine=lua.eval('''function(row) return {generation=1,index=2,steps={{spellID=901}},stepCasts=1,
      completed=false,running=true,usageProgress=nil,shootHandoff=nil,skipStreak=0,
      policySkipStreak=0,attackActivationStreak=0,groupConsumed={},
      Invalidate=function(self) self.generation=self.generation+1 end,Log=function() end,
          groupRun={source='apl',row=row,policyStamp='stable',successful=true,
            steps={{spellID=901}},index=1,count=0,completed=false,running=true,
            group={rounds=2,steps={{spellID=101},{spellID=202}}},
            round=2}} end''')(row)
    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_STOPPED',False)
    assert engine.groupRun is None and engine.index==1
    assert engine.steps[1].spellID==901 and engine.stepCasts==0
    assert engine.groupConsumed[row] is None and engine.policySucceeded is None

    now=100.1
    fields=_skill_group_frame(now,1)
    parent={'spellID':101,'behavior':{'trigger':'edge'},
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}},
        'group':{'name':'取消组','rounds':2,'steps':{1:{'spellID':101},2:{'spellID':202}},
            'maintain':False,'adoptCurrentCast':False,'exit':'next'}}
    run=ListLoopRun(); assert run.arm({1:parent},'none')
    report=run.prepare(fields,fields['动作目录'],now)
    assert report['status']=='CANDIDATE' and run.succeeded(1)
    run.stop('内部异常')
    terminal=run.last_group_terminal
    assert run.group_run is None and run.index==1
    assert terminal['cancelled'] is True and terminal['finished'] is False
    assert terminal['completed'] is False and terminal['policy_consumed'] is False
    assert ('group-entry',1) not in run.trigger_policy.consumed


def test_skill_group_pause_preserves_progress_and_reset_restores_parent_like_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false,Invalidated=function() end},
      Dispatch={StopContinuous=function() end,Cancel=function() end},Research={Invalidate=function() end},
      APL={Invalidate=function() end,IsActive=function() return false end,Custom={}},Profiles={}}''')
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    load((root/'Sequence.lua').read_text(encoding='utf-8'),tef)
    load((root/'SequenceUsage.lua').read_text(encoding='utf-8'),tef)
    load((root/'SkillGroups.lua').read_text(encoding='utf-8'),tef)
    engine=lua.eval('''function(E) return setmetatable({generation=4,index=2,stepCasts=1,completed=false,running=true,
      associations={},associationCount=0,seen={},seenCount=0,session=1,
      steps={{spellID=101},{spellID=202}},groupRun={round=2,index=2,count=1,
        steps={{spellID=303},{spellID=404}},successful=true},
      Invalidate=function(self) self.generation=self.generation+1; self.associations={}; self.associationCount=0 end,
      Log=function() end},{__index=E}) end''')(tef.Engine)
    tef.Engine.Pause(engine)
    assert engine.running is False and engine.groupRun is not None
    assert engine.groupRun.round==2 and engine.groupRun.index==2 and engine.groupRun.count==1
    tef.Engine.Resume(engine)
    assert engine.running is True and engine.groupRun.round==2 and engine.groupRun.index==2

    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_RESET',False)
    tef.Engine.Reset(engine)
    assert engine.groupRun is None and engine.index==1 and engine.stepCasts==0

    model=OfflineLifecycle(); assert model.set_sequence([{'spellID':101},{'spellID':202}]); model.start()
    assert model.begin_group([{'spellID':303},{'spellID':404}],2)
    first=model.offer(303); assert model.sent(first,'pause-1') and model.receipt(first,True,'pause-1')
    assert model.group is not None and model.index==2
    model.suspend('测试暂停')
    assert model.group is not None and model.index==2
    assert model.start() and model.group is not None and model.index==2
    model.edit()
    assert model.group is None and model.index==1 and model.step_casts==0

def test_group_target_policy_is_not_consumed_when_stamp_changes():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,
      Custom={PolicyStamp=function() return 'GUID:new' end,PolicySucceeded=function(self,e) e.policySucceeded=true end}},Profiles={},Dispatch={}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('''{generation=1,Invalidate=function(self) self.generation=self.generation+1 end,Log=function() end,
      LoopsParent=function() return false end,
      groupRun={source='manual',row={},policyStamp='GUID:old',successful=true,steps={{spellID=10157},{spellID=10220}},index=1,count=0,completed=false,running=true}}''')
    tef.SkillGroups.Restore(tef.SkillGroups,engine,'GROUP_FINISHED',True)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157},{'spellID':10220}]); run.start(); key=('entry','group')
    assert run.begin_group([{'spellID':133}],1,policy={'trigger':'target','key':key,'target':'GUID:old'})
    attempt=run.offer(133); run.sent(attempt,'g1'); run.target_changed(True,False,'GUID:new'); run.receipt(attempt,True,'g1'); assert run.progress_group(target_valid=True)
    assert engine.policySucceeded is None and run.policy.allowed(key,'target',10157,target='GUID:old') is True

def test_group_round_progress_requires_refresh_like_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={Call=function() return true,'target' end,Identity=function(v) return v end},
      UI={settingsOpen=false},Runtime={ReplaceRecommendation=function(self) self.e.generation=self.e.generation+1; return true end},
      APL={State={Boolean=function(path) return path=='UnitExists' end}}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('''{generation=3,usageTargetSerial=0,index=1,stepCasts=1,completed=true,running=false,
      RecommendationLocked=function() return false end,Log=function() end,
      groupRun={targetSerial=0,round=1,group={rounds=2,maintain=false,steps={{spellID=133}}}}}''')
    tef.Runtime.e=engine
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157}]); run.start(); run.begin_group([{'spellID':133}],2)
    attempt=run.offer(133); run.sent(attempt,'g1'); run.receipt(attempt,True,'g1')
    assert run.completed and run.group['round']==1
    tef.SkillGroups.Refresh(tef.SkillGroups,engine,'progress'); assert run.progress_group(target_valid=True)
    assert engine.groupRun['round']==run.group['round']==2 and engine.index==run.index==1
    assert engine.completed is run.completed is False

@pytest.mark.parametrize('allowed,exit_mode',[(None,'next'),(False,'next'),(False,'stop'),(True,'next')])
def test_group_maintain_unknown_and_exit_match_original(allowed,exit_mode):
    lua=LuaRuntime(unpack_returned_tuples=True); lua.globals().allowed=allowed
    tef=lua.eval('''{Safety={Call=function() return true,'target' end,Identity=function(v) return v end},
      UI={settingsOpen=false},Runtime={Stop=function(self) self.stopped=true end},
      APL={State={Boolean=function(path) return path=='UnitExists' end}}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SkillGroups.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    tef.SkillGroups.KeepAllowed=lua.eval('function() return allowed end')
    tef.SkillGroups.Restore=lua.eval('function(self,e,reason) e.restored=reason; e.groupRun=nil end')
    engine=lua.eval('''{usageTargetSerial=0,completed=false,RecommendationLocked=function() return false end,
      groupRun={targetSerial=0,round=1,group={rounds=1,maintain=true,exit='next'}}}''')
    engine.groupRun.group.exit=exit_mode
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157},{'spellID':10220}]); run.start(); assert run.begin_group([{'spellID':133}],1,maintain=True,exit_mode=exit_mode)
    tef.SkillGroups.Refresh(tef.SkillGroups,engine,'progress'); run.progress_group(target_valid=True,keep_allowed=allowed)
    assert (engine.groupRun is None)==(run.group is None)
    assert engine.groupPolicyBlocked==run.group_blocked
    assert (tef.Runtime.stopped is True)==(not run.intent)

def test_world_auto_start_only_on_first_world_entry():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Dispatch={StopContinuous=function() end,Cancel=function() end}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime
    runtime.e=lua.eval('''{running=false,generation=1,index=1,steps={},groupConsumed={},
      db={diagnostics={},dispatch={autoStart=true,gateKey1=''}},ClearUsage=function() end,
      Pause=function(self) self.running=false end,Log=function() end}''')
    runtime.PlayIntentSound=lua.eval('function() end')
    runtime.SetIntent=lua.eval('function(self,enabled,reason) self.intent=enabled; self.testreason=reason; return true end')
    run=OfflineLifecycle()
    runtime.World(runtime); run.world(auto_start=True)
    assert runtime.intent is run.intent is True and runtime.testreason=='RUNTIME_AUTO_WORLD' and not run.manual_intent
    runtime.World(runtime); run.world(auto_start=True)
    assert runtime.intent is run.intent is False

def test_world_change_restores_running_group_before_pause():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Dispatch={StopContinuous=function() end,Cancel=function() end},
      APL={Invalidate=function() end,Custom={}},Profiles={}}''')
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'; load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    load((root/'Runtime.lua').read_text(encoding='utf-8'),tef); load((root/'SkillGroups.lua').read_text(encoding='utf-8'),tef)
    runtime=tef.Runtime; runtime.intent=True; runtime.worldSeen=True; runtime.PlayIntentSound=lua.eval('function() end')
    engine=lua.eval('''{generation=3,index=1,stepCasts=0,completed=false,running=true,groupConsumed={},
      db={diagnostics={},dispatch={autoStart=false}},ClearUsage=function(self) self.usageProgress=nil end,
      Invalidate=function(self) self.generation=self.generation+1 end,
      Pause=function(self) self.running=false; self:Invalidate() end,Log=function() end,
      groupRun={source='manual',steps={{spellID=10157},{spellID=10220}},index=1,count=0,completed=false,running=true}}''')
    runtime.e=engine; tef.engine=engine
    run=OfflineLifecycle(); run.set_sequence([{'spellID':10157},{'spellID':10220}]); run.start(); run.world_seen=True; run.begin_group([{'spellID':133}],1)
    runtime.World(runtime); run.world()
    assert engine.groupRun is None and run.group is None and engine.index==run.index==1
    assert engine.generation==run.generation==5 and runtime.intent is run.intent is False

def test_retry_clock_and_generation_against_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={Field=function(t,k) return t[k] end},
      APL={IsActive=function() return false end,State={Time=function() return clock end}}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime; runtime.e=lua.eval('{generation=2,index=1,receiptSerial=4,db={dispatch={retryDelay=0.15}}}')
    runtime.intent=True; lua.globals().clock=10
    runtime.DeferRetry(runtime)
    retry=OfflineRetry(); identity=(2,1,4); retry.defer(True,identity,10,0.15)
    lua.globals().clock=None
    assert runtime.RetryReady(runtime)==retry.ready(identity,None)
    lua.globals().clock=10.1
    assert runtime.RetryReady(runtime)==retry.ready(identity,10.1)
    runtime.e.generation=3
    assert runtime.RetryReady(runtime) is True and retry.ready((3,1,4),10.1)==(True,None)

def test_retry_wait_retires_when_engine_identity_changes():
    lua=LuaRuntime(unpack_returned_tuples=True); lua.globals().clock=10
    tef=lua.eval('''{Safety={Field=function(t,k) return t[k] end},
      APL={IsActive=function() return false end,State={Time=function() return clock end}}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime; runtime.e=lua.eval('{generation=2,index=1,receiptSerial=4,db={dispatch={retryDelay=0.15}}}'); runtime.intent=True
    runtime.DeferRetry(runtime); retry=OfflineRetry(); retry.defer(True,('engine-a',2,1,4),10,.15)
    runtime.e=lua.eval('{generation=2,index=1,receiptSerial=4,db={dispatch={retryDelay=0.15}}}')
    assert runtime.RetryReady(runtime) is True and retry.ready(('engine-b',2,1,4),10)==(True,None)

def test_target_change_during_initiation_preserves_pending_receipt():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},APL={Invalidate=function() end},
      Dispatch={Cancel=function() end,HasCurrentInitiation=function() return true end,CastIdle=function() return false end}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime; runtime.intent=True
    runtime.e=lua.eval('{generation=1,index=1,steps={},db={},Log=function() end}')
    run=OfflineLifecycle(); run.start(); attempt=run.offer(10157); run.sent(attempt,str(attempt.request))
    runtime.TargetChanged(runtime); run.target_changed(True,False)
    assert runtime.intent is run.intent is True and runtime.e.finishOldTargetReceipt is True
    assert runtime.targetChangePending is run.target_pending is True and runtime.reason==run.blocked
    assert run.receipt(attempt,True,str(attempt.request)) and run.target_reconciled()

def test_internal_cooldown_history_and_saturation_against_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('{Safety={},Engine={},APL={State={Time=function() return clock end}}}')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SequenceUsage.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.table(); cooldown=OfflineCooldowns(); lua.globals().clock=10
    record=tef.Engine.MarkInternalCooldownSuccess; ready=tef.Engine.InternalCooldownReady
    assert record(engine,10157,'one') is cooldown.record(10157,'one',10) is True
    assert record(engine,10157,'one') is cooldown.record(10157,'one',10) is False
    for now in (None,9,10,11,13):
        lua.globals().clock=now
        assert ready(engine,10157,3) is cooldown.ready(10157,3,now)
    lua.globals().clock=20
    for sid in range(1,129):
        record(engine,sid,'id-'+str(sid)); cooldown.record(sid,'id-'+str(sid),20)
    assert ready(engine,9999,3) is cooldown.ready(9999,3,20) is None

def test_observed_cooldown_unknown_guid_and_retired_identity_against_original():
    lua=LuaRuntime(unpack_returned_tuples=True); lua.execute('function issecretvalue(v) return false end; clock=10')
    tef=lua.eval('{Engine={},APL={State={Time=function() return clock end}}}')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'SequenceUsage.lua').read_text(encoding='utf-8'),tef)
    engine=lua.eval('function(E) return setmetatable({seen={},associations={},UsesInternalCooldown=function() return true end,Log=function() end},{__index=E}) end')(tef.Engine)
    model=OfflineCooldowns()
    engine.ObserveInternalCooldownSuccess(engine,'player',None,10157); model.observe('player',10157,None,True,10)
    assert engine.InternalCooldownReady(engine,10157,3) is model.ready(10157,3,10) is None
    engine.seen['retired']='retired'
    engine.ObserveInternalCooldownSuccess(engine,'player','retired',10157); model.observe('player',10157,'retired',True,10,retired=True)
    assert engine.InternalCooldownReady(engine,10157,3) is model.ready(10157,3,10) is None
    engine.ObserveInternalCooldownSuccess(engine,'player','valid',10157); model.observe('player',10157,'valid',True,10)
    assert engine.InternalCooldownReady(engine,10157,3) is model.ready(10157,3,10) is False

def test_exact_success_history_saturation_against_original():
    lua=LuaRuntime(unpack_returned_tuples=True); lua.globals().clock=10
    tef=lua.eval('{Safety={},Engine={},APL={State={Time=function() return clock end}}}')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/SequenceUsage.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    engine=lua.eval('function(E) return setmetatable({},{__index=E}) end')(tef.Engine)
    run=OfflineLifecycle()
    assert engine.StrategySucceeded(engine,999)==run.strategy_succeeded(999)==False
    for sid in range(1,130):
        engine.MarkStrategySuccess(engine,sid,'s'+str(sid)); run._mark_success(sid,'s'+str(sid),10)
    assert engine.StrategySucceeded(engine,1) is run.strategy_succeeded(1) is True
    assert engine.StrategySucceeded(engine,999) is run.strategy_succeeded(999) is None

def test_timing_diagnostics_against_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},APL={IsActive=function() return apl_active end},
      Dispatch={HasCurrentInitiation=function(self) return self.initiation end,
      ChannelTailAllowed=function(self) return self.tail end}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime; dispatch=tef.Dispatch; timing=tef.DispatchTiming
    for intent,queue,retry,channel,tail,initiation,pending,state,reason,apl in [
        (False,False,False,False,False,False,False,'paused','',False),
        (True,True,False,False,False,False,False,'running','',False),
        (True,False,True,False,False,False,False,'running','',True),
        (True,False,False,True,True,False,False,'running','',False),
        (True,False,False,True,False,False,False,'running','',False),
        (True,False,False,False,False,True,False,'running','CONTINUOUS_CAST_PRESENT_OR_UNKNOWN',False),
        (True,False,False,False,False,True,False,'running','',False),
        (True,False,False,False,False,False,True,'running','',False),
        (True,False,False,False,False,False,False,'blocked','',True),
        (True,False,False,False,False,False,False,'running','',False)]:
        runtime.intent=intent; runtime.state=state; runtime.reason=reason; runtime.retryWait=lua.table() if retry else None; runtime.retryClass='REEVALUATE' if retry else None
        dispatch.castQueue=lua.table() if queue else None; dispatch.channelInputLock=lua.table() if channel else None; dispatch.tail=tail; dispatch.initiation=initiation; dispatch.pending=lua.table() if pending else None
        lua.globals().apl_active=apl
        assert timing.Phase(timing)==timing_phase(intent=intent,queue=queue,retry=retry,channel=channel,channel_tail=tail,initiation=initiation,pending=pending,state=state,reason=reason)
        assert timing.RetryDecision(timing)==retry_decision(initiation=initiation,retry=retry,retry_class='REEVALUATE' if retry else None,intent=intent,state=state,apl=apl,pending=pending)

def test_timing_window_calculation_against_original():
    import pytest
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      C_CVar={GetCVar=function() return cvar end}
      function GetNetStats() return 0,0,30,world end''')
    tef=lua.eval('{APL={State={Time=function() return 10 end}},engine={generation=1,db={dispatch={}}}}')
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef)
    load((root/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    for client,lead,mode,channel,compensate,cap,world in [
        (.4,.2,'custom',False,True,.15,100),(.4,.2,'custom',False,False,.15,100),
        (.8,.2,'client',False,True,.15,100),(.4,.05,None,True,True,.15,100),
        (.2,.4,'custom',False,True,.03,200),(.4,0,'custom',False,True,.15,100),
        (0,.2,'custom',False,True,.15,100),(.4,.6,'custom',False,True,.15,100)]:
        lua.globals().cvar=str(int(client*1000)); lua.globals().world=world
        options=tef.engine.db.dispatch; options.castQueueLead=lead; options.channelTailLead=lead; options.queueWindowMode=mode; options.latencyCompensation=compensate; options.latencyAllowanceMax=cap
        tef.Dispatch.networkTiming=None
        result=tef.Dispatch.TimingWindow(tef.Dispatch,channel)
        actual=result[0] if isinstance(result,tuple) else result
        expected=timing_window(client,lead,mode=mode,channel=channel,compensate=compensate,cap=cap,world_ms=world)
        if expected is None: assert actual is None
        else: assert actual==pytest.approx(expected)

def test_combat_gate_manual_and_automatic_intent_against_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('{Safety={},Maintenance={OutsideAllowed=function() return maintenance_allowed end}}')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime; engine=lua.eval('{db={dispatch={mode="manual"}}}'); runtime.e=engine; tef.engine=engine
    runtime.GatePullWindowOpen=lua.eval('function() return pull_open end')
    for combat,intent,manual,mode,shot,gate,pull,maintenance in [
        (True,False,False,'auto',False,None,False,False),(None,True,True,'manual',False,None,False,False),
        (False,True,True,'manual',False,None,False,False),(False,True,False,'manual',False,None,False,False),
        (False,True,True,'auto',False,None,False,False),(False,False,False,'auto',True,None,False,False),
        (False,True,False,'auto',False,'opened',True,False),(False,True,False,'auto',False,None,False,True)]:
        runtime.intent=intent; runtime.maintenanceManual=manual; runtime.hudShot=lua.table() if shot else None; runtime.gateRound=gate; engine.db.dispatch.mode=mode
        lua.globals().pull_open=pull; lua.globals().maintenance_allowed=maintenance
        assert runtime.CombatAllowed(runtime,engine,combat) is combat_allowed(combat,same_engine=True,intent=intent,manual=manual,mode=mode,hud_shot=shot,gate_round=gate,pull_window=pull,maintenance_allowed=maintenance)

def test_dispatch_fault_classification_matches_original():
    lua=LuaRuntime(unpack_returned_tuples=True); tef=lua.eval('{Safety={},engine={}}')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Runtime.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    runtime=tef.Runtime; runtime.e=tef.engine
    runtime.Suspend=lua.eval('function(self) self.outcome="SUSPEND_RETRY" end')
    runtime.DeferRetry=lua.eval('function() end'); runtime.Fault=lua.eval('function(self) self.outcome="FATAL" end')
    for reason in ('CONTINUOUS_FAILURE_STOP','OTHER_FATAL'):
        runtime.outcome=None; runtime.OnDispatchFault(runtime,reason)
        assert runtime.outcome==dispatch_fault_action(reason,True)
    runtime.outcome=None; runtime.e=lua.table(); runtime.OnDispatchFault(runtime,'OTHER_FATAL')
    assert runtime.outcome is None and dispatch_fault_action('OTHER_FATAL',False)=='IGNORE'

def test_manual_usage_target_and_combat_eligibility_against_original():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function InCombatLockdown() return combat end
      function UnitExists() return exists end
      function UnitGUID() return guid end''')
    tef=lua.eval('''{Engine={},APL={Custom={PolicyIdentities={}}},Recommendation={Source=function() return 'manual' end}}''')
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'; load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'SequenceUsage.lua').read_text(encoding='utf-8'),tef)
    engine=lua.eval('function(E) return setmetatable({generation=1,index=1,receiptSerial=0,usageTargetSerial=0,steps={{usagePolicy="target"}}},{__index=E}) end')(tef.Engine)
    run=OfflineUsage(); lua.globals().combat=False; lua.globals().exists=True; lua.globals().guid='one'
    allowed,_,context=engine.UsageEligibility(engine,1); result,py_context=run.eligible('target','row',1,False,target_exists=True,target_guid='one')
    assert allowed is result is True and context.target==py_context['target']=='GUID:one'
    engine.MarkUsage(engine,context); run.mark(py_context)
    assert engine.UsageEligibility(engine,1)[0] is run.eligible('target','row',1,False,target_exists=True,target_guid='one')[0] is False
    engine.usageTargetSerial=1; lua.globals().guid='two'
    assert engine.UsageEligibility(engine,1)[0] is run.eligible('target','row',1,False,target_exists=True,target_guid='two',selection=1)[0] is True
    lua.globals().combat=None
    assert engine.UsageEligibility(engine,1)[0] is run.eligible('target','row',1,None,target_exists=True,target_guid='two',selection=1)[0] is None

def test_target_identity_fallback_stays_stable_until_selection_changes():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
      function UnitExists() return true end
      function UnitGUID() return guid end''')
    tef=lua.eval('{Engine={},APL={}}'); root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'SequenceUsage.lua').read_text(encoding='utf-8'),tef)
    engine=lua.eval('function(E) return setmetatable({generation=1,usageTargetSerial=0},{__index=E}) end')(tef.Engine)
    run=OfflineUsage(); lua.globals().guid=None
    assert engine.UsageTargetIdentity(engine)==run.target_identity(True,None,0)=='SELECTION:0'
    lua.globals().guid='visible'
    assert engine.UsageTargetIdentity(engine)==run.target_identity(True,'visible',0)=='SELECTION:0'
    engine.usageTargetSerial=1
    assert engine.UsageTargetIdentity(engine)==run.target_identity(True,'visible',1)=='GUID:visible'

def test_combat_usage_epoch_preserves_unknown_and_resets_after_exit():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('function issecretvalue(v) return false end; function InCombatLockdown() return combat end')
    tef=lua.eval('{Engine={},APL={Custom={PolicyIdentities={}}},Recommendation={Source=function() return "manual" end}}')
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'; load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    load((root/'Safety.lua').read_text(encoding='utf-8'),tef); load((root/'SequenceUsage.lua').read_text(encoding='utf-8'),tef)
    engine=lua.eval('function(E) return setmetatable({generation=1,index=1,receiptSerial=0,steps={{usagePolicy="combat"}}},{__index=E}) end')(tef.Engine)
    run=OfflineUsage(); lua.globals().combat=True
    allowed,_,context=engine.UsageEligibility(engine,1); result,py_context=run.eligible('combat','row',1,True)
    assert allowed is result is True; engine.MarkUsage(engine,context); run.mark(py_context)
    lua.globals().combat=None
    assert engine.UsageEligibility(engine,1)[0] is run.eligible('combat','row',1,None)[0] is None
    lua.globals().combat=False
    assert engine.UsageEligibility(engine,1)[0] is run.eligible('combat','row',1,False)[0] is True
    assert engine.usage.epoch==run.epoch==2
