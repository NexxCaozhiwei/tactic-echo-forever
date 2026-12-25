from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from asset_manifest import (discover_probe_manifests, discover_spellbook_snapshots, read_manifest,
                            read_performance_snapshot, read_spellbook_snapshot, discover_probe_data)


def test_reads_lua_literal_manifest_without_executing(tmp_path):
    path=tmp_path/"TEF_State_Lab.lua"
    path.write_text('''
TEF_StateLabDB = {
 ["interval"] = 0.2,
 ["assetManifest"] = {
  ["schemaVersion"] = 1, ["partial"] = false,
  ["entries"] = {
   { ["category"] = "spell", ["objectID"] = 133, ["fileDataID"] = 135812,
     ["source"] = "ActionCatalog", ["quality"] = "PUBLIC" },
  },
 },
}
''',encoding="utf-8")
    result=read_manifest(path)
    assert result["entries"][0]["objectID"]==133
    assert result["entries"][0]["fileDataID"]==135812
    assert result["partial"] is False

def test_reads_format10_versioned_manifest_and_client_identity(tmp_path):
    path=tmp_path/"TEF10.lua"
    path.write_text('''TEF10DB={assetManifest={schemaVersion=2,partial=false,
 client={product="wow",build=71319,version="12.1.7"},entries={{category="spell",objectID=133,
 fileDataID=135812,source="ActionCatalog",quality="PUBLIC"}}}}''',encoding="utf-8")
    result=read_manifest(path)
    assert result["schemaVersion"]==2 and result["client"]=={"product":"wow","build":71319,"version":"12.1.7"}


def test_reads_format10_schema3_spell_aura_and_exact_cdm_resource_identities(tmp_path):
    path=tmp_path/"TEF10.lua"
    path.write_text('''TEF10DB={assetManifest={schemaVersion=3,partial=false,
 client={product="wowf",build=71309,version="1.60.1"},entries={
 {category="spell",objectID=10157,fileDataID=135735,source="SpellbookCatalog",quality="PUBLIC"},
 {category="aura",objectID=10157,fileDataID=135735,source="AuraObservationConfig",quality="PUBLIC"},
 {category="cdm",objectID=55,cdmCategory=0,spellID=10157,fileDataID=135735,source="CDMCatalog",quality="PUBLIC"},
 {category="cdm",objectID=55,cdmCategory=2,spellID=10157,fileDataID=135735,source="CDMCatalog",quality="PUBLIC"}
 }}}''',encoding="utf-8")
    result=read_manifest(path)
    assert result["schemaVersion"]==3 and len(result["entries"])==4
    assert [(row["cdmCategory"],row["objectID"],row["spellID"]) for row in result["entries"] if row["category"]=="cdm"]==[(0,55,10157),(2,55,10157)]


@pytest.mark.parametrize("content",[
    'TEF_StateLabDB = {}; os.execute("evil")',
    'TEF_StateLabDB = {assetManifest = function() end}',
    'TEF_StateLabDB = {assetManifest = {schemaVersion=1,partial=false,entries={{category="spell",objectID=133,source="ActionCatalog",quality="PUBLIC",body="bad"}}}}',
    'TEF_StateLabDB = {assetManifest = {schemaVersion=1,partial=false,entries={{category="spell",objectID=133,source="ActionCatalog",quality="PUBLIC"}}}}',
    'TEF10DB = {assetManifest = {schemaVersion=2,partial=false,client={product="wow",build="71319"},entries={}}}',
])
def test_rejects_code_unknown_fields_and_incomplete_public_values(tmp_path,content):
    path=tmp_path/"TEF_State_Lab.lua"
    path.write_text(content,encoding="utf-8")
    with pytest.raises(ValueError):
        read_manifest(path)


def test_reads_only_own_plugin_spellbook_snapshot_and_class_identity(tmp_path):
    path=tmp_path/"WTF"/"Account"/"account"/"Realm"/"Character"/"SavedVariables"/"TEF_Format10_Probe.lua"
    path.parent.mkdir(parents=True)
    path.write_text('''TEF10SpellbookCharacterDB={schemaVersion=1,catalog={schemaVersion=1,class="MAGE",
 status="PUBLIC",reason="当前角色公开法术书已完整读取",source="C_SpellBook",capturedAt=1796534400,
 client={product="wowf",build=71309,version="1.60.1"},character={name="测试角色",realm="测试服务器"},
 rows={{spellID=10157,actionID=10157,name="奥术智慧",skillLine="法师",slot=1,learned=true,
 passive=false,lowRank=false,source="C_SpellBook",quality="PUBLIC"}}}}''',encoding="utf-8")
    result=read_spellbook_snapshot(path)
    assert result["class"]=="MAGE" and result["rows"][0]["spellID"]==10157
    assert result["rows"][0]["learned"] is True and result["character"]["name"]=="测试角色"
    (path.parent/"OtherAddon.lua").write_text(path.read_text(encoding="utf-8"),encoding="utf-8")
    assert len(discover_spellbook_snapshots(tmp_path))==1


def test_spellbook_metadata_keeps_public_target_attributes_and_source(tmp_path):
    path=tmp_path/"snapshot.lua"
    path.write_text('''TEF10SpellbookCharacterDB={schemaVersion=1,catalog={schemaVersion=1,class="MAGE",
 status="PUBLIC",reason="公开",source="C_SpellBook",capturedAt=1796534400,
 client={product="wowf",build=71309,version="1.60.1"},character={name="测试角色",realm="测试服务器"},
 rows={{spellID=10157,actionID=10157,name="奥术智慧",skillLine="法师",slot=1,learned=true,
 passive=false,lowRank=false,source="C_SpellBook",quality="PUBLIC",minRange=0,maxRange=0,
 harmful=false,helpful=true,selfBuff=true,hasRange=false,targetProfile="self",targetProfileQuality="PUBLIC",
 targetProfileSource="C_Spell.GetSpellInfo+C_Spell.IsSpellHarmful+C_Spell.IsSpellHelpful+C_Spell.SpellHasRange"}}}}''',encoding="utf-8")
    row=read_spellbook_snapshot(path)["rows"][0]
    assert row["targetProfile"]=="self" and row["selfBuff"] is True
    assert row["targetProfileSource"]=="C_Spell.GetSpellInfo+C_Spell.IsSpellHarmful+C_Spell.IsSpellHelpful+C_Spell.SpellHasRange"


def test_spellbook_snapshot_keeps_game_collected_icon_file_ids(tmp_path):
    path=tmp_path/"snapshot.lua"
    path.write_text('''TEF10SpellbookCharacterDB={schemaVersion=1,catalog={schemaVersion=1,class="MAGE",
 status="PUBLIC",reason="公开",source="C_SpellBook",capturedAt=1796534400,
 client={product="wowf",build=71309,version="1.60.1"},character={name="测试角色",realm="测试服务器"},
 rows={{spellID=10157,actionID=10157,name="奥术智慧",skillLine="法师",slot=1,learned=true,
 passive=false,lowRank=false,source="C_SpellBook",quality="PUBLIC",iconID=20927,originalIconID=20922}}}}''',encoding="utf-8")
    row=read_spellbook_snapshot(path)["rows"][0]
    assert row["iconID"]==20927 and row["originalIconID"]==20922


@pytest.mark.parametrize("icon_field",["iconID=0","originalIconID=-1"])
def test_rejects_invalid_spellbook_icon_file_ids(tmp_path,icon_field):
    path=tmp_path/"snapshot.lua"
    path.write_text('''TEF10SpellbookCharacterDB={schemaVersion=1,catalog={schemaVersion=1,class="MAGE",
 status="PUBLIC",reason="公开",source="C_SpellBook",rows={{spellID=10157,slot=1,
 source="C_SpellBook",quality="PUBLIC",''' + icon_field + '''}}}}''',encoding="utf-8")
    with pytest.raises(ValueError):
        read_spellbook_snapshot(path)


def test_rejects_secret_or_malformed_spellbook_catalog(tmp_path):
    path=tmp_path/"snapshot.lua"
    path.write_text('TEF10SpellbookCharacterDB={schemaVersion=1,catalog=function() end}',encoding="utf-8")
    with pytest.raises(ValueError): read_spellbook_snapshot(path)
    path.write_text('TEF10SpellbookCharacterDB={schemaVersion=1,catalog={schemaVersion=1,class="MAGE",status="PUBLIC",reason="就绪",source="C_SpellBook",rows={{spellID=10157,slot=1,source="C_SpellBook",quality="PUBLIC"}}}}',encoding="utf-8")
    with pytest.raises(ValueError): read_spellbook_snapshot(path)


def test_spellbook_snapshot_reads_target_from_multivariable_character_savedvariables(tmp_path):
    path=tmp_path/"TEF_Format10_Probe.lua"
    path.write_text('''TEF10CharacterDB={schemaVersion=1}
TEF10ControlsCharacterDB={schemaVersion=1,bindings={}}
TEF10SpellbookCharacterDB={schemaVersion=1,catalog={schemaVersion=1,class="MAGE",status="PUBLIC",reason="公开",source="C_SpellBook",rows={{spellID=10157,actionID=10157,name="奥术智慧",skillLine="法师",slot=1,learned=true,passive=false,lowRank=false,source="C_SpellBook",quality="PUBLIC"}}}}
''',encoding="utf-8")
    result=read_spellbook_snapshot(path)
    assert result["rows"][0]["spellID"]==10157 and result["status"]=="PUBLIC"


def test_discovers_spellbook_and_account_data_with_one_product_scoped_walk(tmp_path):
    root=tmp_path/"_forever_"; character=root/"WTF"/"Account"/"Account"/"Realm"/"法师"/"SavedVariables"; character.mkdir(parents=True)
    account=root/"WTF"/"Account"/"Account"/"SavedVariables"; account.mkdir(parents=True)
    (character/"TEF_Format10_Probe.lua").write_text('''TEF10CharacterDB={}
TEF10ControlsCharacterDB={}
TEF10SpellbookCharacterDB={schemaVersion=1,catalog={schemaVersion=1,class="MAGE",status="PUBLIC",reason="公开",source="C_SpellBook",rows={{spellID=10157,slot=1,name="奥术智慧",skillLine="法师",learned=true,passive=false,lowRank=false,source="C_SpellBook",quality="PUBLIC"}}}}
''',encoding="utf-8")
    (account/"TEF_Format10_Probe.lua").write_text('''TEF10DB={assetManifest={schemaVersion=3,partial=false,client={product="wowf",build=71309},entries={}}}
''',encoding="utf-8")
    other=tmp_path/"WTF"/"Account"/"SavedVariables"; other.mkdir(parents=True)
    (other/"TEF_Format10_Probe.lua").write_text((character/"TEF_Format10_Probe.lua").read_text(encoding="utf-8"),encoding="utf-8")
    found=discover_probe_data(root)
    assert len(found)==2
    assert sum(entry["snapshot"] is not None for entry in found)==1
    assert sum(entry["manifest"] is not None for entry in found)==1


def test_discovers_only_own_addon_manifest_file(tmp_path):
    root=tmp_path/"_forever_"; wtf=root/"WTF"/"Account"/"account"/"SavedVariables"; wtf.mkdir(parents=True)
    own=wtf/"TEF_Format10_Probe.lua"
    own.write_text('''TEF10DB={assetManifest={schemaVersion=3,partial=false,
 client={product="wowf",build=71309,version="1.60.1"},entries={}}}''',encoding="utf-8")
    (wtf/"TEF_State_Lab.lua").write_text(own.read_text(encoding="utf-8"),encoding="utf-8")
    found=discover_probe_manifests(root)
    assert len(found)==1 and found[0]["manifest"]["client"]["product"]=="wowf"


def test_reads_bounded_public_probe_performance_snapshot(tmp_path):
    path=tmp_path/"TEF_Format10_Probe.lua"
    path.write_text('''TEF10DB={performanceSnapshot={schemaVersion=1,source="PUBLIC_READONLY_PROBE",product="wowf",
 version="1.60.1",build="71309",mode="PUBLIC_READONLY",elapsedSeconds=1800,
 measuredCpuMilliseconds=7200,measuredCpuPercentSingleCore=0.4,memoryKB=12345.5,
 metrics={ ["采集帧总耗时"]={count=36000,average=0.2,minimum=0.1,maximum=2.0,p95=0.4,sampleCount=512}},
 counters={ ["完整采集帧"]=36000}}}''',encoding="utf-8")
    result=read_performance_snapshot(path)
    assert result["mode"]=="PUBLIC_READONLY" and result["elapsedSeconds"]==1800
    assert result["measuredCpuMilliseconds"]==7200 and result["memoryKB"]==12345.5
    assert result["metrics"]["采集帧总耗时"]["p95"]==0.4
    path.write_text('TEF10DB={performanceSnapshot={schemaVersion=1,source="NATIVE_VISUAL",product="wowf",mode="PUBLIC_READONLY",metrics={},counters={}}}',encoding="utf-8")
    with pytest.raises(ValueError): read_performance_snapshot(path)


def test_config_catalog_entries_are_optional_and_do_not_require_learned_spells(tmp_path):
    path=tmp_path/"TEF10.lua"
    path.write_text('''TEF10DB={assetManifest={schemaVersion=3,partial=false,
 client={product="wowf",build=71309,version="1.60.1"},entries={
 {category="spell",objectID=75,fileDataID=135735,source="ConfigCatalog",quality="PUBLIC"},
 {category="item",objectID=12640,fileDataID=133473,source="ConfigCatalog",quality="PUBLIC"},
 {category="spell",objectID=1130,source="ConfigCatalog",quality="UNKNOWN"}
 }}}''',encoding="utf-8")
    result=read_manifest(path)
    assert [(row["source"],row["category"],row["objectID"]) for row in result["entries"]]==[
        ("ConfigCatalog","spell",75),("ConfigCatalog","item",12640),("ConfigCatalog","spell",1130)]


@pytest.mark.parametrize("entry",[
    '{category="cdm",objectID=55,cdmCategory=0,spellID=75,fileDataID=135735,source="ConfigCatalog",quality="PUBLIC"}',
    '{category="aura",objectID=75,fileDataID=135735,source="ConfigCatalog",quality="PUBLIC"}',
    '{category="spell",objectID=75,fileDataID=135735,source="UnknownCatalog",quality="PUBLIC"}',
])
def test_rejects_config_catalog_entries_with_borrowed_or_unknown_identity(tmp_path,entry):
    path=tmp_path/"TEF10.lua"
    path.write_text('TEF10DB={assetManifest={schemaVersion=3,partial=false,client={product="wowf",build=71309},entries={'
                    +entry+'}}}',encoding="utf-8")
    with pytest.raises(ValueError):
        read_manifest(path)