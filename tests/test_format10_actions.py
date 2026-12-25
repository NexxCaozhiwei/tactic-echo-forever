from format10_lua_env import ensure_codec
from pathlib import Path
import sys
import pytest
lupa=pytest.importorskip('lupa.lua51')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from format10_palette import VISUAL

def test_action_visuals_and_public_readiness_are_distinct():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={ActionCatalog={available=true,revision=1,buttons={{id=10157,slot=1}}}}; textures={}
      function issecretvalue() return false end
      C_Spell={IsSpellUsable=function() return true,false end, IsSpellInRange=function() return false end,
       GetSpellCooldownDuration=function() return {IsActive=function() return false end} end}
      function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end
       function f:Show() end; function f:Hide() end; function f:ClearAllPoints() end
       function f:SetPoint() end; function f:SetSize() end; function f:SetTexture() end
       function f:SetVertexColor(r,g,b) self.color={r,g,b} end
       function f:CreateTexture() local t=object(); textures[#textures+1]=t; return t end
       return f end
      function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Actions.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Actions.layout(object(),3,true); lab.Format10Actions.update(0.05); local p={}; lab.Format10Actions.write(p); written=p[2127]; marker=p[2223]; version=p[2224]; available=p[2225]')
    colors=lua.globals().textures
    assert round(colors[1]['color'][1]*255)==VISUAL['matched'][0]
    assert round(colors[2]['color'][1]*255)==VISUAL['matched'][0] and round(colors[3]['color'][1]*255)==VISUAL['matched'][0]
    assert round(colors[4]['color'][1]*255)==VISUAL['unmatched'][0]
    assert lua.globals().written==101
    assert (lua.globals().marker,lua.globals().version,lua.globals().available)==(217,1,1)
    lua.execute('lab.Format10Actions.resetTarget()')
    assert round(colors[4]['color'][1]*255)==VISUAL['unknown'][0]
    lua.execute('for i=1,3 do lab.Format10Actions.update(0.2) end; local q={}; lab.Format10Actions.write(q); stale=q[2127]')
    assert lua.globals().stale==0


def test_auto_attack_v2_encodes_shoot_and_auto_shot_states():
    """版本2扩展：6603 用 IsCurrentSpell，5019/75 用动作栏自动重复状态。"""
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      local shotState={[5019]={current=false,repeating=true},[75]={current=false,repeating=false}}
      lab={ActionCatalog={available=true,revision=1,buttons={{id=10157,slot=1},{id=5019,slot=2},{id=75,slot=3}}}}; textures={}
      function issecretvalue() return false end
      C_Spell={IsSpellUsable=function() return true,false end, IsSpellInRange=function() return false end,
       GetSpellCooldownDuration=function() return {IsActive=function() return false end} end,
       IsCurrentSpell=function(id) return id==6603 and true or false end}
      C_ActionBar={
        IsCurrentAction=function(slot) if slot==2 then return shotState[5019].current end return false end,
        IsAutoRepeatAction=function(slot) if slot==2 then return shotState[5019].repeating end
          if slot==3 then return shotState[75].repeating end return false end}
      function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end
       function f:Show() end; function f:Hide() end; function f:ClearAllPoints() end
       function f:SetPoint() end; function f:SetSize() end; function f:SetTexture() end
       function f:SetVertexColor(r,g,b) self.color={r,g,b} end
       function f:CreateTexture() local t=object(); textures[#textures+1]=t; return t end
       return f end
      function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Actions.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Actions.layout(object(),3,true); lab.Format10Actions.update(0.05); local p={}; lab.Format10Actions.write(p); marker=p[2226]; version=p[2227]; attack=p[2228]; shoot=p[2229]; autoshot=p[2230]')
    g=lua.globals()
    assert (g.marker,g.version)==(218,2)
    assert g.attack==1       # 6603 开 → code(true)=1
    assert g.shoot==1        # 5019 current=false, repeating=true → 自动重复开
    assert g.autoshot==2     # 75 全 false → 关
