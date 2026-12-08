from test_hud_class_icons import QApplication,AssetService

def test_profession_icon_mappings_accumulate_and_survive_restart(tmp_path):
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.local_identity=('wowf','123')
    def manifest(sid,fid):
        return {'client':{'product':'wowf','build':'123'},'entries':[
            {'quality':'PUBLIC','category':'spell','objectID':sid,'fileDataID':fid}]}
    service._apply_manifest_result(None,manifest(101,1001))
    service._apply_manifest_result(None,manifest(202,1002))
    assert service.mapping[('spell',101)]==1001
    service.close()
    restored=AssetService(tmp_path); restored.local_identity=('wowf','123')
    restored._apply_manifest_result(None,manifest(303,1003))
    assert restored.mapping[('spell',101)]==1001
    assert restored.mapping[('spell',202)]==1002
    restored.close()
