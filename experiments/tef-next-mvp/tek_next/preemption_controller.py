"""自动抢占停止宏控制器：按原版 Dispatch.PreemptTick/PreemptPacket 语义。

输入全部来自第十版 AP 的公开观察（生命周期页的停止宏绑定与精确读条起止）。
未知、Secret、冲突、过期一律阻断；独立 stopSerial 上限 4096；尝试即封存；
0.5s 候选窗、原施法尾部 0.15s 保护、followup 0.75s 复核。
本模块只做决策与发键封装，Workbench 负责在采样循环中调用与重新求值。
"""
from dataclasses import dataclass
import math
import time
from binding_codes import binding_from_token
from tek.src.input_planner import plan_binding

CANDIDATE_WINDOW = 0.5      # 候选确认窗（原版 ConditionSample / PreemptTick 0.5s）
TAIL_PROTECT = 0.15         # 原施法尾保护（含末跳）
FOLLOWUP_WINDOW = 0.75      # 抢占后 followup 复核窗
STOP_SERIAL_MAX = 4096      # 控制编号上限（单会话 1..4096）
MAX_AGE = 0.5               # 观察帧新鲜度上限


@dataclass(frozen=True)
class StopBinding:
    token: int
    slot: int
    macro_id: int


@dataclass(frozen=True)
class Cast:
    kind: str               # cast / channel / idle / unknown
    spell_id: int | None
    start_ms: int | None
    end_ms: int | None
    observed_at: float | None


@dataclass(frozen=True)
class PreemptionDecision:
    binding: str
    token: int
    stop_slot: int
    origin_guid: str
    origin_spell: int
    channel: bool
    reason: str


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def read_lifecycle(fields, now):
    """从公开观察提取停止宏绑定与精确读条；不修改任何状态。"""
    if not isinstance(fields, dict):
        return None, None, '观察帧缺失'
    life = fields.get('生命周期观察')
    if not isinstance(life, dict) or life.get('质量') != 'PUBLIC':
        return None, None, '生命周期公开观察不可用'
    frame = fields.get('采集帧身份')
    if not isinstance(frame, dict):
        return None, None, '采集帧身份缺失'
    observed = frame.get('observed_at')
    if not _finite(observed) or now < observed or now - observed > MAX_AGE:
        return None, None, '观察帧过期'
    raw_stop = life.get('停止宏')
    stop = None
    if isinstance(raw_stop, dict) and raw_stop.get('quality') == 'PUBLIC':
        token = raw_stop.get('token')
        slot = raw_stop.get('slot')
        macro = raw_stop.get('macroID')
        if type(token) is int and 0 < token < 256 and type(slot) is int and 1 <= slot <= 180 \
                and type(macro) is int and macro >= 1 and binding_from_token(token):
            stop = StopBinding(token, slot, macro)
    raw_cast = life.get('当前施法')
    cast = None
    if isinstance(raw_cast, dict) and raw_cast.get('quality') == 'PUBLIC':
        kind = raw_cast.get('kind')
        if kind in ('cast', 'channel'):
            sid = raw_cast.get('spellID'); start = raw_cast.get('startMS'); end = raw_cast.get('endMS')
            if type(sid) is int and sid > 0 and _finite(start) and _finite(end) and end > start:
                cast = Cast(kind, sid, int(start), int(end), observed)
        elif kind in ('idle', 'unknown'):
            cast = Cast(kind, None, None, None, observed)
    return stop, cast, None


class PreemptionController:
    """持有跨帧的抢占候选确认、pending 与 followup 身份；纯 Python 状态机。"""
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.serial = 0
        self.preempted_guid = None       # 已发过停止请求的原施法身份（每次 origin 仅一次）
        self.authorized_guid = None      # 已实际调用输入器的原施法身份；未发送不进入 followup
        self.candidate = None            # {'guid','spell','channel','slot','at','remaining'}
        self.pending = None              # 已封存并发出停止请求的身份
        self.followup = None             # 等待重新求值的候选身份
        self.last_reason = None

    def reset_session(self):
        """会话/代次变化时废弃全部跨帧身份；serial 保留但上限后不再发。"""
        self.candidate = None
        self.pending = None
        self.followup = None
        self.preempted_guid = None
        self.authorized_guid = None
        self.last_reason = None

    def _origin_identity(self, cast, generation, dispatched_guid):
        """仿 PreemptOrigin：只承认 TEF 已发布并确认起手的当前施法。"""
        if cast is None or cast.kind not in ('cast', 'channel'):
            return None
        if not isinstance(dispatched_guid, str) or not dispatched_guid:
            return None
        return {'guid': dispatched_guid, 'spell': cast.spell_id,
                'channel': cast.kind == 'channel', 'generation': generation}

    def tick(self, fields, *, stop_allowed, channel_allowed, candidate_spell,
             candidate_row, generation, dispatched_guid, now=None):
        """返回 PreemptionDecision 或 None；candidate_spell 为当前 APL 实时候选技能 ID。"""
        now = self.clock() if now is None else now
        stop, cast, err = read_lifecycle(fields, now)
        if err:
            self.last_reason = err
            self.candidate = None
            return None
        if self.pending is not None:
            # 已发停止请求：等待原施法结束或超时，不再重复发键。
            p = self.pending
            if now - p['at'] >= CANDIDATE_WINDOW or generation != p['generation'] \
                    or cast is None or cast.spell_id != p['origin_spell'] \
                    or not _finite(cast.end_ms):
                self.pending = None
                self.last_reason = '原施法已结束或停止等待窗过期'
            else:
                self.last_reason = '停止请求已发出，等待原施法结束'
            return None
        if stop is None:
            self.last_reason = '公开停止宏唯一绑定不可用'
            self.candidate = None
            return None
        if cast is None or cast.kind not in ('cast', 'channel'):
            self.last_reason = '当前无公开精确施法'
            self.candidate = None
            return None
        origin = self._origin_identity(cast, generation, dispatched_guid)
        if origin is None:
            self.last_reason = '当前施法非本次已发布起手，不能抢占'
            self.candidate = None
            return None
        if origin['guid'] == self.preempted_guid:
            self.last_reason = '同一次原施法最多一次停止请求'
            return None
        if self.serial >= STOP_SERIAL_MAX:
            self.last_reason = '控制编号已达上限，需重载'
            self.candidate = None
            return None
        if not stop_allowed or type(candidate_spell) is not int or candidate_spell <= 0 \
                or candidate_spell == origin['spell'] or candidate_spell in (5019, 6603, 75):
            self.last_reason = '没有可抢占的候选技能或未开启抢占'
            self.candidate = None
            return None
        if origin['channel'] and not channel_allowed:
            self.last_reason = '引导抢占未开启'
            self.candidate = None
            return None
        if not isinstance(candidate_row, dict):
            self.last_reason = '候选配置行未知'
            self.candidate = None
            return None
        remaining = (cast.end_ms / 1000.0) - now
        if not _finite(remaining) or remaining <= TAIL_PROTECT:
            self.last_reason = '原施法剩余不足或时间未知'
            self.candidate = None
            return None
        # 候选确认窗：同一原施法身份需连续观察满 CANDIDATE_WINDOW。
        identity = (origin['guid'], candidate_spell, generation)
        if self.candidate is None or self.candidate['identity'] != identity:
            self.candidate = {'identity': identity, 'at': now, 'spell': candidate_spell,
                              'origin_guid': origin['guid'], 'origin_spell': origin['spell'],
                              'channel': origin['channel'], 'generation': generation,
                              'slot': stop.slot, 'token': stop.token, 'macro_id': stop.macro_id}
            self.last_reason = '抢占候选已确认，等待候选窗'
            return None
        if now - self.candidate['at'] < CANDIDATE_WINDOW:
            self.last_reason = '抢占候选确认窗未满'
            return None
        binding = binding_from_token(stop.token)
        if not binding:
            self.last_reason = '停止宏按键编码无效'
            return None
        # 封存：尝试即占用独立序号，避免部分发送重发。
        self.serial += 1
        self.preempted_guid = origin['guid']
        self.pending = {'origin_guid': origin['guid'], 'origin_spell': origin['spell'],
                        'channel': origin['channel'], 'generation': generation,
                        'spell': candidate_spell, 'at': now, 'serial': self.serial,
                        'binding': binding, 'target': fields.get('目标代次')}
        self.candidate = None
        self.last_reason = '停止宏请求已封存'
        return PreemptionDecision(binding, stop.token, stop.slot, origin['guid'],
                                  origin['spell'], origin['channel'], self.last_reason)

    def resolve_origin_end(self, fields, now=None):
        """观察到原施法结束后，把 pending 转为 followup 等待重新求值。"""
        now = self.clock() if now is None else now
        p = self.pending
        if p is None or p.get('authorized') is not True:
            return None
        _stop, cast, err = read_lifecycle(fields, now)
        if err or (cast is not None and cast.spell_id == p['origin_spell']):
            return None
        self.pending = None
        self.followup = {**p, 'at': now}
        return self.followup_candidate(fields, now)

    def followup_candidate(self, fields, now=None):
        """0.75s 内且目标/代次/入口未变时返回应重新求值的候选技能 ID。"""
        now = self.clock() if now is None else now
        p = self.followup
        if p is None:
            return None
        if now - p['at'] >= FOLLOWUP_WINDOW or fields.get('目标代次') != p.get('target'):
            self.followup = None
            return None
        control = fields.get('游戏派发控制')
        generation = control.get('revision') if isinstance(control, dict) else None
        if generation is not None and generation != p['generation']:
            self.followup = None
            return None
        return p['spell']

    def send_stop(self, decision, protection, *, audit=None):
        """走完整输入保护链发送停止宏键；返回 (sent, reason)。失败一律不重发。"""
        def denied(reason):
            self.pending = None
            self.last_reason = reason
            return False, reason
        try:
            plan = plan_binding(decision.binding)
        except (ValueError, TypeError):
            return denied('停止宏按键计划无效')
        permit, reason = protection.preflight(decision.binding)
        if permit is None:
            return denied('停止宏输入保护预检阻断：' + str(reason))
        valid, reason = protection.recheck(permit)
        if not valid:
            return denied('停止宏输入保护复核阻断：' + str(reason))
        reservation = None
        reserve = getattr(protection, 'reserve_dispatch', None)
        if callable(reserve):
            try:
                reservation, rate_reason = reserve(plan)
            except Exception:
                reservation, rate_reason = None, 'dispatch_rate_limiter_error'
            if reservation is None:
                return denied('停止宏频率保护阻断：' + str(rate_reason))
        commit = getattr(protection, 'commit_dispatch', None)
        if callable(commit) and reservation is not None:
            try:
                if commit(reservation) is not True:
                    rollback = getattr(protection, 'rollback_dispatch', None)
                    if callable(rollback):
                        rollback(reservation)
                    return denied('停止宏频率额度失效，输入器未调用')
            except Exception:
                rollback = getattr(protection, 'rollback_dispatch', None)
                if callable(rollback):
                    rollback(reservation)
                return denied('停止宏频率提交异常，输入器未调用')
        try:
            result = protection.dispatcher.dispatch(plan)
        except Exception as exc:
            record = getattr(protection, 'record_dispatch_exception', None)
            if callable(record):
                try:
                    record(exc)
                except TypeError:
                    pass
            return denied('停止宏输入接口异常：' + type(exc).__name__)
        record_result = getattr(protection, 'record_dispatch_result', None)
        if callable(record_result):
            record_result(result)
        sent = getattr(result, 'sent', False) is True
        if sent:
            if self.pending is not None:
                self.pending['authorized'] = True
            self.authorized_guid = decision.origin_guid
            self.last_reason = '停止宏输入尝试已发送；游戏结果待公开回执'
        else:
            self.pending = None
            self.last_reason = '停止宏输入接口拒绝；不再重发，等待人工核查'
        if callable(audit):
            try:
                audit(decision, result)
            except Exception:
                pass
        return sent, self.last_reason
