from pathlib import Path

from lupa.lua51 import LuaRuntime
from format10_lua_env import ensure_codec


SOURCE=Path(__file__).resolve().parents[1]/"Tactic Echo Forever"/"SpellbookCatalog.lua"


def _runtime():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      local secret={}
      function issecretvalue(value) return value==secret end
      Enum={SpellBookSpellBank={Player=1},SpellBookItemType={Spell=1,FutureSpell=2,Other=3}}
      TEF10SpellbookCharacterDB={}
      function UnitClass() return "法师","MAGE" end
      function UnitName() return "测试角色" end
      function GetRealmName() return "测试服务器" end
      function GetBuildInfo() return "1.60.1","71309" end
      function time() return 1796534400 end
      C_SpellBook={
       GetNumSpellBookSkillLines=function() return 1 end,
       GetSpellBookSkillLineInfo=function(line) return {itemIndexOffset=0,numSpellBookItems=3,name="法师"} end,
       GetSpellBookItemType=function(slot,bank)
        if slot==1 then return 1,10157,10157 end
        if slot==2 then return 2,777,777 end
        return 1,10161,nil
       end,
       GetSpellBookItemName=function(slot,bank) return slot==1 and "奥术智慧" or "冰锥术" end,
       IsSpellBookItemPassive=function(slot,bank) return slot==3 end,
       IsSpellBookItemLowRank=function(slot,bank) return false end,
       IsSpellKnown=function(id,bank) return id==10157 end,
      }
      lab={}
    ''')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',SOURCE.read_text(encoding="utf-8"))
    return lua


def test_spellbook_catalog_reads_exact_public_spellbook_ids_and_status():
    lua=_runtime()
    lua.execute('''
      local catalog=lab.SpellbookCatalog
      assert(catalog.refresh()=="PUBLIC")
      assert(#catalog.rows==3)
      assert(catalog.rows[1].spellID==10157 and catalog.rows[1].name=="奥术智慧")
      assert(catalog.rows[1].learned==true and catalog.rows[1].passive==false)
      assert(catalog.rows[2].spellID==777 and catalog.rows[2].itemType=="FUTURE_SPELL" and catalog.rows[2].learned==false)
      assert(catalog.rows[3].spellID==10161 and catalog.rows[3].actionID==10161)
      assert(catalog.rows[3].learned==false and catalog.rows[3].passive==true)
      assert(TEF10SpellbookCharacterDB.catalog.class=="MAGE")
      assert(TEF10SpellbookCharacterDB.catalog.character.name=="测试角色")
      assert(TEF10SpellbookCharacterDB.catalog.client.product=="wowf")
    ''')


def test_target_attributes_are_public_exact_and_do_not_confuse_self_effect_with_target():
    lua=_runtime()
    lua.execute('''
      C_Spell={
       GetSpellInfo=function(id)
        if id==10157 then return {spellID=id,minRange=0,maxRange=0} end
        if id==10161 then return {spellID=id,minRange=0,maxRange=25} end
        return {spellID=id,minRange=0,maxRange=0}
       end,
       IsSpellHarmful=function(id) return id==10161 end,
       IsSpellHelpful=function(id) return id~=10161 end,
       IsSelfBuff=function() return true end,
       SpellHasRange=function(id) return id==10161 end,
      }
      lab.SpellbookCatalog.invalidate()
      assert(lab.SpellbookCatalog.refresh()=="PUBLIC")
      local self=lab.SpellbookCatalog.rows[1]
      assert(self.targetProfile=="self" and self.targetProfileQuality=="PUBLIC")
      assert(self.selfBuff==true and self.source=="C_SpellBook")
      local harmful=lab.SpellbookCatalog.rows[3]
      assert(harmful.selfBuff==true)
      assert(harmful.targetProfile=="enemy" and harmful.targetProfileQuality=="PUBLIC")
      assert(harmful.harmful==true and harmful.maxRange==25)
      assert(harmful.targetProfileSource=="C_Spell.GetSpellInfo+C_Spell.IsSpellHarmful+C_Spell.IsSpellHelpful+C_Spell.SpellHasRange")
    ''')


def test_spellbook_snapshot_is_cached_until_explicit_invalidation():
    lua=_runtime()
    lua.execute('''
      calls=0
      local original=C_SpellBook.GetNumSpellBookSkillLines
      C_SpellBook.GetNumSpellBookSkillLines=function() calls=calls+1; return original() end
      lab.SpellbookCatalog.refresh(); lab.SpellbookCatalog.refresh()
      assert(calls==1)
      lab.SpellbookCatalog.invalidate(); lab.SpellbookCatalog.refresh()
      assert(calls==2)
    ''')


def test_secret_spell_id_is_not_replaced_with_base_action_id():
    lua=_runtime()
    lua.execute('''
      local secret={}
      function issecretvalue(value) return value==secret end
      C_SpellBook.GetNumSpellBookSkillLines=function() return 1 end
      C_SpellBook.GetSpellBookSkillLineInfo=function() return {itemIndexOffset=0,numSpellBookItems=1,name="法师"} end
      C_SpellBook.GetSpellBookItemType=function() return 1,10157,secret end
      assert(lab.SpellbookCatalog.refresh()=="PARTIAL")
      assert(#lab.SpellbookCatalog.rows==0)
      assert(TEF10SpellbookCharacterDB.catalog.status=="PARTIAL")
    ''')


def test_missing_spellbook_api_is_reported_as_unsupported():
    lua=_runtime()
    lua.execute('''
      C_SpellBook=nil
      assert(lab.SpellbookCatalog.refresh()=="UNSUPPORTED")
      assert(lab.SpellbookCatalog.reason=="Forever 法术书 API 或枚举不存在")
    ''')


def test_performance_snapshot_contains_bounded_lua_cpu_and_memory_sample():
    from lupa.lua51 import LuaRuntime
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      function issecretvalue() return false end
      now=0; profile=0
      function GetTime() return now end
      function debugprofilestop() profile=profile+1; return profile*2 end
      GetBuildInfo=function() return "1.60.1","71309" end
      lab={}; TEF10DB={}
    ''')
    source=SOURCE.parent/"Performance.lua"
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding="utf-8"))
    lua.execute('''
      now=1
      local perf=lab.Performance
      assert(perf.start())
      local started=perf.frameStart(); perf.record("模块采集",2); perf.frameEnd(started,4)
      now=11
      local result=perf.stop()
      assert(result.measuredCpuMilliseconds==2)
      assert(result.measuredCpuPercentSingleCore==0.02)
      assert(type(result.memoryKB)=="number")
      assert(result.counters["完整采集帧"]==1)
      assert(TEF10DB.performanceSnapshot.source=="PUBLIC_READONLY_PROBE")
    ''')


def test_direct_exact_passive_api_fills_missing_book_flag_and_conflict_stays_unknown():
    lua=_runtime()
    lua.execute("""
      C_SpellBook.IsSpellBookItemPassive=function() return nil end
      called={}
      C_Spell={IsSpellPassive=function(id) called[id]=true; return false end}
      lab.SpellbookCatalog.refresh()
      assert(called[10157] and called[777] and called[10161])
      assert(lab.SpellbookCatalog.rows[1].passive==false)
      C_SpellBook.IsSpellBookItemPassive=function() return true end
      lab.SpellbookCatalog.invalidate();lab.SpellbookCatalog.refresh()
      assert(lab.SpellbookCatalog.rows[1].passive==nil)
    """)
