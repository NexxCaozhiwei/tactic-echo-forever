"""原生实验色块分类；只报告颜色，不将背景解释为光环不存在。"""
from aura_catalog import AURAS

PALETTE = {"header": (255, 40, 40), "footer": (40, 100, 255),
           "background": (32, 32, 32), "green": (40, 255, 40)}


def close_color(actual, expected, tolerance=18):
    return all(abs(a-b) <= tolerance for a, b in zip(actual, expected))


def decode_colors(image, size):
    if not 1 <= size <= 32 or image.width < 12*size or image.height < size:
        raise ValueError("颜色观察区尺寸无效")
    rgb = image.convert("RGB")
    colors = [rgb.getpixel((i*size+size//2, size//2)) for i in range(12)]
    if not close_color(colors[0], PALETTE["header"]) or not close_color(colors[-1], PALETTE["footer"]):
        raise ValueError("颜色区域标记无效")
    states = []
    for value in colors[1:-1]:
        if close_color(value, PALETTE["green"]): states.append("GREEN")
        elif close_color(value, PALETTE["background"]): states.append("BACKGROUND")
        else: states.append("UNKNOWN")
    return tuple(states)


def describe_colors(states):
    labels = {"GREEN": "绿色", "BACKGROUND": "底色", "UNKNOWN": "未知"}
    items = [f"{name} {id_}:{labels[value]}" for (id_, name), value in zip(AURAS, states)]
    return "原生颜色（底色不表示不存在）：\n" + "\n".join("　".join(items[i:i+2]) for i in range(0, 10, 2))
