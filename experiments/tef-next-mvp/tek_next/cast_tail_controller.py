"""读条尾部派发决策：只消费第十版 AP 的公开精确读条身份。

本模块不读取私有内存、不估算受限战斗信息、不直接调用输入器。
Workbench 仍须用 SingleAttempt 的公开状态、前台/人工输入保护与精确回执完成派发。
"""
from dataclasses import dataclass
import math
import time

from preemption_controller import read_lifecycle

TAIL_LEAD = 0.5          # 原版 TimingWindow 上限：不公开客户端 CVar 时取保守上限
TAIL_SERIAL_MAX = 4096   # 与抢占停止宏一致的会话控制容量


@dataclass(frozen=True)
class TailDecision:
    origin_guid: str
    origin_spell: int
    candidate_spell: int
    kind: str
    start_ms: int
    end_ms: int
    remaining: float
    generation: int | None
    target: int | None
    serial: int
    reason: str


class CastTailController:
    """同一原施法至多采纳一次尾部候选；未知、冲突、过期一律阻断。"""
    def __init__(self, clock=time.monotonic, lead=TAIL_LEAD):
        self.clock = clock
        self.lead = lead if type(lead) in (int, float) and math.isfinite(lead) and 0 < lead <= TAIL_LEAD else TAIL_LEAD
        self.reset_session()

    def reset_session(self):
        self.serial = 0
        self.queued_guid = None
        self.last_reason = '等待公开精确读条'

    def tick(self, fields, *, candidate_spell, candidate_row, generation, target, dispatched_guid, now=None):
        """返回尾部派发决策或 None；候选身份由 Workbench 的 APL 求值提供。"""
        now = self.clock() if now is None else now
        stop, cast, err = read_lifecycle(fields, now)
        if err:
            self.last_reason = err
            return None
        if cast is None or cast.kind not in ('cast', 'channel'):
            self.last_reason = '当前无公开精确读条'
            return None
        if not isinstance(dispatched_guid, str) or not dispatched_guid \
                or dispatched_guid != str(dispatched_guid):
            self.last_reason = '当前施法不是本次已发布起手'
            return None
        if self.queued_guid == dispatched_guid:
            self.last_reason = '同一次原施法最多采纳一次尾部候选'
            return None
        if self.serial >= TAIL_SERIAL_MAX:
            self.last_reason = '控制编号已达上限，需重载'
            return None
        if type(candidate_spell) is not int or candidate_spell <= 0 \
                or candidate_spell == cast.spell_id or candidate_spell in (5019, 6603, 75):
            self.last_reason = '没有可尾部派发的候选技能'
            return None
        if not isinstance(candidate_row, dict) or candidate_row.get('spellID') != candidate_spell:
            self.last_reason = '候选配置行身份不一致'
            return None
        behavior = candidate_row.get('behavior')
        if behavior is not None and (not isinstance(behavior, dict)
                                     or behavior.get('trigger', 'continuous') != 'continuous'):
            self.last_reason = '尾部候选触发方式不是连续评估'
            return None
        remaining = cast.end_ms / 1000.0 - now
        if not math.isfinite(remaining) or remaining <= 0 or remaining > self.lead:
            self.last_reason = '原施法剩余时间不在尾部窗口'
            return None
        if cast.observed_at is None or now < cast.observed_at:
            self.last_reason = '观察时钟异常'
            return None
        self.serial += 1
        self.queued_guid = dispatched_guid
        self.last_reason = '读条尾部候选已确认，等待公开回执'
        return TailDecision(dispatched_guid, cast.spell_id, candidate_spell, cast.kind,
                            cast.start_ms, cast.end_ms, remaining, generation, target,
                            self.serial, self.last_reason)
