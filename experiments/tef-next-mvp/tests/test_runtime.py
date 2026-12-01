from pathlib import Path
import sys
from lupa.lua51 import LuaRuntime
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from protocol import decode, describe
from main import Freshness, overlaps
from state_store import StateStore
from aura_catalog import AURAS

CORE = Path(__file__).resolve().parents[1] / "TEF_State_Lab" / "Core.lua"
AURA = CORE.with_name("Aura.lua")


def runtime():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
        secret = {}; colors = {}; frames = {}
        function issecretvalue(v) return v == secret end
        parentScale=1; pixelFactor=1
        PixelUtil={GetPixelToUIUnitFactor=function() return pixelFactor end}
        UIParent = {GetTop=function() return 1000 end, GetEffectiveScale=function() return parentScale end}
        SlashCmdList = {}
        function CreateFrame()
          local f = {scripts={},shown=false}
          function f:SetFrameStrata() end; function f:SetMovable() end; function f:SetClampedToScreen() end
          function f:EnableMouse() end; function f:RegisterForDrag() end
          function f:SetSize(w,h) self.size={w,h} end
          function f:SetPoint(...) self.point={...} end
          function f:ClearAllPoints() end; function f:SetScale(v) self.scale=v end
          function f:RegisterEvent() end; function f:SetScript(k,v) self.scripts[k]=v end
          function f:Show() self.shown=true end; function f:Hide() self.shown=false end
          function f:IsShown() return self.shown end
          function f:CreateTexture()
            local n = #colors+1; colors[n] = 0
            return {SetPoint=function() end, SetSize=function() end, ClearAllPoints=function() end,
              SetColorTexture=function(_,r,g,b) colors[n]=math.floor(r*255+0.5) end}
          end
          table.insert(frames,f); return f
        end
        function UnitClass() return '法师', 'MAGE' end
        function UnitLevel() return 24 end
        function UnitAffectingCombat() return false end
        function UnitExists() return true end
        function UnitCanAttack() return true end
        function UnitIsDeadOrGhost() return false end
        function UnitCastingInfo() return nil end
        function UnitChannelInfo() return nil end
        function UnitHealth() return 50 end; function UnitHealthMax() return 100 end
        function UnitPower() return 30 end; function UnitPowerMax() return 100 end
        function GetUnitSpeed() return 0 end
        function IsPlayerSpell(id) return id == 133 end
    ''')
    lua.execute('lab = {}; assert(loadstring(...))("TEF_State_Lab", lab)', AURA.read_text(encoding="utf-8"))
    lua.execute('assert(loadstring(...))("TEF_State_Lab", lab)', CORE.with_name("PixelGeometry.lua").read_text(encoding="utf-8"))
    lua.execute('assert(loadstring(...))("TEF_State_Lab", lab)', CORE.read_text(encoding="utf-8"))
    lua.execute('frames[1].scripts.OnEvent(frames[1], "ADDON_LOADED", "TEF_State_Lab"); frames[1].scripts.OnEvent(frames[1], "PLAYER_ENTERING_WORLD"); SlashCmdList.TEFSTATELAB("live"); SlashCmdList.TEFSTATELAB("show")')
    return lua


def snapshot(lua):
    im = Image.new("RGB", (32, 16))
    for i in range(128):
        value = lua.globals().colors[i+1]
        im.putpixel((i % 32, i // 32), (value, 255-value, value % 16 * 17))
    return decode(im, 1)


def test_matrix_uses_physical_pixels_with_ui_scale():
    lua = runtime()
    lua.execute('parentScale=0.71; pixelFactor=768/2160; SlashCmdList.TEFSTATELAB("scale 3")')
    f = lua.globals().frames[1]
    factor = 768/2160
    assert abs(f.size[1] * 0.71 / factor - 96) < 1e-9
    assert abs(f.point[4] * 0.71 / factor - 16) < 1e-9
    assert abs(f.point[5] * 0.71 / factor + 128) < 1e-9
    lua.execute('SlashCmdList.TEFSTATELAB("scale 1")')
    assert abs(f.size[1] * 0.71 / factor - 96) < 1e-9
    assert abs(f.point[4] * 0.71 / factor - 16) < 1e-9


def test_unknown_ui_scale_hides_unverifiable_matrix():
    lua = runtime()
    lua.execute('UIParent.GetEffectiveScale=function() return secret end; SlashCmdList.TEFSTATELAB("show")')
    assert not lua.globals().frames[1].shown


def test_lua_to_python_public_secret_and_lifecycle():
    lua = runtime()
    obs = snapshot(lua)
    assert "法师／24" in describe(obs) and "生命：50%" in describe(obs)
    assert obs.values[4] == 0 and obs.values[8] == 0
    lua.execute('UnitHealth=function() return secret end; SlashCmdList.TEFSTATELAB("spell 1 133"); frames[1].scripts.OnUpdate(frames[1], 1)')
    obs = snapshot(lua)
    assert obs.values[9] == 255 and obs.spells[0] == 133 and obs.values[14] == 1
    lua.execute('frames[1].scripts.OnEvent(frames[1], "PLAYER_LEAVING_WORLD")')
    assert not lua.globals().frames[1].shown
    lua.execute('frames[1].scripts.OnEvent(frames[1], "PLAYER_ENTERING_WORLD")')
    assert snapshot(lua).session != obs.session


def test_freshness_requires_change_and_times_out():
    lua = runtime(); obs = snapshot(lua); f = Freshness()
    assert f.update(obs, 10) == "等待新心跳"
    assert f.update(obs, 12) == "STALE"
    lua.execute('frames[1].scripts.OnUpdate(frames[1], 1)')
    assert f.update(snapshot(lua), 12.1) == "有效"


def test_overlap():
    assert overlaps((0, 0, 10, 10), (9, 9, 20, 20))
    assert not overlaps((0, 0, 10, 10), (10, 0, 20, 10))


def test_resource_reason_classes_and_skill_observations():
    lua = runtime()
    lua.execute('''
       UnitHealth=function() return secret end
       UnitHealthMax=function() return 100 end
       UnitPower=function() error('failure') end
       UnitPowerMax=nil
       C_Spell={GetSpellInfo=function(id) return {spellID=id} end, IsSpellUsable=function(id) return false end,
                GetSpellCooldown=function(id) return {startTime=0,duration=0} end}
       SlashCmdList.TEFSTATELAB('spell 1 133')
       frames[1].scripts.OnEvent(frames[1], 'UNIT_SPELLCAST_START', 'player', 'guid', 133)
       frames[1].scripts.OnUpdate(frames[1], 1)
    ''')
    obs = snapshot(lua)
    assert obs.resource_reasons == (3, 0, 2, 1)
    assert obs.values[9:11] == (255, 255)
    assert obs.skill_details[0] == (0, 1, 0, 0, 4, 0, 1, 0)
    lua.execute('C_Spell.GetSpellCooldown=function() return {startTime=secret,duration=0} end; frames[1].scripts.OnUpdate(frames[1],1)')
    assert snapshot(lua).skill_details[0][1:4:2] == (255, 3)


def test_store_clears_observation_on_failure_and_timeout():
    lua = runtime(); first = snapshot(lua); store = StateStore()
    assert store.accept(first, 1.0) == "WAITING" and store.observation is None
    lua.execute('frames[1].scripts.OnUpdate(frames[1],1)')
    second = snapshot(lua)
    assert store.accept(second, 1.2) == "VALID" and store.fields["生命"].value == 50
    assert store.modules["资源"]["PUBLIC"] == 2
    assert store.accept(second, 3.0) == "STALE" and store.fields == {} and store.observation is None
    lua.execute('UnitHealth=function() return secret end; frames[1].scripts.OnUpdate(frames[1],1)')
    assert store.accept(snapshot(lua), 3.2) == "VALID"
    assert store.fields["生命"].quality == "UNKNOWN" and store.fields["生命"].value is None
    store.invalidate("INVALID", "颜色错误")
    assert store.observation is None and store.fields == {}


def test_no_data_is_not_false_and_invalid_resource_not_zero():
    lua = runtime()
    lua.execute('''
        IsPlayerSpell=function() return nil end
        UnitHealth=function() return 200 end
        UnitHealthMax=function() return 100 end
        SlashCmdList.TEFSTATELAB('spell 1 133')
        frames[1].scripts.OnUpdate(frames[1], 1)
    ''')
    obs = snapshot(lua)
    assert obs.values[14] == 255 and obs.skill_details[0][5] == 5
    assert obs.values[9] == 255 and obs.resource_reasons[:2] == (0, 7)


def test_exact_aura_secret_no_data_and_invalidation():
    lua = runtime()
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        if id==10157 then return {spellId=id} end
        if id==10220 then return secret end
        if id==22783 then return {spellId=123} end
        return nil
      end}
      lab.Auras.reset(); lab.Auras.cursor=1
      frames[1].scripts.OnUpdate(frames[1],1)
    ''')
    obs = snapshot(lua)
    assert obs.auras[0] == (1,0) and obs.auras[1] == (255,3)
    lua.execute('frames[1].scripts.OnUpdate(frames[1],1)')
    obs = snapshot(lua)
    assert obs.auras[2] == (255,7) and obs.auras[3] == (255,5)
    lua.execute('frames[1].scripts.OnEvent(frames[1],"UNIT_AURA","player"); frames[1].scripts.OnUpdate(frames[1],1)')
    assert snapshot(lua).auras[0] == (255,8)


def test_all_ten_aura_slots_keep_exact_id_order():
    lua = runtime()
    assert tuple(lua.globals().lab.Auras.ids[i] for i in range(1, 11)) == tuple(id_ for id_, _ in AURAS)
    assert AURAS[7][0] == 400589
    lua.execute('''
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return {spellId=id} end}
      lab.Auras.reset(); lab.Auras.cursor=1
      for i=1,5 do frames[1].scripts.OnUpdate(frames[1],1) end
    ''')
    obs = snapshot(lua)
    assert obs.auras == ((1, 0),) * 10
