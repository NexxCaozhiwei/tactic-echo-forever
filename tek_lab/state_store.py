"""独立观察状态仓库：帧状态与字段质量分离。"""
from dataclasses import dataclass
from aura_catalog import AURAS
from protocol import effective_auras, skill_blockers
from visual_colors import condition_states


@dataclass(frozen=True)
class Field:
    value: object
    quality: str
    source: str
    reason: str
    observed_at: float


class StateStore:
    def __init__(self):
        self.frame_status = "DISCONNECTED"
        self.layout_complete = None
        self.extension_quality = {}
        self.observation = None
        self.fields = {}
        self.modules = {}
        self.session = None
        self.protocol_version = 9
        self.last_identity = None
        self.changed_at = 0.0
        self.confirmed = False
        self.frames = self.valid = self.invalid = self.expired = 0
        self.last_error = None
        self.visual = None
        self.visual_colors = None
        self.native_conditions = {}

    def accept(self, obs, now):
        self.frames += 1
        identity = (obs.session, obs.tick)
        if self.last_identity is None or self.last_identity[0] != obs.session:
            self.confirmed = False
            self.last_identity, self.changed_at = identity, now
            self.fields = {}
        elif self.last_identity != identity:
            self.confirmed = True
            self.last_identity, self.changed_at = identity, now
        if now - self.changed_at >= 1.5:
            self.invalidate("STALE", "心跳未更新", keep_identity=True)
            return self.frame_status
        if not self.confirmed:
            self.invalidate("WAITING", "等待新心跳", keep_identity=True)
            return self.frame_status
        self.session, self.observation, self.frame_status = obs.session, obs, "VALID"
        self.layout_complete = obs.layout_complete
        self.extension_quality = {"动作扩展":obs.action_quality,"名称分片":obs.name_quality,"环境页":obs.environment_quality,"施法事件":getattr(obs,'spell_event_quality','UNKNOWN')}
        self.valid += 1
        source = "模拟" if obs.mode == 0 else "游戏公开接口"
        names = ("职业", "等级", "玩家存活", "战斗", "移动", "目标存在", "目标敌对", "目标存活", "施法", "生命", "资源", "事件", "世界", "检测器", "技能1", "技能2", "技能3")
        self.fields = {name: Field(None if value == 255 else value,
                         "UNKNOWN" if value == 255 else ("UNCONFIGURED" if i >= 14 and value == 2 else ("SIMULATED" if obs.mode == 0 else "PUBLIC")),
                         source, "字段未知" if value == 255 else "", now)
                       for i, (name, value) in enumerate(zip(names, obs.values))}
        reasons = ("PUBLIC", "API_MISSING", "CALL_FAILED", "SECRET", "TYPE_ERROR", "NO_DATA", "DETECTOR_UNKNOWN", "INVALID_RANGE_OR_ID", "PENDING")
        for name, code in zip(("生命当前诊断", "生命上限诊断", "资源当前诊断", "资源上限诊断"), obs.resource_reasons):
            self.fields[name] = Field(code, "PUBLIC" if code == 0 else "UNKNOWN", source, reasons[code], now)
        for name, value, status in zip(("生命染色", "当前资源染色", "法力染色"), obs.resource_bands, obs.resource_status):
            self.fields[name] = Field(value, "UNKNOWN" if value is None else ("SIMULATED" if obs.mode == 0 else "NATIVE_VISUAL"), "AP_MATRIX", f"绘制状态{status}", now)
        for i, detail in enumerate(obs.skill_details):
            usable, cooldown, ur, cr, event, kr, identity, ir = detail
            for name, value, reason in (("可用", usable, ur), ("冷却0/0", cooldown, cr)):
                self.fields[f"技能{i+1}{name}"] = Field(None if value in (2, 255) else value,
                    "UNCONFIGURED" if value == 2 else ("UNKNOWN" if value == 255 else ("SIMULATED" if obs.mode == 0 else "PUBLIC")),
                    source, reasons[reason], now)
            self.fields[f"技能{i+1}事件"] = Field(event, "SIMULATED" if obs.mode == 0 else "PUBLIC", "游戏事件", "", now)
            self.fields[f"技能{i+1}身份"] = Field(None if identity in (2, 255) else identity,
                "UNCONFIGURED" if identity == 2 else ("UNKNOWN" if identity == 255 else ("SIMULATED" if obs.mode == 0 else "PUBLIC")),
                source, reasons[ir], now)
        for i, (shortage, sr, distance, dr) in enumerate(obs.skill_context):
            for name, value, reason in (("资源不足",shortage,sr),("目标范围",distance,dr)):
                self.fields[f"技能{i+1}{name}"] = Field(None if value in (2,255) else value,
                    "UNCONFIGURED" if value==2 else ("UNKNOWN" if value==255 else ("SIMULATED" if obs.mode==0 else "PUBLIC")),
                    source,reasons[reason],now)
            if i < len(obs.skill_details):
                detail=obs.skill_details[i]
                blockers=skill_blockers(obs.values[14+i],detail[6],detail[0],shortage,distance,obs.values[5])
                self.fields[f"技能{i+1}当前状态"] = Field(blockers if blockers else None,
                    ("SIMULATED" if obs.mode==0 else "PUBLIC") if blockers else "UNKNOWN", source,
                    "、".join(blockers) if blockers else "尚未确认全部施法条件",now)
        for i, value in enumerate(obs.cooldown_visual):
            self.fields[f"技能{i+1}冷却染色"] = Field(None if value=="UNKNOWN" else value,
                "UNKNOWN" if value=="UNKNOWN" else ("SIMULATED" if obs.mode==0 else "NATIVE_VISUAL"),
                "GetSpellCooldownDuration(ignoreGCD)/AP_MATRIX", "时长对象活动状态", now)
        for (id_, _), (value, reason) in zip(AURAS, obs.auras):
            self.fields[f"光环{id_}"] = Field(None if value == 255 else value,
                "UNKNOWN" if value == 255 else ("SIMULATED" if obs.mode == 0 else "PUBLIC"),
                "C_UnitAuras.GetPlayerAuraBySpellID", reasons[reason], now)
        for r in effective_auras(obs):
            key=f"光环{r['spell_id']}" if r["condition"]=="presence" else f"光环{r['spell_id']}>=3"
            self.fields[key]=Field(r["value"],r["quality"],"AP_MATRIX",r["condition"],now)
        groups = {"玩家": ("职业", "等级", "玩家存活", "战斗", "移动"),
                  "目标": ("目标存在", "目标敌对", "目标存活"), "资源": ("生命", "资源"),
                  "施法": ("施法", "事件"), "技能": ("技能1", "技能2", "技能3"), "光环": tuple(f"光环{id_}" for id_, _ in AURAS)+("光环400625>=3",)}
        self.modules = {name: {quality: sum(self.fields[key].quality == quality for key in keys)
                               for quality in ("PUBLIC", "SIMULATED", "UNKNOWN", "UNCONFIGURED", "UNSUPPORTED", "NATIVE_VISUAL")}
                        for name, keys in groups.items()}
        self.last_error = None
        self.accept_native(condition_states(obs.native_states),now)
        return self.frame_status

    def accept_native(self, records, now):
        if self.frame_status != "VALID":
            self.native_conditions = {}
            return
        self.native_conditions = {
            (r["spell_id"],r["condition"],r["minimum"]): Field(
                None if r["state"]=="UNKNOWN" else r["state"]=="MATCHED",
                r["quality"], "NativeAuraContainer", r["state"], now)
            for r in records
        }

    def invalidate(self, status, reason, keep_identity=False):
        if status == "STALE" and self.frame_status != "STALE": self.expired += 1
        if status in ("INVALID", "DISCONNECTED"): self.invalid += 1
        self.frame_status, self.last_error = status, reason
        self.layout_complete = None
        self.extension_quality = {}
        self.visual = None
        self.visual_colors = None
        self.native_conditions = {}
        self.observation = None
        self.fields = {}
        self.modules = {}
        self.session = None
        if not keep_identity:
            self.last_identity, self.confirmed, self.changed_at = None, False, 0.0
