"""Format 10 跨语言调色板一致性：Lua 编码与 Python 解码必须逐项相同。"""
import sys
from pathlib import Path
import pytest
lupa=pytest.importorskip('lupa.lua51')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from format10_palette import FAMILIES, VISUAL, RESOURCE_BANDS, base_color

def _codec():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={}')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Codec.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    return lua.eval('lab.Format10Codec')

def test_lua_and_python_public_palette_match_for_all_256_values():
    codec=_codec()
    for value in range(256):
        r,g,b=codec.color(value)
        assert (r,g,b)==base_color(value)

def test_lua_and_python_visual_and_resource_colors_match():
    codec=_codec()
    def as_rgb(lua_table):
        return tuple(lua_table[i] for i in (1,2,3))
    for name,rgb in VISUAL.items():
        assert as_rgb(codec.VISUAL[name])==rgb
    for count,colors in RESOURCE_BANDS.items():
        lua_colors=codec.RESOURCE_BANDS[count]
        assert len(lua_colors)==len(colors)
        for index,rgb in enumerate(colors):
            assert as_rgb(lua_colors[index+1])==rgb
    for index,rgb in enumerate(FAMILIES):
        assert as_rgb(codec.FAMILIES[index+1])==rgb
