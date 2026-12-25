"""合成玩家施法事件，直接对照原 Sequence 与离线生命周期模型。"""
import sys
from pathlib import Path
from lupa.lua51 import LuaRuntime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from offline_lifecycle import OfflineLifecycle
from offline_queue import promote_queued_round

ROOT=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
MODULES=('Config.lua','Safety.lua','ActionSources.lua','APL/Packs/Mage/Abilities.lua','APL/Packs/Mage/Talents.lua','APL/TalentState.lua','APL/Registry.lua','APL/PublicConditions.lua','APL/Custom.lua','APL/RankResolver.lua','APL/Packs/Mage/BuildSelector.lua','APL/State.lua','APL/Conditions.lua','APL/Trace.lua','APL/Packs/Mage/Mage60.lua','APL/Packs/Mage/Rules.lua','APL/Engine.lua','SkillGroups.lua','Sequence.lua','SequenceUsage.lua','HudStyles.lua','Profiles.lua','Recommendation.lua','Maintenance.lua','Research.lua','PlanShare.lua')

def original_environment():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''function issecretvalue(v) return false end
    function UnitClass() return '法师','MAGE' end
    C_Spell={GetSpellInfo=function(id) return {name='spell'..id} end,GetSpellTexture=function() return 123 end,
    GetSpellLossOfControlCooldownInfo=function() return {isActive=false} end,
    IsSpellInRange=function() return true end,IsSpellUsable=function() return true,false end}''')
    tef=lua.table(); load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f("Tactic Echo Forever",t) end')
    for name in MODULES: load((ROOT/name).read_text(encoding='utf-8'),tef)
    tef.ActionSources.Clear(tef.ActionSources)
    return lua,tef

def test_fixed_sequence_events_match_original():
    lua,tef=original_environment()
    original=tef.Engine.New(tef.StandardConfig or tef.Config)
    original.Start(original)
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':sid,'repeatCount':1} for sid in (205,143,2136,5143)]); run.start()
    assert original.generation==run.generation
    failed=run.offer(205); assert run.sent(failed,str(failed.request))
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player','failed-1',205)
    original.Handle(original,original.generation,'UNIT_SPELLCAST_FAILED','player','failed-1',205)
    assert run.receipt(failed,False,str(failed.request))
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player','failed-1',205)
    assert not run.receipt(failed,True,str(failed.request)) and original.index==run.index==1
    paused=run.offer(205); assert run.sent(paused,str(paused.request))
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player','paused-1',205)
    original.Pause(original); run.suspend('临时阻断')
    assert original.generation==run.generation
    # 原版接受普通 Engine Resume；实验版在已看到起手但缺少终态时要求人工核查。
    assert not run.start() and run.pending_review is not None
    assert run.manual_review_recover(confirmed=True)
    original.Resume(original); run.start()
    assert original.generation==run.generation
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player','paused-1',205)
    assert not run.receipt(paused,True,str(paused.request)) and original.index==run.index==1
    for i,sid in enumerate((205,143,2136,5143),1):
        identity=run.offer(sid); assert identity and run.sent(identity,str(identity.request))
        guid='offline-'+str(i)
        original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player',guid,sid)
        original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player',guid,sid)
        assert run.receipt(identity,True,str(identity.request))
        assert original.index==run.index and original.completed is run.completed
        original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player',guid,sid)
        assert not run.receipt(identity,True,str(identity.request)) and original.index==run.index

def test_repeated_step_counts_and_completion_match_original():
    lua,tef=original_environment()
    config=lua.table_from({1:{'name':'a','spellID':205,'matchIDs':{1:205},'repeatCount':2},2:{'name':'b','spellID':143,'matchIDs':{1:143},'repeatCount':1}},recursive=True)
    original=tef.Engine.New(config); original.Start(original)
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':205,'repeatCount':2},{'spellID':143,'repeatCount':1}]); run.start()
    for i,sid in enumerate((205,205,143),1):
        identity=run.offer(sid); assert identity and run.sent(identity,str(identity.request))
        guid='repeat-'+str(i)
        original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player',guid,sid)
        original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player',guid,sid)
        assert run.receipt(identity,True,str(identity.request))
        assert original.index==run.index and original.stepCasts==run.step_casts and original.completed is run.completed


def test_manual_success_and_exact_strategy_success_keep_separate_original_histories():
    lua,tef=original_environment()
    lua.globals().clock=10.0
    tef.APL.State.Time=lua.eval('function() return clock end')
    original=tef.Engine.New(tef.StandardConfig or tef.Config)
    original.classToken='MAGE'; original.scene='single'
    original.db.apl=lua.eval("{custom={MAGE={single={{spellID=205,strategies={{mode='use',conditions={{kind='internalCooldown',threshold=5}}}}}}}}}")
    original.Start(original)
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':205,'repeatCount':1}]); run.start()
    assert original.UsesInternalCooldown(original,205)

    # 原版 Bootstrap 在派发状态机之前观察玩家成功；这只更新人工内置 CD。
    original.ObserveInternalCooldownSuccess(original,'player','manual-cast',205)
    run.observe_spell_success('player',205,'manual-cast',True,10.0)
    assert original.InternalCooldownReady(original,205,5) is False
    assert original.StrategySucceeded(original,205) is False
    offline=run.strategy_state([205],[(205,5)],10.0)
    assert offline['internal_cooldown_ready'][(205,5)] is False and offline['succeeded'][205] is False

    # 只有序列正式接纳的精确成功才进入 succeeded 历史。
    lua.globals().clock=11.0
    original.MarkStrategySuccess(original,205,'accepted-cast')
    attempt=run.offer(205); assert attempt and run.sent(attempt,'accepted-cast')
    assert run.receipt(attempt,True,'accepted-cast',11.0)
    assert original.StrategySucceeded(original,205) is True
    offline=run.strategy_state([205],[(205,5)],11.0)
    assert offline['succeeded'][205] is True and offline['internal_cooldown_ready'][(205,5)] is False
    lua.globals().clock=12.0
    original.Pause(original)
    run.suspend('暂停期间保留运行历史')
    assert original.StrategySucceeded(original,205) is True
    original.Resume(original)
    assert run.start()
    assert original.InternalCooldownReady(original,205,5) is False
    assert run.strategy_state([205],[(205,5)],12.0)['internal_cooldown_ready'][(205,5)] is False

    # Engine:Start 与 Reset 调用 ClearUsage：清精确 succeeded，保留独立的内置 CD 时间。
    original.Start(original)
    run.stop(); assert run.start()
    assert original.StrategySucceeded(original,205) is False
    assert run.strategy_succeeded(205) is False
    assert original.InternalCooldownReady(original,205,5) is False
    assert run.strategy_state([205],[(205,5)],12.0)['internal_cooldown_ready'][(205,5)] is False
    original.MarkStrategySuccess(original,205,'second-run-cast')
    original.Reset(original)
    run.edit()
    assert original.StrategySucceeded(original,205) is False
    assert run.strategy_succeeded(205) is False
    assert original.InternalCooldownReady(original,205,5) is False
    assert run.strategy_state([205],[(205,5)],12.0)['internal_cooldown_ready'][(205,5)] is False

def test_priority_success_does_not_advance_fixed_sequence():
    lua,tef=original_environment()
    original=tef.Engine.New(tef.StandardConfig); original.Start(original)
    tef.APL.IsActive=lua.eval('function() return true end')
    tef.APL.Custom.PolicySucceeded=lua.eval('function() end')
    tef.APL.Invalidate=lua.eval('function() end')
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205,'repeatCount':1},{'spellID':143,'repeatCount':1}]); run.set_priority(True); run.start()
    attempt=run.offer(205); run.sent(attempt,str(attempt.request))
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player','apl-1',205)
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player','apl-1',205)
    assert run.receipt(attempt,True,str(attempt.request))
    assert original.index==run.index==1 and original.stepCasts==run.step_casts==0 and run.policy_successes==1

def test_attack_activation_is_not_a_spell_receipt():
    lua,tef=original_environment()
    config=lua.table_from({1:{'name':'attack','spellID':6603,'matchIDs':{1:6603},'repeatCount':3},2:{'name':'spell','spellID':205,'matchIDs':{1:205}}},recursive=True)
    original=tef.Engine.New(config); original.Start(original)
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':6603,'repeatCount':3},{'spellID':205}]); run.start()
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player','attack-1',6603)
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player','attack-1',6603)
    attempt=run.offer(6603); assert run.sent(attempt,'attack-1') and not run.receipt(attempt,True,'attack-1')
    assert original.index==run.index==1
    run.suspend('模拟撤销请求')
    assert not run.start() and run.pending_review is not None
    assert run.manual_review_recover(confirmed=True)
    run.start()
    original.Pause(original); original.Resume(original)
    assert original.ConfirmAttackEnabled(original,original.generation,original.index,original.receiptSerial or 0)
    assert run.confirm_attack(run.generation,run.index,run.receipt_serial,True)
    assert original.index==run.index==2 and original.receiptSerial==run.receipt_serial==1

def test_candidate_replacement_preserves_intent_and_retires_generation():
    lua,tef=original_environment()
    original=tef.Engine.New(tef.StandardConfig); original.Start(original)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205}]); run.start()
    replacement=lua.table_from({1:{'name':'fire','spellID':143,'matchIDs':{1:143}}},recursive=True)
    assert original.ReplaceRecommendation(original,replacement) and run.replace_recommendation([{'spellID':143}])
    assert original.generation==run.generation and original.index==run.index==1 and run.intent
    attempt=run.offer(143); run.sent(attempt,'current')
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player','current',143)
    assert not original.ReplaceRecommendation(original,replacement) and not run.replace_recommendation([{'spellID':205}])

def test_group_queue_round_requires_exact_identity_and_success_serial():
    lua,tef=original_environment()
    for guid,generation,serial,expected in [('cast',2,5,True),('other',2,5,False),('cast',3,5,False),('cast',2,6,False)]:
        engine=lua.eval('{generation=2,completed=true,running=false,index=2,stepCasts=1,receiptSerial=5,groupRun={round=1,group={rounds=2}},Log=function() end}')
        engine.generation=generation; engine.receiptSerial=serial
        queue=lua.table_from({'nextRound':2,'originGUID':'cast','generation':2,'receiptSerial':4,'groupRun':engine.groupRun})
        actual=tef.Engine.PromoteQueuedRound(engine,queue,guid)
        group={'round':1,'rounds':2}; state={'generation':generation,'completed':True,'receipt_serial':serial,'group':group}
        planned={'next_round':2,'origin_guid':'cast','generation':2,'receipt_serial':4,'group':group}
        assert actual is promote_queued_round(state,planned,guid) is expected
        if expected: assert state['index']==engine.index==1 and group['round']==engine.groupRun['round']==2

def test_target_scoped_repeat_invalidates_on_target_change():
    lua,tef=original_environment()
    lua.execute("function InCombatLockdown() return false end; function UnitExists() return true end; function UnitGUID() return target_guid end; target_guid='one'")
    config=lua.table_from({1:{'name':'a','spellID':205,'matchIDs':{1:205},'repeatCount':2,'usagePolicy':'target'},2:{'name':'b','spellID':143,'matchIDs':{1:143}}},recursive=True)
    original=tef.Engine.New(config); original.Start(original)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205,'repeatCount':2,'usagePolicy':'target'},{'spellID':143}]); run.start()
    allowed,context=run.usage.eligible('target','row1',1,False,target_exists=True,target_guid='one',selection=0)
    attempt=run.offer(205,usage_context=context,usage_allowed=allowed); assert attempt and run.sent(attempt,'g1')
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player','g1',205)
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player','g1',205)
    assert run.receipt(attempt,True,'g1',usage_context=context)
    assert original.stepCasts==run.step_casts==1
    lua.globals().target_guid='two'; original.UsageTargetChanged(original)
    allowed,new_context=run.usage.eligible('target','row1',1,False,target_exists=True,target_guid='two',selection=1)
    actual=original.PrepareUsage(original); expected=run.prepare_usage(allowed,new_context)
    assert actual[0] is expected[0] is None and actual[1]==expected[1]=='SEQUENCE_USAGE_SCOPE_CHANGED'
    assert original.stepCasts==run.step_casts==0 and original.generation==run.generation

def test_consumed_target_usage_skips_to_next_step():
    lua,tef=original_environment()
    lua.execute("function InCombatLockdown() return false end; function UnitExists() return true end; function UnitGUID() return 'one' end")
    config=lua.table_from({1:{'name':'a','spellID':205,'matchIDs':{1:205},'usagePolicy':'target'},2:{'name':'b','spellID':143,'matchIDs':{1:143}}},recursive=True)
    original=tef.Engine.New(config); original.Start(original)
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205,'usagePolicy':'target'},{'spellID':143}]); run.start()
    _,_,original_context=original.UsageEligibility(original,1); original.MarkUsage(original,original_context)
    _,context=run.usage.eligible('target','row1',1,False,target_exists=True,target_guid='one'); run.usage.mark(context)
    actual=original.PrepareUsage(original); allowed,context=run.usage.eligible('target','row1',1,False,target_exists=True,target_guid='one')
    expected=run.prepare_usage(allowed,context,{2:True})
    assert actual[0] is expected[0] is None and actual[1]==expected[1]=='SEQUENCE_USAGE_SKIPPED'
    assert original.index==run.index==2 and original.generation==run.generation

def test_queued_next_start_then_origin_and_next_success_match_original():
    lua,tef=original_environment(); tef.UI=lua.table_from({'settingsOpen':False})
    config=lua.table_from({1:{'name':'a','spellID':205,'matchIDs':{1:205}},2:{'name':'b','spellID':143,'matchIDs':{1:143}}},recursive=True)
    original=tef.Engine.New(config); original.Start(original); tef.engine=original
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SENT','player','origin',205)
    load=lua.eval('function(src,t) local f,e=loadstring(src); assert(f,e); f(nil,t) end')
    load((ROOT/'Dispatch.lua').read_text(encoding='utf-8'),tef)
    d=tef.Dispatch; d.continuous=True; d.initiation=lua.table_from({'guid':'origin','spellID':205})
    d.castQueue=lua.table_from({'generation':original.generation,'index':1,'receiptSerial':0,'nextIndex':2,'spellID':143,'originGUID':'origin','request':2})
    d.WaitingPreemptReceipt=lua.eval('function() return false end'); d.HasCurrentInitiation=lua.eval('function() return true end'); d.OrdinaryContinuous=lua.eval('function() return false end'); d.ObserveDeliveryInitiation=lua.eval('function() end'); d.TraceQueue=lua.eval('function() end'); d.Cancel=lua.eval('function() end')
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143}]); run.start()
    origin=run.offer(205); run.sent(origin,'origin'); run.reserve_queue(origin,2,143,window_open=True)
    d.Event(d,'UNIT_SPELLCAST_SENT','player',143,'next'); assert run.queued_start(143,'next')
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player','origin',205)
    assert run.receipt(origin,True,'origin') and run.promote_queue(origin,'origin')
    assert original.index==run.index==2 and d.initiation.guid==run.cast_guid=='next'
    original.Handle(original,original.generation,'UNIT_SPELLCAST_SUCCEEDED','player','next',143)
    assert run.receipt(run.pending,True,'next')
    assert original.completed is run.completed is True and original.receiptSerial==run.receipt_serial==2
