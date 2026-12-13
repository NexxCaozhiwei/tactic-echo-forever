"""奥冲层数短时保持缓存：填补四格视觉信号的瞬间全灭。

背景（2026-12-13 实机日志）：奥冲读条/施放时，已染色的固定四格
（fields['奥冲观察']['CDM层数阈值']）会短暂从真实层数变成 [null]*4。
此前把这段 null 交给可配置光环槽聚合，四格全假被当成 0 层，导致
min=0,max=2 的条件在 3/4 层仍放行。

本缓存只在独立实验内使用：四格给出一致的真实层数时记住层数与游戏帧时间；
四格全灭时在新鲜度上限内沿用最近一次有效层数，供 auraPresence 层数条件
判定。来源与质量保持 NATIVE_VISUAL／OBSERVATION_ONLY，不伪装成 PUBLIC 数值；
超过新鲜度上限、会话变化或来源质量不符则失效，保持 UNKNOWN。

缓存是工作台实例级状态，随帧更新，不写入磁盘，不影响正式 TEF/TEK。
"""
import math

MAX_AGE = 0.5  # 与 Format10 观察帧新鲜度一致（游戏时钟）


class ArcaneStackHold:
    """按游戏帧时间保持最近一次有效的奥冲层数。"""

    def __init__(self, max_age=MAX_AGE):
        self.max_age = float(max_age)
        self._stack = None
        self._stamp = None
        self._frame_session = None

    def reset(self):
        self._stack = None
        self._stamp = None
        self._frame_session = None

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
        """四格全为布尔且真在前假在后时推断层数；否则 None。"""
        if any(type(value) is not bool for value in bits):
            return None
        count = sum(1 for value in bits if value)
        if list(bits) != [True] * count + [False] * (len(bits) - count):
            return None
        return count

    def observe(self, fields):
        """用一帧字段更新缓存；返回最近有效层数记录或 None。"""
        if not isinstance(fields, dict):
            return None
        bits, stamp, frame = self._bits(fields)
        if bits is not None:
            stack = self._infer(bits)
            if stack is not None and type(stamp) in (int, float) and math.isfinite(stamp):
                session = frame.get('session') if isinstance(frame, dict) else None
                self._stack = stack
                self._stamp = stamp
                self._frame_session = session
        return self.held(fields)

    def held(self, fields):
        """若四格当前不可用且缓存仍新鲜，返回可供 aura_stacks 覆盖的记录。"""
        if self._stack is None or type(self._stamp) not in (int, float):
            return None
        stamp = fields.get('观察帧时间') if isinstance(fields, dict) else None
        if type(stamp) not in (int, float) or not math.isfinite(stamp):
            return None
        if stamp < self._stamp or stamp - self._stamp > self.max_age:
            return None
        frame = fields.get('采集帧身份') if isinstance(fields, dict) else None
        session = frame.get('session') if isinstance(frame, dict) else None
        if self._frame_session is not None and session is not None and session != self._frame_session:
            return None
        return {
            'value': self._stack,
            'source': 'NATIVE_VISUAL',
            'quality': 'OBSERVATION_ONLY',
            'observed_at': self._stamp,
            'thresholds': (1, 2, 3, 4),
            'filter': 'HARMFUL',
            'reason': '四格信号瞬间全灭；沿用最近有效层数（游戏时钟新鲜度内）',
        }
