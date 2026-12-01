from pathlib import Path
from xml.etree import ElementTree
from lupa.lua51 import LuaRuntime
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from visual_colors import PALETTE

ROOT = Path(__file__).resolve().parents[1] / "TEF_State_Lab"


def test_native_container_receives_exact_ids_and_fixed_colors():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      UIParent={}; SlashCmdList={}; frames={}; slots={}; swatches={}; highlights={}; combat=false
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      C_AddOns={LoadAddOn=function() return true end}
      function InCombatLockdown() return combat end
      function issecretvalue() return false end
      function CreateFrame(kind)
        local f={scripts={},shown=true}
        function f:SetSize() end; function f:SetPoint() end; function f:ClearAllPoints() end
        function f:SetFrameStrata() end; function f:SetMovable() end; function f:SetClampedToScreen() end
        function f:EnableMouse() end; function f:RegisterForDrag() end
        function f:SetScript(k,v) self.scripts[k]=v end; function f:RegisterEvent() end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end
        function f:SetAllPoints() end; function f:SetUnit() end; function f:SetEnabled() end
        function f:UpdateAllAuras() end
        function f:CreateTexture()
          local t={SetSize=function() end,SetPoint=function() end,
            SetColorTexture=function(_,r,g,b) table.insert(swatches,{r,g,b}) end}
          return t
        end
        function f:AddAuraSlot(key,filter,opt)
          local id
          for spellID in pairs(opt.candidateFilters.includeSpellIDs) do id=spellID end
          local item={colorBar={colorTexture={SetColorTexture=function(_,r,g,b) table.insert(highlights,{r,g,b}) end}},
            EnableMouse=function() end,SetSize=function() end,ClearAllPoints=function() end,SetPoint=function() end,
            SetApplicationBar=function(_,bar,range) assert(range.minApplications==0 and range.maxApplications==1) end}
          opt.initializeFrame(item); table.insert(slots,id); return item
        end
        table.insert(frames,f); return f
      end
    ''')
    lua.execute('assert(loadstring(...))("TEF_State_Lab", {})', (ROOT / "ColorSignal.lua").read_text(encoding="utf-8"))
    lua.execute('frames[2].scripts.OnEvent(frames[2],"PLAYER_ENTERING_WORLD"); SlashCmdList.TEFCOLORS("on")')
    assert tuple(lua.globals().slots[i] for i in range(1, 11)) == (10157, 10220, 22783, 460939, 10937, 14818, 400670, 400589, 12536, 400573)
    color = lambda table: tuple(round(table[i]*255) for i in range(1, 4))
    assert color(lua.globals().swatches[1]) == PALETTE["header"]
    assert color(lua.globals().swatches[2]) == PALETTE["background"]
    assert color(lua.globals().swatches[12]) == PALETTE["footer"]
    assert all(color(lua.globals().highlights[i]) == PALETTE["green"] for i in range(1, 11))
    assert lua.globals().frames[1].shown
    lua.execute('SlashCmdList.TEFCOLORS("off")')
    assert not lua.globals().frames[1].shown


def test_color_template_xml_is_well_formed():
    ElementTree.parse(ROOT / "ColorSignal.xml")
