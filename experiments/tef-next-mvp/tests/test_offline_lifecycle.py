import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from offline_lifecycle import Identity, OfflineLifecycle, OfflinePolicy, OfflineRetry

def test_unknown_or_mismatched_receipts_never_advance():
    run=OfflineLifecycle(); run.start(); attempt=run.offer(10157)
    assert not run.receipt(attempt,True,str(attempt.request))
    assert run.sent(attempt,str(attempt.request))
    assert not run.receipt(attempt,True,'different-guid')
    assert not run.receipt(Identity(attempt.generation,attempt.index,attempt.request,10220),True,str(attempt.request))
    assert not run.receipt(attempt,None,str(attempt.request)) and run.index==1
    assert run.receipt(attempt,True,str(attempt.request)) and run.index==2
    assert not run.receipt(attempt,True,str(attempt.request))

def test_suspend_preserves_intent_and_edit_invalidates_attempt():
    run=OfflineLifecycle(); run.start(); attempt=run.offer(10157); run.sent(attempt,str(attempt.request))
    run.suspend('状态未知'); assert run.intent and run.offer(10220) is None
    run.edit(); assert not run.intent and not run.receipt(attempt,True,str(attempt.request))
    run.start(); replacement=run.offer(10157)
    assert replacement.generation!=attempt.generation and replacement!=attempt

def test_failed_receipt_does_not_advance_and_requires_new_offer():
    run=OfflineLifecycle(); run.start(); attempt=run.offer(10157); run.sent(attempt,str(attempt.request))
    assert run.receipt(attempt,False,str(attempt.request)) and run.index==1
    replacement=run.offer(10157); assert replacement.request!=attempt.request

def test_retired_attempts_never_match_replacements_or_reload():
    run=OfflineLifecycle(); run.start(); old=run.offer(10157)
    assert run.sent(old,'old-guid') and run.receipt(old,False,'old-guid')
    current=run.offer(10157)
    assert not run.sent(old,'another-guid') and not run.receipt(old,True,'old-guid')
    assert run.sent(current,'new-guid') and run.receipt(current,True,'new-guid')
    run.reload(); run.start(); replacement=run.offer(10157)
    assert replacement.session != old.session
    assert not run.sent(old,'old-guid') and not run.receipt(old,True,'old-guid')
    assert run.sent(replacement,'old-guid')

def test_save_preserves_intent_and_rejects_old_receipt():
    run=OfflineLifecycle(); run.start(); old=run.offer(10157); run.sent(old,str(old.request))
    run.save_plan()
    assert run.intent and not run.receipt(old,True,str(old.request))
    assert run.offer(10157)!=old

def test_fixed_sequence_repeats_and_requires_exact_success():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157,'repeatCount':2},{'spellID':10220,'repeatCount':1}])
    run.start(); assert run.offer(10220) is None
    first=run.offer(10157); run.sent(first,str(first.request)); assert run.receipt(first,True,str(first.request))
    assert run.index==1 and run.step_casts==1
    second=run.offer(10157); run.sent(second,str(second.request)); assert run.receipt(second,True,str(second.request))
    assert run.index==2 and run.step_casts==0
    third=run.offer(10220); run.sent(third,str(third.request)); assert run.receipt(third,True,str(third.request))
    assert run.completed and run.offer(10220) is None

def test_group_rounds_restore_parent_only_on_exact_success():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157,'repeatCount':1},{'spellID':10220,'repeatCount':1}]); run.start()
    assert run.begin_group([{'spellID':133,'repeatCount':1},{'spellID':116,'repeatCount':1}],2)
    for sid in (133,116,133,116):
        attempt=run.offer(sid); assert attempt and run.sent(attempt,str(attempt.request))
        assert not run.receipt(Identity(attempt.generation,attempt.index,attempt.request,999),True,str(attempt.request))
        assert run.receipt(attempt,True,str(attempt.request))
        if run.completed: assert run.progress_group(target_valid=True)
    assert run.group is None and run.index==2 and run.offer(10220)

def test_retry_unknown_clock_and_identity_change():
    retry=OfflineRetry(); identity=(2,1,4)
    retry.defer(True,identity,10,0.15)
    assert retry.ready(identity,None)==(False,'CONTINUOUS_RETRY_CLOCK_UNKNOWN')
    assert retry.ready(identity,10.1)==(False,'CONTINUOUS_RETRY_DELAY')
    assert retry.ready((3,1,4),10.1)==(True,None)

def test_duplicate_guid_and_identity_capacity_fail_closed():
    run=OfflineLifecycle(); run.start(); first=run.offer(10157)
    assert not run.sent(first,'') and run.sent(first,'cast-1') and run.receipt(first,True,'cast-1',10)
    second=run.offer(10157)
    assert not run.sent(second,'cast-1')
    run.seen_guids.update('id-'+str(i) for i in range(4096))
    assert not run.sent(second,'new-cast')

def test_reload_creates_new_session_and_rejects_old_identity():
    run=OfflineLifecycle(); run.start(); old=run.offer(10157); assert run.sent(old,'cast')
    run.reload(); run.start(); new=run.offer(10157)
    assert new.session==old.session+1 and run.sent(new,'cast')
    assert not run.receipt(old,True,'cast') and run.receipt(new,True,'cast')

def test_policy_is_consumed_only_by_exact_success_and_rearms_on_false():
    run=OfflineLifecycle(); run.start(); key=('entry','buff'); policy={'key':key,'trigger':'edge'}
    failed=run.offer(10157,policy); assert run.sent(failed,'first') and run.receipt(failed,False,'first')
    attempt=run.offer(10157,policy); assert run.sent(attempt,'second')
    assert not run.receipt(attempt,True,'wrong') and run.receipt(attempt,True,'second')
    assert run.offer(10157,policy) is None
    run.policy.observe_edge(key,False)
    assert run.offer(10157,policy) is not None

def test_strategy_state_distinguishes_never_seen_and_saturated():
    run=OfflineLifecycle()
    state=run.strategy_state([10157],[(10157,3)],10)
    assert state['succeeded'][10157] is False and state['internal_cooldown_ready'][(10157,3)] is True
    run._mark_success(10157,'cast',10)
    state=run.strategy_state([10157,10220],[(10157,3)],11)
    assert state['succeeded'][10157] is True and state['succeeded'][10220] is False and state['internal_cooldown_ready'][(10157,3)] is False
    run.success_saturated=True
    assert run.strategy_state([10220],[],11)['succeeded'][10220] is None


def test_external_public_success_starts_manual_cd_but_not_strategy_success():
    run=OfflineLifecycle(); run.start()
    run.observe_spell_success('player',10157,'manual-cast',True,10.0)
    state=run.strategy_state([10157],[(10157,5)],11.0)
    assert state['internal_cooldown_ready'][(10157,5)] is False
    assert state['succeeded'][10157] is False
    attempt=run.offer(10157); assert run.sent(attempt,'tef-cast')
    assert run.receipt(attempt,True,'tef-cast',12.0)
    state=run.strategy_state([10157],[(10157,5)],12.5)
    assert state['internal_cooldown_ready'][(10157,5)] is False
    assert state['succeeded'][10157] is True


def test_new_start_clears_policy_usage_and_success_history_like_original_clear_usage():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157,'usagePolicy':'combat'}])
    assert run.start()
    key=OfflinePolicy.key('row-1','entry','manual','MAGE','single',10157,'edge')
    run.policy.succeeded(key,'edge')
    run.usage.combat_used.add('row-1')
    run._mark_success(10157,'cast-1',10.0)
    run.stop(); assert run.start()
    assert run.policy.records=={}
    assert run.usage.combat_used==set() and run.cooldowns.ready(10157,5,11.0) is False
    assert run.successes==set() and run.success_saturated is False


def test_restart_after_completed_list_clears_run_history_but_keeps_internal_cd():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157,'repeatCount':1,'usagePolicy':'combat'}])
    assert run.start(); run.update_combat(True)
    allowed,usage=run.usage.eligible('combat','row-1',1,True)
    assert allowed is True
    key=OfflinePolicy.key(1,'entry','manual','MAGE','single',10157,'edge')
    policy={'key':key,'trigger':'edge','live_combat':True}
    attempt=run.offer(10157,policy,usage,allowed)
    assert attempt and run.sent(attempt,'cast-1')
    assert run.receipt(attempt,True,'cast-1',10.0,usage_context=usage)
    assert run.completed and key in run.policy.records and 'row-1' in run.usage.combat_used
    assert run.strategy_succeeded(10157) is True

    assert run.start()
    assert run.index==1 and not run.completed
    assert run.policy.records=={} and run.usage.combat_used==set()
    assert run.strategy_succeeded(10157) is False
    assert run.cooldowns.ready(10157,5,11.0) is False


def test_policy_keys_isolate_same_row_and_spell_across_class_plan_and_source():
    entry=OfflinePolicy.key(1,'entry','apl','MAGE','single',10157,'edge')
    same_plan_row=OfflinePolicy.key(2,'entry','apl','MAGE','single',10157,'edge')
    assert entry!=same_plan_row
    assert entry!=OfflinePolicy.key(1,'entry','apl','MAGE','multi',10157,'edge')
    assert entry!=OfflinePolicy.key(1,'entry','manual','MAGE','single',10157,'edge')
    assert entry!=OfflinePolicy.key(1,'entry','apl','PALADIN','single',10157,'edge')
    spell=OfflinePolicy.key(1,'spell','apl','MAGE','single',10157,'combat')
    assert spell==OfflinePolicy.key(2,'spell','apl','MAGE','single',10157,'combat')
    assert spell!=OfflinePolicy.key(2,'spell','apl','MAGE','multi',10157,'combat')
    assert spell!=OfflinePolicy.key(2,'spell','manual','MAGE','single',10157,'combat')
    assert spell!=OfflinePolicy.key(2,'spell','apl','PALADIN','single',10157,'combat')

def test_queue_keeps_origin_and_next_identities_separate():
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143}]); run.start()
    origin=run.offer(205); assert run.sent(origin,'origin')
    assert run.reserve_queue(origin,2,143,window_open=True) and run.queued_start(143,'next')
    assert not run.queued_start(143,'origin') and not run.promote_queue(origin,'origin')
    assert run.receipt(origin,True,'origin') and run.promote_queue(origin,'origin')
    queued=run.pending
    assert queued.spell_id==143 and queued.request!=origin.request
    assert not run.receipt(queued,True,'origin') and run.receipt(queued,True,'next')
    assert run.completed and run.receipt_serial==2

def test_queued_success_before_origin_is_retired_and_never_promoted():
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143}]); run.start()
    origin=run.offer(205); run.sent(origin,'origin'); run.reserve_queue(origin,2,143,window_open=True); run.queued_start(143,'early')
    assert run.queued_early_result(143,'early') and run.receipt(origin,True,'origin')
    assert not run.promote_queue(origin,'origin') and run.offer(143) is not None

def test_queue_group_round_is_promoted_without_new_generation():
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143}]); run.start(); run.begin_group([{'spellID':116}],2)
    origin=run.offer(116); run.sent(origin,'origin'); assert run.reserve_queue(origin,1,116,window_open=True); assert run.queued_start(116,'next')
    generation=run.generation
    assert run.receipt(origin,True,'origin') and run.completed and run.promote_queue(origin,'origin')
    assert run.group['round']==2 and run.generation==generation and run.pending.spell_id==116

def test_queue_usage_scope_change_retires_queued_identity():
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143,'usagePolicy':'target'}]); run.start()
    origin=run.offer(205); run.sent(origin,'origin')
    allowed,old=run.usage.eligible('target','row2',2,False,target_exists=True,target_guid='one')
    assert run.reserve_queue(origin,2,143,window_open=True,usage_allowed=allowed,usage_context=old)
    assert run.queued_start(143,'next') and run.receipt(origin,True,'origin')
    _,changed=run.usage.eligible('target','row2',2,False,target_exists=True,target_guid='two',selection=1)
    assert not run.promote_queue(origin,'origin',usage_context=changed)
    assert 'next' in run.seen_guids and run.pending is None

def test_queue_requires_actual_next_step_and_known_window():
    run=OfflineLifecycle(); run.set_sequence([{'spellID':205},{'spellID':143}]); run.start()
    origin=run.offer(205); run.sent(origin,'origin')
    assert not run.reserve_queue(origin,1,205,window_open=True)
    assert not run.reserve_queue(origin,2,143,window_open=None)
