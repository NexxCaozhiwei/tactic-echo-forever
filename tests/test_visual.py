from pathlib import Path
from lupa.lua51 import LuaRuntime

VISUAL = Path(__file__).resolve().parents[1] / "archive/tef-next-mvp-history/TEF_State_Lab" / "Visual.lua"


def test_native_sinks_and_secret_aura_not_interpreted():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret = {}; frames = {}; labels = {}; consumed = 0
      function issecretvalue(v) return v == secret end
      UIParent = {}; SlashCmdList = {}
      function UnitHealth() return secret end; function UnitHealthMax() return 100 end
      function UnitPower() return secret end; function UnitPowerMax() return 100 end
      C_UnitAuras={GetPlayerAuraBySpellID=function() return {spellId=400625,applications=secret} end}
      function CreateFrame()
        local f = {scripts={}}
        function f:SetSize() end; function f:SetPoint() end; function f:SetFrameStrata() end
        function f:SetMovable() end; function f:SetClampedToScreen() end; function f:EnableMouse() end
        function f:RegisterForDrag() end; function f:SetScript(k,v) self.scripts[k]=v end
        function f:RegisterEvent() end; function f:Show() end; function f:Hide() end
        function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end
        function f:SetMinMaxValues() end
        function f:SetValue(v) if rawequal(v,secret) then consumed=consumed+1 end end
        function f:CreateTexture() return {SetSize=function() end,SetPoint=function() end,
          SetAllPoints=function() end,SetColorTexture=function() end} end
        function f:CreateFontString()
          local x={SetPoint=function() end,SetText=function(self,v) self.text=v end}
          table.insert(labels,x); return x
        end
        table.insert(frames,f); return f
      end
    ''')
    lua.execute('assert(loadstring(...))("TEF_State_Lab", {})', VISUAL.read_text(encoding="utf-8"))
    lua.execute('frames[4].scripts.OnEvent(frames[4],"PLAYER_ENTERING_WORLD"); SlashCmdList.TEFVISUAL("on"); SlashCmdList.TEFVISUAL("aura")')
    assert lua.globals().consumed >= 2
    assert "未知" in lua.globals().labels[4].text
