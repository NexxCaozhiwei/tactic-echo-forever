import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tactic_echo_console"))
from list_loop import ListLoopRun
from maintenance_dispatch import SingleAttempt
from cast_history import CastHistory


def action(spell_id, key=1, *, learned=True, usable=True, power_ok=True, in_range=True):
    return {
        "kind": "spell", "id": spell_id, "key": key, "learned": learned,
        "public_state": {
            "usable": usable, "power_ok": power_ok,
            "in_range": in_range, "cooldown_ready": True,
            # 合成精确逐技能 LOC；真实 Format 10 未发送此字段。
            "loss_control_clear": True,
        },
    }


def frame(now, actions, *, session=3, tick=1, combat=0):
    return {
        "观察帧时间": now, "战斗": combat, "移动": 0,
        "环境观察原始页": {0: 0, 10: 0},
        "目标代次": 7,
        "采集帧身份": {"session": session, "tick": tick, "observed_at": now},
        "施法事件观察": {"身份版本": 2, "序号": tick, "事件": []},
        "当前精确技能资格": {item["id"]: True for item in actions},
        "动作目录": actions,
        "技能属性目录": {item["id"]: {"spellID": item["id"], "source": "C_SpellBook", "passive": False}
            for item in actions if isinstance(item, dict) and item.get("kind") in ("spell", "macro")
            and type(item.get("id")) is int},
    }


def candidate(run, fields, now, runtime=None):
    return run.prepare(fields, fields["动作目录"], now, runtime)


def test_flat_sequence_advances_only_after_exact_success_and_repeats_step():
    now = time.monotonic()
    run = ListLoopRun()
    rows = {1: {"spellID": 101, "repeatCount": 2}, 2: {"spellID": 202}}
    assert ListLoopRun._legacy_defaults(rows[1]), rows[1]
    assert run.arm(rows, "none")
    fields = frame(now, [action(101, 1), action(202, 2)])
    result=candidate(run, fields, now); assert result.get("candidate",{}).get("index") == 1, result
    assert run.index == 1 and run.step_successes == 0
    assert run.succeeded(1) and run.index == 1 and run.step_successes == 1
    assert run.succeeded(1) and run.index == 2 and run.step_successes == 0
    assert candidate(run, fields, now)["candidate"]["index"] == 2
    assert run.succeeded(2) and run.phase == "COMPLETED"


def test_normal_loop_wraps_and_combat_loop_resets_on_combat_exit():
    now = time.monotonic()
    normal = ListLoopRun(); assert normal.arm({1: {"spellID": 101}}, "normal")
    fields = frame(now, [action(101)])
    assert candidate(normal, fields, now)["status"] == "CANDIDATE"
    assert normal.succeeded(1) and normal.phase == "ARMED" and normal.index == 1

    combat = ListLoopRun(); assert combat.arm({1: {"spellID": 101, "usagePolicy": "combat"}}, "combat")
    fields = frame(now, [action(101)], combat=1)
    assert candidate(combat, fields, now)["status"] == "CANDIDATE"
    assert combat.succeeded(1) and 1 in combat.combat_used
    fields = frame(now + .1, [action(101)], tick=2, combat=0)
    assert candidate(combat, fields, now + .1)["status"] == "CANDIDATE"
    assert combat.index == 1 and not combat.combat_used


def test_policy_and_explicit_unavailable_skip_advance_but_unknown_does_not():
    now = time.monotonic()
    fields = frame(now, [action(101), action(202, 2, learned=False)])
    run = ListLoopRun()
    rows = {
        1: {"spellID": 101, "strategies": {1: {"mode": "use", "conditions": {1: {"kind": "combat", "value": True}}}}},
        2: {"spellID": 202, "skipUnavailable": True},
    }
    assert run.arm(rows, "none")
    result = candidate(run, fields, now)
    assert result["status"] == "COMPLETED"  # 两步分别被策略和不可用跳过

    blocked = ListLoopRun(); assert blocked.arm({1: {"spellID": 101, "skipUnavailable": False}}, "normal")
    unavailable = frame(now, [action(101, learned=False)])
    result = candidate(blocked, unavailable, now)
    assert result["status"] == "WAIT" and blocked.index == 1

    unknown = ListLoopRun(); assert unknown.arm({1: {"spellID": 101, "strategies": {1: {"mode": "use", "conditions": {1: {"kind": "cdmBuff", "spellID": 1459, "value": True}}}}}}, "normal")
    result = candidate(unknown, frame(now, [action(101)]), now)
    assert result["status"] == "UNKNOWN" and unknown.index == 1


def test_edge_trigger_consumes_after_success_and_rearms_only_when_strategy_is_false():
    now=time.monotonic()
    row={"spellID":101,"behavior":{"trigger":"edge"},
         "strategies":{1:{"mode":"use","conditions":{1:{"kind":"combat","value":True}}}}}
    run=ListLoopRun(); assert run.arm({1:row},"normal")
    live=frame(now,[action(101)],combat=1)
    first=candidate(run,live,now); assert first["status"]=="CANDIDATE",first
    assert run.succeeded(1)
    consumed=candidate(run,live,now)
    assert consumed["status"]=="NO_CANDIDATE",consumed
    false_frame=frame(now+0.1,[action(101)],tick=2,combat=0)
    run.observe_edges(false_frame,now+0.1)
    rearmed=candidate(run,live,now)
    assert rearmed["status"]=="CANDIDATE",rearmed


def test_edge_trigger_does_not_rearm_when_strategy_is_unknown():
    now=time.monotonic()
    row={"spellID":101,"behavior":{"trigger":"edge"},
         "strategies":{1:{"mode":"use","conditions":{1:{"kind":"combat","value":True}}}}}
    run=ListLoopRun(); assert run.arm({1:row},"normal")
    live=frame(now,[action(101)],combat=1)
    first=candidate(run,live,now); assert first["status"]=="CANDIDATE",first
    assert run.succeeded(1)
    unknown=frame(now+0.1,[action(101)],tick=2,combat=2)
    run.observe_edges(unknown,now+0.1)
    still_consumed=candidate(run,live,now)
    assert still_consumed["status"]=="NO_CANDIDATE",still_consumed


def test_group_entry_edge_is_consumed_only_after_successful_group_completion():
    now=time.monotonic()
    group={"name":"边沿组","rounds":2,"steps":{1:{"spellID":101},2:{"spellID":202}},
           "maintain":False,"adoptCurrentCast":False,"exit":"next"}
    row={"spellID":101,"group":group,"behavior":{"trigger":"edge"},
         "strategies":{1:{"mode":"use","conditions":{1:{"kind":"combat","value":True}}}}}
    run=ListLoopRun(); assert run.arm({1:row},"normal")
    actions=[action(101,1),action(202,2)]
    first_frame=frame(now,actions,tick=1,combat=1)
    first=candidate(run,first_frame,now); assert first["status"]=="CANDIDATE",first
    assert run.succeeded(1) and ("group-entry",1) not in run.trigger_policy.consumed
    second_frame=frame(now+0.1,actions,tick=2,combat=1)
    second=candidate(run,second_frame,now+0.1); assert second["candidate"]["index"]==2,second
    assert run.succeeded(2) and run.group_run["round"]==2
    assert ("group-entry",1) not in run.trigger_policy.consumed
    third_frame=frame(now+0.2,actions,tick=3,combat=1)
    third=candidate(run,third_frame,now+0.2); assert third["candidate"]["index"]==1,third
    assert run.succeeded(1)
    fourth_frame=frame(now+0.3,actions,tick=4,combat=1)
    fourth=candidate(run,fourth_frame,now+0.3); assert fourth["candidate"]["index"]==2,fourth
    assert run.succeeded(2) and run.completed_groups==1
    assert ("group-entry",1) in run.trigger_policy.consumed
    assert run.last_group_terminal=={
        "parent_index":1,"reason":"技能组已完成","round":2,"rounds":2,
        "successful_steps":4,"finished":True,"completed":True,"policy_consumed":True}
    fifth_frame=frame(now+0.4,actions,tick=5,combat=1)
    assert candidate(run,fifth_frame,now+0.4)["status"]=="NO_CANDIDATE"
    unknown_frame=frame(now+0.5,actions,tick=6,combat=2)
    run.observe_edges(unknown_frame,now+0.5)
    still_spent=frame(now+0.6,actions,tick=7,combat=1)
    assert candidate(run,still_spent,now+0.6)["status"]=="NO_CANDIDATE"
    false_frame=frame(now+0.7,actions,tick=8,combat=0)
    run.observe_edges(false_frame,now+0.7)
    rearmed=frame(now+0.8,actions,tick=9,combat=1)
    assert candidate(run,rearmed,now+0.8)["status"]=="CANDIDATE"


def test_group_all_skipped_has_terminal_without_success_or_parent_quota():
    now=time.monotonic()
    group={"name":"全跳过组","rounds":1,"steps":{
        1:{"spellID":101,"skipUnavailable":True},
        2:{"spellID":202,"skipUnavailable":True}},
        "maintain":False,"adoptCurrentCast":False,"exit":"next"}
    parent={"spellID":101,"group":group,"behavior":{"trigger":"edge"},
            "strategies":{1:{"mode":"use","conditions":{1:{"kind":"combat","value":True}}}}}
    run=ListLoopRun(); assert run.arm({1:parent},"none")
    live=frame(now,[action(101,learned=False),action(202,2,learned=False)],combat=1)
    report=candidate(run,live,now)
    assert report["status"]=="COMPLETED",report
    assert run.completed_groups==0
    assert ("group-entry",1) not in run.trigger_policy.consumed
    assert run.last_group_terminal=={
        "parent_index":1,"reason":"技能组已完成","round":1,"rounds":1,
        "successful_steps":0,"finished":True,"completed":False,"policy_consumed":False}


def test_explicit_stop_cancels_group_and_restores_parent_without_consuming_quota():
    now=time.monotonic()
    group={"name":"取消组","rounds":2,"steps":{
        1:{"spellID":101},2:{"spellID":202}},
        "maintain":False,"adoptCurrentCast":False,"exit":"next"}
    parent={"spellID":101,"group":group,"behavior":{"trigger":"edge"},
        "strategies":{1:{"mode":"use","conditions":{1:{"kind":"combat","value":True}}}}}
    run=ListLoopRun(); assert run.arm({1:parent},"none")
    actions=[action(101),action(202,2)]
    assert candidate(run,frame(now,actions,tick=1,combat=1),now)["status"]=="CANDIDATE"
    assert run.succeeded(1) and run.group_run["step_index"]==2

    run.stop("内部异常")

    assert run.phase=="STOPPED" and run.group_run is None and run.index==1
    assert run.last_group_terminal=={
        "parent_index":1,"reason":"内部异常","round":1,"rounds":2,
        "successful_steps":1,"finished":False,"completed":False,
        "policy_consumed":False,"cancelled":True}
    assert ("group-entry",1) not in run.trigger_policy.consumed


def test_combat_trigger_waits_at_current_step_and_rearms_after_observed_combat_exit():
    now=time.monotonic()
    row={"spellID":101,"behavior":{"trigger":"combat"}}
    run=ListLoopRun(); assert run.arm({1:row},"normal")
    actions=[action(101)]
    out_of_combat=frame(now,actions,tick=1,combat=0)
    waiting=candidate(run,out_of_combat,now)
    assert waiting["status"]=="WAIT" and run.index==1
    in_combat=frame(now+0.1,actions,tick=2,combat=1)
    first=candidate(run,in_combat,now+0.1); assert first["status"]=="CANDIDATE",first
    assert first["candidate"]["trigger_epoch"]==1
    assert run.succeeded(1)
    still_same=candidate(run,in_combat,now+0.1)
    assert still_same["status"]=="NO_CANDIDATE",still_same
    unknown=frame(now+0.2,actions,tick=3,combat=2)
    assert candidate(run,unknown,now+0.2)["status"]=="UNKNOWN"
    ended=frame(now+0.3,actions,tick=4,combat=0)
    assert candidate(run,ended,now+0.3)["status"]=="WAIT"
    next_combat=frame(now+0.4,actions,tick=5,combat=1)
    second=candidate(run,next_combat,now+0.4)
    assert second["status"]=="CANDIDATE" and second["candidate"]["trigger_epoch"]==2


def test_public_cooldown_obeys_skip_setting_and_missing_state_passes():
    now = time.monotonic()
    rows = {1: {"spellID": 101, "skipUnavailable": False}}
    cooling = action(101)
    cooling["public_state"]["cooldown_ready"] = False
    run = ListLoopRun(); assert run.arm(rows, "normal")
    result = candidate(run, frame(now, [cooling]), now)
    assert result["status"] == "WAIT" and run.index == 1

    rows[1]["skipUnavailable"] = True
    run = ListLoopRun(); assert run.arm(rows, "normal")
    result = candidate(run, frame(now, [cooling]), now)
    assert result["status"] == "NO_CANDIDATE" and run.index == 1

    missing = action(101)
    missing["public_state"].pop("cooldown_ready")
    run = ListLoopRun(); assert run.arm({1: {"spellID": 101}}, "normal")
    result = candidate(run, frame(now, [missing]), now)
    # 2026-12-10 策略：冷却 UNKNOWN 放行，只有明确冷却中阻断。
    assert result["status"] == "CANDIDATE" and run.index == 1


def test_target_loop_uses_target_generation_and_session_change_fail_closed():
    now = time.monotonic()
    run = ListLoopRun(); assert run.arm({1: {"spellID": 101}}, "target")
    fields = frame(now, [action(101)])
    assert candidate(run, fields, now)["status"] == "CANDIDATE"
    assert run.target_generation == 7

    run = ListLoopRun(); assert run.arm({1: {"spellID": 101}}, "normal")
    fields = frame(now, [action(101)])
    assert candidate(run, fields, now)["status"] == "CANDIDATE"
    fields = frame(now + .1, [action(101)], session=4)
    session_change=candidate(run, fields, now + .1)
    assert session_change["status"] == "UNKNOWN"
    assert run.phase == "ARMED" and run.index == 1


def test_session_review_requires_fresh_frame_and_explicit_acknowledgement():
    now=time.monotonic()
    run=ListLoopRun(); assert run.arm({1:{"spellID":101}},"target")
    initial=frame(now,[action(101)],session=3,tick=1)
    assert candidate(run,initial,now)["status"]=="CANDIDATE"
    changed=frame(now+.1,[action(101)],session=4,tick=2)
    report=candidate(run,changed,now+.1)
    assert report["status"]=="REVIEW_REQUIRED"
    assert run.phase=="PAUSED" and run.session_review_required and run.index==1
    assert not run.resume(changed)
    stale=dict(changed)
    stale["采集帧身份"]={**changed["采集帧身份"],"observed_at":time.monotonic()-1}
    assert not run.resume(stale,acknowledge_session_change=True)
    assert run.session_review_required and run.phase=="PAUSED"
    fresh=frame(time.monotonic(),[action(101)],session=4,tick=3)
    assert run.resume(fresh,acknowledge_session_change=True)
    assert run.phase=="ARMED" and not run.session_review_required
    assert run.session==4 and run.index==1


def test_single_attempt_can_be_bound_to_one_fixed_list_step():
    run = SingleAttempt()
    assert run.arm_sequence({1: {"spellID": 101}, 2: {"spellID": 202}}, "MAGE", 2)
    assert run.sequence_index == 2 and run.source == "sequence"


def test_skill_group_runs_each_step_and_round_only_after_exact_success():
    now=time.monotonic()
    group={"name":"寒冰箭连发","rounds":2,"steps":{
        1:{"spellID":101,"repeatCount":2},2:{"spellID":202}},
        "maintain":False,"adoptCurrentCast":False,"exit":"next"}
    rows={1:{"spellID":101,"group":group},2:{"spellID":303}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    fields=frame(now,[action(101),action(202,2),action(303,3)])

    report=candidate(run,fields,now)
    selected=report["candidate"]
    assert selected["spellID"]==101 and selected["parent_index"]==1
    assert selected["group_name"]=="寒冰箭连发" and selected["group_round"]==1
    assert selected["dispatch_index"]==1 and selected["dispatch_rows"][1]["repeatCount"]==2
    assert run.succeeded(1) and run.group_run["step_index"]==1
    assert run.usage_counts()=={1:1}
    assert run.succeeded(1) and run.group_run["step_index"]==2
    assert candidate(run,fields,now)["candidate"]["spellID"]==202
    assert run.succeeded(2) and run.group_run["round"]==2 and run.group_run["step_index"]==1
    assert run.succeeded(1) and run.group_run["step_index"]==1
    assert run.succeeded(1) and run.group_run["step_index"]==2
    assert run.succeeded(2) and run.group_run is None and run.index==2
    assert candidate(run,fields,now)["candidate"]["spellID"]==303


def test_group_skips_disabled_and_explicitly_unavailable_inner_steps():
    now=time.monotonic()
    rows={1:{"spellID":202,"group":{"name":"G","rounds":1,"steps":{
        1:{"spellID":101,"enabled":False},
        2:{"spellID":202,"skipUnavailable":False},
        3:{"spellID":303}},"maintain":False,"exit":"next"}}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    actions=[action(101),action(202,2,usable=False),action(303,3)]
    report=candidate(run,frame(now,actions),now)
    assert report["status"]=="WAIT" and run.group_run["step_index"]==2

    rows[1]["group"]["steps"][2]["skipUnavailable"]=True
    run=ListLoopRun(); assert run.arm(rows,"none")
    report=candidate(run,frame(now,actions),now)
    assert report["candidate"]["spellID"]==303 and report["candidate"]["dispatch_index"]==3


def test_group_maintain_policy_exits_to_next_row_or_stops_as_configured():
    now=time.monotonic()
    def configured(exit_mode):
        return {1:{"spellID":101,"strategies":{1:{"mode":"use","conditions":{
            1:{"kind":"combat","value":True}}}},"group":{"name":"G","rounds":2,"steps":{
            1:{"spellID":101}},"maintain":True,"exit":exit_mode}},2:{"spellID":202}}
    actions=[action(101),action(202,2)]
    run=ListLoopRun(); assert run.arm(configured("next"),"none")
    fighting=frame(now,actions,combat=1)
    assert candidate(run,fighting,now)["candidate"]["spellID"]==101
    out_of_combat=frame(now+.1,actions,tick=2,combat=0)
    report=candidate(run,out_of_combat,now+.1)
    assert report["candidate"]["spellID"]==202 and run.group_run is None

    run=ListLoopRun(); assert run.arm(configured("stop"),"none")
    assert candidate(run,fighting,now)["candidate"]["spellID"]==101
    report=candidate(run,out_of_combat,now+.1)
    assert report["status"]=="STOPPED" and run.phase=="STOPPED"


def test_group_maintain_unknown_preserves_current_step_until_explicit_false():
    now=time.monotonic()
    rows={1:{"spellID":101,"strategies":{1:{"mode":"use","conditions":{
        1:{"kind":"combat","value":True}}}},"group":{"name":"未知保持",
        "rounds":2,"steps":{1:{"spellID":101},2:{"spellID":202}},
        "maintain":True,"adoptCurrentCast":False,"exit":"next"}},
        2:{"spellID":303}}
    actions=[action(101),action(202,2),action(303,3)]
    run=ListLoopRun(); assert run.arm(rows,"none")
    assert candidate(run,frame(now,actions,combat=1),now)["candidate"]["spellID"]==101
    unknown=frame(now+.1,actions,tick=2,combat=2)
    report=candidate(run,unknown,now+.1)
    assert report["status"]=="UNKNOWN"
    assert run.group_run["step_index"]==1 and run.last_group_terminal is None
    ended=frame(now+.2,actions,tick=3,combat=0)
    report=candidate(run,ended,now+.2)
    assert report["candidate"]["spellID"]==303
    assert run.group_run is None and run.last_group_terminal["finished"] is True
    assert run.last_group_terminal["completed"] is False


def test_group_inner_unknown_does_not_advance_or_create_terminal():
    now=time.monotonic()
    rows={1:{"spellID":101,"group":{"name":"组内未知","rounds":1,"steps":{
        1:{"spellID":101,"strategies":{1:{"mode":"use","conditions":{
            1:{"kind":"cdmBuff","spellID":999,"value":True}}}}},
        2:{"spellID":202}},"maintain":False,"adoptCurrentCast":False,"exit":"next"}}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    live=frame(now,[action(101),action(202,2)])
    report=candidate(run,live,now)
    assert report["status"]=="UNKNOWN"
    assert run.group_run["step_index"]==1 and run.group_run["successful_steps"]==0
    assert run.last_group_terminal is None


def test_group_aborts_on_target_change_and_requires_target_epoch():
    now=time.monotonic()
    rows={1:{"spellID":101,"group":{"name":"G","rounds":2,"steps":{1:{"spellID":101}},
        "maintain":False,"exit":"next"}},2:{"spellID":202}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    fields=frame(now,[action(101),action(202,2)])
    assert candidate(run,fields,now)["candidate"]["spellID"]==101
    changed=frame(now+.1,[action(101),action(202,2)],tick=2)
    changed["目标代次"]=8
    assert candidate(run,changed,now+.1)["candidate"]["spellID"]==202
    assert run.group_run is None and run.index==2
    assert run.last_group_terminal["reason"]=="目标已切换，技能组按原序列语义结束"
    assert run.last_group_terminal["finished"] is True and run.last_group_terminal["completed"] is False

    run=ListLoopRun(); assert run.arm(rows,"none")
    missing=frame(now,[action(101),action(202,2)]); missing["目标代次"]=None
    result=candidate(run,missing,now)
    assert result["status"]=="UNKNOWN" and "目标代次" in result["reason"]


def test_single_group_finishes_cleanly_when_target_changes():
    now=time.monotonic()
    rows={1:{"spellID":101,"group":{"name":"G","rounds":2,"steps":{
        1:{"spellID":101}},"maintain":False,"exit":"next"}}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    fields=frame(now,[action(101)])
    assert candidate(run,fields,now)["status"]=="CANDIDATE"
    changed=frame(now+.1,[action(101)],tick=2); changed["目标代次"]=8
    report=candidate(run,changed,now+.1)
    assert report["status"]=="COMPLETED"
    assert "目标已切换" in report["reason"]
    assert run.last_group_terminal["finished"] is True and run.last_group_terminal["completed"] is False


def test_group_target_loop_restarts_at_first_row_and_adopt_cast_fails_closed():
    now=time.monotonic()
    rows={1:{"spellID":101},2:{"spellID":202}}
    run=ListLoopRun(); assert run.arm(rows,"target")
    fields=frame(now,[action(101),action(202,2)])
    assert candidate(run,fields,now)["candidate"]["index"]==1
    assert run.succeeded(1) and run.index==2
    changed=frame(now+.1,[action(101),action(202,2)],tick=2); changed["目标代次"]=8
    assert candidate(run,changed,now+.1)["candidate"]["index"]==1 and run.index==1

    group_rows={1:{"spellID":101,"group":{"name":"G","rounds":1,"steps":{1:{"spellID":101}},
        "adoptCurrentCast":True}}}
    run=ListLoopRun(); assert run.arm(group_rows,"none")
    result=candidate(run,fields,now)
    assert result["status"]=="UNKNOWN" and "沿用当前施法" in result["reason"]


def test_group_adopts_matching_public_cast_until_exact_success_then_continues():
    now=time.monotonic()
    group={"name":"沿用寒冰箭","rounds":1,"steps":{
        1:{"spellID":101},2:{"spellID":202}},"maintain":False,
        "adoptCurrentCast":True,"exit":"next"}
    run=ListLoopRun(); assert run.arm({1:{"spellID":101,"group":group}},"none")
    start={"序号":1,"类型":4,"技能ID":101,"施法身份":51}
    first=frame(now,[action(101),action(202,2)],tick=1)
    first["施法事件观察"]["事件"]=[start]
    history=CastHistory(); assert history.observe(first,now)
    runtime=history.state_for_rows({1:{"spellID":101}},now)
    report=candidate(run,first,now,runtime)
    assert report["status"]=="WAIT" and "等待精确成功" in report["reason"], report
    assert run.group_run["step_index"]==1 and run.group_run["adopted_cast"]["cast_token"]==51

    success={"序号":2,"类型":8,"技能ID":101,"施法身份":51}
    second=frame(now+.1,[action(101),action(202,2)],tick=2)
    second["施法事件观察"]["事件"]=[start,success]
    assert history.observe(second,now+.1)
    runtime=history.state_for_rows({1:{"spellID":101}},now+.1)
    report=candidate(run,second,now+.1,runtime)
    assert report["status"]=="CANDIDATE"
    assert report["candidate"]["spellID"]==202 and report["candidate"]["index"]==2
    assert run.group_run["successful_steps"]==1 and run.group_run["step_index"]==2


def test_adopted_cast_failure_retries_first_step_and_event_gap_stops_group():
    now=time.monotonic()
    group={"name":"失败重试","rounds":1,"steps":{
        1:{"spellID":101},2:{"spellID":202}},"maintain":False,
        "adoptCurrentCast":True,"exit":"next"}
    rows={1:{"spellID":101,"group":group}}
    start={"序号":1,"类型":4,"技能ID":101,"施法身份":51}
    runtime={"current_cast":{"known":True,"active":{
        "spellID":101,"castToken":51,"kind":4,"sequence":1}}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    first=frame(now,[action(101),action(202,2)],tick=1); first["施法事件观察"]["事件"]=[start]
    assert candidate(run,first,now,runtime)["status"]=="WAIT"
    failed={"序号":2,"类型":10,"技能ID":101,"施法身份":51}
    second=frame(now+.1,[action(101),action(202,2)],tick=2)
    second["施法事件观察"]["事件"]=[start,failed]
    report=candidate(run,second,now+.1,{"current_cast":{"known":True,"active":None}})
    assert report["status"]=="WAIT" and run.group_run["step_index"]==1
    report=candidate(run,second,now+.2,{"current_cast":{"known":True,"active":None}})
    assert report["status"]=="CANDIDATE" and report["candidate"]["spellID"]==101
    assert run.group_run["step_index"]==1 and run.group_run["successful_steps"]==0

    run=ListLoopRun(); assert run.arm(rows,"none")
    assert candidate(run,first,now,runtime)["status"]=="WAIT"
    gap=[{"序号":serial,"类型":3,"技能ID":303,"施法身份":70+serial}
         for serial in range(3,10)]
    lost=frame(now+.2,[action(101),action(202,2)],tick=9)
    lost["施法事件观察"]["事件"]=gap
    report=candidate(run,lost,now+.2,{"current_cast":{"known":False,"active":None}})
    assert report["status"]=="STOPPED" and "事件记录不连续" in report["reason"]


def test_adopted_cast_counts_toward_repeated_first_step_without_double_sending():
    now=time.monotonic()
    group={"name":"首步重复","rounds":1,"steps":{
        1:{"spellID":101,"repeatCount":2},2:{"spellID":202}},
        "maintain":False,"adoptCurrentCast":True,"exit":"next"}
    run=ListLoopRun(); assert run.arm({1:{"spellID":101,"group":group}},"none")
    start={"序号":1,"类型":4,"技能ID":101,"施法身份":51}
    first=frame(now,[action(101),action(202,2)],tick=1)
    first["施法事件观察"]["事件"]=[start]
    assert candidate(run,first,now,{'current_cast':{'known':True,'active':{
        'spellID':101,'castToken':51,'kind':4,'sequence':1}}})['status']=='WAIT'
    success={"序号":2,"类型":8,"技能ID":101,"施法身份":51}
    second=frame(now+.1,[action(101),action(202,2)],tick=2)
    second["施法事件观察"]["事件"]=[start,success]
    report=candidate(run,second,now+.1,{'current_cast':{'known':True,'active':None}})
    assert report['status']=='WAIT' and run.group_run['step_successes']==1
    report=candidate(run,second,now+.2,{'current_cast':{'known':True,'active':None}})
    assert report['status']=='CANDIDATE' and report['candidate']['spellID']==101
    assert run.group_run['step_index']==1 and run.group_run['step_successes']==1


def test_group_step_order_is_numeric_not_json_insertion_order():
    now=time.monotonic()
    steps={2:{"spellID":202},1:{"spellID":101}}
    rows={1:{"spellID":101,"group":{"name":"G","rounds":1,"steps":steps,
        "maintain":False,"exit":"next"}}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    result=candidate(run,frame(now,[action(101),action(202,2)]),now)
    assert result["candidate"]["spellID"]==101
    assert result["candidate"]["index"]==1


def test_group_rebinds_each_step_to_the_current_cast_event_sequence():
    now=time.monotonic()
    rows={1:{"spellID":101,"group":{"name":"G","rounds":1,"steps":{
        1:{"spellID":101},2:{"spellID":202}},"maintain":False,"exit":"next"}}}
    actions=[action(101,1),action(202,2)]
    run=ListLoopRun(); assert run.arm(rows,"none")
    first_fields=frame(now,actions,tick=11)
    first=candidate(run,first_fields,now)["candidate"]
    assert first["event_sequence"]==11
    assert run.succeeded(first["dispatch_index"])
    second_fields=frame(now+.1,actions,tick=12)
    second=candidate(run,second_fields,now+.1)["candidate"]
    assert second["dispatch_index"]==2
    assert second["event_sequence"]==12


def test_restart_group_keeps_every_combat_quota_and_only_resets_step_progress():
    now=time.monotonic()
    rows={1:{"spellID":101,"group":{"name":"G","rounds":2,"steps":{
        1:{"spellID":101,"usagePolicy":"combat"},
        2:{"spellID":202,"usagePolicy":"combat"}},
        "maintain":False,"adoptCurrentCast":False,"exit":"next"}}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    fields=frame(now,[action(101,1),action(202,2)],combat=1)
    assert candidate(run,fields,now)["candidate"]["spellID"]==101
    assert run.succeeded(1) and run.group_run["step_index"]==2
    assert ("group",1,1) in run.combat_used
    assert run.restart_group("本步结果未知") is True
    assert run.group_run is not None and run.group_run["step_index"]==1
    assert run.group_run["round"]==1 and run.group_run["step_successes"]==0
    assert run.group_run["successful_steps"]==0
    assert run.phase=="ARMED" and run.last_group_terminal is None
    # 每战斗额度随组对象保留：已用完额度的首步被跳过，不重复派发。
    assert ("group",1,1) in run.combat_used
    assert run.usage_counts()=={1:1}
    assert candidate(run,fields,now)["candidate"]["spellID"]==202


def test_completed_group_count_requires_at_least_one_successful_cast():
    now=time.monotonic()
    rows={1:{"spellID":101,"group":{"name":"G","rounds":1,"steps":{
        1:{"spellID":101}},"maintain":False,"exit":"next"}}}
    run=ListLoopRun(); assert run.arm(rows,"none")
    fields=frame(now,[action(101)])
    result=candidate(run,fields,now); assert result["status"]=="CANDIDATE"
    assert run.succeeded(1)
    assert run.phase=="COMPLETED" and run.completed_groups==1
