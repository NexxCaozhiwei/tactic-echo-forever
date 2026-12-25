"""用游戏端 Lua 编码器生成帧图，再交给桌面观察器解码。"""
from pathlib import Path

from PIL import Image

from format10_palette import VISUAL, display_color


def lua_codec_image(lua, payload, session, sequence, revision, visual=None, gamma=1.0, size=1):
    """执行真实 Format10Codec.lua 编码，并模拟显示 Gamma 后的矩阵截图。"""
    source = Path(__file__).resolve().parents[1] / "Tactic Echo Forever" / "Format10Codec.lua"
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)', source.read_text(encoding="utf-8"))
    codec = lua.globals().lab.Format10Codec
    lua_payload = lua.table()
    for index, value in enumerate(payload, start=1):
        lua_payload[index] = int(value)
    encoded = codec.encode(lua_payload, session, sequence, revision, 1, size)
    if encoded is None:
        raise AssertionError("Format10Codec.lua 拒绝测试帧")

    visual = visual or {}
    image = Image.new("RGB", (codec.WIDTH * size, codec.HEIGHT * size))
    pixels = image.load()
    for index in range(codec.CELLS):
        if index in visual:
            color = visual[index]
        elif codec.visual[index] is True:
            color = VISUAL["unknown"]
        else:
            color = tuple(codec.color(encoded[index + 1]))
        shown = display_color(color, gamma)
        x, y = (index % codec.WIDTH) * size, (index // codec.WIDTH) * size
        for dy in range(size):
            for dx in range(size):
                pixels[x + dx, y + dy] = shown
    return image
