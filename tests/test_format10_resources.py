from format10_lua_env import ensure_codec
from pathlib import Path
import pytest
lupa=pytest.importorskip('lupa.lua51')

def test_resources_render_percent_and_clear_missing_target():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
     lab={}; textures={}; target=true
     function issecretvalue() return false end; function UnitPowerType() return 0 end
     function UnitExists() return target end
     function CreateColor(r,g,b,a) return {GetRGBA=function() return r,g,b,a end} end
     curves={}
     C_CurveUtil={CreateColorCurve=function()
      local c={points=0,SetType=function() end,AddPoint=function(self) self.points=self.points+1 end}
      curves[#curves+1]=c; return c end}
     Enum={LuaCurveType={Step=1}}
     function UnitHealthPercent(unit,useCurve,curve) health_curve=curve; return CreateColor(0.2,0.3,0.4,1) end
     function UnitPowerPercent(unit,power,useCurve,curve) power_curve=curve; return CreateColor(0.4,0.5,0.6,1) end
     function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
      function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetTexture() end
      function f:SetVertexColor(r,g,b) self.color={r,g,b} end
      function f:CreateTexture() local t=object(); textures[#textures+1]=t; return t end; return f end
     function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Resources.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Resources.layout(object(),3,true); lab.Format10Resources.update(0.2)')
    assert len(lua.globals().curves)==1
    assert lua.globals().curves[1]['points']==10
    assert lua.globals().health_curve['points']==10
    assert lua.globals().power_curve['points']==10
    assert lua.globals().textures[4]['color'][1]==pytest.approx(0.2)
    lua.execute('target=false; lab.Format10Resources.resetTarget(); lab.Format10Resources.update(0.2)')
    assert lua.globals().textures[4]['color'][1]==pytest.approx(128/255)
