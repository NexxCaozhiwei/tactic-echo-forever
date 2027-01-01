"""HUD 独立只读消费：复制生命周期，复用现有策略解释器。"""
import copy
from priority_preview import preview_priority


def _frame_stamp(fields):
    """帧身份只取小标量，避免为缓存键遍历整份观察。

    `fields` 里的动作目录、技能属性目录和资源信息都是大结构；它们随帧身份
    整体更新，所以帧身份相同即视为同一帧，不再逐个字符构造字符串。
    """
    frame = fields.get('采集帧身份')
    if isinstance(frame, dict):
        return tuple(sorted((str(key), repr(value)) for key, value in frame.items()))
    return repr(frame)


def _usage_stamp(runtime):
    counts = runtime.get('priority_usage_counts') if isinstance(runtime, dict) else None
    if not isinstance(counts, dict):
        return None
    return tuple(sorted((key, value) for key, value in counts.items() if type(value) is int))


def _policy_stamp(policy):
    """触发额度的可观察状态：键集合与次数变动都必须让缓存失效。"""
    state = getattr(policy, '__dict__', None)
    if not isinstance(state, dict):
        return None
    consumed = state.get('consumed')
    combat = state.get('combat_consumed')
    return (len(consumed) if isinstance(consumed, (set, frozenset)) else None,
            len(combat) if isinstance(combat, dict) else None,
            state.get('combat_epoch'), state.get('last_combat'), state.get('combat_rebaseline'))


class HudRecommendation:
    def __init__(self):
        self.key = None
        self.report = None
        self.time = None

    def refresh(self, fields, now, context, rows, runtime, policy, namespace, runner=None, runtime_owned=False,
                outside_combat_allowed=False):
        """只读求值；`runtime_owned=True` 表示调用方已为本帧单独构造 runtime，可直接读取。

        调用方自建且不再复用的 runtime 不必再复制一次；默认仍复制，保证预览器
        即使修改运行状态也不会泄漏到调用方。
        """
        stamp = fields.get('观察帧时间') if isinstance(fields, dict) else None
        if type(stamp) not in (int, float) or not 0 <= now - stamp <= 0.5:
            self.key = None; self.report = None; self.time = None
            return {'status': 'UNKNOWN', 'reason': 'HUD 观察过期或无效', 'candidate': None, 'rows': []}
        # 键只含小标量：行内容仍完整参与比较，运行状态用额度与触发状态摘要，
        # 观察状态用帧身份。内容相同的新字典不会失去推荐，帧改变则必然重算。
        key = (context,
               fields.get('目标代次') if isinstance(fields, dict) else None,
               fields.get('战斗') if isinstance(fields, dict) else None,
               bool(outside_combat_allowed),
               _frame_stamp(fields) if isinstance(fields, dict) else None,
               repr(rows),
               _usage_stamp(runtime),
               _policy_stamp(policy))
        if key == self.key and self.time is not None and 0 <= now - self.time < 0.05 and self.report is not None:
            return self.report
        runtime_state = runtime if runtime_owned and isinstance(runtime, dict) else copy.deepcopy(runtime)
        if runner is None:
            from maintenance_dispatch import outside_combat_priority_rows
            effective_rows, _, _ = outside_combat_priority_rows(rows, fields, outside_combat_allowed)
            report = preview_priority(effective_rows, fields, now, runtime_state=runtime_state,
                trigger_policy=copy.deepcopy(policy), trigger_namespace=namespace, observe_triggers=False)
        else:
            cloned = copy.deepcopy(runner)
            if cloned.phase == 'PAUSED' and not cloned.session_review_required: cloned.phase = 'ARMED'
            report = cloned.prepare(fields, fields.get('动作目录', []), now, runtime_state)
        self.key = key; self.time = now; self.report = report
        return report
