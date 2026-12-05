from pathlib import Path
import pytest
lupa=pytest.importorskip('lupa.lua51')

def test_arcane_cdm_threshold_bars_use_linked_aura_applications():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
     lab={}; bars={}; hits=0
     function issecretvalue() return false end; function InCombatLockdown() return false end
     C_AddOns={LoadAddOn=function() return true end}; AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
     Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
     C_CooldownViewer={GetCooldownViewerCooldownInfo=function() return {spellID=400574} end}
     BuffIconCooldownViewer={GetChildren=function() return {cooldownID=123,auraDataCached={applications=2}} end}
     function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
      function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
      function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end; function f:SetStatusBarTexture() end
      function f:SetStatusBarColor() end; function f:SetMinMaxValues() end; function f:SetFillStyle() end
      function f:SetValue(v) self.value=v; hits=hits+1 end; function f:SetApplicationBar() end
      function f:GetIcon() return nil end; function f:CreateTexture() return object() end
      function f:AddAuraSlot(n,filter,opts) opts.initializeFrame(object()) end; return f end
     function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Arcane.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
