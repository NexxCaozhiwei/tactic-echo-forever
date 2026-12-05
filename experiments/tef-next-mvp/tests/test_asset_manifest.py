from pathlib import Path
import sys
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from asset_manifest import read_manifest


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
