"""有界定位完整只读实验矩阵，不接纳正式TEAP或仅匹配颜色的画面。"""
from PIL import ImageChops, ImageDraw
from display_colors import GAMMAS, palette
from protocol import decode


def locate_matrix(image, max_hits=128):
    rgb = image.convert("RGB")
    for gamma in GAMMAS:
        table = palette(gamma)
        mask = None
        for channel, expected in zip(rgb.split(), table[84]):
            band = channel.point([255 if abs(value-expected)<=2 else 0 for value in range(256)])
            mask = band if mask is None else ImageChops.multiply(mask, band)
        draw = ImageDraw.Draw(mask)
        for _ in range(max_hits):
            bbox = mask.getbbox()
            if bbox is None:
                break
            hy = bbox[1]
            row = mask.crop((0, hy, mask.width, hy+1)).getbbox()
            hx = row[0]
            for size in (3, 1, 2, 4):
                for dy in range(size):
                    for dx in range(size):
                        x, y = hx-dx, hy-dy
                        if x<0 or y<0 or x+32*size>rgb.width or y+35*size>rgb.height:
                            continue
                        if not all(all(abs(a-b)<=2 for a,b in zip(
                            rgb.getpixel((x+i*size+size//2,y+size//2)), table[value]))
                            for i,value in enumerate((84,83,76,9))):
                            continue
                        try:
                            obs = decode(rgb.crop((x,y,x+32*size,y+35*size)),size)
                        except ValueError:
                            continue
                        return x,y,size,obs
            draw.rectangle((hx-4,hy-4,hx+4,hy+4),fill=0)
    raise ValueError("未找到完整实验矩阵：请启用TEF_State_Lab并输入 /tefstatelab show；正式TEF信号不可替代")
