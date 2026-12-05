from pathlib import Path
import pytest

lupa=pytest.importorskip('lupa.lua51')

def test_character_configuration_and_public_cdm_identity():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; TEF10CharacterDB=nil; messages={}
      function print(...) messages[#messages+1]={...} end
      function issecretvalue() return false end
      function UnitClass() return "法师","MAGE" end
      function object()
       local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end
       function f:Hide() end; function f:ClearAllPoints() end; function f:SetPoint() end
       function f:SetSize() end; function f:SetColorTexture() end; function f:CreateTexture() return object() end
       return f
      end
      function CreateFrame() return object() end
      child={cooldownID=123,isActive=true,IsVisible=function() return true end}
      EssentialCooldownViewer={IsVisible=function() return true end,GetChildren=function() return child end}
      C_CooldownViewer={GetCooldownViewerCategorySet=function() return {123} end,
       GetCooldownViewerCooldownInfo=function() return {spellID=10157} end}
    ''')
    root=Path(__file__).resolve().parents[1]/'format10_lab'
    for name in ('Config.lua','ObservationValidator.lua','ProfileManager.lua','ObservationManager.lua','CharacterProfile.lua','ActiveObservationPlan.lua','Format10CDM.lua'):
        lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(root/name).read_text(encoding='utf-8'))
    lua.execute('lab.Format10CDM.layout(object(),3,true); lab.Format10CDM.command("add 0 123 10157"); payload={}; lab.Format10CDM.write(payload,0.05)')
    p=lua.globals().payload
    assert [p[i] for i in range(1217,1228)]==[2,1,1,0,0,0,39,173,0,0,123]
    assert p[30]==1 and lua.globals().TEF10CharacterDB['class']=='MAGE'
    lua.execute('child.isActive=false; lab.Format10CDM.write(payload,0.21)')
    assert p[1219]==2
    lua.execute('EssentialCooldownViewer.GetChildren=function() return child,child end; lab.Format10CDM.write(payload,0.21)')
    assert p[1219]==0 and p[1221]==6
    lua.execute('lab.Format10CDM.command("del 1"); lab.Format10CDM.write(payload,0.05)')
    assert p[1217]==0
