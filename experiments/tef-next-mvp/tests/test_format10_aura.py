from pathlib import Path
import pytest

lupa=pytest.importorskip('lupa.lua51')

def test_native_aura_initialization_and_public_metadata():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; count=0; ranges={}; prints={}
      function issecretvalue(v) return false end
      function InCombatLockdown() return false end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      function print(s) prints[#prints+1]=s end
      function object()
       local f={}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
       function f:SetColorTexture() end; function f:SetUnit() end; function f:SetEnabled() end
       function f:SetAuraSlotEnabled() end; function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end
       function f:UpdateAllAuras() end; function f:GetIcon() return nil end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end
       function f:SetApplicationBar(bar,options) ranges[#ranges+1]=options.minApplications end
       function f:CreateTexture() return object() end
       function f:AddAuraSlot(name,filter,options) count=count+1; options.initializeFrame(object()) end
       return f
      end
      function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Aura.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    p=lua.globals().payload
    ranges=lua.globals().ranges
    assert lua.globals().count==11 and any(ranges[i]==3 for i in range(1,len(ranges)+1))
    assert [p[i] for i in range(961,969)]==[1,1,0,0,9,0,39,173]
    assert p[29]==1 and p[960+16*10+12]==3

def test_missing_native_container_fails_closed():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue() return false end; function InCombatLockdown() return false end
      function print() end
      function CreateFrame() return {SetAllPoints=function() end,EnableMouse=function() end,Show=function() end,Hide=function() end} end''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Aura.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout({},3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==0 and lua.globals().payload[965]==4

def test_character_plan_changes_replace_identity_only_outside_combat():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; locked=false; TEF10DB={}
      function issecretvalue() return false end; function InCombatLockdown() return locked end
      C_AddOns={LoadAddOn=function() return true end}; AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}; Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      lab.ActiveObservationPlan={revision=1,current=function() return {entries={{kind="aura",index=1,enabled=true,row={spellID=10157,unit="player",filter="HELPFUL",mode="presence"}}}} end}
      function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
       function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end
       function f:SetAuraSlotEnabled() end; function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end; function f:SetApplicationBar() end
       function f:GetIcon() return nil end; function f:CreateTexture() return object() end
       function f:AddAuraSlot(n,filter,opts) opts.initializeFrame(object()) end; return f end
      function CreateFrame() return object() end; function print() end
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Aura.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==1 and lua.globals().payload[968]==173
    lua.execute('locked=true; lab.ActiveObservationPlan.revision=2; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==0 and lua.globals().payload[965]==4
    lua.execute('locked=false; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==1
