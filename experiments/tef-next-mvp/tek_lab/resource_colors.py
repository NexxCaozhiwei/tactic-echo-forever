"""从原生绘制颜色识别资源档位；不将档位当作精确百分比。"""
from display_colors import GAMMAS, display_color, palette

COLORS = ((230,40,40),(255,145,20),(255,240,30),(30,210,255),(40,255,40))
LABELS = ("约0–20%", "约20–40%", "约40–60%", "约60–80%", "约80–100%")

def decode_resources(image, size, statuses):
    rgb=image.convert("RGB")
    header=(84,83,76,9)
    gamma=next((g for g in GAMMAS if all(
        all(abs(a-b)<=2 for a,b in zip(rgb.getpixel((i*size+size//2,size//2)),palette(g)[v]))
        for i,v in enumerate(header))),None)
    if gamma is None:
        raise ValueError("资源颜色显示变换无法确认")
    expected=[display_color(c,gamma) for c in COLORS]
    result=[]
    for i,status in enumerate(statuses):
        value=rgb.getpixel(((11+i)*size+size//2,4*size+size//2))
        matches=[n for n,c in enumerate(expected) if all(abs(a-b)<=18 for a,b in zip(value,c))]
        result.append(matches[0] if status==1 and len(matches)==1 else None)
    return tuple(result)
