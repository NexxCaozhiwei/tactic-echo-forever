"""TEAP State Lab 0.1 的只读实验编码。"""
from dataclasses import dataclass
from aura_catalog import AURAS, NATIVE_CONDITIONS
from display_colors import decode_pixels
from visual_colors import decode_colors

CLASSES = {1: "战士", 2: "圣骑士", 3: "猎人", 4: "潜行者", 5: "牧师", 6: "死亡骑士",
           7: "萨满祭司", 8: "法师", 9: "术士", 10: "武僧", 11: "德鲁伊", 12: "恶魔猎手", 13: "唤魔师"}
EVENTS = {0: "尚未观察", 1: "进入战斗", 2: "离开战斗", 3: "目标变化", 4: "施法开始", 5: "施法结束",
          6: "引导开始", 7: "引导结束", 8: "施法成功事件", 9: "施法失败事件"}


@dataclass(frozen=True)
class Observation:
    session: int
    tick: int
    mode: int
    values: tuple
    spells: tuple
    resource_reasons: tuple
    skill_details: tuple
    auras: tuple
    native_status: int = 0
    native_states: tuple = ()


def checksum(data):
    a = b = 0
    for value in data:
        a = (a + value) % 256
        b = (b + a) % 255
    return a, b


def decode(image, size=3):
    if size not in (1, 2, 3, 4) or image.width < 32 * size or image.height < 16 * size:
        raise ValueError("观察区域尺寸无效")
    image = image.convert("RGB")
    pixels = []
    for i in range(128):
        x, y = (i % 32) * size + size // 2, (i // 32) * size + size // 2
        pixels.append(image.getpixel((x, y)))
    data = decode_pixels(pixels)
    if data[:4] != [84, 83, 76, 5] or tuple(data[126:128]) != checksum(data[:126]):
        raise ValueError("协议身份或校验值无效")
    if data[19] not in (0,1,3) or data[20:22] != [11,1]:
        raise ValueError("AP光环元数据无效")
    session, tick, mode = data[4:7]
    v = tuple(data[7:16] + data[64:66] + data[16:19] + data[66:69])
    ids = tuple(data[i] * 65536 + data[i+1] * 256 + data[i+2] for i in (69, 72, 75))
    resource_reasons = tuple(data[78:82])
    skill_details = tuple(tuple(data[82+i*6:88+i*6] + data[100+i*2:102+i*2]) for i in range(3))
    auras = tuple(tuple(data[106+i*2:108+i*2]) for i in range(10))
    if not session or mode not in (0, 1) or v[0] not in (*CLASSES, 255) or v[1] == 0:
        raise ValueError("身份字段无效")
    if any(v[i] not in (0, 1, 255) for i in (2, 3, 4, 5, 6, 7)):
        raise ValueError("布尔字段无效")
    if v[8] not in (0, 1, 2, 255) or any(v[i] not in (*range(101), 255) for i in (9, 10)):
        raise ValueError("状态字段无效")
    if v[11] not in EVENTS or v[12] != 1 or v[13] not in (0, 1) or any(x not in (0, 1, 2, 255) for x in v[14:17]):
        raise ValueError("能力字段无效")
    if any(x not in range(8) for x in resource_reasons):
        raise ValueError("资源诊断编码无效")
    for usable, cooldown, ur, cr, event, kr, identity, ir in skill_details:
        if usable not in (0, 1, 2, 255) or cooldown not in (0, 1, 2, 255) or identity not in (0, 1, 2, 255) or any(x not in range(8) for x in (ur, cr, kr, ir)) or event not in (0, 4, 5, 6, 7, 8, 9):
            raise ValueError("技能诊断编码无效")
    if any(value not in (1, 255) or reason not in range(9) or (value == 1 and reason != 0) or (value == 255 and reason == 0) for value, reason in auras):
        raise ValueError("光环诊断编码无效")
    native = decode_colors(image,size,ready=data[19]==1)
    return Observation(session, tick, mode, v, ids, resource_reasons, skill_details, auras,data[19],native)


def effective_auras(obs):
    records=[]
    for i,(id_,name,kind,minimum) in enumerate(NATIVE_CONDITIONS):
        state=obs.native_states[i] if i<len(obs.native_states) else "UNKNOWN"
        value=None if state=="UNKNOWN" else state=="MATCHED"
        quality="UNKNOWN" if value is None else "NATIVE_VISUAL"
        if value is None and i<len(obs.auras) and obs.auras[i][0]==1:
            value,quality=True,"PUBLIC"
        records.append({"spell_id":id_,"name":name,"condition":kind,"minimum":minimum,
                        "value":value,"quality":quality})
    return tuple(records)


def describe(obs):
    v = obs.values
    flag = lambda x: {0: "否", 1: "是"}.get(x, "未知")
    num = lambda x: "未知" if x == 255 else str(x)
    pct = lambda x: "未知" if x == 255 else f"{x}%"
    spell = lambda id_, value: "未配置" if not id_ else f"{id_}：" + {0: "未学", 1: "已学", 2: "未配置"}.get(value, "未知")
    reasons = ("公开", "接口不存在", "调用失败", "受限值", "类型异常", "无数据", "检测器不可用", "身份或范围异常", "待采样")
    skills = []
    for id_, value, (usable, cooldown, ur, cr, event, kr, identity, ir) in zip(obs.spells, v[14:17], obs.skill_details):
        if not id_:
            skills.append("未配置")
        else:
            known_text = {0:"未学", 1:"已学"}.get(value, "未知/" + reasons[kr])
            usable_text = {0:"否", 1:"是"}.get(usable, "未知/" + reasons[ur])
            cooldown_text = {0:"非0/0", 1:"公开0/0"}.get(cooldown, "未知/" + reasons[cr])
            identity_text = {0:"不匹配", 1:"匹配"}.get(identity, "未知/" + reasons[ir])
            skills.append(f"{id_} 身份:{identity_text} {known_text} 可用:{usable_text} CD:{cooldown_text} 事件:{EVENTS[event]}")
    unknown = sum(x == 255 for x in v)
    aura_items=[]
    for r in effective_auras(obs):
        text="未知" if r["value"] is None else ("存在" if r["value"] else "不存在")
        if r["condition"]=="applications_at_least" and r["value"] is not None:
            text="达到3层" if r["value"] else "未达到3层"
        aura_items.append(f"{r['name']} {r['spell_id']}：{text}")
    aura_text = "\n".join("　".join(aura_items[i:i+2]) for i in range(0, len(aura_items), 2))
    return (f"TEF 状态观察 | {'模拟' if obs.mode == 0 else '实机'}\n"
            f"连接：有效　未知字段：{unknown}\n"
            f"职业／等级：{CLASSES.get(v[0], '未知')}／{num(v[1])}\n"
            f"存活：{flag(v[2])}　战斗：{flag(v[3])}　移动：{flag(v[4])}\n"
            f"目标存在：{flag(v[5])}　敌对：{flag(v[6])}　存活：{flag(v[7])}\n"
            f"施法：{ {0:'空闲',1:'普通读条',2:'引导'}.get(v[8], '未知')}\n"
            f"生命：{pct(v[9])}　当前资源：{pct(v[10])}\n"
            f"生命当前/上限：{reasons[obs.resource_reasons[0]]}/{reasons[obs.resource_reasons[1]]}\n"
            f"资源当前/上限：{reasons[obs.resource_reasons[2]]}/{reasons[obs.resource_reasons[3]]}\n"
            f"最近事件：{EVENTS[v[11]]}\n技能观察：\n" + "\n".join(skills) + "\n"
            f"受限值检测：{'可用' if v[13] else '不可用'}\n光环状态：\n" + aura_text)
