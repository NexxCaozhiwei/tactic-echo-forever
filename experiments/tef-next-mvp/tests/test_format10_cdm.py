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

def test_independent_cdm_uses_decoder_palette_and_colors_hidden_secret_child():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; TEF10CharacterDB=nil; secret={}; painted={}; observed={}
      function issecretvalue(v) return v==secret end
      function UnitClass() return "法师","MAGE" end
      function CreateColor(r,g,b,a)
       return {r=r,g=g,b=b,a=a,GetRGBA=function(self) return self.r,self.g,self.b,self.a end}
      end
      C_CurveUtil={EvaluateColorFromBoolean=function(value,yes,no)
       observed[#observed+1]=value; return value==true and yes or no
      end}
      function object()
       local f={}; function f:SetAllPoints() end; function f:EnableMouse() end
       function f:Show() end; function f:Hide() end; function f:ClearAllPoints() end
       function f:SetPoint() end; function f:SetSize() end
       function f:SetColorTexture(r,g,b,a) painted[#painted+1]={r,g,b,a} end
       function f:CreateTexture() return object() end
       return f
      end
      function CreateFrame() return object() end
      child={cooldownID=123,isActive=secret,IsVisible=function() return false end}
      BuffIconCooldownViewer={IsVisible=function() return true end,GetChildren=function() return child end}
      C_CooldownViewer={GetCooldownViewerCategorySet=function() return {123} end,
       GetCooldownViewerCooldownInfo=function() return {spellID=10157} end}
    ''')
    root=Path(__file__).resolve().parents[1]/'format10_lab'
    for name in ('Config.lua','ObservationValidator.lua','ProfileManager.lua','ObservationManager.lua','CharacterProfile.lua','ActiveObservationPlan.lua','Format10CDM.lua'):
        lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(root/name).read_text(encoding='utf-8'))
    lua.execute('''
      lab.Format10CDM.layout(object(),3,true)
      assert(lab.Native.paintIndependentBoolean(16,true))
      green_color=painted[#painted]
      assert(lab.Native.paintIndependentBoolean(16,false))
      red_color=painted[#painted]
      local p=lab.Config.defaultProfile("MAGE"); p.aura={}
      p.cdm={{category=2,cooldownID=123,spellID=10157,enabled=true,priority=50}}
      assert(lab.CharacterProfile.write("MAGE",p))
      local groups=lab.ActiveObservationPlan.independent(TEF10DB)
      assert(groups.cdm[1].status==0 and groups.cdm[1].reason==8)
      assert(observed[3]==secret)
    ''')
    green_color=lua.globals().green_color
    red_color=lua.globals().red_color
    assert tuple(green_color[i] for i in range(1,5))==pytest.approx((40/255,1,40/255,1))
    assert tuple(red_color[i] for i in range(1,5))==pytest.approx((1,40/255,40/255,1))


def cdm_catalog_runtime():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={ObservationNames={observation=function(_,row) return "测试名称" end}}
      function issecretvalue() return false end
      C_CooldownViewer={
       GetCooldownViewerCategorySet=function(category)
        local sets={[0]={},[1]={},[2]={200289},[3]={}}
        return sets[category]
       end,
       GetCooldownViewerCooldownInfo=function(cooldownID)
        if cooldownID==200289 then return {spellID=25780} end
       end
      }
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'CDMCatalog.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    return lua


def test_cdm_tooltip_spellid_resolves_to_exact_public_identity():
    lua=cdm_catalog_runtime()
    entry=lua.eval('lab.CDMCatalog.resolveSpellID(25780)')
    assert (entry['category'],entry['cooldownID'],entry['spellID'])==(2,200289,25780)
    exact=lua.eval('lab.CDMCatalog.resolveIdentity(2,200289)')
    assert (exact['category'],exact['cooldownID'],exact['spellID'])==(2,200289,25780)


def test_cdm_tooltip_spellid_does_not_guess_with_incomplete_or_ambiguous_catalog():
    lua=cdm_catalog_runtime()
    lua.execute('''
      C_CooldownViewer.GetCooldownViewerCategorySet=function(category)
       if category==3 then return nil end
       local sets={[0]={},[1]={},[2]={200289}}
       return sets[category]
      end
      lab.CDMCatalog.invalidate()
    ''')
    entry,reason=lua.eval('lab.CDMCatalog.resolveSpellID(25780)')
    assert entry is None and '不完整' in reason

    lua=cdm_catalog_runtime()
    lua.execute('''
      C_CooldownViewer.GetCooldownViewerCategorySet=function(category)
       local sets={[0]={},[1]={},[2]={200289},[3]={300001}}
       return sets[category]
      end
      C_CooldownViewer.GetCooldownViewerCooldownInfo=function(cooldownID)
       if cooldownID==200289 or cooldownID==300001 then return {spellID=25780} end
      end
      lab.CDMCatalog.invalidate()
    ''')
    entry,reason=lua.eval('lab.CDMCatalog.resolveSpellID(25780)')
    assert entry is None and '多个' in reason
