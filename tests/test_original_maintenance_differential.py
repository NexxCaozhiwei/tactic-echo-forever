"""合成公开结果对照原增益选择；不产生输入。"""
import sys
from pathlib import Path
import pytest
from lupa.lua51 import LuaRuntime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from offline_maintenance import OfflineMaintenance
from offline_lifecycle import OfflineLifecycle

@pytest.mark.parametrize('first,second,first_done,combat,manual,locked',[
    (True,True,False,True,True,False),(True,False,False,True,True,False),
    (None,True,False,True,True,False),(True,True,True,True,True,False),
    (False,False,True,True,True,True),(True,True,False,False,False,False),
    (True,True,False,False,True,False),(True,True,False,None,True,False),
])
def test_emergency_order_rearm_and_gate_match_original(first,second,first_done,combat,manual,locked):
    lua=LuaRuntime(unpack_returned_tuples=True); lua.globals().combat=combat
    tef=lua.eval('''{Safety={},ConditionSampleInterval=.05,UI={settingsOpen=false},
      Runtime={maintenanceManual=true,ReplaceRecommendation=function() return true end},
      APL={State={revision=0,Boolean=function() return combat end,Time=function() return 10 end},
        Custom={Check=function(self,state,row) return row.allowed,'synthetic' end},
        Trace={Record=function() end}}}''')
    tef.Runtime.maintenanceManual=manual; tef.UI.settingsOpen=locked
    rows={1:{'spellID':10157,'allowed':first},2:{'spellID':10220,'allowed':second,'behavior':{'emergency':True}}}
    lrows=lua.table_from(rows,recursive=True)
    engine=lua.eval('''{generation=1,receiptSerial=0,index=1,stepCasts=0,completed=false,running=false,
      classToken='MAGE',scene='single',steps={},RecommendationLocked=function() return false end,Log=function() end}''')
    engine.db=lua.table_from({'maintenance':lua.table_from({'MAGE':lua.table_from({'enabled':True,'rows':lrows})})})
    engine.maintenanceDone=lua.table_from({10157:True} if first_done else {})
    engine.maintenanceSnapshot=lua.table_from({'sampledAt':10,'generation':1,'receiptSerial':0,'revision':0,'actions':lua.table_from({'custom_1':lua.table_from({'name':'one'}),'custom_2':lua.table_from({'name':'two'})})})
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Maintenance.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    tef.Maintenance.BuffSpell=lua.eval('function() return true end')
    tef.Maintenance.Refresh(tef.Maintenance,engine)
    model=OfflineMaintenance()
    if first_done: model.succeeded(10157,exact=True)
    candidate,_=model.select(rows,{1:first,2:second},{10157:True,10220:True},enabled=True,combat=combat,manual=manual,locked=locked)
    original=engine.aplCandidate
    assert (original.spellID if original else None)==(candidate['spellID'] if candidate else None)
    assert bool(engine.maintenanceDone[10157])==(10157 in model.done)

def test_successful_maintenance_restores_parent_without_advancing():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},APL={Invalidate=function() end,
      Custom={CurrentPolicyRow=function(self,e) return e.currentRow end}}}''')
    engine=lua.eval('''{generation=4,index=1,stepCasts=0,completed=false,running=true,maintenanceActive=true,
      currentRow={},steps={{spellID=10157}},Log=function() end,
      Invalidate=function(self) self.generation=self.generation+1 end,
      maintenanceBase={steps={{spellID=205},{spellID=143}},index=2,stepCasts=1,completed=false,running=true}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Maintenance.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143,'repeatCount':2}]); run.start()
    run.index=2; run.step_casts=1; run.generation=3; assert run.begin_maintenance(10157)
    attempt=run.offer(10157); assert run.sent(attempt,'buff') and run.receipt(attempt,True,'buff')
    tef.Maintenance.Succeeded(tef.Maintenance,engine,10157)
    tef.Maintenance.Restore(tef.Maintenance,engine); assert run.restore_maintenance()
    assert engine.maintenanceDone[10157] is True and 10157 in run.maintenance.done
    assert engine.index==run.index==2 and engine.stepCasts==run.step_casts==1 and engine.generation==run.generation==5

def test_emergency_exit_restores_parent_group_only_after_exact_success():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},Runtime={internal=false},SkillGroups={Restore=function(self,e,reason) e.groupRestored=reason; e.groupRun=nil end},
      APL={Invalidate=function() end,Custom={CurrentPolicyRow=function(self,e) return e.currentRow end}}}''')
    engine=lua.eval('''{generation=4,index=1,stepCasts=0,completed=false,running=true,maintenanceActive=true,groupRun={},
      currentRow={behavior={emergency=true,after='exit'}},steps={{spellID=10157}},Log=function() end,
      Invalidate=function(self) self.generation=self.generation+1 end,
      maintenanceBase={steps={{spellID=133}},index=1,stepCasts=0,completed=false,running=true}}''')
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Maintenance.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143}]); run.start(); run.begin_group([{'spellID':133}],1)
    assert run.begin_maintenance(10157,{'emergency':True,'after':'exit'})
    attempt=run.offer(10157); assert run.sent(attempt,'buff') and run.receipt(attempt,True,'buff')
    tef.Maintenance.Succeeded(tef.Maintenance,engine,10157); tef.Maintenance.Restore(tef.Maintenance,engine); run.restore_maintenance()
    assert engine.groupRestored=='GROUP_EMERGENCY_EXIT' and run.group is None and run.index==2

def test_maintenance_select_success_and_parent_restore_end_to_end():
    lua=LuaRuntime(unpack_returned_tuples=True)
    tef=lua.eval('''{Safety={},ConditionSampleInterval=.05,UI={settingsOpen=false},
      Runtime={maintenanceManual=true,ReplaceRecommendation=function(self,rows)
        self.e.steps=rows; self.e.index=1; self.e.stepCasts=0; self.e.generation=self.e.generation+1; return true end},
      APL={Invalidate=function() end,State={revision=0,Boolean=function() return true end,Time=function() return 10 end},
      Custom={Check=function(self,state,row) return row.allowed,'synthetic' end,CurrentPolicyRow=function(self,e) return e.currentRow end},
      Trace={Record=function() end}}}''')
    rows={1:{'spellID':10157,'allowed':True}}
    engine=lua.eval('''{generation=3,receiptSerial=0,index=2,stepCasts=1,completed=false,running=true,
      classToken='MAGE',scene='single',steps={{spellID=205},{spellID=143}},
      RecommendationLocked=function() return false end,Invalidate=function(self) self.generation=self.generation+1 end,Log=function() end}''')
    tef.Runtime.e=engine
    lrows=lua.table_from(rows,recursive=True); engine.currentRow=lrows[1]
    engine.db=lua.table_from({'maintenance':lua.table_from({'MAGE':lua.table_from({'enabled':True,'rows':lrows})})})
    def snapshot(serial,generation): return lua.table_from({'sampledAt':10,'generation':generation,'receiptSerial':serial,'revision':0,'actions':lua.table_from({'custom_1':lua.table_from({'name':'buff'})})})
    engine.maintenanceSnapshot=snapshot(0,3)
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever/Maintenance.lua').read_text(encoding='utf-8')
    lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')(source,tef)
    tef.Maintenance.BuffSpell=lua.eval('function() return true end')
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143,'repeatCount':2}]); run.start(); run.index=2; run.step_casts=1; run.generation=3
    tef.Maintenance.Refresh(tef.Maintenance,engine)
    candidate,_=run.refresh_maintenance(rows,{1:True},{10157:True},enabled=True,combat=True,manual=True)
    assert candidate['spellID']==engine.aplCandidate.spellID==10157 and engine.generation==run.generation==4
    attempt=run.offer(10157); run.sent(attempt,'buff'); assert run.receipt(attempt,True,'buff')
    tef.Maintenance.Succeeded(tef.Maintenance,engine,10157); engine.receiptSerial=1; engine.maintenanceSnapshot=snapshot(1,4)
    tef.Maintenance.Refresh(tef.Maintenance,engine)
    run.refresh_maintenance(rows,{1:True},{10157:True},enabled=True,combat=True,manual=True)
    assert engine.maintenanceActive is None and run.maintenance_active is False
    assert engine.index==run.index==2 and engine.stepCasts==run.step_casts==1 and engine.generation==run.generation==5
