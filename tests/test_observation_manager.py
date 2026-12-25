from pathlib import Path
from lupa.lua51 import LuaRuntime

ROOT=Path(__file__).resolve().parents[1]/"archive/tef-next-mvp-history/TEF_State_Lab"

def setup():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('secret={}; function issecretvalue(v) return v==secret end; lab={}; db={}; messages={}; function print(...) table.insert(messages,{...}) end')
    for name in ("Config/Config.lua","Observation/ObservationValidator.lua","Config/ProfileManager.lua","Observation/ObservationManager.lua","Config/CharacterProfile.lua","Observation/Names.lua","Observation/CDMCatalog.lua","Observation/AssetCatalog.lua","Observation/ObservationCommands.lua"):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(ROOT/name).read_text(encoding="utf-8"))
    return lua

def test_frozen_slots_copied_and_profiles_isolated():
    lua=setup()
    lua.execute('''
      local slots=lab.Config.frozenSlots(); assert(#slots==11 and slots[10].id==400573 and slots[10].filter=="HARMFUL")
      slots[1].id=1; slots[11].threshold=99
      local again=lab.Config.frozenSlots(); assert(again[1].id==10157 and again[11].threshold==3)
      local mage=assert(lab.ObservationManager.read(db,"MAGE")); assert(#mage.aura==11 and #mage.cdm==0)
      mage.aura[1].spellID=1; assert(lab.ObservationManager.read(db,"MAGE").aura[1].spellID==10157)
      local paladin=assert(lab.ObservationManager.read(db,"PALADIN")); assert(#paladin.aura==0 and #paladin.cdm==0)
      assert(lab.ObservationManager.add(db,"PALADIN","aura",{spellID=20154,unit="player",filter="HELPFUL",mode="presence",enabled=true,priority=20}))
      assert(lab.ObservationManager.add(db,"MAGE","cdm",{category=2,cooldownID=123,spellID=400574,enabled=true,priority=50}))
      assert(#lab.ObservationManager.read(db,"PALADIN").aura==1)
      assert(#lab.ObservationManager.read(db,"PALADIN").cdm==0 and #lab.ObservationManager.read(db,"MAGE").cdm==1)
      assert(lab.Config.frozenSlots()[1].id==10157)
    ''')

def test_budget_duplicate_secret_and_import_are_atomic():
    lua=setup()
    lua.execute('''
      local m=lab.ObservationManager
      assert(m.budgets(db,"ROGUE",1,1,1))
      local aura={spellID=1784,unit="player",filter="HELPFUL",mode="presence",enabled=true,priority=50}
      assert(m.add(db,"ROGUE","aura",aura))
      local ok=m.add(db,"ROGUE","aura",aura); assert(not ok)
      ok=m.add(db,"ROGUE","cdm",{category=0,cooldownID=4,enabled=true,priority=50}); assert(not ok)
      assert(#m.read(db,"ROGUE").aura==1 and #m.read(db,"ROGUE").cdm==0)
      assert(m.setEnabled(db,"ROGUE","aura",1,false))
      assert(m.add(db,"ROGUE","cdm",{category=0,cooldownID=4,enabled=true,priority=50}))
      ok=m.setEnabled(db,"ROGUE","aura",1,true); assert(not ok and not m.read(db,"ROGUE").aura[1].enabled)
      local p=m.export(db,"ROGUE"); p.cdm[1].cooldownID=secret
      ok=m.import(db,"ROGUE",p); assert(not ok and m.read(db,"ROGUE").cdm[1].cooldownID==4)
      assert(m.priority(db,"ROGUE","cdm",1,10)); assert(m.read(db,"ROGUE").cdm[1].priority==10)
      assert(m.remove(db,"ROGUE","cdm",1)); assert(#m.read(db,"ROGUE").cdm==0)
      ok=m.add(db,"ROGUE","cdm",{category=0,cooldownID=4,enabled=true,priority=50,extra=true}); assert(not ok)
    ''')

def test_chat_commands_save_drafts_and_reject_invalid_values():
    lua=setup()
    lua.execute('''
      local m=lab.ObservationManager
      m.command("add aura PALADIN 20154 HELPFUL",db)
      m.command("add cdm PALADIN 2 8001 20154",db)
      local p=assert(m.read(db,"PALADIN")); assert(#p.aura==1 and #p.cdm==1)
      m.command("off PALADIN aura 1",db); assert(not m.read(db,"PALADIN").aura[1].enabled)
      m.command("add aura PALADIN 4 HELPFUL bad",db); assert(#m.read(db,"PALADIN").aura==1)
      m.command("list PALADIN",db); assert(#messages>0)
    ''')

def test_invalid_saved_data_is_not_replaced_or_guessed():
    lua=setup()
    lua.execute('''
      db.observationProfiles={MAGE=secret}
      local p=lab.ObservationManager.read(db,"MAGE"); assert(p==nil)
      assert(db.observationProfiles.MAGE==secret)
      function issecretvalue() error("detector failure") end
      p=lab.ObservationManager.read(db,"MAGE"); assert(p==nil)
    ''')


def test_names_use_public_spell_and_exact_cdm_mapping():
    lua=setup()
    lua.execute('''
      C_Spell={GetSpellInfo=function(id) return {name=id==10157 and "奥术智慧" or "冰锥术",spellID=id} end}
      C_CooldownViewer={GetCooldownViewerCooldownInfo=function(id)
        if id==55 then return {spellID=10161} end
        return {spellID=secret}
      end}
      assert(lab.ObservationNames.observation("aura",{spellID=10157})=="奥术智慧")
      assert(lab.ObservationNames.observation("cdm",{cooldownID=55})=="冰锥术")
      assert(lab.ObservationNames.observation("cdm",{cooldownID=56})==nil)
      C_Spell.GetSpellInfo=function() return {name=secret} end
      assert(lab.ObservationNames.observation("aura",{spellID=10157})==nil)
      function issecretvalue() error("unavailable") end
      assert(lab.ObservationNames.observation("aura",{spellID=10157})==nil)
    ''')


def test_cdm_catalog_preserves_exact_identity_and_partial_quality():
    lua=setup()
    lua.execute('''
      C_CooldownViewer={
       GetCooldownViewerCategorySet=function(cat,allowUnlearned) assert(allowUnlearned==true); if cat==0 then return {1,2} elseif cat==1 then return {3} elseif cat==2 then error("unavailable") else return {4} end end,
       GetCooldownViewerCooldownInfo=function(id)
        if id==4 then return {spellID=secret} end
        return {spellID=133}
       end}
      C_Spell={GetSpellInfo=function(id) return {spellID=id,name="火球术"} end}
      local result=lab.CDMCatalog.discover()
      assert(result.partial and #result.rows==4)
      assert(result.rows[1].cooldownID==1 and result.rows[2].cooldownID==2)
      assert(result.rows[1].spellID==133 and result.rows[2].spellID==133)
      assert(result.rows[3].category==1 and result.rows[4].quality=="UNKNOWN")
      assert(result.categories[3].quality=="UNKNOWN")
    ''')


def test_asset_export_only_public_metadata_no_macro_body():
    lua=setup()
    lua.execute('''
      C_Spell={GetSpellInfo=function(id) return {spellID=id,iconID=id==133 and 111 or secret} end}
      C_Item={GetItemIconByID=function(id) return 222 end}
      local catalog={available=true,buttons={
        {id=133,macro={body="do not export"}},{id=133},{id=5,item=true},{id=116}}}
      local ok,manifest=lab.AssetCatalog.export(db,catalog,nil)
      assert(ok and manifest.partial and #manifest.entries==3)
      assert(manifest.entries[1].fileDataID==111 and manifest.entries[2].fileDataID==222)
      assert(manifest.entries[3].quality=="UNKNOWN" and manifest.entries[3].fileDataID==nil)
      for _,entry in ipairs(manifest.entries) do assert(entry.body==nil and entry.macro==nil) end
      assert(db.assetManifest==manifest and manifest.schemaVersion==1)
      local onlyKnown=lab.AssetCatalog.build({available=true,buttons={{id=133}}},nil)
      assert(onlyKnown.partial and onlyKnown.entries[1].fileDataID==111)
    ''')


def test_invalid_character_data_never_overwritten():
    lua=setup()
    lua.execute('''
      function UnitClass() return "法师","MAGE" end
      TEF_StateLabCharacterDB={version=99,class="MAGE",profile={}}
      local p=lab.CharacterProfile.read(db,"MAGE"); assert(p==nil)
      local ok=lab.CharacterProfile.write("MAGE",lab.Config.defaultProfile("MAGE"))
      assert(not ok and TEF_StateLabCharacterDB.version==99)
      p=lab.CharacterProfile.read(db,"PALADIN"); assert(p==nil)
    ''')


def test_unresolved_aura_cannot_carry_guessed_parameters():
    lua=setup()
    lua.execute('''
      local p=lab.Config.defaultProfile("WARLOCK")
      p.aura={{spellID=999999,mode="unresolved",enabled=true,priority=50}}
      assert(lab.ObservationManager.replace(db,"WARLOCK",p))
      p.aura[1].filter="HELPFUL"
      local ok=lab.ObservationManager.replace(db,"WARLOCK",p)
      assert(not ok)
      local row=lab.ObservationManager.read(db,"WARLOCK").aura[1]
      assert(row.mode=="unresolved" and row.filter==nil and row.unit==nil)
    ''')
