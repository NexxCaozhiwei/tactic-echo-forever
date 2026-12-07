"""Format 10 矩阵像素调色与颜色解码；供实验只读观察使用，不接入 Format 9。"""
from functools import lru_cache
from math import floor

HEADER=(84,83,76,10)
GAMMAS=(1.0,1.2)
TOLERANCE=2

def base_color(value):
    if type(value) is not int or not 0<=value<=255: raise ValueError('字节值无效')
    return (50+12*(value%8),140+12*((value//8)%8),50+20*(value//64))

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
VISUAL={'matched':(72,182,85),'unmatched':(188,204,76),'unknown':(121,147,119),'channel':(68,125,91)}
# CDM 原生布尔沿用已验证的绿／红曲线输出；不能套用光环等状态的绿／黄调色。
CDM_VISUAL={'matched':(40,255,40),'unmatched':(255,40,40)}
