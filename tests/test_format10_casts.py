from format10_lua_env import ensure_codec
from pathlib import Path
import pytest
lupa=pytest.importorskip('lupa.lua51')

def test_casts_use_declared_slots_and_clear_on_target_change():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
     lab={}; count=0
     function issecretvalue() return false end
     function UnitCastingInfo() return nil end; function UnitChannelInfo() return nil end
     function UnitExists() return false end
     function object()
      local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
      function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
      function f:SetColorTexture() end; function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end
      function f:SetMinMaxValues() end; function f:CreateTexture() count=count+1; return object() end
      return f
     end
     function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Casts.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Casts.layout(object(),3,true); lab.Format10Casts.update(); lab.Format10Casts.event("PLAYER_TARGET_CHANGED")')
    assert lua.globals().count==90
