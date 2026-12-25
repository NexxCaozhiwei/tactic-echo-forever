"""固定显示变换；只恢复公开协议字节，不读取秘密值。"""
from functools import lru_cache
from math import floor

GAMMAS = (1.0, 1.2)


def display_color(rgb, gamma):
    return tuple(floor(255 * (v / 255) ** (1 / gamma) + 0.5) for v in rgb)


@lru_cache(maxsize=2)
def palette(gamma):
    return tuple(display_color((v, 255-v, (v % 16)*17), gamma) for v in range(256))


@lru_cache(maxsize=2)
def exact_palette(gamma):
    return {rgb: value for value, rgb in enumerate(palette(gamma))}


def decode_pixels(pixels):
    # 用四个固定头字节选择变换，不逐格切换模型。
    header = (84, 83, 76, 9)
    gamma = next((g for g in GAMMAS if all(
        all(abs(a-b) <= 2 for a, b in zip(pixel, palette(g)[value]))
        for pixel, value in zip(pixels[:4], header))), 1.0)
    data = []
    table = palette(gamma)
    exact = exact_palette(gamma)
    for index, pixel in enumerate(pixels):
        if gamma == 1.0:
            r, g, b = pixel
            if abs(g-(255-r)) > 2 or abs(b-(r % 16)*17) > 2:
                raise ValueError(f"颜色校验失败：格{index+1} RGB={pixel}；请核对坐标和物理格宽")
            data.append(r)
            continue
        if pixel in exact:
            data.append(exact[pixel])
            continue
        matches = []
        for value, expected in enumerate(table):
            errors = tuple(abs(a-b) for a, b in zip(pixel, expected))
            if max(errors) <= 2:
                matches.append((sum(errors), value))
        matches.sort()
        if not matches or (len(matches)>1 and matches[0][0]==matches[1][0]):
            raise ValueError(f"颜色校验失败：格{index+1} RGB={pixel}，Gamma={gamma}")
        data.append(matches[0][1])
    return data
