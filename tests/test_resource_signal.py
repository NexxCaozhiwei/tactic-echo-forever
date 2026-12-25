from pathlib import Path
from lupa.lua51 import LuaRuntime

def test_lua_resource_channels_and_failure_clear():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; function issecretvalue(v) return v==secret end
      Enum={LuaCurveType={Step=1}}
      function CreateColor(r,g,b,a) return {r,g,b,a} end
      C_CurveUtil={CreateColorCurve=function() return {SetType=function() end,AddPoint=function() end} end}
      textures={}
      lab={PixelGeometry={Layout={matrixCell=3}},SignalFrame={}}
      function lab.SignalFrame:CreateTexture()
        local t={}; function t:SetTexture() end; function t:SetVertexColor(...) self.rgb={...} end
        function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
        function t:Show() end; function t:Hide() end
        table.insert(textures,t); return t
      end
      function UnitPowerType() return 0 end
      local function color() return {GetRGBA=function() return 1,0,0,1 end} end
      UnitHealthPercent=color; UnitPowerPercent=color
    ''')
    path=Path(__file__).resolve().parents[1]/"archive/tef-next-mvp-history/TEF_State_Lab"/"ResourceSignal.lua"
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',path.read_text(encoding="utf-8"))
    lua.execute('lab.Resources.layout(1); lab.Resources.update(1)')
    assert [lua.globals().lab.Resources.status[i] for i in range(1,4)] == [1,1,1]
    lua.execute('UnitHealthPercent=function() return secret end; UnitPowerType=function() return secret end; lab.Resources.update(1)')
    assert [lua.globals().lab.Resources.status[i] for i in range(1,4)] == [3,0,1]
    assert lua.globals().lab.Resources.powerType==255
    assert abs(lua.globals().textures[1].rgb[1]-128/255)<1e-9

def test_target_color_is_cleared_when_target_changes_or_missing():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      function issecretvalue(v) return false end
      Enum={LuaCurveType={Step=1}}
      function CreateColor(...) return {} end
      C_CurveUtil={CreateColorCurve=function() return {SetType=function() end,AddPoint=function() end} end}
      textures={}; lab={PixelGeometry={Layout={matrixCell=3}},SignalFrame={}}
      function lab.SignalFrame:CreateTexture()
        local t={}; function t:SetTexture() end; function t:SetVertexColor(...) self.rgb={...} end
        function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
        function t:Show() end; function t:Hide() end; table.insert(textures,t); return t
      end
      targetExists=true; function UnitExists(unit) return targetExists end
      function UnitHealthPercent(unit) return {GetRGBA=function() return 1,0,0,1 end} end
    ''')
    path=Path(__file__).resolve().parents[1]/"archive/tef-next-mvp-history/TEF_State_Lab"/"ResourceSignal.lua"
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab); lab.Resources.update(1)',path.read_text(encoding="utf8"))
    assert lua.globals().textures[4].rgb[1]==1
    lua.execute('lab.Resources.clearTarget()')
    assert abs(lua.globals().textures[4].rgb[1]-128/255)<1e-9
    lua.execute('targetExists=false; lab.Resources.update(1)')
    assert abs(lua.globals().textures[4].rgb[1]-128/255)<1e-9
