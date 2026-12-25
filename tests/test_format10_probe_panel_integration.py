"""观察面板「自动探测类型」按钮的端到端离线冒烟测试。

验证：面板加载真实探测模块后，点击按钮会探测当前 spellID 的公开类型，
把同一 spellID 的所有阈值 filter 统一到配置草稿（仍需暂存/保存），
探测失败时保持配置不变——探测值不写入运行时观察标签。
"""
from pathlib import Path
import pytest
from format10_lua_env import ensure_codec

lupa = pytest.importorskip('lupa.lua51')
ROOT = Path(__file__).resolve().parents[1] / "Tactic Echo Forever"


def _load(lua, name):
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',
                (ROOT / name).read_text(encoding='utf-8'))


def panel_with_probe():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; widgets={}; secret={}
      function issecretvalue(v) return v==secret end
      function print() end
      GameFontHighlight="GameFontHighlight"; GameFontNormal="GameFontNormal"
      UIParent={}
      C_Spell={GetSpellName=function(id) return "法术"..tostring(id) end}
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        if id==400573 then return {spellId=400573,isHelpful=false} end
        return nil
      end}
      C_CooldownViewer={}
      function UnitClass() return "法师","MAGE" end
      function InCombatLockdown() return false end
      local function mk()
        local f={kind="Frame",value="",shown=false,scripts={},checked=false}
        function f:SetSize(w,h) self.width=w; self.height=h end
        function f:SetPoint(a,b,c,x,y) self.point={a,b,c,x,y} end
        function f:ClearAllPoints() end
        function f:SetFrameStrata() end
        function f:SetMovable() end; function f:EnableMouse() end
        function f:RegisterForDrag() end; function f:SetClampedToScreen() end
        function f:SetScript(k,v) self.scripts[k]=v end
        function f:StartMoving() end; function f:StopMovingOrSizing() end
        function f:SetText(v) self.value=tostring(v) end
        function f:GetText() return self.value end
        function f:SetTextColor(...) self.color={...} end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end
        function f:IsShown() return self.shown end
        function f:SetShown(v) self.shown=v and true or false end
        function f:SetEnabled(v) self.enabled=v end
        function f:SetChecked(v) self.checked=v end
        function f:GetChecked() return self.checked end
        function f:SetJustifyH() end; function f:SetJustifyV() end
        function f:SetWordWrap() end; function f:SetHeight(h) self.height=h end
        function f:SetWidth() end
        function f:SetAutoFocus() end; function f:SetMaxLetters() end
        function f:ClearFocus() end; function f:SetTextInsets() end
        function f:SetBackdrop() end; function f:SetBackdropColor() end
        function f:SetBackdropBorderColor() end
        function f:CreateFontString() local s=mk(); s.kind="FontString"; return s end
        return f
      end
      function CreateFrame(kind,name,parent,template)
        local f=mk(); f.kind=kind; f.name=name; widgets[#widgets+1]=f
        f.TitleText=mk(); f.CloseButton=mk(); f.Text=mk()
        return f
      end
      function click(text)
        for _,w in ipairs(widgets) do
          if w.kind=="Button" and w.value==text and w.scripts.OnClick then w.scripts.OnClick(w); return end
        end
        error("button not found: "..text)
      end
      -- 真实校验器/探测模块/配置源；其余依赖以替身提供。
      lab.ActionCatalog={rows={},dirty=false}
      lab.CDMCatalog={discover=function() return {partial=false,rows={}} end,
        resolveSpellID=function() return nil end, resolveIdentity=function() return nil end}
      lab.ObservationNames={spell=function(id) return "法术"..id end}
      lab.Format10Assets={snapshot=function() return nil end}
      lab.SpellbookCatalog={snapshot=function() return nil end}
      lab.Format10PublicState={collect=function() return nil end}
      lab.ActiveObservationPlan={current=function() return nil end,revision=0}
      lab.Format10Aura={snapshot=function() return nil end}
      lab.RuntimeControls={buildInline=function() return mk() end}
      SlashCmdList={}
      -- 预置一份含混杂 filter 的已保存配置（400573: 1=HARMFUL, 2/3=HELPFUL）
      -- read 返回同一份 STORED，便于验证保存后落盘内容。
      STORED={
        version=1, budgets={aura=16,cdm=16,total=32},
        aura={
          {spellID=400573,unit="player",filter="HARMFUL",mode="threshold",threshold=1,enabled=true,priority=50},
          {spellID=400573,unit="player",filter="HELPFUL",mode="threshold",threshold=2,enabled=true,priority=50},
          {spellID=400573,unit="player",filter="HELPFUL",mode="threshold",threshold=3,enabled=true,priority=50},
        }, cdm={}}
      lab.CharacterProfile={
        read=function() return STORED end,
        write=function(_,profile) STORED=profile; SAVED=true; return true end}
      SAVED=false
    ''')
    # CharacterProfile 用上文替身（直接返回预置混杂配置），加载真实 Config/校验器/探测模块
    for name in ("Config.lua", "ObservationValidator.lua", "AuraTypeDetect.lua"):
        _load(lua, name)
    _load(lua, "ObservationPanel.lua")
    return lua


def test_probe_button_unifies_mixed_filters_into_draft():
    lua = panel_with_probe()
    lua.execute('''
      assert(lab.ObservationPanel.open("aura"))
      -- 通过导出入口传 spellID（按钮路径从输入框读取，测试直接传值）
      local before=lab.CharacterProfile.read(TEF10DB,"MAGE")
      assert(before.aura[2].filter=="HELPFUL", "预置应为混杂 filter")
      local count,filter=lab.ObservationPanel.probeAndUnify(400573)
      assert(filter=="HARMFUL", "isHelpful=false 应探测为减益")
      assert(count==2, "应统一 2 条混杂 filter，实际 "..tostring(count))
      assert(SAVED==false, "探测回填不应触发自动保存")
      -- 400573 在 C_UnitAuras 里 isHelpful=false → HARMFUL；探测只写草稿，不改已保存源
      local after=lab.CharacterProfile.read(TEF10DB,"MAGE")
      assert(after.aura[2].filter=="HELPFUL", "未保存前磁盘配置不应改变")
      for i=1,#after.aura do
        assert(after.aura[i].source==nil and after.aura[i].quality==nil, "探测不得写运行时标签")
      end
    ''')


def test_probe_unknown_keeps_draft_unchanged():
    lua = panel_with_probe()
    lua.execute('''
      lab.ObservationPanel.open("aura")
      -- 400625 在 C_UnitAuras 里无公开观察 → 探测 UNKNOWN → 不改动、不保存
      local count,filter=lab.ObservationPanel.probeAndUnify(400625)
      assert(filter==nil and count==nil, "探测失败不应返回类型或统一数")
      assert(SAVED==false)
      local p=lab.CharacterProfile.read(TEF10DB,"MAGE")
      assert(p.aura[2].filter=="HELPFUL")
    ''')
