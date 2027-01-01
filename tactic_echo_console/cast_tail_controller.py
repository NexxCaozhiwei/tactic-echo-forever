"""读条尾部派发决策：只消费第十版 AP 的公开精确读条身份。

本模块不读取私有内存、不估算受限战斗信息、不直接调用输入器。
Workbench 仍须用 SingleAttempt 的公开状态、前台/人工输入保护与精确回执完成派发。
"""
from dataclasses import dataclass
import math
import time

from preemption_controller import read_lifecycle

TAIL_LEAD = 0.3          # 预派发默认提前量；本机设置允许 0.1-0.5 秒、步进 0.1
TAIL_LEAD_MIN = 0.1
TAIL_LEAD_MAX = 0.5
TAIL_SERIAL_MAX = 4096   # 与抢占停止宏一致的会话控制容量


def normalize_lead(value):
    """只接受设置页给出的离散提前量；非法值退回默认值。"""
    if type(value) not in (int, float) or not math.isfinite(value):
        return TAIL_LEAD
    rounded = round(float(value), 1)
    if rounded < TAIL_LEAD_MIN or rounded > TAIL_LEAD_MAX:
        return TAIL_LEAD
    if abs(rounded - float(value)) > 1e-9:
        return TAIL_LEAD
    return rounded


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
        self.lead = normalize_lead(lead)
        self.reset_session()

    def set_lead(self, lead):
        """软件设置保存后热更新提前量；不影响已建立的会话代次。"""
        self.lead = normalize_lead(lead)
        return self.lead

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
        # 同技能连续施法属于合法客户端排队场景：寒冰箭接寒冰箭也必须提前发键。
        # 只拒绝明确的保护技能；同一原施法仍由 queued_guid 保证最多采纳一次。
        if type(candidate_spell) is not int or candidate_spell <= 0 \
                or candidate_spell in (5019, 6603, 75):
            self.last_reason = '没有可尾部派发的候选技能'
            return None
        if not isinstance(candidate_row, dict) or candidate_row.get('spellID') != candidate_spell:
            self.last_reason = '候选配置行身份不一致'
            return None
        behavior = candidate_row.get('behavior')
        # 尾部候选允许连续评估与一次性（边沿／每目标／每战斗）技能；一次性额度仍由
        # attempt_once 内的 trigger_policy 在派发前复核，成功后由主流程消费。
        if behavior is not None and (not isinstance(behavior, dict)
                                     or behavior.get('trigger', 'continuous') not in ('continuous', 'edge', 'target', 'combat')):
            self.last_reason = '尾部候选触发方式不是已知评估方式'
            return None
        remaining = cast.end_ms / 1000.0 - now
        # wakeAt 由 end_ms/1000.0 - lead 算出；浮点减法在到达 wakeAt 时可能让
        # remaining 比 lead 大 1e-16 量级，须留容差否则精确到点帧会被误拒。
        if not math.isfinite(remaining) or remaining <= 0 or remaining > self.lead + 1e-9:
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
