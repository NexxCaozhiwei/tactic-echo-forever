"""TEAP State Lab 0.1 的只读实验编码。"""
from dataclasses import dataclass
from aura_catalog import AURAS, NATIVE_CONDITIONS
from display_colors import decode_pixels
from visual_colors import decode_colors, decode_cooldowns, decode_fixed_skills, decode_arcane_probe, decode_cast_signals
from resource_colors import decode_resources, decode_target_health, LABELS
from independent_slots import decode_slot

CLASSES = {1: "战士", 2: "圣骑士", 3: "猎人", 4: "潜行者", 5: "牧师", 6: "死亡骑士",
           7: "萨满祭司", 8: "法师", 9: "术士", 10: "武僧", 11: "德鲁伊", 12: "恶魔猎手", 13: "唤魔师"}
EVENTS = {0: "尚未观察", 1: "进入战斗", 2: "离开战斗", 3: "目标变化", 4: "施法开始", 5: "施法结束",
          6: "引导开始", 7: "引导结束", 8: "施法成功事件", 9: "施法失败事件"}
SKILL_NAMES = {1326082: "奥术愤怒", 10161: "冰锥术", 10216: "烈焰风暴"}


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
    resource_status: tuple = (0,0,0)
    resource_bands: tuple = (None,None,None)
    power_type: int = 255
    skill_context: tuple = ()
    cooldown_visual_status: tuple = (0,0,0)
    cooldown_visual: tuple = ("UNKNOWN","UNKNOWN","UNKNOWN")
    batch: tuple = ()
    fixed_skills: tuple = ()
    target_revision: int = 0
    arcane_probe: tuple = ()
    arcane_cdm: tuple = ()
    target_health_band: int | None = None
    cast_signals: tuple = ()
    environment_page: tuple = ()
    slot_tokens: tuple = ()
    action_buttons: tuple = ()
    name_fragment: tuple = ()
    layout_complete: bool = False
    action_quality: str = "UNKNOWN"
    name_quality: str = "UNKNOWN"
    environment_quality: str = "UNKNOWN"
    spell_event: tuple = ()
    spell_event_quality: str = "UNKNOWN"
    spell_event_queue: tuple = ()
    spell_queue_quality: str = "UNKNOWN"
    configured_observation: tuple = ()
    configured_quality: str = "UNKNOWN"
    configured_visual: str = "UNKNOWN"
    independent_slots: tuple = ()
    independent_quality: str = "TRUNCATED"
    independent_visual: tuple = ()
    arcane_qualification: tuple = ()


def checksum(data):
    a = b = 0
    for value in data:
        a = (a + value) % 256
        b = (b + a) % 255
    return a, b


def decode(image, size=3):
    if size not in (1, 2, 3, 4) or image.width < 32 * size or image.height < 32 * size:
        raise ValueError("观察区域尺寸无效")
    image = image.convert("RGB")
    pixels = []
    for i in range(128):
        x, y = (i % 32) * size + size // 2, (i // 32) * size + size // 2
        pixels.append(image.getpixel((x, y)))
    data = decode_pixels(pixels)
    if data[:4] != [84, 83, 76, 9] or tuple(data[126:128]) != checksum(data[:126]):
        raise ValueError("协议身份或校验值无效")
    if data[19] not in (0,1,3) or data[20:22] != [11,1]:
        raise ValueError("AP光环元数据无效")
    if any(status not in (0,1,3) for status in data[22:25]):
        raise ValueError("资源颜色元数据无效")
    if data[42] not in (0,1) or (data[42]==1 and any(x not in (0,1,3) for x in data[39:42])):
        raise ValueError("冷却颜色元数据无效")
    if data[26] not in (0,1):
        raise ValueError("技能补充元数据无效")
    if data[43] not in (0,1): raise ValueError("动作栏目录修订无效")
    batch=()
    if data[43]==1:
        revision,total,start,encoded,part,length=data[44:50]
        group,which=divmod(encoded,4)
        fragment=part%128
        if not revision or total>180 or (total==0 and start!=0) or (total>0 and (start<1 or start>total or (start-1)%3)) or group<1 or group>max(1,(total+29)//30):
            raise ValueError("动作栏目录字段无效")
        if which and (start+which-1>total or not length or fragment*12>=length):
            raise ValueError("动作栏名称片段无效")
        if not which and (part or length): raise ValueError("动作栏名称元数据无效")
        if data[62]>180 or data[63]>180: raise ValueError("动作栏诊断计数无效")
        batch=(revision,total,start,which,part,length,bytes(data[50:62]),data[62],data[63],group)
    contexts = tuple(tuple(data[27+i*4:31+i*4]) for i in range(3)) if data[26] else ((255,5,255,5),)*3
    if any(a not in (0,1,2,255) or c not in (0,1,2,255) or b not in range(8) or d not in range(8) for a,b,c,d in contexts):
        raise ValueError("技能补充字段无效")
    session, tick, mode = data[4:7]
    v = tuple(data[7:16] + data[64:66] + data[16:19] + data[66:69])
    target_revision=data[17]//2
    v=v[:12]+(data[17]%2,)+v[13:]
    ids = tuple(data[i] * 65536 + data[i+1] * 256 + data[i+2] for i in (69, 72, 75))
    if batch and any((batch[1]>0 and i+batch[2]<=batch[1]) != (id_!=0) for i,id_ in enumerate(ids)):
        raise ValueError("动作栏目录与技能身份不匹配")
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
    spell_event=(); spell_event_quality='SIMULATED' if mode==0 else 'INVALID'
    try:
        ext=[image.getpixel(((i%32)*size+size//2,(i//32)*size+size//2)) for i in range(145,155)]
        raw=decode_pixels(pixels[:4]+ext)[4:]
        if all(v==0 for v in raw): spell_event_quality='NOT_CONFIGURED' if mode==1 else 'SIMULATED'
        elif raw[0]==212 and tuple(raw[8:10])==checksum(raw[:8]+[session,tick]):
            serial=raw[1]*65536+raw[2]*256+raw[3]; kind=raw[4]; spell_id=raw[5]*65536+raw[6]*256+raw[7]
            if (kind==0 and spell_id==0) or (serial>0 and kind in (4,5,6,7,8,9) and spell_id>0):
                spell_event=(serial,kind,spell_id); spell_event_quality='VALID' if mode==1 else 'SIMULATED'
    except ValueError:
        pass
    spell_event_queue=(); spell_queue_quality='TRUNCATED' if image.height<37*size else ('SIMULATED' if mode==0 else 'INVALID')
    if image.height>=37*size:
        try:
            ext=[image.getpixel(((i%32)*size+size//2,(i//32)*size+size//2)) for i in range(1120,1159)]
            raw=decode_pixels(pixels[:4]+ext)[4:]
            if all(v==0 for v in raw): spell_queue_quality='NOT_CONFIGURED' if mode==1 else 'SIMULATED'
            elif raw[0]==213 and tuple(raw[37:39])==checksum(raw[:37]+[session,tick]):
                serial=raw[1]*65536+raw[2]*256+raw[3]; count=raw[4]
                entries=[(raw[5+4*i],raw[6+4*i]*65536+raw[7+4*i]*256+raw[8+4*i]) for i in range(8)]
                if count<=8 and count<=serial and all((k==0 and sid==0) or (k in (4,5,6,7,8,9) and sid>0) for k,sid in entries[:count]) and all(k==0 and sid==0 for k,sid in entries[count:]):
                    spell_event_queue=tuple((serial-count+1+i,k,sid) for i,(k,sid) in enumerate(entries[:count])); spell_queue_quality='VALID' if mode==1 else 'SIMULATED'
        except (ValueError,IndexError): pass
    configured=(); configured_quality='TRUNCATED' if image.height<37*size else 'INVALID'
    if image.height>=37*size:
        try:
            ext=[image.getpixel(((i%32)*size+size//2,(i//32)*size+size//2)) for i in range(1159,1178)]
            raw=decode_pixels(pixels[:4]+ext)[4:]
            if all(v==0 for v in raw): configured_quality='NOT_CONFIGURED'
            elif raw[0]==214 and tuple(raw[17:19])==checksum(raw[:17]+[session,tick]):
                revision=raw[1]*256+raw[2]; index,total,kind,enabled,value,reason=raw[3:9]
                spell=raw[9]*65536+raw[10]*256+raw[11]; cooldown=raw[12]*65536+raw[13]*256+raw[14]
                flags,threshold=raw[15:17]
                valid=(revision>0 and ((index==0 and total==0 and kind==0 and enabled==0 and value==0 and reason in (0,7) and not spell and not cooldown and not flags and not threshold)
                    or (1<=index<=total<=255 and kind in (1,2) and enabled in (0,1) and value in (0,1,2) and reason in (*range(7),8,9)
                        and ((value==0 and reason!=0) or (enabled==1 and value in (1,2) and reason==0))
                        and ((kind==1 and spell>0 and cooldown==0 and flags<=11) or (kind==2 and cooldown>0 and flags<=3 and threshold==0)))))
                if valid:
                    configured=(revision,index,total,kind,enabled,value,reason,spell,cooldown,flags,threshold)
                    configured_quality='VALID' if mode==1 else 'SIMULATED'
        except (ValueError,IndexError): pass
    configured_visual='UNKNOWN'
    if configured_quality=='VALID' and configured and configured[5]==0:
        if configured[3]==2 and configured[6]==8:
            configured_visual=decode_arcane_probe(image,size,ready=True,start=1178,count=1)[0]
        elif configured[3]==1 and configured[6]==9:
            configured_visual=decode_arcane_probe(image,size,ready=True,start=1179,count=1)[0]
    independent_slots=(); independent_quality='TRUNCATED'
    if image.height>=52*size:
        independent_quality='INVALID'
        try:
            if configured_quality!='VALID' or not configured: raise ValueError('配置代次未知')
            slotpixels=[image.getpixel(((i%32)*size+size//2,(i//32)*size+size//2)) for i in range(1184,1664)]
            rawslots=decode_pixels(pixels[:4]+slotpixels)[4:]
            independent_slots=tuple(decode_slot(bytes(rawslots[i*15:(i+1)*15]),session,tick,configured[0],i) for i in range(32))
            independent_quality='VALID'
        except (ValueError,IndexError,TypeError): independent_slots=()
    bands=decode_resources(image,size,data[22:25])
    cd_status=tuple(data[39:42]) if data[42]==1 else (0,0,0)
    cd_visual=decode_cooldowns(image,size,cd_status)
    fixed=(decode_fixed_skills(image,size,batch[1]) if image.height<34*size else ((None,None,None,None),)*batch[1]) if batch else ()
    environment_quality="SIMULATED" if mode!=1 else "INVALID"
    try:
        tail=[image.getpixel(((i%32)*size+size//2,(i//32)*size+size//2)) for i in range(1021,1024)]
        header,low,check=decode_pixels(pixels[:4]+tail)[4:]
        page=header//16
        env=(page,(header%16)*256+low) if page<=14 and check==(header+low+tick+71)%256 and mode==1 else ()
        if env: environment_quality="VALID"
    except ValueError:
        env=()
    slot_tokens=(); action_buttons=(); name_fragment=()
    action_quality=name_quality="TRUNCATED" if image.height<35*size else ("SIMULATED" if mode!=1 else "NOT_CONFIGURED" if not batch else "INVALID")
    if batch and mode==1 and image.height>=35*size: name_quality="BLOCKED"
    if batch and mode==1 and image.height>=35*size:
        try:
            def pixel(index): return image.getpixel(((index%32)*size+size//2,(index//32)*size+size//2))
            def pos(index): return 160+index if index<720 else 1024+index-720
            raw=decode_pixels(pixels[:4]+[pixel(pos(i*8+j)) for i in range(96) for j in range(4)]+[pixel(i) for i in range(1076,1100)]+[pixel(i) for i in range(1072,1076)])[4:]
            a,b=checksum(raw[:408])
            if raw[408:]==[184,batch[0],a,b]:
                from visual_colors import decode_action_states
                states=decode_action_states(image,size)
                candidate=tuple((raw[i*4]*65536+raw[i*4+1]*256+raw[i*4+2],raw[i*4+3],states[i],bool(raw[384+i//8] & (1 << (i%8))),bool(raw[396+i//8] & (1 << (i%8)))) for i in range(96))
                if any((row[3] and row[4]) or ((row[3] or row[4]) and not row[0]) for row in candidate): raise ValueError('动作类型与身份冲突')
                action_quality="VALID"
                name_quality="INVALID"
                action_buttons=candidate
                slot_tokens=tuple(row[1] for row in action_buttons)
                try:
                    name=decode_pixels(pixels[:4]+[pixel(i) for i in range(1100,1120)])[4:]
                    marker,high,mid,low,part,length=name[:6]
                    identity=high*65536+mid*256+low
                    is_item=marker==202
                    if marker in (201,202) and identity and 0<length<=240 and part*12<length and tuple(name[18:20])==checksum(name[:18]+[session,tick]) and any(row[0]==identity and row[4]==is_item for row in action_buttons):
                        name_fragment=(is_item,identity,part,length,bytes(name[6:18]))
                        name_quality="VALID"
                    elif all(value==0 for value in name):
                        name_quality="EMPTY"
                except ValueError:
                    pass
        except ValueError:
            pass
    independent_visual=decode_arcane_probe(image,size,ready=True,start=1664,count=32) if independent_quality=='VALID' and image.height>=53*size else ()
    arcane_qualification=()
    if mode==1 and image.height>=54*size:
        try:
            qp=[image.getpixel(((i%32)*size+size//2,(i//32)*size+size//2)) for i in range(1696,1710)]
            q=decode_pixels(pixels[:4]+qp)[4:]
            if q[:4]==[215,0,39,173] and tuple(q[12:14])==checksum(q[:12]+[session,tick]) and all(q[i] in (0,1,255) for i in (4,6,8,10)):
                arcane_qualification=tuple(q[4:12])
        except (ValueError,IndexError): pass
    return Observation(session, tick, mode, v, ids, resource_reasons, skill_details, auras,data[19],native,tuple(data[22:25]),bands,data[25],contexts,cd_status,cd_visual,batch,fixed,target_revision,decode_arcane_probe(image,size,ready=data[19]==1),decode_arcane_probe(image,size,ready=data[19]==1,start=890,count=4),decode_target_health(image,size,v[5]) if mode==1 else None,decode_cast_signals(image,size,valid=mode==1),env,slot_tokens,action_buttons,name_fragment,image.height>=35*size,action_quality,name_quality,environment_quality,spell_event,spell_event_quality,spell_event_queue,spell_queue_quality,configured,configured_quality,configured_visual,independent_slots,independent_quality,independent_visual,arcane_qualification)

def describe_cast_only(obs):
    states=obs.cast_signals if len(obs.cast_signals)==126 else ("UNKNOWN",)*126
    names={"YES":"普通读条","NO":"空闲","CHANNEL":"引导","UNKNOWN":"未知"}
    def interval(items):
        if any(x not in ("YES","NO") for x in items): return "未知"
        if any(items[i]=="NO" and items[i+1]=="YES" for i in range(len(items)-1)): return "未知"
        count=items.count("YES")
        return ("≥6.0秒" if count==30 else f"{count*0.2:.1f}～{(count+1)*0.2:.1f}秒")
    target=names.get(states[1],"未知") if obs.values[5]==1 else ("无目标" if obs.values[5]==0 else "未知")
    active=states[1] in ("YES","CHANNEL") or (states[1]=="UNKNOWN" and states[124] in ("YES","CHANNEL"))
    can={"YES":"可打断","NO":"不可打断"}.get(states[2],"未知") if active and obs.values[5]==1 else "不适用" if states[1]=="NO" and obs.values[5]==1 else "未知"
    total=interval(states[3:33]); remaining=interval(states[33:63])
    target_total=interval(states[64:94]); target_remaining=interval(states[94:124])
    event_target=names.get(states[124],"未知") if obs.values[5]==1 else "未知"
    event_interrupt={"YES":"可打断","NO":"不可打断"}.get(states[125],"未知") if obs.values[5]==1 else "未知"
    title="TEF 状态观察｜校准数值（非真实读条）" if states[63]=="YES" else "TEF 状态观察｜施法"
    return f"{title}\n自身：{names.get(states[0],'未知')}\n总时长：{total}\n剩余时间：{remaining}\n目标：{target}\n目标总时长：{target_total}\n目标剩余时间：{target_remaining}\n目标可打断：{can}\n目标事件：{event_target}｜打断事件：{event_interrupt}"


def describe_aura_only(obs):
    lines=["TEF 状态观察｜光环与奥冲", "连接：有效"]
    band=obs.target_health_band
    lines.append("目标生命："+("未知" if band is None else f"约{band*10}～{(band+1)*10}%"))
    for record in effective_auras(obs):
        value=record["value"]
        if record["condition"]=="applications_at_least":
            state="未知" if value is None else ("达到3层" if value else "未达到3层")
        else:
            state="未知" if value is None else ("存在" if value else "不存在")
        lines.append(f"{record['name']} {record['spell_id']}：{state}")
    labels={"MATCHED":"亮","UNMATCHED":"灭","UNKNOWN":"未知"}
    states=obs.arcane_probe or ("UNKNOWN",)*10
    lines.append("奥冲对照（匹配/≥1/≥2/≥3/≥4）：")
    for name,start in (("有益",0),("有害",5)):
        lines.append(name+"："+" / ".join(labels.get(x,"未知") for x in states[start:start+5]))
    lines.append("CDM层数（≥1/≥2/≥3/≥4）："+" / ".join(labels.get(x,"未知") for x in (obs.arcane_cdm or ("UNKNOWN",)*4)))
    return "\n".join(lines)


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


def skill_blockers(known, identity, usable, shortage, distance, target_exists):
    """仅报告独立公开确认的阻断；没有阻断不代表完整施法条件成立。"""
    if identity != 1:
        return ()
    blockers=[]
    if known == 0: blockers.append("未学习")
    if shortage == 1: blockers.append("资源不足")
    if distance == 0 and target_exists == 1: blockers.append("目标超出技能范围")
    if usable == 0 and shortage != 1: blockers.append("技能接口报告不可用")
    return tuple(blockers)


def describe(obs, batch=None, now=None):
    v = obs.values
    flag = lambda x: {0: "否", 1: "是"}.get(x, "未知")
    num = lambda x: "未知" if x == 255 else str(x)
    pct = lambda x: "未知" if x == 255 else f"{x}%"
    band = lambda x: "未知" if x is None else LABELS[x]
    power = {0:"法力",1:"怒气",2:"集中值",3:"能量",6:"符文能量"}.get(obs.power_type, "未知" if obs.power_type==255 else f"类型{obs.power_type}")
    spell = lambda id_, value: "未配置" if not id_ else f"{id_}：" + {0: "未学", 1: "已学", 2: "未配置"}.get(value, "未知")
    reasons = ("公开", "接口不存在", "调用失败", "受限值", "类型异常", "无数据", "检测器不可用", "身份或范围异常", "待采样")
    skills = []
    contexts=obs.skill_context or ((255,5,255,5),)*3
    if batch is None:
        entries=zip(obs.spells,v[14:17],obs.skill_details,contexts,obs.cooldown_visual,[None]*3,[False]*3,[v[5]]*3,[False]*3)
    else:
        def batch_entries():
            for r in batch.ordered():
                active,usable,shortage,distance=batch.signals(r.index,now)
                fresh=any(x is not None for x in (active,usable,shortage,distance))
                metadata_stale=now-r.observed_at>=1.5
                detail=list(r.obs.skill_details[r.slot]); known=r.obs.values[14+r.slot]
                if metadata_stale:
                    known=255; detail[1]=255; detail[3]=5; detail[5]=5; detail[6]=255; detail[7]=5
                if fresh:
                    detail[0]=255 if usable is None else int(usable); detail[2]=5 if usable is None else 0
                    context=(255 if shortage is None else int(shortage),5 if shortage is None else 0,
                             255 if distance is None else int(distance),5 if distance is None else 0)
                    cd="UNKNOWN" if active is None else ("ACTIVE" if active else "INACTIVE")
                else:
                    context=r.obs.skill_context[r.slot]; cd="UNKNOWN"
                yield (r.spell_id,known,tuple(detail),context,cd,r.name,not fresh,r.obs.values[5],metadata_stale)
        entries=batch_entries()
    for id_, value, (usable, cooldown, ur, cr, event, kr, identity, ir), (shortage,sr,distance,dr), cd_visual, name, stale, target_exists, metadata_stale in entries:
        if not id_:
            skills.append("未配置")
        else:
            known_text = {0:"未学", 1:"已学"}.get(value, "未知/" + reasons[kr])
            usable_text = {0:"否", 1:"是"}.get(usable, "未知/" + reasons[ur])
            cooldown_text = {0:"非0/0", 1:"公开0/0"}.get(cooldown, "未知/" + reasons[cr])
            identity_text = {0:"不匹配", 1:"匹配"}.get(identity, "未知/" + reasons[ir])
            shortage_text={0:"否",1:"是"}.get(shortage,"未知/"+reasons[sr])
            distance_text={0:"否",1:"是"}.get(distance,"未知/"+reasons[dr])
            if stale:
                skills.append(f"【动作栏技能】{name or SKILL_NAMES.get(id_, '名称未知')}｜ID {id_}\n  状态：未知，等待固定信号更新")
                continue
            if batch is not None:
                active_text={"ACTIVE":"活动", "INACTIVE":"未活动"}.get(cd_visual,"未知")
                skills.append(f"【动作栏技能】{name or SKILL_NAMES.get(id_, '名称未知')}｜ID {id_}\n  接口可用：{usable_text}｜资源不足：{shortage_text}｜目标范围：{distance_text}\n  冷却染色（排除公共冷却）：{active_text}")
                continue
            blockers=skill_blockers(value,identity,usable,shortage,distance,target_exists)
            result="已确认阻断/"+"、".join(blockers) if blockers else "未知（未确认全部条件）"
            cd_text={"ACTIVE":"活动", "INACTIVE":"未活动"}.get(cd_visual,"未知")
            name=name or SKILL_NAMES.get(id_, "名称未知")
            event_text="已过期" if metadata_stale else EVENTS[event]
            skills.append(f"【{'动作栏技能' if batch is not None else '技能'}】{name}｜ID {id_}\n  身份：{identity_text}｜学习：{known_text}｜接口可用：{usable_text}\n  资源不足：{shortage_text}｜目标范围：{distance_text}\n  冷却公开：{cooldown_text}｜冷却染色（排除公共冷却）：{cd_text}\n  当前状态：{result}｜最近事件：{event_text}")
    if batch is not None:
        skills.insert(0,f"动作栏目录：已接收 {len(batch.rows)}/{batch.total}｜宏未解析：{batch.macros}｜身份未知：{batch.unknown}")
    unknown = sum(x == 255 for x in v)
    aura_items=[]
    for r in effective_auras(obs):
        text="未知" if r["value"] is None else ("存在" if r["value"] else "不存在")
        if r["condition"]=="applications_at_least" and r["value"] is not None:
            text="达到3层" if r["value"] else "未达到3层"
        kind="层数条件" if r["condition"]=="applications_at_least" else "存在状态"
        aura_items.append(f"【光环】{r['name']}｜ID {r['spell_id']}｜{kind}：{text}")
    labels={"MATCHED":"亮","UNMATCHED":"灭","UNKNOWN":"未知"}
    probe=obs.arcane_probe or ("UNKNOWN",)*10
    aura_items.append("奥冲对照（匹配/≥1/≥2/≥3/≥4）：")
    for name,start in (("有益",0),("有害",5)):
        aura_items.append(name+"："+" / ".join(labels.get(x,"未知") for x in probe[start:start+5]))
    aura_text = "\n".join(aura_items)
    return (f"TEF 状态观察 | {'模拟' if obs.mode == 0 else '实机'}\n"
            f"连接：有效　未知字段：{unknown}\n"
            f"职业／等级：{CLASSES.get(v[0], '未知')}／{num(v[1])}\n"
            f"存活：{flag(v[2])}　战斗：{flag(v[3])}　移动：{flag(v[4])}\n"
            f"目标存在：{flag(v[5])}　敌对：{flag(v[6])}　存活：{flag(v[7])}\n"
            f"施法：{ {0:'空闲',1:'普通读条',2:'引导'}.get(v[8], '未知')}\n"
            f"生命：{pct(v[9])}　当前资源：{pct(v[10])}\n"
            f"生命染色：{band(obs.resource_bands[0])}　当前资源（{power}）：{band(obs.resource_bands[1])}\n"
            f"法力染色：{band(obs.resource_bands[2])}\n"
            f"生命当前/上限：{reasons[obs.resource_reasons[0]]}/{reasons[obs.resource_reasons[1]]}\n"
            f"资源当前/上限：{reasons[obs.resource_reasons[2]]}/{reasons[obs.resource_reasons[3]]}\n"
            f"最近事件：{EVENTS[v[11]]}\n技能观察：\n" + "\n".join(skills) + "\n"
            f"受限值检测：{'可用' if v[13] else '不可用'}\n光环状态：\n" + aura_text)
