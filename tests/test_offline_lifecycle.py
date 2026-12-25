import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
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
    assert not run.start() and run.pending_review is not None
    assert run.manual_review_recover(confirmed=True)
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
    run.reload(); assert not run.start() and run.pending_review is not None
    assert run.manual_review_recover(confirmed=True)
    run.start(); new=run.offer(10157)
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


def test_lifecycle_replay_separates_pause_save_stop_and_reset_histories():
    run=OfflineLifecycle()
    assert run.set_sequence([{'spellID':10157},{'spellID':10220}])
    run.saved_plan_identity='MAGE:single'; run.draft_plan_identity='draft-1'
    assert run.start(config_identity='MAGE:single')
    key=('entry','MAGE','single',1)
    run.policy.records[key]={'consumed':True}
    run.usage.combat_used.add('row-1')
    run.usage.targets['GUID:target-1']={'row-2'}
    run.cooldowns.record(10157,'external-cast',10.0)
    run.successes.add(10157)
    run.group_consumed=True
    assert run.begin_group([{'spellID':10157},{'spellID':10220}],2)
    run.group['step_index']=2

    snapshots=run.replay([
        {'operation':'pause'},
        {'operation':'resume','plan':'MAGE:single','observation_valid':True},
        {'operation':'save','plan':'MAGE:single','changed':False},
    ])
    assert snapshots[0]['intent'] and snapshots[0]['group']['step_index']==2
    assert snapshots[0]['trigger_records']=={key:{'consumed':True}}
    assert snapshots[0]['group_consumed'] is False
    assert snapshots[1]['usage_combat']=={'row-1'} and snapshots[1]['strategy_successes']=={10157}
    assert snapshots[2]['blocked']=='PLAN_SAVE_PAUSED' and snapshots[2]['observation_status']=='PAUSED'
    assert snapshots[2]['saved_plan_identity']=='MAGE:single' and snapshots[2]['draft_plan_identity'] is None
    assert snapshots[2]['group'] is None and snapshots[2]['index']==1
    assert snapshots[2]['trigger_records']=={key:{'consumed':True}}
    assert snapshots[2]['internal_cooldowns']=={10157:10.0}
    assert run.offer(10157) is None
    assert run.resume('MAGE:single',observation_valid=True)

    run.stop(restore_group=True)
    stopped=run.snapshot()
    assert not stopped['intent'] and stopped['trigger_records']=={key:{'consumed':True}}
    assert stopped['usage_combat']=={'row-1'} and stopped['strategy_successes']=={10157}
    assert stopped['internal_cooldowns']=={10157:10.0}
    assert run.start(config_identity='MAGE:single')
    assert run.policy.records=={} and run.usage.combat_used==set() and run.successes==set()
    assert run.cooldowns.times=={10157:10.0}

    run.policy.records[key]={'consumed':True}; run.usage.combat_used.add('row-1'); run.successes.add(10157)
    assert run.reset()
    assert not run.intent and run.index==1 and run.policy.records=={}
    assert run.usage.combat_used==set() and run.successes==set()
    assert run.cooldowns.times=={10157:10.0}


def test_prepared_attempt_can_be_retired_but_uncertain_input_requires_manual_review():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157}]); assert run.start()
    prepared=run.offer(10157)
    assert prepared and run.snapshot()['input_call_state']=='PREPARED'
    assert run.pause('用户暂停') and run.pending_review is None
    assert run.pending is None and run.intent and run.resume(observation_valid=True)

    attempt=run.offer(10157)
    assert attempt and run.mark_input_calling(attempt)
    assert run.mark_input_unknown(attempt)
    assert run.invalidate_client('AP 暂时失效')
    review=run.pending_review
    assert review and review['identity']==attempt and review['outcome']=='UNKNOWN'
    assert run.intent and run.blocked=='PENDING_MANUAL_REVIEW'
    assert not run.resume(observation_valid=True)
    assert not run.manual_review_recover(confirmed=False)
    assert run.manual_review_recover(confirmed=True)
    assert run.snapshot()['manual_review_history'][-1]['outcome']=='MANUALLY_REVIEWED_NO_SUCCESS_INFERRED'
    assert run.strategy_succeeded(10157) is False and run.index==1
    assert run.resume(observation_valid=True)
    replacement=run.offer(10157)
    assert replacement and replacement!=attempt


def test_target_boundary_clears_usage_policy_success_but_keeps_manual_cooldown():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157}]); assert run.start()
    run.policy.records['edge']={'consumed':True}
    run.usage.combat_used.add('row-1'); run.usage.targets['GUID:old']={'row-2'}
    run.successes.add(10157); run.cooldowns.record(10157,'cast-1',20.0)
    run.target_changed(False,True,'GUID:new')
    assert run.blocked=='RUNTIME_TARGET_CHANGED' and run.intent
    assert run.policy.records=={} and run.usage.combat_used==set() and run.usage.targets=={}
    assert run.successes==set() and run.cooldowns.times=={10157:20.0}
    assert run.resume(observation_valid=True)

    run.policy.records['edge']={'consumed':True}; run.usage.combat_used.add('row-1'); run.successes.add(10157)
    attempt=run.offer(10157); assert attempt and run.mark_input_calling(attempt)
    assert run.sent(attempt,'target-cast')
    run.target_changed(False,False,'GUID:next')
    assert not run.target_reconciled()  # 精确回执未到，不能结算目标边界
    assert run.receipt(attempt,True,'target-cast',30.0)
    assert run.target_reconciled()
    assert run.policy.records=={} and run.usage.combat_used==set() and run.successes==set()
    assert run.cooldowns.times=={10157:30.0}


def test_ap_disconnect_resume_keeps_intent_identity_and_runtime_history():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157}])
    assert run.start(config_identity='MAGE:single')
    run.policy.records['edge']={'consumed':True}
    run.usage.combat_used.add('row-1'); run.successes.add(10157)
    run.cooldowns.record(10157,'cast-1',10.0)
    before=run.snapshot()

    assert run.invalidate_client('AP_DISCONNECTED')
    disconnected=run.snapshot()
    assert disconnected['intent'] is True and disconnected['observation_status']=='INVALID'
    assert disconnected['plan_identity']=='MAGE:single'
    assert disconnected['trigger_records']==before['trigger_records']
    assert disconnected['usage_combat']==before['usage_combat']
    assert disconnected['strategy_successes']==before['strategy_successes']
    assert disconnected['internal_cooldowns']==before['internal_cooldowns']
    assert run.resume('MAGE:single',observation_valid=True)
    resumed=run.snapshot()
    assert resumed['intent'] is True and resumed['observation_status']=='VALID'
    assert resumed['trigger_records']==before['trigger_records']
    assert resumed['usage_combat']==before['usage_combat']
    assert resumed['strategy_successes']==before['strategy_successes']


def test_edit_tracks_draft_identity_and_explicit_stop_restores_group_parent():
    run=OfflineLifecycle(); assert run.set_sequence([{'spellID':10157},{'spellID':10220}])
    run.saved_plan_identity='MAGE:single'; run.active_plan_identity='MAGE:single'
    assert run.start(config_identity='MAGE:single')
    run.policy.records['edge']={'consumed':True}; run.successes.add(10157)
    run.cooldowns.record(10157,'manual-cast',10.0)
    assert run.begin_group([{'spellID':10157},{'spellID':10220}],2)
    run.group['step_index']=2

    run.stop()
    stopped=run.snapshot()
    assert not stopped['intent'] and stopped['group'] is None
    assert stopped['index']==1 and stopped['trigger_records']=={'edge':{'consumed':True}}
    assert stopped['strategy_successes']=={10157}
    assert stopped['group_consumed'] is False
    assert stopped['internal_cooldowns']=={10157:10.0}

    run.edit('MAGE:single:draft-2')
    edited=run.snapshot()
    assert edited['saved_plan_identity']=='MAGE:single'
    assert edited['draft_plan_identity']=='MAGE:single:draft-2'
    assert edited['trigger_records']=={} and edited['strategy_successes']==set()
    assert edited['internal_cooldowns']=={10157:10.0}
    run.save_plan('MAGE:single',changed=True)
    saved=run.snapshot()
    assert saved['saved_plan_identity']=='MAGE:single' and saved['draft_plan_identity'] is None
    assert saved['plan_identity']=='MAGE:single' and saved['blocked']=='PLAN_SAVE_PAUSED'
