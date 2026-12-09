from pathlib import Path

from lupa.lua51 import LuaRuntime


ROOT=Path(__file__).resolve().parents[1]/"format10_lab"


def _runtime():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      function issecretvalue() return false end
      function GetBuildInfo() return "1.60.1","71309" end
      C_Spell={GetSpellInfo=function(id) return {spellID=id,iconID=id+200000} end}
      C_Item={GetItemIconByID=function(id) return id+300000 end}
      lab={}; TEF10DB={}
    ''')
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
