from pathlib import Path
from lupa.lua51 import LuaRuntime

ROOT=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'

def setup():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('secret={}; function issecretvalue(v) return v==secret end; lab={}; db={}; function UnitClass() return "法师","MAGE" end')
    for name in ('Config/Config.lua','Observation/ObservationValidator.lua','Config/ProfileManager.lua','Observation/ObservationManager.lua','Config/CharacterProfile.lua','Observation/ActiveObservationPlan.lua'):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(ROOT/name).read_text(encoding='utf-8-sig'))
    return lua

def test_identity_and_configuration_are_not_claimed_as_wired():
    lua=setup()
    lua.execute('''
      local p=assert(lab.ActiveObservationPlan.prepare(db,"MAGE"))
      assert(p.class=="MAGE" and #p.entries==11)
      assert(p.entries[1].identity=="aura:10157:player:HELPFUL:presence:0" and p.entries[1].status=="NOT_WIRED")
      assert(lab.ObservationManager.add(db,"MAGE","cdm",{category=2,cooldownID=5,spellID=133,enabled=true,priority=50}))
      local q=assert(lab.ActiveObservationPlan.prepare(db,"MAGE"))
      assert(q.entries[12].identity=="cdm:2:5:133" and q.entries[12].status=="NOT_WIRED")
      assert(#p.entries==11)
    ''')

def test_character_override_unresolved_and_invalid_config_fail_closed():
    lua=setup()
    lua.execute('''
      local profile=lab.Config.defaultProfile("MAGE")
      profile.aura={{spellID=9,mode="unresolved",enabled=true,priority=50},{spellID=10,mode="unresolved",enabled=false,priority=50}}
      assert(lab.CharacterProfile.write("MAGE",profile))
      local p=assert(lab.ActiveObservationPlan.prepare(db,"MAGE"))
      assert(#p.entries==2 and p.entries[1].status=="UNRESOLVED" and p.entries[2].status=="DISABLED")
      assert(lab.ActiveObservationPlan.prepare(db,"PALADIN")==nil)
      TEF_StateLabCharacterDB.profile=secret
      assert(lab.ActiveObservationPlan.prepare(db,"MAGE")==nil)
    ''')

def test_configured_aura_and_cdm_sampling():
    lua=setup()
    lua.execute('''
      local profile=lab.Config.defaultProfile("MAGE")
      profile.aura={{spellID=10157,unit="player",filter="HELPFUL",mode="presence",enabled=true,priority=50}}
      profile.cdm={{category=2,cooldownID=8,spellID=133,enabled=true,priority=50}}
      assert(lab.CharacterProfile.write("MAGE",profile))
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return {spellId=id,isHelpful=true} end}
      local entry,rev,total,value,why=lab.ActiveObservationPlan.next(db)
      assert(entry.row.spellID==10157 and total==2 and value==1 and why==0)
      local child={cooldownID=8,isActive=false,IsVisible=function() return true end}
      BuffIconCooldownViewer={IsVisible=function() return true end,GetChildren=function() return child end}
      C_CooldownViewer={GetCooldownViewerCategorySet=function() return {8} end,GetCooldownViewerCooldownInfo=function() return {spellID=133} end}
      lab.ActiveObservationPlan.next(db); lab.ActiveObservationPlan.next(db)
      entry,rev,total,value,why=lab.ActiveObservationPlan.next(db)
      assert(entry.row.cooldownID==8 and value==2 and why==0)
      child.isActive=secret
      entry,rev,total,value,why=lab.ActiveObservationPlan.next(db)
      assert(value==0 and why==5)
      local old=rev; profile.cdm[1].enabled=false; assert(lab.CharacterProfile.write("MAGE",profile))
      lab.ActiveObservationPlan.invalidate(); entry,rev,total,value,why=lab.ActiveObservationPlan.next(db)
      assert(rev~=old)
    ''')

def test_cdm_secret_boolean_goes_directly_to_native_without_comparison():
    lua=setup()
    lua.execute('''
      local profile=lab.Config.defaultProfile("MAGE"); profile.aura={}
      profile.cdm={{category=2,cooldownID=8,spellID=133,enabled=true,priority=50}}
      assert(lab.CharacterProfile.write("MAGE",profile))
      local child={cooldownID=8,isActive=secret,IsVisible=function() return true end}
      local unrelated={IsVisible=function() return true end}
      BuffIconCooldownViewer={IsVisible=function() return true end,GetChildren=function() return unrelated,child end}
      C_CooldownViewer={GetCooldownViewerCategorySet=function() return {8} end,GetCooldownViewerCooldownInfo=function() return {spellID=133} end}
      local seen
      lab.Native={resetConfigured=function() end,paintConfiguredBoolean=function(v) seen=v; return true end}
      local row,rev,total,value,reason=lab.ActiveObservationPlan.next(db)
      assert(row.row.cooldownID==8 and value==0 and reason==8 and seen==secret)
      lab.Native.paintConfiguredBoolean=function() return false end
      row,rev,total,value,reason=lab.ActiveObservationPlan.next(db)
      assert(value==0 and reason==5)
    ''')

def test_failed_visibility_is_not_inactive_and_failed_aura_field_is_not_harmful():
    lua=setup()
    lua.execute('''
      local p=lab.Config.defaultProfile("MAGE")
      p.aura={{spellID=400573,unit="player",filter="HARMFUL",mode="presence",enabled=true,priority=50}}
      p.cdm={{category=2,cooldownID=8,spellID=133,enabled=true,priority=50}}
      assert(lab.CharacterProfile.write("MAGE",p))
      C_UnitAuras={GetPlayerAuraBySpellID=function(id)
        return setmetatable({spellId=id},{__index=function(_,key) if key=="isHelpful" then error("受限读取失败") end end})
      end}
      local entry,rev,total,value,reason=lab.ActiveObservationPlan.next(db)
      assert(value==0 and reason==6)
      lab.ActiveObservationPlan.next(db); lab.ActiveObservationPlan.next(db)
      local child={cooldownID=8,isActive=false,hideWhenInactive=true,allowHideWhenInactive=true,IsVisible=function() error("读取失败") end}
      BuffIconCooldownViewer={IsVisible=function() return true end,GetChildren=function() return child end}
      C_CooldownViewer={GetCooldownViewerCategorySet=function() return {8} end,GetCooldownViewerCooldownInfo=function() return {spellID=133} end}
      entry,rev,total,value,reason=lab.ActiveObservationPlan.next(db)
      assert(entry.kind=="cdm" and value==0 and reason==5)
    ''')
