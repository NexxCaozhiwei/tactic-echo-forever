from pathlib import Path
import sys
from lupa.lua51 import LuaRuntime
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from visual_colors import PALETTE
ROOT = Path(__file__).resolve().parents[1] / "archive/tef-next-mvp-history/TEF_State_Lab"
IDS = (10157,10220,22783,460939,10937,14818,400670,400589,12536,400573,400625)

def runtime(setup=""):
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute("""
      UIParent={GetEffectiveScale=function() return 0.71 end}; SlashCmdList={}; frames={}; slots={}; swatches={}; combat=false
      PixelUtil={GetPixelToUIUnitFactor=function() return 768/2160 end}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      C_UnitAuras={GetPlayerAuraBySpellID=function() error('MUST_NOT_READ_PUBLIC_AURA') end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      C_AddOns={LoadAddOn=function() return true end}
      function InCombatLockdown() return combat end
      function issecretvalue() return false end
      local methods={}
      function methods:SetSize(w,h) self.size={w,h} end
      function methods:SetStatusBarTexture(v) self.statusTexture=v end
      function methods:SetStatusBarColor(r,g,b) self.statusColor={r,g,b} end
      function methods:SetMinMaxValues(a,b) self.range={a,b} end
      function methods:SetValue(value) self.value=value end
      function methods:SetFillStyle(v) self.fillStyle=v end
      function methods:SetScale(v) self.scale=v end
      function methods:SetAlpha(v) self.alpha=v end
      function methods:SetPoint(...) self.point={...} end
      function methods:ClearAllPoints() end
      function methods:SetFrameStrata() end; function methods:SetMovable() end
      function methods:SetClampedToScreen() end; function methods:EnableMouse() end
      function methods:RegisterForDrag() end; function methods:RegisterEvent() end
      function methods:SetScript(k,v) self.scripts[k]=v end
      function methods:Show() self.shown=true end; function methods:Hide() self.shown=false end
      function methods:SetAllPoints(parent) self.allPoints=parent end
      function methods:SetUnit(unit) assert(unit=='player') end
      function methods:UpdateAllAuras() end
      function methods:CreateTexture(_,layer)
        local t={layer=layer,SetSize=function() end,SetPoint=function() end,ClearAllPoints=function() end,
          SetAllPoints=function(self,parent) self.parent=parent end,
          SetColorTexture=function(self,r,g,b) self.color={r,g,b}; table.insert(swatches,self) end}
        self.texture=t; return t
      end
      function methods:AddAuraSlot(key,filter,opt)
        assert(not self.opt and not self.enabled)
        assert(not opt.templateNames)
        local id
        for spellID in pairs(opt.candidateFilters.includeSpellIDs) do assert(not id); id=spellID end
        self.opt=opt; self.id=id; self.filter=filter; table.insert(slots,self)
        -- 没有光环时不返回按钮，随后由客户端延迟创建。
      end
      function methods:SetEnabled(value)
        self.enabled=value; if value then assert(self.opt) end
      end
      function methods:Activate()
        if not self.button then
          local item=setmetatable({scripts={},shown=true},{__index=methods})
          item.icon={Hide=function(self) self.hidden=true end}
          function item:GetIcon() return self.icon end
          local id=self.id
          function item:SetApplicationBar(bar,range) assert(id==400625 or id==400573); self.bar=bar; self.range=range end
          self.opt.initializeFrame(item); self.button=item
        end
        self.button:Show()
      end
      function CreateFrame(kind,_,parent)
        if failAt and kind=='AuraContainer' and #slots==failAt-1 then error('INJECTED') end
        local f=setmetatable({kind=kind,parent=parent,scripts={},shown=true},{__index=methods})
        table.insert(frames,f); return f
      end
    """)
    lua.execute('lab={SignalFrame=UIParent}; assert(loadstring(...))("TEF_State_Lab", lab)',(ROOT/"PixelGeometry.lua").read_text(encoding="utf-8"))
    lua.execute('assert(loadstring(...))("TEF_State_Lab", lab)',(ROOT/"Config"/"Config.lua").read_text(encoding="utf-8"))
    lua.execute('assert(loadstring(...))("TEF_State_Lab", lab)',(ROOT/"ColorSignal.lua").read_text(encoding="utf-8"))
    lua.execute(setup)
    lua.execute('frames[2].scripts.OnEvent(frames[2],"PLAYER_ENTERING_WORLD")')
    return lua

def rgb(table):
    return tuple(round(table[i]*255) for i in range(1,4))


def test_cdm_info_secret_or_detector_error_fails_closed_without_throwing():
    lua=runtime('''
      secret={}
      BuffIconCooldownViewer={GetChildren=function() return {cooldownID=55} end}
      C_CooldownViewer={GetCooldownViewerCooldownInfo=function() return secret end}
      function issecretvalue(v) if v==secret then return true end return false end
    ''')
    lua.execute('''
      assert(pcall(lab.Native.updateCDMProbe))
      function issecretvalue(v) if v==secret then error("detector failure") end return false end
      assert(pcall(lab.Native.updateCDMProbe))
    ''')

def test_auto_initialization_uses_exact_ids_and_presence_buttons():
    lua=runtime();g=lua.globals()
    assert tuple(g.slots[i].id for i in range(1,12))==IDS
    assert tuple(g.slots[i].filter for i in range(1,12)) == tuple("HARMFUL" if id == 400573 else "HELPFUL" for id in IDS)
    assert all(g.slots[i].enabled for i in range(1,12))
    assert all(rgb(g.swatches[i].color)==PALETTE["unknown"] for i in range(11,15))
    assert g.lab.Native.status==1
    assert lua.eval("frames[1].parent==lab.SignalFrame")
    lua.execute('for i=1,11 do slots[i]:Activate() end')
    for i in range(1,11):
        item=g.slots[i].button
        assert item.icon.hidden and item.texture.layer=="OVERLAY"
        assert rgb(item.texture.color)==PALETTE["green"]
        assert abs(item.point[4]-(i-1)*3*(768/2160)/0.71)<1e-9
        assert abs(item.point[5]+4*3*(768/2160)/0.71)<1e-9
    assert g.frames[1].shown

def test_hot_streak_uses_verified_native_three_stack_threshold():
    lua=runtime();lua.execute('slots[11]:Activate()')
    button=lua.globals().slots[11].button
    assert button.range.minApplications==3 and button.range.maxApplications==3
    assert button.bar.fillStyle==1
    assert rgb(button.bar.statusColor)==PALETTE["threshold"]
    assert rgb(button.texture.color)==PALETTE["unmatched"]

def test_arcane_probe_filters_and_thresholds_are_independent():
    lua=runtime(); g=lua.globals()
    for i in range(12,22):
        slot=g.slots[i]
        assert slot.id==400573
        assert slot.filter==("HELPFUL" if i<=16 else "HARMFUL")
        slot.Activate(slot)
        threshold=(i-12)%5
        if threshold:
            assert slot.button.range.minApplications==threshold
            assert slot.button.range.maxApplications==threshold
        else:
            assert rgb(slot.button.texture.color)==PALETTE["green"]

def test_initialized_controls_stay_available_in_combat_without_public_aura():
    lua=runtime()
    lua.execute("""
      combat=true
      slots[1]:Activate(); slots[3]:Activate(); slots[11]:Activate()
      assert(lab.Native.status==1)
      assert(frames[1].shown and #slots==21)
      assert(slots[1].button.shown and slots[3].button.shown)
      slots[3].button:Hide()
      assert(not slots[3].button.shown and slots[1].button.shown)
    """)

def test_waits_for_combat_end_when_loaded_during_combat():
    lua=runtime("combat=true")
    lua.execute("""
      assert(#slots==0 and lab.Native.status==0)
      combat=false
      frames[2].scripts.OnEvent(frames[2],"PLAYER_REGEN_ENABLED")
      assert(#slots==21 and frames[1].shown)
    """)

def test_world_switch_resets_readiness_then_restores_same_matrix():
    lua=runtime()
    lua.execute("""
      frames[2].scripts.OnEvent(frames[2],"PLAYER_LEAVING_WORLD")
      assert(lab.Native.status==0 and not frames[1].shown)
      frames[2].scripts.OnEvent(frames[2],"PLAYER_ENTERING_WORLD")
      assert(lab.Native.status==1 and frames[1].shown and #slots==21)
    """)

def test_partial_failure_hides_markers_and_disables_created_containers():
    lua=runtime("failAt=4")
    lua.execute("""
      assert(lab.Native.status==3 and #slots==3)
      for _,slot in ipairs(slots) do assert(not slot.enabled and not slot.shown) end
    """)

def test_unknown_combat_waits_without_guessing():
    lua=runtime("function issecretvalue() return true end")
    lua.execute("""
      assert(#slots==0 and lab.Native.status==0)
      function issecretvalue() return false end
      frames[2].scripts.OnEvent(frames[2],"PLAYER_REGEN_ENABLED")
      assert(#slots==21 and frames[1].shown)
    """)

def test_missing_loader_hides_entire_signal():
    lua=runtime("C_AddOns=nil")
    lua.execute('assert(#slots==0 and lab.Native.status==3)')

def test_configured_boolean_uses_native_curve_and_resets_on_error():
    lua=runtime('''
      secret={}; recorded=nil
      function CreateColor(r,g,b,a) return {r=r,g=g,b=b,a=a} end
      C_CurveUtil={EvaluateColorFromBoolean=function(value,yes,no)
        recorded=value
        return {GetRGBA=function() return yes.r,yes.g,yes.b,yes.a end}
      end}
    ''')
    lua.execute('''
      assert(lab.Native.paintConfiguredBoolean(secret))
      assert(recorded==secret)
      C_CurveUtil.EvaluateColorFromBoolean=function() error("unavailable") end
      assert(not lab.Native.paintConfiguredBoolean(secret))
    ''')

def test_configured_aura_container_reuses_exact_identity_and_defers_new_in_combat():
    lua=runtime()
    lua.execute('''
      local a={spellID=777,unit="player",filter="HELPFUL",mode="presence"}
      assert(lab.Native.selectConfiguredAura(a)); local count=#slots
      assert(slots[count].id==777 and slots[count].filter=="HELPFUL")
      assert(lab.Native.selectConfiguredAura(a) and #slots==count)
      assert(lab.Native.resetConfiguredAura())
      combat=true
      assert(not lab.Native.selectConfiguredAura({spellID=778,unit="player",filter="HELPFUL",mode="presence"}))
      assert(#slots==count)
      assert(lab.Native.selectConfiguredAura(a) and #slots==count)
      assert(not lab.Native.selectConfiguredAura({spellID=777,unit="target",filter="HELPFUL",mode="presence"}))
    ''')

def test_configured_aura_hide_failure_never_reassigns_visual_identity():
    lua=runtime()
    lua.execute('''
      local a={spellID=777,unit="player",filter="HELPFUL",mode="presence"}
      assert(lab.Native.selectConfiguredAura(a))
      local gate=slots[#slots].parent
      gate.SetAlpha=function() error("受保护") end
      assert(not lab.Native.selectConfiguredAura({spellID=778,unit="player",filter="HELPFUL",mode="presence"}))
      assert(not lab.Native.selectConfiguredAura({spellID=778,unit="player",filter="HELPFUL",mode="presence"}))
    ''')

def test_unresolved_user_id_observes_player_both_filters_without_guessing_type():
    lua=runtime()
    lua.execute('''
      local before=#slots
      assert(lab.Native.selectConfiguredAura({spellID=888,mode="unresolved"}))
      assert(#slots==before+2)
      assert(slots[before+1].id==888 and slots[before+1].filter=="HELPFUL")
      assert(slots[before+2].id==888 and slots[before+2].filter=="HARMFUL")
      assert(lab.Native.selectConfiguredAura({spellID=888,mode="unresolved"}) and #slots==before+2)
    ''')

def test_configured_aura_world_transition_requires_successful_refresh():
    lua=runtime()
    lua.execute('''
      local row={spellID=777,unit="player",filter="HELPFUL",mode="presence"}
      assert(lab.Native.selectConfiguredAura(row))
      local c=slots[#slots]; local old=c.UpdateAllAuras
      c.UpdateAllAuras=function() error("世界刷新失败") end
      frames[2].scripts.OnEvent(frames[2],"PLAYER_LEAVING_WORLD")
      frames[2].scripts.OnEvent(frames[2],"PLAYER_ENTERING_WORLD")
      assert(not lab.Native.selectConfiguredAura(row))
      c.UpdateAllAuras=old
      frames[2].scripts.OnEvent(frames[2],"PLAYER_REGEN_ENABLED")
      assert(lab.Native.selectConfiguredAura(row))
    ''')

def test_configured_aura_threshold_is_applied_to_native_bar():
    lua=runtime()
    lua.execute('''
      local row={spellID=400625,unit="player",filter="HELPFUL",mode="threshold",threshold=3}
      assert(lab.Native.selectConfiguredAura(row))
      local c=slots[#slots]; c:Activate()
      assert(c.button.range.minApplications==3 and c.button.range.maxApplications==3)
    ''')

def test_failed_dynamic_aura_creation_is_not_retried_every_frame():
    lua=runtime()
    lua.execute('''
      local row={spellID=777,unit="player",filter="HELPFUL",mode="presence"}
      failAt=#slots+1
      assert(not lab.Native.selectConfiguredAura(row))
      local count=#frames
      for i=1,8 do assert(not lab.Native.selectConfiguredAura(row)) end
      assert(#frames==count)
      failAt=nil
      frames[2].scripts.OnEvent(frames[2],"PLAYER_REGEN_ENABLED")
      assert(lab.Native.selectConfiguredAura(row))
    ''')
