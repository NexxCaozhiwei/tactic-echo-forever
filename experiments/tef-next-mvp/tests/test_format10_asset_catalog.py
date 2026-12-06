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
