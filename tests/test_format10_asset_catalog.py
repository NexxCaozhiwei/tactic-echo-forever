from pathlib import Path

from lupa.lua51 import LuaRuntime
from format10_lua_env import ensure_codec


ROOT=Path(__file__).resolve().parents[1]/"Tactic Echo Forever"


def _runtime():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      function issecretvalue() return false end
      function GetBuildInfo() return "1.60.1","71309" end
      C_Spell={GetSpellInfo=function(id) return {spellID=id,iconID=id+200000} end}
      C_Item={GetItemIconByID=function(id) return id+300000 end}
      lab={}; TEF10DB={}
    ''')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(ROOT/"AssetCatalog.lua").read_text(encoding="utf-8"))
    return lua


def test_asset_manifest_keeps_spellbook_aura_and_cdm_sources_distinct():
    lua=_runtime()
    lua.execute('''
      local actions={available=true,buttons={{id=10157},{id=5,item=true}}}
      local book={status="PUBLIC",rows={{spellID=10157,quality="PUBLIC"},{spellID=10161,quality="PUBLIC"}}}
      local cdm={partial=false,rows={
        {quality="PUBLIC",category=0,cooldownID=55,spellID=10157},
        {quality="PUBLIC",category=2,cooldownID=55,spellID=10157}}}
      local plan={entries={{kind="aura",row={spellID=10157}}}}
      local manifest=lab.AssetCatalog.build(actions,cdm,book,plan)
      assert(manifest.schemaVersion==3 and manifest.client.product=="wowf" and manifest.client.build==71309)
      local found={}
      for _,entry in ipairs(manifest.entries) do
        local key=entry.source..":"..entry.category..":"..tostring(entry.objectID)
        if entry.cdmCategory~=nil then key=key..":"..entry.cdmCategory end
        found[key]=entry
      end
      assert(found["ActionCatalog:spell:10157"] and found["ActionCatalog:spell:10157"].fileDataID==210157,"动作栏法术资源条目缺失")
      assert(found["SpellbookCatalog:spell:10157"] and found["SpellbookCatalog:spell:10157"].fileDataID==210157,"法术书资源没有保留独立来源")
      assert(found["SpellbookCatalog:spell:10161"] and found["SpellbookCatalog:spell:10161"].quality=="PUBLIC","新增法术书身份缺失")
      assert(found["AuraObservationConfig:aura:10157"] and found["AuraObservationConfig:aura:10157"].quality=="PUBLIC","光环资源条目缺失")
      assert(found["CDMCatalog:cdm:55:0"] and found["CDMCatalog:cdm:55:0"].spellID==10157,"CDM 0 类身份缺失")
      assert(found["CDMCatalog:cdm:55:2"] and found["CDMCatalog:cdm:55:2"].spellID==10157,"CDM 2 类相同数字身份被合并")
      assert(found["ActionCatalog:item:5"] and found["ActionCatalog:item:5"].fileDataID==300005,"动作栏物品资源缺失")
    ''')


def test_config_catalog_collects_config_spell_and_item_ids_and_skips_diagnostics():
    lua=_runtime()
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(ROOT/"ConfigCatalog.lua").read_text(encoding="utf-8"))
    lua.execute('''
      local db={}
      db.apl={custom={MAGE={single={{{spellID=75,conditions={{{spellID=1130,itemID=12640}}}}}}}}}
      db.classProfiles={["HUNTER:base"]={{spellID=3044}}}
      db.deliveryDiagnostics={{spellID=9999}}
      db.resourceDiagnostics={rows={{spellID=8888}}}
      local ids,reason=lab.ConfigCatalog.collect(db)
      local found={}
      for _,row in ipairs(ids) do found[row.kind..":"..row.id]=true end
      assert(found["spell:75"] and found["spell:1130"] and found["item:12640"] and found["spell:3044"],"配置引用未收集完整")
      assert(not found["spell:9999"] and not found["spell:8888"],"诊断区不应计入配置引用")
      assert(reason=="配置引用已收集","收集原因不符："..tostring(reason))
      local empty=lab.ConfigCatalog.collect(nil)
      assert(type(empty)=="table" and #empty==0,"缺失原版配置时应返回空集合")
    ''')


def test_asset_manifest_adds_config_catalog_source_without_marking_partial():
    lua=_runtime()
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(ROOT/"ConfigCatalog.lua").read_text(encoding="utf-8"))
    lua.execute('''
      C_Spell.GetSpellInfo=function(id) if id==1130 then return nil end return {spellID=id,iconID=id+200000} end
      local actions={available=true,buttons={{id=10157}}}
      local book={status="PUBLIC",rows={{spellID=10157,quality="PUBLIC"}}}
      local cdm={partial=false,rows={}}
      local plan={entries={}}
      local config={{kind="spell",id=75},{kind="spell",id=1130},{kind="item",id=12640},{kind="spell",id=75}}
      local manifest=lab.AssetCatalog.build(actions,cdm,book,plan,config)
      local found={}
      for _,entry in ipairs(manifest.entries) do found[entry.source..":"..entry.category..":"..entry.objectID]=entry end
      assert(found["ConfigCatalog:spell:75"] and found["ConfigCatalog:spell:75"].fileDataID==200075,"配置法术图标缺失")
      assert(found["ConfigCatalog:spell:1130"] and found["ConfigCatalog:spell:1130"].quality=="UNKNOWN","未解析图标应记为 UNKNOWN")
      assert(found["ConfigCatalog:item:12640"] and found["ConfigCatalog:item:12640"].fileDataID==312640,"配置物品图标缺失")
      local count=0
      for _,entry in ipairs(manifest.entries) do if entry.source=="ConfigCatalog" and entry.objectID==75 then count=count+1 end end
      assert(count==1,"同一配置引用被重复写入")
      assert(manifest.partial==false,"配置引用缺图标不应把清单标为残缺")
    ''')


def test_spell_texture_api_recovers_icon_when_spell_identity_is_overridden():
    lua=_runtime()
    lua.execute('''
      C_Spell.GetSpellTexture=function(id) if id==75 then return 400075,400176 end end
      C_Spell.GetSpellInfo=function(id) if id==75 then return {spellID=999,iconID=111} end return {spellID=id,iconID=id+200000} end
      local actions={available=true,buttons={}}
      local book={status="PUBLIC",rows={}}
      local cdm={partial=false,rows={}}
      local plan={entries={}}
      local config={{kind="spell",id=75}}
      local manifest=lab.AssetCatalog.build(actions,cdm,book,plan,config)
      local found=nil
      for _,entry in ipairs(manifest.entries) do if entry.source=="ConfigCatalog" then found=entry end end
      assert(found and found.fileDataID==400075,"覆盖法术的公开纹理没有被采集")
    ''')


def test_action_bar_visible_texture_takes_priority_for_manifest():
    lua=_runtime()
    lua.execute('''
      ACTION_ICON="Interface/Icons/Temp"
      function GetActionTexture(slot) if slot==1 then return ACTION_ICON end end
      function GetFileIDFromPath(path) if path=="Interface/Icons/Temp" then return 555001 end end
      local actions={available=true,buttons={{id=10157,slot=1}}}
      local book={status="PUBLIC",rows={{spellID=10157,quality="PUBLIC"}}}
      local cdm={partial=false,rows={}}
      local plan={entries={}}
      local manifest=lab.AssetCatalog.build(actions,cdm,book,plan)
      local action,spellbook
      for _,entry in ipairs(manifest.entries) do
        if entry.source=="ActionCatalog" then action=entry end
        if entry.source=="SpellbookCatalog" then spellbook=entry end
      end
      assert(action and action.fileDataID==555001,"动作栏实际纹理没有进入清单")
      assert(spellbook and spellbook.fileDataID==210157,"法术书来源不应被动作栏纹理覆盖")
    ''')


def test_spellbook_catalog_records_icon_ids_from_game_api():
    lua=_runtime()
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF",lab)',(ROOT/"SpellbookCatalog.lua").read_text(encoding="utf-8"))
    lua.execute('''
      Enum={SpellBookSpellBank={Player=1},SpellBookItemType={Spell=1,FutureSpell=2}}
      C_Spell.GetSpellTexture=function(id) if id==10157 then return 20927,20922 end end
      C_Spell.GetSpellInfo=function(id) return {spellID=id,minRange=0,maxRange=0} end
      function C_Spell.IsSpellHarmful() return false end
      function C_Spell.IsSpellHelpful() return true end
      function C_Spell.IsSelfBuff() return true end
      function C_Spell.SpellHasRange() return false end
      C_SpellBook={
        GetNumSpellBookSkillLines=function() return 1 end,
        GetSpellBookSkillLineInfo=function() return {itemIndexOffset=0,numSpellBookItems=1,name="奥术"} end,
        GetSpellBookItemType=function(slot,bank) return 1,10157,10157 end,
        GetSpellBookItemName=function(slot,bank) return "奥术智慧" end,
        IsSpellBookItemPassive=function() return false end,
        IsSpellBookItemLowRank=function() return false end,
        IsSpellKnown=function() return true end}
      function UnitClass() return "法师","MAGE" end
      TEF10SpellbookCharacterDB={}
      lab.SpellbookCatalog.refresh()
      local row=lab.SpellbookCatalog.rows[1]
      assert(row and row.iconID==20927 and row.originalIconID==20922,"法术书采集阶段没有记录游戏内图标ID")
    ''')


def test_live_auto_attack_icon_is_always_in_manifest():
    lua=_runtime()
    lua.execute('''
      lab.Format10AutoAttack={fileDataID=999001}
      local actions={available=true,buttons={}}
      local book={status="PUBLIC",rows={}}
      local cdm={partial=false,rows={}}
      local plan={entries={}}
      local manifest=lab.AssetCatalog.build(actions,cdm,book,plan)
      local found
      for _,entry in ipairs(manifest.entries) do
        if entry.source=="ActionCatalog" and entry.objectID==6603 then found=entry end
      end
      assert(found and found.fileDataID==999001,"实时主手图标未进入资源清单，同步不会提取该 PNG")
    ''')
