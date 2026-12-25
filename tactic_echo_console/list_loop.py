"""新版 TEK 固定列表循环执行状态机。

使用能力表允许且经验证的 Format 10 状态来源和精确施法回执。技能组复用同一输入保护链；
`usable`、`power_ok`、`in_range` 资格未知按用户约束不作否决，且原始值仍为 UNKNOWN；
缺少目标代次、施法身份或其他公开策略状态时仍失败关闭，不降级为普通按键派发。
"""
from qualification_policy import passive_qualification_passes
import copy
import math
import time

from offline_priority import check as check_row
from maintenance_preview import evaluate_row
from plan_model import sequence
from strategy_preview import (action_key_conflicts, action_public_state, public_state,
                              select_direct_spell_action, runtime_dispatch_context)
from trigger_policy import TriggerPolicyState, selection_identity
from qualification_policy import unknown_qualification_passes, target_mode_decision, cooldown_qualification_passes
from skill_eligibility import unit_range_eligibility
from condition_capabilities import is_mode_value_supported


class ListLoopRun:
    MODES = {"none", "normal", "target", "combat"}
    GROUP_FIELDS = {"name", "rounds", "steps", "maintain", "adoptCurrentCast", "exit"}
    BEHAVIOR_FIELDS = {"trigger", "scope", "emergency", "after", "preempt", "preemptChannel"}

    def __init__(self):
        self.rows = None
        self.loop_mode = "none"
        self.index = 1
        self.step_successes = 0
        self.combat_used = set()
        self.previous_combat = None
        self.session = None
        self.event_sequence = None
        self.target_generation = None
        self.group_run = None
        self.completed_groups = 0
        # 最近一次技能组终态。用于外层 APL 与只读预览消费同一完成事实；
        # 它不替代 group_run，也不代表父策略触发额度已消耗。
        self.last_group_terminal = None
        self.trigger_policy = TriggerPolicyState()
        self.candidate_trigger = None
        self.observed_combat = None
        self.adopted_success_count = 0
        self.adopted_failure_count = 0
        self.session_review_required = False
        self.phase = "STOPPED"
        self.reason = "未启动"

    def arm(self, rows, loop_mode="none"):
        if loop_mode not in self.MODES:
            self.reason = "列表循环方式无效"
            return False
        try:
            normalized = sequence(rows, 16)
        except (TypeError, ValueError):
            self.reason = "列表循环配置无效"
            return False
        if not normalized:
            self.reason = "列表循环为空"
            return False
        self.rows = copy.deepcopy(normalized)
        self.loop_mode = loop_mode
        self.index = 1
        self.step_successes = 0
        self.combat_used.clear()
        self.previous_combat = None
        self.session = None
        self.event_sequence = None
        self.target_generation = None
        self.group_run = None
        self.completed_groups = 0
        self.last_group_terminal = None
        self.trigger_policy = TriggerPolicyState()
        self.candidate_trigger = None
        self.observed_combat = None
        self.adopted_success_count = 0
        self.adopted_failure_count = 0
        self.session_review_required = False
        self.phase = "ARMED"
        self.reason = "等待公开状态"
        return True

    def pause(self, reason="用户暂停"):
        """暂停保留列表、当前步骤、重复数、额度和技能组游标。"""
        if self.phase in ("ARMED", "PAUSED"):
            self.phase = "PAUSED"
            self.reason = str(reason)
            return True
        return False

    def require_session_review(self, fields=None):
        """会话身份变化时保留进度，但阻止继续使用旧目标／施法代次。"""
        self.session_review_required = True
        self.pause("AP 会话变化；目标或施法事件可能在断线期间变化，需人工核查后继续")
        return True

    def resume(self, fields=None, *, acknowledge_session_change=False):
        if self.phase != "PAUSED":
            return False
        if self.session_review_required:
            if acknowledge_session_change is not True or not isinstance(fields, dict):
                self.reason = "AP 会话变化待人工核查；未恢复运行"
                return False
            frame = fields.get("采集帧身份")
            session = frame.get("session") if isinstance(frame, dict) else None
            observed_at = frame.get("observed_at") if isinstance(frame, dict) else None
            now = time.monotonic()
            event_state = fields.get("施法事件观察")
            event_sequence = event_state.get("序号") if isinstance(event_state, dict) else None
            if (type(session) is not int or not 1 <= session <= 0xFFFFFFFF
                    or type(observed_at) not in (int, float) or not math.isfinite(observed_at)
                    or now < observed_at or now - observed_at > 0.5
                    or not isinstance(event_state, dict) or event_state.get("身份版本") != 2
                    or not self._is_counter(event_sequence)):
                self.reason = "当前 AP 帧过期或施法事件身份无效；不能恢复"
                return False
            needs_target = self.group_run is not None or self.loop_mode == "target"
            target_generation = fields.get("目标代次")
            if needs_target and not self._is_counter(target_generation):
                self.reason = "目标代次未知；不能恢复目标相关进度"
                return False
            self.session = session
            self.event_sequence = event_sequence
            self.target_generation = target_generation if self._is_counter(target_generation) else None
            self.previous_combat = None
            self.observed_combat = None
            self.trigger_policy.invalidate_combat_context()
            if self.group_run is not None:
                self.group_run["target_generation"] = target_generation
                self.group_run["event_sequence"] = event_sequence
            self.session_review_required = False
        self.phase = "ARMED"
        self.reason = "已继续；等待新鲜公开状态"
        return True

    def prepare_plan_save(self):
        """保存期间取消未完成组并回到父行；不结算完成额度或清空其余历史。"""
        if self.group_run is not None:
            self.stop("保存方案：恢复未完成的父行")
        self.session_review_required = False
        self.phase = "PAUSED"
        self.reason = "方案已保存；运行意图暂停，等待继续"
        return True

    def restart_group(self, reason="组从头重来"):
        """组内步骤从头重来，但保留每战斗额度、触发额度与精确成功历史。

        与 stop() 不同：不丢弃组运行对象，避免新建对象把 combat_used 等
        额度状态与 trigger_policy 记忆一起清零后超发；只清掉步骤游标、
        本次步骤计数与沿用施法绑定。父策略额度仍不结算。
        """
        group = self.group_run
        steps = group.get("steps") if isinstance(group, dict) else None
        if not isinstance(steps, dict) or not steps:
            return False
        first = next((index for index in sorted(steps)
                      if isinstance(steps[index], dict)
                      and steps[index].get("enabled", True) is not False), None)
        if first is None:
            return False
        group["round"] = 1
        group["step_index"] = first
        group["step_successes"] = 0
        group["successful_steps"] = 0
        group["adopted_cast"] = None
        group["target_generation"] = self.target_generation
        group["event_sequence"] = self.event_sequence
        self.step_successes = 0
        self.candidate_trigger = None
        self.phase = "ARMED"
        self.session_review_required = False
        self.reason = str(reason)
        return True

    def reset(self, reason="用户重置运行进度"):
        rows = copy.deepcopy(self.rows)
        mode = self.loop_mode
        if not isinstance(rows, dict) or not rows:
            self.stop(reason)
            self.session_review_required = False
            return False
        if not self.arm(rows, mode):
            return False
        self.phase = "STOPPED"
        self.reason = reason
        self.session_review_required = False
        return True

    def stop(self, reason="已停止"):
        # 显式停止／异常出口对应原版 GROUP_STOPPED / GROUP_INVALIDATED：
        # 恢复到父条目，不把半途进度误报为完成或消耗父策略额度。
        group = self.group_run
        if isinstance(group, dict):
            self.last_group_terminal = {
                "parent_index": group.get("parent_index"), "reason": reason,
                "round": group.get("round"), "rounds": group.get("rounds"),
                "successful_steps": group.get("successful_steps", 0),
                "finished": False, "completed": False,
                "policy_consumed": False, "cancelled": True,
            }
            self.index = group.get("parent_index", self.index)
            self.group_run = None
            self.step_successes = 0
            self.candidate_trigger = None
        self.phase = "STOPPED"
        self.reason = reason
        self.session_review_required = False

    @staticmethod
    def _is_counter(value):
        return type(value) is int and 0 <= value <= 0xFFFFFFFF

    def _observe_lifecycle(self, fields):
        frame = fields.get("采集帧身份") if isinstance(fields, dict) else None
        session = frame.get("session") if isinstance(frame, dict) else None
        if type(session) is not int or not 1 <= session <= 0xFFFFFFFF:
            return "UNKNOWN", "AP 会话身份未知"
        if self.session is None:
            self.session = session
        elif self.session != session:
            self.session = session
            self.event_sequence = None
            self.target_generation = None
            self.previous_combat = None
            self.observed_combat = None
            self.trigger_policy.invalidate_combat_context()
            if self.group_run is not None or self.loop_mode == "target":
                self.require_session_review(fields)
                return "REVIEW_REQUIRED", self.reason
            return "UNKNOWN", "AP 会话变化；列表进度保留，等待连续的新鲜观察"

        event_state = fields.get("施法事件观察") if isinstance(fields, dict) else None
        event_sequence = event_state.get("序号") if isinstance(event_state, dict) else None
        if isinstance(event_state, dict) and event_state.get("身份版本") == 2 and self._is_counter(event_sequence):
            if self.event_sequence is not None and event_sequence < self.event_sequence:
                if self.group_run is not None or self.loop_mode == "target":
                    self.stop("施法事件代次倒退，疑似插件重载；需重新启动列表循环")
                    return "STOPPED", self.reason
            self.event_sequence = event_sequence
        elif self.group_run is not None or self.loop_mode == "target":
            return "UNKNOWN", "目标范围运行需要有效的施法事件代次"
        if self.group_run is not None or self.loop_mode == "target":
            if self.event_sequence != event_sequence:
                return "UNKNOWN", "施法事件代次未能确认"

        generation = fields.get("目标代次") if isinstance(fields, dict) else None
        needs_target_generation = self.group_run is not None or self.loop_mode == "target"
        if needs_target_generation and not self._is_counter(generation):
            return "UNKNOWN", "目标代次未知；请更新 Format 10 插件并等待有效观察"
        if self._is_counter(generation):
            if self.target_generation is None:
                self.target_generation = generation
            elif generation != self.target_generation:
                self.target_generation = generation
                if self.group_run is not None:
                    self._finish_group("目标已切换，技能组按原序列语义结束")
                if self.loop_mode == "target":
                    self.group_run = None
                    self.index = 1
                    self.step_successes = 0

        rows_to_check = list(self.rows.values()) if isinstance(self.rows, dict) else []
        if self.group_run is not None:
            rows_to_check.extend(self.group_run["steps"].values())
        needs_combat = self.loop_mode == "combat" or any(
            isinstance(row, dict) and row.get("usagePolicy", "always") == "combat"
            for row in rows_to_check
        )
        combat_raw = fields.get("战斗") if isinstance(fields, dict) else None
        self.observed_combat = bool(combat_raw) if combat_raw in (0, 1) else None
        self.trigger_policy.observe_combat(self.observed_combat)
        if needs_combat and combat_raw not in (0, 1):
            return "UNKNOWN", "当前步骤需要战斗状态，但公开状态未知"
        if combat_raw in (0, 1):
            combat = bool(combat_raw)
            if self.previous_combat is True and combat is False:
                self.combat_used.clear()
                if self.loop_mode == "combat":
                    self.group_run = None
                    self.index = 1
                    self.step_successes = 0
            self.previous_combat = combat
        return "READY", ""

    @staticmethod
    def _legacy_defaults(row):
        defaults = {
            "requireReady": False, "moving": "any", "activity": "any",
            "experimentalEnemies": False, "enemyMin": None, "enemyMax": None,
            "manaOp": "any", "manaValue": None, "distanceOp": "any",
            "distanceValue": None, "cdmKind": "none", "cdmState": "active",
            "cdmSpellID": None,
        }
        # cdmKind=none 时 cdmState/cdmSpellID 不参与任何求值，是配置标准化写入的死字段。
        # 旧值（如 inactive）不应再把条目判成"尚未迁移"，否则技能组入口被误挡。
        base = dict(defaults)
        if row.get("cdmKind", "none") == "none":
            base.pop("cdmState", None)
            base.pop("cdmSpellID", None)
        return all(row.get(key, default) == default for key, default in base.items())

    @staticmethod
    def _behavior_ready(row):
        behavior = row.get("behavior") or {}
        if not isinstance(behavior, dict):
            return False, "触发行为配置格式未知"
        if set(behavior) - ListLoopRun.BEHAVIOR_FIELDS:
            return False, "触发行为包含未知字段"
        trigger = behavior.get("trigger", "continuous")
        scope = behavior.get("scope", "entry")
        if (trigger not in ("continuous", "edge", "target", "combat")
                or scope not in ("entry", "spell")
                or (trigger == "edge" and scope != "entry")
                or (row.get("group") is not None and scope != "entry")):
            return False, "触发字段取值未知"
        # 高级行为字段统一问能力表（list 口径），与优先级主线、UI 能力声明共用事实来源；
        # 抢占/紧急由 Workbench 生命周期链消费，带这些字段的行本身仍是合法候选。
        for field in ("preempt", "preemptChannel", "emergency", "after"):
            value = behavior.get(field, False if field != "after" else "resume")
            if not is_mode_value_supported(field, value, "list"):
                return False, field + " 的取值超出 list 入口已支持范围"
        return True, ""

    @staticmethod
    def _trigger_key(row, index, group_run=None, *, group_entry=False):
        behavior = row.get("behavior") or {}
        if isinstance(behavior, dict) and behavior.get("scope", "entry") == "spell":
            return ("spell", row.get("spellID"))
        if group_entry:
            return ("group-entry", index)
        if group_run is not None:
            return ("group-step", group_run["parent_index"], index)
        return ("row", index)

    def _trigger_ready(self, row, index, strategy_result, group_run=None, *, group_entry=False, observe=True):
        behavior = row.get("behavior") or {}
        trigger = behavior.get("trigger", "continuous") if isinstance(behavior, dict) else None
        key = self._trigger_key(row, index, group_run, group_entry=group_entry)
        target = selection_identity(self.target_generation)
        result = self.trigger_policy.check(
            key, trigger, strategy_result, observe=observe,
            combat=self.observed_combat, target=target)
        epoch = self.trigger_policy.combat_epoch if trigger == "combat" else None
        return result, key, trigger, epoch, target if trigger == "target" else None

    def observe_edges(self, fields, now, runtime_state=None):
        """派发等待回执期间仍采样明确的条件不满足，以便正确重新武装。"""
        state = self._state(fields, now, runtime_state)
        if state is None:
            return
        self.observed_combat = state.get("combat")
        self.trigger_policy.observe_combat(state.get("combat"))
        sources = [(self.rows, None)]
        if self.group_run is not None:
            sources.append((self.group_run["steps"], self.group_run))
        for rows, group_run in sources:
            for index, row in rows.items():
                if not isinstance(row, dict) or row.get("enabled", True) is False:
                    continue
                behavior = row.get("behavior") or {}
                if not isinstance(behavior, dict) or behavior.get("trigger", "continuous") != "edge":
                    continue
                strategy, _ = evaluate_row(row, state)
                key = self._trigger_key(row, index, group_run,
                                        group_entry=group_run is None and row.get("group") is not None)
                self.trigger_policy.observe_false(key, strategy)

    @staticmethod
    def _usage_key(row_index, group_run=None, step_index=None):
        if group_run is None:
            return row_index
        return ("group", group_run["parent_index"], step_index)

    def usage_counts(self):
        """提供给发送前的第二次公开策略复核，确保次数状态没有过期。"""
        if self.group_run is None:
            row = self.rows.get(self.index) if isinstance(self.rows, dict) else None
            index = self.index
        else:
            index = self.group_run["step_index"]
            row = self.group_run["steps"].get(index)
        if not isinstance(row, dict):
            return {}
        key = self._usage_key(self.index, self.group_run, index if self.group_run else None)
        used = self.step_successes
        if key in self.combat_used:
            used = row.get("repeatCount", 1)
        return {index: used}

    def _state(self, fields, now, runtime_state):
        state = public_state(fields, now,mode='list')
        if state is not None and isinstance(runtime_state, dict):
            state.update(runtime_state)
        return state

    def _group_definition(self, row):
        group = row.get("group")
        if not isinstance(group, dict):
            return None, "技能组配置未知"
        if set(group) - self.GROUP_FIELDS:
            return None, "技能组包含尚未识别的字段"
        try:
            steps = sequence(group.get("steps"), 36)
        except (TypeError, ValueError):
            return None, "技能组步骤格式无效"
        rounds = group.get("rounds", 1)
        maintain = group.get("maintain", False)
        adopt = group.get("adoptCurrentCast", False)
        exit_mode = group.get("exit", "next")
        name = group.get("name")
        if (type(rounds) is not int or not 1 <= rounds <= 99
                or type(maintain) is not bool or type(adopt) is not bool
                or exit_mode not in ("next", "stop")
                or not isinstance(name, str) or not 1 <= len(name.encode("utf-8")) <= 64
                or any(ord(char) < 32 or char == "|" for char in name)):
            return None, "技能组轮次、维持、退出方式或名称无效"
        if not steps or any(not isinstance(step, dict) or step.get("group") is not None for step in steps.values()):
            return None, "技能组为空、格式无效或包含嵌套组"
        enabled = [steps[index] for index in sorted(steps)
                   if steps[index].get("enabled", True) is not False]
        if not enabled:
            return None, "技能组没有启用步骤"
        if row.get("spellID") != enabled[0].get("spellID"):
            return None, "技能组占位技能与首个启用步骤不一致"
        return {
            "name": name, "steps": copy.deepcopy(steps), "rounds": rounds,
            "maintain": maintain, "adoptCurrentCast": adopt, "exit": exit_mode,
        }, ""

    def _enter_group(self, row, fields, actions, now, runtime_state):
        if type(row.get("enabled", True)) is not bool:
            return "UNKNOWN", "技能组启用状态未知"
        if row.get("enabled", True) is False:
            return "SKIP", "技能组已停用"
        if row.get("unverified") is True:
            return "UNKNOWN", "技能组首个技能身份尚未验证"
        target_allowed, _target_mode, target_note = target_mode_decision(
            row.get("targetMode", "auto"), fields)
        if not target_allowed:
            return "UNKNOWN", target_note
        if not self._legacy_defaults(row):
            return "UNKNOWN", "技能组条目含尚未迁移的旧版条件字段"
        behavior_ready, behavior_reason = self._behavior_ready(row)
        if not behavior_ready:
            return "UNKNOWN", behavior_reason
        if row.get("repeatCount", 1) != 1:
            return "UNKNOWN", "技能组使用组内轮次；父条目次数必须为 1"
        usage = row.get("usagePolicy", "always")
        if usage not in ("always", "combat"):
            return "UNKNOWN", "技能组每目标一次需要目标实体身份"
        usage_key = self._usage_key(self.index)
        if usage == "combat" and usage_key in self.combat_used:
            return "SKIP", "本战斗已完成该技能组"
        definition, reason = self._group_definition(row)
        if definition is None:
            return "UNKNOWN", reason
        if not self._is_counter(fields.get("目标代次")):
            return "UNKNOWN", "目标代次未知，不能安全启动技能组"
        event_state = fields.get("施法事件观察")
        event_sequence = event_state.get("序号") if isinstance(event_state, dict) else None
        if (not isinstance(event_state, dict) or event_state.get("身份版本") != 2
                or not self._is_counter(event_sequence)):
            return "UNKNOWN", "施法事件身份未知，不能安全启动技能组"
        state = self._state(fields, now, runtime_state)
        if state is None:
            return "UNKNOWN", "等待有效且新鲜的公开状态"
        strategy, strategy_reason = evaluate_row(row, state)
        trigger_result, trigger_key, trigger, trigger_epoch, trigger_target = self._trigger_ready(
            row, self.index, strategy, group_entry=True)
        if trigger_result[0] is None:
            return "UNKNOWN", trigger_result[1]
        if strategy is False:
            return "SKIP", strategy_reason or "技能组使用策略未满足"
        if strategy is not True:
            return "UNKNOWN", strategy_reason or "技能组策略状态未知"
        if trigger_result[0] is False:
            if trigger == "combat" and trigger_result[1] == "每战斗触发：等待进入战斗":
                return "WAIT", trigger_result[1]
            return "SKIP", trigger_result[1]
        first_enabled = next(i for i in sorted(definition["steps"])
                             if definition["steps"][i].get("enabled", True) is not False)
        group_run = {
            **definition, "parent_index": self.index, "round": 1,
            "step_index": first_enabled, "step_successes": 0,
            "successful_steps": 0,
            "target_generation": fields["目标代次"],
            "event_sequence": event_sequence,
            "trigger_key": trigger_key,
            "trigger": trigger,
            "trigger_epoch": trigger_epoch,
            "trigger_target": trigger_target,
            "adopted_cast": None,
        }
        self.last_group_terminal = None
        self.candidate_trigger = None
        if definition["adoptCurrentCast"]:
            current = runtime_state.get("current_cast") if isinstance(runtime_state, dict) else None
            if not isinstance(current, dict) or current.get("known") is not True:
                return "UNKNOWN", "沿用当前施法已启用，但公开施法身份尚未确认"
            active = current.get("active")
            first_step = definition["steps"][first_enabled]
            if isinstance(active, dict) and active.get("spellID") == first_step.get("spellID"):
                token = active.get("castToken")
                start_sequence = active.get("sequence")
                if (type(token) is not int or token <= 0
                        or not self._is_counter(start_sequence)
                        or start_sequence > event_sequence):
                    return "UNKNOWN", "沿用当前施法缺少有效的精确身份或起手序号"
                step_state, step_reason = evaluate_row(first_step, state)
                if step_state is None:
                    return "UNKNOWN", "沿用当前施法的首步策略状态未知"
                if step_state is True:
                    step_trigger, step_key, step_mode, step_epoch, step_target = self._trigger_ready(
                        first_step, first_enabled, step_state, group_run)
                    if step_trigger[0] is None:
                        return "UNKNOWN", step_trigger[1]
                    if step_trigger[0] is True:
                        group_run["adopted_cast"] = {
                            "spell_id": first_step["spellID"], "cast_token": token,
                            "last_sequence": event_sequence,
                        }
                        self.candidate_trigger = (step_key, step_mode, step_epoch, step_target)
        self.group_run = group_run
        self.step_successes = 0
        return "ENTER_GROUP", "已进入技能组：" + definition["name"]

    def _observe_adopted_cast(self, fields):
        group = self.group_run
        adopted = group.get("adopted_cast") if isinstance(group, dict) else None
        if not isinstance(adopted, dict):
            return "ADVANCED", ""
        event_state = fields.get("施法事件观察") if isinstance(fields, dict) else None
        if not isinstance(event_state, dict) or event_state.get("身份版本") != 2:
            return "STOPPED", "沿用当前施法期间施法身份变为未知"
        sequence = event_state.get("序号")
        previous = adopted.get("last_sequence")
        entries = event_state.get("事件")
        if (not self._is_counter(sequence) or not self._is_counter(previous)
                or not isinstance(entries, (list, tuple)) or len(entries) > 8):
            return "STOPPED", "沿用当前施法期间施法事件字段无效"
        if sequence < previous:
            return "STOPPED", "沿用当前施法期间施法事件序号倒退"
        if sequence == previous:
            return "WAIT", "已沿用匹配的当前施法，等待精确成功或失败事件"
        if sequence - previous > 8:
            return "STOPPED", "沿用当前施法期间事件环可能丢失终态；停止技能组"
        fresh = [event for event in entries
                 if isinstance(event, dict) and type(event.get("序号")) is int
                 and event["序号"] > previous]
        if (not fresh or fresh[0].get("序号") != previous + 1
                or fresh[-1].get("序号") != sequence
                or any(b.get("序号") != a.get("序号") + 1 for a, b in zip(fresh, fresh[1:]))):
            return "STOPPED", "沿用当前施法期间事件记录不连续；无法确认结果"
        spell_id = adopted.get("spell_id")
        token = adopted.get("cast_token")
        outcome = None
        for event in fresh:
            kind = event.get("类型")
            event_spell = event.get("技能ID")
            event_token = event.get("施法身份")
            if (type(kind) is not int or kind not in (0, 3, 4, 5, 6, 7, 8, 9, 10, 11)
                    or type(event_spell) is not int or event_spell <= 0
                    or type(event_token) is not int or event_token <= 0):
                return "STOPPED", "沿用当前施法期间出现不可公开的事件身份"
            if event_token != token or event_spell != spell_id:
                return "STOPPED", "沿用当前施法期间出现其他技能事件；停止以保护序列"
            if kind == 8:
                outcome = "SUCCEEDED"
            elif kind in (9, 10, 11):
                outcome = "FAILED"
        adopted["last_sequence"] = sequence
        if outcome == "FAILED":
            group["adopted_cast"] = None
            self.candidate_trigger = None
            self.reason = "沿用的当前施法失败或被打断；保留技能组首步"
            self.adopted_failure_count += 1
            return "RETRY", self.reason
        if outcome == "SUCCEEDED":
            group["adopted_cast"] = None
            step_index = group.get("step_index")
            if not self.succeeded(step_index):
                return "STOPPED", self.reason
            self.adopted_success_count += 1
            if self.group_run is group and group.get("step_index") == step_index:
                return "RETRY", "沿用的当前施法已计入本步；仍需完成剩余次数"
            return "ADVANCED", "沿用的当前施法已精确成功并计入技能组"
        return "WAIT", "已沿用匹配的当前施法，等待精确成功或失败事件"

    def _inspect_spell(self, row, index, fields, actions, now, runtime_state, group_run=None):
        if not isinstance(row, dict):
            return "UNKNOWN", "当前列表条目格式未知", None
        if row.get("enabled", True) is False:
            return "SKIP", "条目已停用", None
        if type(row.get("enabled", True)) is not bool:
            return "UNKNOWN", "条目启用状态未知", None
        if row.get("unverified") is True:
            return "UNKNOWN", "技能身份尚未验证", None
        if row.get("group") is not None:
            return "UNKNOWN", "技能组中不允许嵌套技能组", None
        target_allowed, _target_mode, target_note = target_mode_decision(
            row.get("targetMode", "auto"), fields)
        if not target_allowed:
            return "UNKNOWN", target_note, None
        if not self._legacy_defaults(row):
            return "UNKNOWN", "条目含尚未迁移的旧版条件字段", None
        behavior_ready, behavior_reason = self._behavior_ready(row)
        if not behavior_ready:
            return "UNKNOWN", behavior_reason, None

        usage = row.get("usagePolicy", "always")
        if usage not in ("always", "combat"):
            return "UNKNOWN", "每目标一次需要公开的精确目标身份", None
        usage_key = self._usage_key(self.index, group_run, index if group_run else None)
        if usage == "combat" and usage_key in self.combat_used:
            return "SKIP", "本战斗已完成该条目", None

        sid = row.get("spellID")
        if type(sid) is not int or sid <= 0:
            return "UNKNOWN", "技能精确 ID 无效", None
        if sid in (5019, 6603, 75):
            return "UNKNOWN", "魔杖／自动攻击等持续动作的专用交接状态机尚未迁移", None
        state = self._state(fields, now, runtime_state)
        if state is None:
            return "UNKNOWN", "等待有效且新鲜的公开状态", None
        row, state, resolve_note = runtime_dispatch_context(actions, row, state)
        sid = row.get("spellID")
        strategy, strategy_reason = evaluate_row(row, state)
        trigger_result, trigger_key, trigger, trigger_epoch, trigger_target = self._trigger_ready(
            row, index, strategy, group_run)
        if trigger_result[0] is None:
            return "UNKNOWN", trigger_result[1], None
        if strategy is False:
            return "SKIP", strategy_reason or "策略条件未满足", None
        if strategy is not True:
            return "UNKNOWN", strategy_reason or "策略条件状态未知", None
        if trigger_result[0] is False:
            if trigger == "combat" and trigger_result[1] == "每战斗触发：等待进入战斗":
                return "WAIT", trigger_result[1], None
            return "SKIP", trigger_result[1], None

        if not isinstance(actions, list):
            return "UNKNOWN", "动作目录未知", None
        action, identity_note = select_direct_spell_action(actions,sid)
        if action is None:
            return "UNKNOWN", identity_note or "精确技能动作缺失或无绑定", None
        qualifications = action_public_state(actions, fields.get("技能属性目录"))
        qualifier_names = ("learned", "usable", "power_ok")
        unavailable = []
        unknown = []
        for name in qualifier_names:
            value = qualifications.get(name, {}).get(sid)
            if value is False:
                unavailable.append(name)
            elif value is not True and not unknown_qualification_passes(name,value):
                unknown.append(name)
        skill_metadata=(fields.get("技能属性目录",{}).get(sid)
                        if isinstance(fields.get("技能属性目录"),dict) else None)
        range_eligibility = unit_range_eligibility(
            qualifications.get("in_range",{}).get(sid),skill_metadata,sid,
            target_mode=row.get("targetMode","auto"),target_relation=state.get("target_type"))
        if sid != 6603:
            if range_eligibility == "FALSE": unavailable.append("in_range")
            elif range_eligibility == "UNKNOWN" and not unknown_qualification_passes("in_range", None):
                unknown.append("in_range")
        if not passive_qualification_passes(qualifications.get("passive", {}).get(sid)):
            unavailable.append("passive")
        cooldown_active = qualifications.get("cooldown_active", {}).get(sid)
        # 只有明确冷却中才阻断；UNKNOWN 放行但保留诊断，不改写原始值。
        if not cooldown_qualification_passes(cooldown_active):
            unavailable.append("cooldown_active")
        if unavailable:
            if row.get("skipUnavailable") is True:
                return "SKIP", "技能不可用且已启用跳过：" + ", ".join(unavailable), None
            if row.get("skipUnavailable") is False:
                return "WAIT", "技能不可用且未启用跳过：" + ", ".join(unavailable), None
            return "UNKNOWN", "不可用跳过设置未知", None
        if unknown:
            return "UNKNOWN", "技能学习、被动、可用性、资源或范围状态未知：" + ", ".join(unknown), None

        key = action.get("key")
        if type(key) is not int or key <= 0:
            return "UNKNOWN", "技能按键身份无效", None
        if action_key_conflicts(actions,action):
            return "UNKNOWN", "技能按键与其他动作冲突", None
        normalized = {
            "spellID": sid,
            "known": qualifications["learned"][sid],
            "usable": qualifications["usable"][sid],
            "power_ok": qualifications["power_ok"][sid],
            "in_range": qualifications["in_range"].get(sid),
            "range_eligibility": range_eligibility,
            "target_profile": qualifications.get("target_profile", {}).get(sid),
            "effect_relation": qualifications.get("effect_relation", {}).get(sid),
            "self_effect_only": qualifications.get("self_effect_only", {}).get(sid),
            "target_mode": row.get("targetMode", "auto"),
            "passive": qualifications.get("passive", {}).get(sid),
            "cooldown_active": cooldown_active,
            # 全局失控类型不能代替原版逐技能失控冷却；Format 10 当前未输出后者。
            "loss_control_clear": qualifications.get("loss_control_clear",{}).get(sid),
            "active": None, "cdmActive": None, "reason": action.get("reason"),
        }
        evaluation_row = copy.deepcopy(row)
        evaluation_row["enabled"] = True
        outcome = check_row(evaluation_row, normalized, state, index)
        if outcome is True:
            dispatch_rows = group_run["steps"] if group_run else self.rows
            contexts = []
            if group_run and group_run["maintain"]:
                contexts = [self.rows[group_run["parent_index"]]]
            candidate_reason = "固定列表当前步骤满足策略与公开资格"
            if target_note:
                candidate_reason += "；" + target_note
            if identity_note:
                candidate_reason += "；" + identity_note
            if resolve_note:
                candidate_reason += "；" + resolve_note
            return "CANDIDATE", candidate_reason, {
                "index": index, "parent_index": self.index, "spellID": sid, "key": key,
                "action_identity_note": identity_note,
                "group_name": group_run.get("name") if group_run else None,
                "group_round": group_run.get("round") if group_run else None,
                "target_generation": group_run.get("target_generation") if group_run else None,
                # 施法事件序号会随每个成功技能递增；末次复核必须绑定
                # 当前候选帧，而不是绑定进入技能组时的旧序号。
                "event_sequence": self.event_sequence if group_run else None,
                "dispatch_rows": copy.deepcopy(dispatch_rows),
                "dispatch_index": index,
                "context_rows": copy.deepcopy(contexts),
                "trigger_key": trigger_key,
                "trigger": trigger,
                "trigger_epoch": trigger_epoch,
                "trigger_target": trigger_target,
            }
        if outcome is False:
            return "UNKNOWN", "条目含有无法解释的非默认资格条件", None
        return "UNKNOWN", "固定列表策略或公开资格未知", None

    def _inspect_current(self, fields, actions, now, runtime_state):
        if self.group_run is None:
            row = self.rows.get(self.index)
            if not isinstance(row, dict):
                return "UNKNOWN", "当前列表条目格式未知", None
            if row.get("group") is not None:
                status, reason = self._enter_group(row, fields, actions, now, runtime_state)
                return status, reason, None
            return self._inspect_spell(row, self.index, fields, actions, now, runtime_state)

        group = self.group_run
        parent = self.rows.get(group["parent_index"])
        if group["maintain"]:
            state = self._state(fields, now, runtime_state)
            if state is None:
                return "UNKNOWN", "技能组维持策略需要有效且新鲜的公开状态", None
            keep, reason = evaluate_row(parent, state)
            if keep is False:
                exit_mode = group["exit"]
                self._finish_group("技能组维持条件结束")
                if exit_mode == "stop":
                    self.stop("技能组维持条件结束，已按设置停止派发")
                    return "STOPPED", self.reason, None
                return "GROUP_EXIT", reason or "技能组维持条件结束", None
            if keep is not True:
                return "UNKNOWN", reason or "技能组维持条件状态未知", None
        if group.get("adopted_cast") is not None:
            status, reason = self._observe_adopted_cast(fields)
            if status == "STOPPED":
                self.stop(reason)
                return "STOPPED", reason, None
            if status == "ADVANCED":
                return "GROUP_ADOPTED", reason or "沿用施法状态已更新", None
            if status == "RETRY":
                return "WAIT", reason, None
            return status, reason, None
        index = group["step_index"]
        row = group["steps"].get(index)
        return self._inspect_spell(row, index, fields, actions, now, runtime_state, group)

    def prepare(self, fields, actions, now, runtime_state=None):
        if self.phase != "ARMED":
            return {"status": self.phase, "reason": self.reason}
        lifecycle, reason = self._observe_lifecycle(fields)
        if lifecycle != "READY":
            self.reason = reason
            return {"status": lifecycle, "reason": reason}
        if self.phase == "COMPLETED":
            return {"status": "COMPLETED", "reason": self.reason}

        visited = set()
        for _ in range(16 + 36 * 99 + 1):
            state_key = ("group", self.group_run["parent_index"], self.group_run["round"], self.group_run["step_index"]) if self.group_run else ("row", self.index)
            if state_key in visited:
                self.reason = "本轮列表中的步骤均已明确跳过"
                return {"status": "NO_CANDIDATE", "reason": self.reason}
            visited.add(state_key)
            status, reason, candidate = self._inspect_current(fields, actions, now, runtime_state)
            if status == "CANDIDATE":
                self.reason = reason
                self.candidate_trigger = (candidate.get("trigger_key"), candidate.get("trigger"),
                                          candidate.get("trigger_epoch"), candidate.get("trigger_target"))
                return {"status": status, "reason": reason, "candidate": candidate}
            if status in ("ENTER_GROUP", "GROUP_EXIT", "GROUP_ADOPTED"):
                continue
            if status == "SKIP":
                if self.group_run is not None:
                    self._advance_group_step()
                else:
                    self._advance_after_step()
                if self.phase == "COMPLETED":
                    return {"status": "COMPLETED", "reason": self.reason}
                continue
            self.reason = reason
            return {"status": status, "reason": reason}

        self.reason = "列表执行超过安全步数上限"
        return {"status": "UNKNOWN", "reason": self.reason}

    def _advance_after_step(self):
        self.step_successes = 0
        if self.index < len(self.rows):
            self.index += 1
        elif self.loop_mode == "none":
            self.phase = "COMPLETED"
            self.reason = "列表循环已完成"
            return "COMPLETED"
        else:
            self.index = 1
        return "ADVANCED"

    def _advance_group_step(self):
        group = self.group_run
        if group is None:
            return self._advance_after_step()
        group["step_successes"] = 0
        self.step_successes = 0
        group["step_index"] += 1
        if group["step_index"] <= len(group["steps"]):
            return "ADVANCED"
        if group["round"] < group["rounds"]:
            group["round"] += 1
            group["step_index"] = 1
            return "NEXT_ROUND"
        self._finish_group("技能组已完成")
        return "GROUP_FINISHED"

    def _finish_group(self, reason):
        group = self.group_run
        if group is None:
            return
        successful_finish = reason == "技能组已完成" and group.get("successful_steps", 0) > 0
        policy_consumed = False
        # 原版在 GROUP_FINISHED 且整组至少有一次精确成功后才结算父策略；
        # 首个子技能成功不能提前占用整组的 edge/combat 额度。
        if successful_finish:
            parent_key = group.get("trigger_key")
            parent_trigger = group.get("trigger", "continuous")
            if not self.trigger_policy.succeeded(
                    parent_key, parent_trigger, epoch=group.get("trigger_epoch"),
                    target=group.get("trigger_target")):
                self.stop("技能组完成后无法安全记录父策略触发额度")
                self.last_group_terminal = {
                    "parent_index": group.get("parent_index"), "reason": reason,
                    "round": group.get("round"), "rounds": group.get("rounds"),
                    "successful_steps": group.get("successful_steps", 0),
                    "finished": False, "completed": False, "policy_consumed": False,
                }
                return
            policy_consumed = parent_trigger != "continuous"
        self.last_group_terminal = {
            "parent_index": group.get("parent_index"), "reason": reason,
            "round": group.get("round"), "rounds": group.get("rounds"),
            "successful_steps": group.get("successful_steps", 0),
            "finished": True, "completed": successful_finish,
            "policy_consumed": policy_consumed,
        }
        if successful_finish:
            self.completed_groups += 1
        parent = self.rows.get(group["parent_index"], {})
        if isinstance(parent, dict) and parent.get("usagePolicy", "always") == "combat":
            self.combat_used.add(self._usage_key(group["parent_index"]))
        self.index = group["parent_index"]
        self.group_run = None
        self.step_successes = 0
        self._advance_after_step()
        self.reason = reason

    def succeeded(self, index):
        expected_index = self.group_run["step_index"] if self.group_run else self.index
        if self.phase != "ARMED" or index != expected_index:
            self.reason = "成功回执与当前列表步骤身份不匹配"
            return False
        row = (self.group_run["steps"].get(expected_index)
               if self.group_run else self.rows.get(self.index))
        if not isinstance(row, dict):
            self.reason = "成功回执对应的列表步骤已丢失"
            return False
        repeat = row.get("repeatCount", 1)
        if type(repeat) is not int or not 1 <= repeat <= 99:
            self.reason = "当前步骤使用次数配置无效"
            return False
        if self.group_run:
            self.group_run["step_successes"] += 1
            self.group_run["successful_steps"] = self.group_run.get("successful_steps", 0) + 1
            count = self.group_run["step_successes"]
            self.step_successes = count
        else:
            self.step_successes += 1
            count = self.step_successes
        if count < repeat:
            self.reason = "当前步骤成功；等待剩余次数"
            return True
        trigger_info = self.candidate_trigger
        if isinstance(trigger_info, tuple) and len(trigger_info) == 4:
            trigger_key, trigger, trigger_epoch, trigger_target = trigger_info
            if not self.trigger_policy.succeeded(
                    trigger_key, trigger, epoch=trigger_epoch, target=trigger_target):
                self.stop("精确成功后无法安全记录触发额度")
                return False
        self.candidate_trigger = None
        key = self._usage_key(self.index, self.group_run, expected_index if self.group_run else None)
        if row.get("usagePolicy", "always") == "combat":
            self.combat_used.add(key)
        if self.group_run:
            self._advance_group_step()
        else:
            self._advance_after_step()
        if self.phase == "ARMED":
            self.reason = "当前步骤已由精确成功回执推进"
        return True
