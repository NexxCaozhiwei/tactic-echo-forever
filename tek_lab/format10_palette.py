"""Format 10 矩阵像素调色与颜色解码；供实验只读观察使用，不接入 Format 9。"""
from functools import lru_cache
from math import floor

HEADER=(84,83,76,10)
GAMMAS=(1.0,1.2)
TOLERANCE=2
# 256 个公开字节按高 2 位分成青绿、宝蓝、紫红、琥珀四个色相族；
# 每族 64 值由低 3 位控制红、次 3 位控制绿，步长 12 保证跨 gamma 唯一解码。
FAMILIES=((28,88,48),(24,48,110),(96,30,132),(120,56,24))

def base_color(value):
    if type(value) is not int or not 0<=value<=255: raise ValueError('字节值无效')
    family=FAMILIES[value//64]
    return (family[0]+12*(value%8),family[1]+12*((value//8)%8),family[2])

def display_color(rgb,gamma):
    return tuple(floor(255*(v/255)**(1/gamma)+0.5) for v in rgb)

@lru_cache(maxsize=2)
def palette(gamma):
    if gamma not in GAMMAS: raise ValueError('显示变换未知')
    return tuple(display_color(base_color(v),gamma) for v in range(256))

@lru_cache(maxsize=8192)
def _decode_color(pixel,gamma):
    matches=[v for v,rgb in enumerate(palette(gamma)) if max(abs(a-b) for a,b in zip(pixel,rgb))<=TOLERANCE]
    if len(matches)!=1: raise ValueError('颜色无法唯一解码')
    return matches[0]

def decode_pixels(pixels):
    if len(pixels)<4: raise ValueError('协议头不足')
    models=[g for g in GAMMAS if all(max(abs(a-b) for a,b in zip(pixel,palette(g)[v]))<=TOLERANCE for pixel,v in zip(pixels[:4],HEADER))]
    if len(models)!=1: raise ValueError('格式10协议头或显示变换无法唯一确认')
    result=[]
    for pixel in pixels:
        if len(pixel)!=3 or any(type(c) is not int or not 0<=c<=255 for c in pixel): raise ValueError('颜色无效')
        result.append(_decode_color(tuple(pixel),models[0]))
    return tuple(result)

# 状态视觉调色仅为候选；不改变 Format 9 的现有语义和容差。
VISUAL={'matched':(45,225,120),'unmatched':(250,145,35),'unknown':(128,132,138),'channel':(185,85,235)}
# CDM 原生布尔沿用已验证的绿／红曲线输出；不能套用光环等状态的绿／橙调色。
CDM_VISUAL={'matched':(40,255,40),'unmatched':(255,40,40)}
# 生命／资源／法力五档与目标生命十档的独立色阶，与公开字节调色板分离。
RESOURCE_BANDS={
    5:((235,70,60),(245,160,45),(240,225,65),(70,210,130),(45,175,235)),
    10:((220,55,55),(235,90,45),(245,130,40),(245,170,40),(240,210,50),
        (195,225,60),(120,220,80),(65,210,140),(50,190,200),(45,150,235)),
}
