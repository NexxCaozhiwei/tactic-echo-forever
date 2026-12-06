from pathlib import Path
import pytest

lupa=pytest.importorskip('lupa.lua51')

def test_native_aura_initialization_and_public_metadata():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; count=0; ranges={}; prints={}; has_application_bar=true; aura_overlay_colors={}
      function issecretvalue(v) return false end
      function InCombatLockdown() return false end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      function print(s) prints[#prints+1]=s end
      function object(slot_index)
       local f={slot_index=slot_index}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
       function f:SetColorTexture() end; function f:SetUnit() end; function f:SetEnabled() end
       function f:SetAuraSlotEnabled() end; function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end
       function f:UpdateAllAuras() end; function f:GetIcon() return nil end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end
       if has_application_bar then function f:SetApplicationBar(bar,options) ranges[#ranges+1]=options.minApplications end end
       function f:CreateTexture()
        local t={}; function t:SetAllPoints() end; function t:ClearAllPoints() end
        function t:SetPoint() end; function t:SetSize() end; function t:Show() end; function t:Hide() end
        function t:SetColorTexture(r,g,b,a) self.color={r,g,b,a}; if f.slot_index then aura_overlay_colors[f.slot_index]=self.color end end
        return t
       end
       function f:AddAuraSlot(name,filter,options) count=count+1; local index=tonumber(string.match(name,"(%d+)$")); options.initializeFrame(object(index)) end
       return f
      end
      function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Aura.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    p=lua.globals().payload
    ranges=lua.globals().ranges
    assert lua.globals().count==11, lua.globals().lab.Format10Aura.snapshot().reason
    assert len(ranges)==2 and ranges[1]==3 and ranges[2]==3
    colors=lua.globals().aura_overlay_colors
    assert abs(colors[1][1]-72/255)<1e-6 and abs(colors[1][2]-182/255)<1e-6
    assert abs(colors[11][1]-188/255)<1e-6 and abs(colors[11][2]-204/255)<1e-6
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


def test_presence_aura_does_not_require_application_bar_but_threshold_does():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; has_application_bar=false
      function issecretvalue() return false end; function InCombatLockdown() return false end; function print() end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      function set_plan(revision,mode,threshold)
       lab.ActiveObservationPlan={revision=revision,current=function() return {entries={{kind="aura",index=1,enabled=true,
        row={spellID=10157,unit="player",filter="HELPFUL",mode=mode,threshold=threshold}}}} end}
      end
      function object()
       local f={}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
       function f:SetUnit() end; function f:SetEnabled() end; function f:SetAuraSlotEnabled() end
       function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end; function f:UpdateAllAuras() end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end
       function f:GetIcon() return nil end; function f:CreateTexture() return object() end
       function f:AddAuraSlot(name,filter,options) options.initializeFrame(object()) end
       if has_application_bar then function f:SetApplicationBar() end end
       return f
      end
      function CreateFrame() return object() end
      set_plan(1,"presence",nil)
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Aura.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==1
    lua.execute('set_plan(2,"threshold",3); lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==0


def test_repeated_plan_revisions_reuse_aura_container_per_slot():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; locked=false; aura_container_creates=0; slot_adds=0
      function issecretvalue() return false end; function InCombatLockdown() return locked end; function print() end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      function set_plan(revision,spellID,enabled,mode,threshold)
       lab.ActiveObservationPlan={revision=revision,current=function()
        return {entries={{kind="aura",index=1,enabled=enabled,row={spellID=spellID,unit="player",filter="HELPFUL",mode=mode,threshold=threshold}}}}
       end}
      end
      function object()
       local f={}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
       function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end
       function f:SetAuraSlotEnabled() end; function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end; function f:SetApplicationBar() end
       function f:GetIcon() return nil end; function f:CreateTexture() return object() end
       function f:AddAuraSlot(name,filter,options) slot_adds=slot_adds+1; options.initializeFrame(object()) end
       return f
      end
      function CreateFrame(kind)
       if kind=="AuraContainer" then aura_container_creates=aura_container_creates+1 end
       return object()
      end
      set_plan(1,10157,true,"presence",nil)
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Aura.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().lab.Format10Aura.snapshot().created==1
    for revision in range(2,202):
        spell_id=10157 if revision%2 else 10220
        enabled=revision%3!=0
        mode="threshold" if revision%2 else "presence"
        threshold=3 if mode=="threshold" else None
        lua.globals().set_plan(revision,spell_id,enabled,mode,threshold)
        lua.globals().lab.Format10Aura.write(lua.globals().payload)
    assert lua.globals().aura_container_creates==1
    assert lua.globals().slot_adds==1
    assert lua.globals().lab.Format10Aura.snapshot().created==1
    assert lua.globals().lab.Format10Aura.snapshot().ready is True
