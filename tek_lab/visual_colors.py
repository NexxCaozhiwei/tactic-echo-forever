"""读取同一AP矩阵第5行的光环状态，不增加其他屏幕区域。"""
from aura_catalog import NATIVE_CONDITIONS
from display_colors import GAMMAS,display_color

PALETTE={"green":(40,255,40),"threshold":(40,255,40),
         "unmatched":(255,40,40),"unknown":(128,128,128)}

def decode_cast_signals(image,size,valid=True):
    if not valid: return ("UNKNOWN",)*126
    from display_colors import palette
    rgb=image.convert("RGB")
    gamma=next((g for g in GAMMAS if all(
        all(abs(a-b)<=2 for a,b in zip(rgb.getpixel((i*size+size//2,size//2)),palette(g)[v]))
        for i,v in enumerate((84,83,76,9)))),None)
    if gamma is None: return ("UNKNOWN",)*126
    colors={"YES":display_color((40,255,40),gamma),"NO":display_color((255,40,40),gamma),"CHANNEL":display_color((40,100,255),gamma)}
    result=[]
    for index in range(895,1021):
        pixel=rgb.getpixel(((index%32)*size+size//2,(index//32)*size+size//2))
        matches=[k for k,v in colors.items() if close_color(pixel,v)]
        result.append(matches[0] if len(matches)==1 else "UNKNOWN")
    return tuple(result)


def close_color(actual,expected,tolerance=18):
    return all(abs(a-b)<=tolerance for a,b in zip(actual,expected))

def decode_arcane_probe(image,size,ready=True,start=880,count=10):
    if not ready: return ("UNKNOWN",)*count
    from display_colors import palette
    rgb=image.convert("RGB")
    gamma=next((g for g in GAMMAS if all(
        all(abs(a-b)<=2 for a,b in zip(rgb.getpixel((i*size+size//2,size//2)),palette(g)[v]))
        for i,v in enumerate((84,83,76,9)))),None)
    if gamma is None: return ("UNKNOWN",)*count
    green=display_color(PALETTE["green"],gamma); red=display_color(PALETTE["unmatched"],gamma)
    result=[]
    for index in range(start,start+count):
        color=rgb.getpixel(((index%32)*size+size//2,(index//32)*size+size//2))
        result.append("MATCHED" if close_color(color,green) else "UNMATCHED" if close_color(color,red) else "UNKNOWN")
    return tuple(result)


def decode_colors(image,size,ready=True):
    if image.width<32*size or image.height<32*size:
        raise ValueError("AP矩阵不完整：需要32列×32行")
    if not ready:
        return ("UNKNOWN",)*len(NATIVE_CONDITIONS)
    rgb=image.convert("RGB")
    # 公开头负责选择显示变换，不能逐格选择不同模型。
    header=(84,83,76,9)
    from display_colors import palette
    gamma=next((g for g in GAMMAS if all(
        all(abs(a-b)<=2 for a,b in zip(rgb.getpixel((i*size+size//2,size//2)),palette(g)[v]))
        for i,v in enumerate(header))),None)
    if gamma is None: raise ValueError("AP显示变换无法确认")
    expected={k:display_color(v,gamma) for k,v in PALETTE.items()}
    result=[]
    for i in range(len(NATIVE_CONDITIONS)):
        value=rgb.getpixel((i*size+size//2,4*size+size//2))
        if close_color(value,expected["green"]):result.append("MATCHED")
        elif close_color(value,expected["unmatched"]):result.append("UNMATCHED")
        else:result.append("UNKNOWN")
    return tuple(result)


def condition_states(states):
    if len(states)!=len(NATIVE_CONDITIONS):raise ValueError("AP光环状态数量无效")
    return tuple({"spell_id":id_,"condition":kind,"minimum":minimum,"state":state,
                  "quality":"NATIVE_VISUAL" if state!="UNKNOWN" else "UNKNOWN"}
                 for (id_,_,kind,minimum),state in zip(NATIVE_CONDITIONS,states))


def decode_cooldowns(image,size,statuses):
    from display_colors import palette
    rgb=image.convert("RGB")
    header=(84,83,76,9)
    gamma=next((g for g in GAMMAS if all(
        all(abs(a-b)<=2 for a,b in zip(rgb.getpixel((i*size+size//2,size//2)),palette(g)[v]))
        for i,v in enumerate(header))),None)
    if gamma is None: raise ValueError("冷却颜色显示变换无法确认")
    active=display_color(PALETTE["unmatched"],gamma)
    inactive=display_color(PALETTE["green"],gamma)
    result=[]
    for i,status in enumerate(statuses):
        color=rgb.getpixel(((14+i)*size+size//2,4*size+size//2))
        if status!=1: result.append("UNKNOWN")
        elif close_color(color,active): result.append("ACTIVE")
        elif close_color(color,inactive): result.append("INACTIVE")
        else: result.append("UNKNOWN")
    return tuple(result)

def decode_action_states(image,size):
    from display_colors import palette
    rgb=image.convert("RGB")
    gamma=next((g for g in GAMMAS if all(all(abs(a-b)<=2 for a,b in zip(rgb.getpixel((i*size+size//2,size//2)),palette(g)[v])) for i,v in enumerate((84,83,76,9)))),None)
    if gamma is None: raise ValueError("动作栏颜色显示变换无法确认")
    green=display_color(PALETTE["green"],gamma); red=display_color(PALETTE["unmatched"],gamma)
    result=[]
    for slot in range(96):
        fields=[]
        for field in range(4):
            logical=slot*8+4+field
            index=160+logical if logical<720 else 1024+logical-720
            pixel=rgb.getpixel(((index%32)*size+size//2,(index//32)*size+size//2))
            if close_color(pixel,green): fields.append(False if field in (0,2) else True)
            elif close_color(pixel,red): fields.append(True if field in (0,2) else False)
            else: fields.append(None)
        result.append(tuple(fields))
    return tuple(result)

def decode_fixed_skills(image,size,total):
    from display_colors import palette
    rgb=image.convert("RGB")
    header=(84,83,76,9)
    gamma=next((g for g in GAMMAS if all(
        all(abs(a-b)<=2 for a,b in zip(rgb.getpixel((i*size+size//2,size//2)),palette(g)[v]))
        for i,v in enumerate(header))),None)
    if gamma is None: raise ValueError("动作栏颜色显示变换无法确认")
    green=display_color(PALETTE["green"],gamma); red=display_color(PALETTE["unmatched"],gamma)
    result=[]
    for slot in range(total):
        if slot >= 134:
            result.append((None,None,None,None))
            continue
        fields=[]
        for field in range(4):
            index=160+slot*4+field
            pixel=rgb.getpixel(((index%32)*size+size//2,(index//32)*size+size//2))
            if close_color(pixel,green): fields.append(False if field in (0,2) else True)
            elif close_color(pixel,red): fields.append(True if field in (0,2) else False)
            else: fields.append(None)
        result.append(tuple(fields))
    return tuple(result)


def describe_colors(states):
    items=[]
    for (_,name,kind,minimum),state in zip(NATIVE_CONDITIONS,states):
        labels={"MATCHED":"存在","UNMATCHED":"不存在","UNKNOWN":"未知"} if kind=="presence" else {
            "MATCHED":f"达到{minimum}层","UNMATCHED":f"未达到{minimum}层","UNKNOWN":"未知"}
        items.append(f"{name}：{labels[state]}")
    return "光环状态：\n"+"\n".join("　".join(items[i:i+2]) for i in range(0,len(items),2))
