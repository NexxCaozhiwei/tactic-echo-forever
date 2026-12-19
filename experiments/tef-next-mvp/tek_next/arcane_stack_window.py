"""奥冲层数窗口 + 预派发前瞻门槛（独立实验，不改正式 TEF/TEK）。

替换 arcane_stack_hold 的 0.5 秒短时保持语义。新语义（用户 2026-12-18 确认）：

1. 层数只由成功施放奥术冲击推动：每命中一次 +1 层，最高 4 层。
2. 从「第一次触发生成 debuff」（首次出现 >=1 层）开始倒计时 18 秒；期间无论
   叠到 1/2/3/4 层都不刷新锚点；第 18 秒后层数无条件清零（游戏时钟）。
3. 权威四格（奥冲观察.CDM层数阈值，NATIVE_VISUAL/OBSERVATION_ONLY）给出层数；
   四格为 NULL 时：战斗中沿用上次层数，脱战/起步无历史按 0 层；NULL 不刷新锚点。
4. 预派发用「前瞻层数」= 真值 +（当前在读技能是奥冲 ? 1 : 0）；前瞻层数达到
   配置上限（如 0..2 的 max=2）时，不预派当前奥冲，改走 APL 下一个非奥冲技能。
   前瞻不写回真值、不建多跳链，每次预派都从真值重算，天然纠偏。

本模块是工作台实例级状态，随帧更新，不写磁盘。
"""
import math

WINDOW_SECONDS = 18.0


class ArcaneStackWindow:
    """按游戏帧时间维护 18 秒奥冲层数窗口，并输出只读快照。"""

    def __init__(self, window_seconds=WINDOW_SECONDS):
        self.window_seconds = float(window_seconds)
        self.reset()

    def reset(self):
        self._stack = 0
        self._window_start = None
        self._frame_session = None
        self._combat = None
        self._stamp = None
        # 18 秒到期后进入抑制态：必须等光环真实结束（四格 0 层或 NULL/脱战/会话变化）
        # 才能由新的 1 层信号开新窗口，避免陈旧 4 层信号在到期瞬间又立即重开。
        self._awaiting_zero = False

    @staticmethod
    def _bits(fields):
        arcane = fields.get('奥冲观察') if isinstance(fields, dict) else None
        if not isinstance(arcane, dict):
            return None, None, None
        if arcane.get('来源') != 'NATIVE_VISUAL' or arcane.get('质量') != 'OBSERVATION_ONLY':
            return None, None, None
        raw = arcane.get('CDM层数阈值')
        if not isinstance(raw, (list, tuple)) or len(raw) < 4:
            return None, None, None
        return tuple(raw[:4]), fields.get('观察帧时间'), fields.get('采集帧身份')

    @staticmethod
    def _infer(bits):
        """四格全布尔且真在前假在后时推断层数 0..4；否则 None。"""
        if any(type(value) is not bool for value in bits):
            return None
        count = sum(1 for value in bits if value)
        if list(bits) != [True] * count + [False] * (len(bits) - count):
            return None
        return count

    @staticmethod
    def _combat_of(fields):
        value = fields.get('战斗') if isinstance(fields, dict) else None
        return value if type(value) is bool else (True if value == 1 else False if value == 0 else None)

    def observe(self, fields):
        """用一帧字段更新窗口状态。返回当前层数（0..4）。"""
        if not isinstance(fields, dict):
            return 0
        bits, stamp, frame = self._bits(fields)
        session = frame.get('session') if isinstance(frame, dict) else None
        if session is not None and self._frame_session is not None and session != self._frame_session:
            # 会话切换：清空窗口与层数，重新计数。
            self.reset()
        if session is not None:
            self._frame_session = session
        self._combat = self._combat_of(fields)
        now = stamp if type(stamp) in (int, float) and math.isfinite(stamp) else None

        # 窗口到期优先：第 18 秒无条件清零，无论四格报什么（4/10）。
        if now is not None and self._window_start is not None and now - self._window_start >= self.window_seconds:
            self._stack = 0
            self._window_start = None
            self._awaiting_zero = True

        stack = self._infer(bits) if bits is not None else None
        if stack is not None:
            if stack == 0:
                # 四格全 false：光环真实结束，关窗并解除抑制，下一 1 层信号可开新窗。
                self._stack = 0
                self._window_start = None
                self._awaiting_zero = False
            elif self._awaiting_zero:
                # 到期抑制期：陈旧高层信号不重开窗口，维持 0 层。
                self._stack = 0
            elif stack >= 1 and self._window_start is None:
                # 第一次 debuff 生成：开窗，锚点只设定一次。
                self._window_start = now
                self._stack = stack
            else:
                # 窗口内后续层数：跟随真实层数，但不刷新锚点（用户 20:38 确认）。
                self._stack = stack
            self._stamp = now
        else:
            # 四格无效（NULL / 来源质量不符）：战斗中沿用，脱战或起步按 0；不刷新锚点。
            if not (self._combat is True and self._stack >= 1):
                self._stack = 0
            if self._combat is False:
                self._window_start = None
                self._awaiting_zero = False
        return self._stack

    def value(self):
        """当前真值层数（0..4）。"""
        return self._stack

    def is_suppressed(self):
        """18 秒到期后的抑制态：真值已被强制清零，但光环尚未真实结束
        （四格仍报 >=1 层的陈旧信号）。此时不得再放奥冲，否则会在清零后
        立刻重开、把层数叠到 3/4 层。必须等四格真实 0 层 / 脱战 / 会话变化
        解除抑制后，才允许新一轮奥冲。
        """
        return bool(self._awaiting_zero)

    def current(self, fields=None):
        """只读快照，形状与 aura_stacks 记录对齐，供 public_state 覆盖 400573。"""
        reason = '窗口内真值'
        if self._window_start is None:
            reason = '起步/脱战或到期清零：按 0 层' if self._stack == 0 else '沿用上次层数（战斗中 NULL）'
        return {
            'value': int(self._stack),
            'source': 'NATIVE_VISUAL',
            'quality': 'OBSERVATION_ONLY',
            'observed_at': getattr(self, '_stamp', None),
            'thresholds': (1, 2, 3, 4),
            'filter': 'HARMFUL',
            'window_start': self._window_start,
            'age': (None if self._window_start is None or getattr(self, '_stamp', None) is None
                    else self._stamp - self._window_start),
            'reason': reason,
        }


def predicted_stack(window, reading_spell_id, arcane_spell_id):
    """前瞻层数 = 真值 +（当前在读技能是奥冲 ? 1 : 0）。不写回真值。"""
    value = window.value() if isinstance(window, ArcaneStackWindow) else 0
    return int(value) + (1 if reading_spell_id == arcane_spell_id else 0)


def arcane_excluded_spell(rows, window, *, prediction=False, reading_spell_id=None,
                          spell_id=400573):
    """统一奥冲门槛：达上限时返回应从 APL 候选中排除的奥冲 spellID，否则 None。

    prediction=False（显示 / 正式派发 / PENDING 重算）：用真值层数。当前 debuff
        已达配置上限（如 2 层）时不再把奥冲当候选，显示与实发都自然落到下一技能。
    prediction=True（预派发尾窗）：用前瞻层数（真值 + 当前在读奥冲 ? 1 : 0），
        即“第二次奥冲在读条时就按命中后 2 层转下一技能”。

    不写回真值、不改行配置；调用方以 excluded_spell_id 重跑 APL 即可。
    """
    cap, arcane_id = predispatch_cap(rows, spell_id=spell_id)
    if cap is None or arcane_id is None or not isinstance(window, ArcaneStackWindow):
        return None
    # 18 秒到期抑制态：真值虽被强制清零，但光环未真实结束，不得再放奥冲。
    # 否则清零后的假 0 会被门槛当成"可放"，在限制外一路叠到 3/4 层。
    if window.is_suppressed():
        return arcane_id
    level = predicted_stack(window, reading_spell_id, arcane_id) if prediction else window.value()
    return arcane_id if level >= cap else None


def predispatch_cap(rows, spell_id=400573):
    """从 APL 行里找出奥冲层数条件（auraPresence + spellID + min/max）的上限 max。

    返回 (上限, 奥冲技能ID)；没有符合条件时返回 (None, None)。只推 max，min 侧不管。
    """
    cap = None
    arcane_cast_id = None
    if not isinstance(rows, dict):
        return None, None
    for row in rows.values():
        if not isinstance(row, dict):
            continue
        strategies = row.get('strategies')
        if isinstance(strategies, dict):
            strategy_values = strategies.values()
        elif isinstance(strategies, (list, tuple)):
            strategy_values = strategies
        else:
            strategy_values = ()
        for strategy in strategy_values:
            if not isinstance(strategy, dict):
                continue
            conditions = strategy.get('conditions')
            if isinstance(conditions, dict):
                condition_values = conditions.values()
            elif isinstance(conditions, (list, tuple)):
                condition_values = conditions
            else:
                condition_values = ()
            for condition in condition_values:
                if not isinstance(condition, dict):
                    continue
                if condition.get('kind') != 'auraPresence' or condition.get('spellID') != spell_id:
                    continue
                if condition.get('max') is None:
                    continue
                high = condition.get('max')
                if type(high) is int and high >= 0:
                    cap = high if cap is None else min(cap, high)
                    sid = row.get('spellID')
                    if type(sid) is int and sid > 0:
                        arcane_cast_id = sid
    return cap, arcane_cast_id
