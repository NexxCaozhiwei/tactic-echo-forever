from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime

SOURCE = Path(__file__).resolve().parents[1] / "archive/tef-next-mvp-history/TEF_State_Lab" / "PixelGeometry.lua"


def runtime():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; function issecretvalue(v) return v==secret end
      scale=0.71; height=2160
      UIParent={GetEffectiveScale=function() return scale end}
      PixelUtil={GetPixelToUIUnitFactor=function() return 768/height end}
      GetPhysicalScreenSize=function() return 3840,height end
      lab={}
    ''')
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)', SOURCE.read_text(encoding="utf-8"))
    return lua


@pytest.mark.parametrize("height", [1080,1440,2160])
@pytest.mark.parametrize("scale", [0.71,1.0])
def test_three_ui_units_are_converted_to_three_physical_pixels(height,scale):
    lua=runtime();g=lua.globals();g.height=height;g.scale=scale
    units=g.lab.PixelGeometry.UIUnitsPerPixel()
    assert abs((3*units)*scale/(768/height)-3)<1e-9


def test_missing_pixel_util_uses_physical_screen_height():
    lua=runtime();lua.execute('PixelUtil=nil')
    assert abs(lua.globals().lab.PixelGeometry.UIUnitsPerPixel()-768/2160/0.71)<1e-9


def test_missing_or_secret_geometry_is_not_guessed():
    lua=runtime();lua.execute('PixelUtil=nil; GetPhysicalScreenSize=nil')
    assert lua.globals().lab.PixelGeometry.UIUnitsPerPixel() is None
    lua.execute('PixelUtil={GetPixelToUIUnitFactor=function() return secret end}')
    assert lua.globals().lab.PixelGeometry.UIUnitsPerPixel() is None
