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


def test_stale_historical_mappings_pruned_when_index_available(tmp_path):
    """客户端 Build 切换后，历史映射里当前索引无哈希的失效 ID 必须剔除，
    否则界面按失效 ID 找图会长期显示 ?。有效映射仍要保留。"""
    import json
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.local_identity=('wowf','71427')
    service._apply_identity(service.local_identity)
    # 模拟历史累积映射：两个有图标、两个指向旧 Build 的失效 ID
    (service.cache/'icon-mappings.json').write_text(json.dumps({
        'client':['wowf','71427'],'entries':[
            {'quality':'PUBLIC','category':'spell','objectID':101,'fileDataID':1001},
            {'quality':'PUBLIC','category':'spell','objectID':202,'fileDataID':1002},
            {'quality':'PUBLIC','category':'spell','objectID':303,'fileDataID':9991},
            {'quality':'PUBLIC','category':'spell','objectID':404,'fileDataID':9992},
        ]},ensure_ascii=False),encoding='utf8')
    from qt_prototype.casc_resources import _write_resource_index
    _write_resource_index(service.cache,('wowf','71427'),{1001:'a'*64,1002:'b'*64,5000:'c'*64})
    service._apply_identity(service.local_identity)
    manifest={'client':{'product':'wowf','build':'71427'},'entries':[
        {'quality':'PUBLIC','category':'spell','objectID':500,'fileDataID':5000}]}
    service._apply_manifest_result(None,manifest)
    assert service.mapping[('spell',101)]==1001   # 有效历史保留
    assert service.mapping[('spell',202)]==1002
    assert ('spell',303) not in service.mapping   # 失效历史剔除
    assert ('spell',404) not in service.mapping
    saved=json.loads((service.cache/'icon-mappings.json').read_text(encoding='utf8'))
    assert all(e.get('fileDataID') not in (9991,9992) for e in saved['entries'])
    service.close()


def test_stale_mappings_kept_when_index_missing(tmp_path):
    """索引尚不可用（首次同步前）时不得剔除历史映射，避免误伤尚未提取的有效 ID。"""
    import json
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.local_identity=('wowf','71427')
    service.cache=service.base_cache/'wowf'/'71427'
    service.cache.mkdir(parents=True,exist_ok=True)
    (service.cache/'icon-mappings.json').write_text(json.dumps({
        'client':['wowf','71427'],'entries':[
            {'quality':'PUBLIC','category':'spell','objectID':101,'fileDataID':1001}]},ensure_ascii=False),encoding='utf8')
    manifest={'client':{'product':'wowf','build':'71427'},'entries':[]}
    service._apply_manifest_result(None,manifest)
    assert service.mapping.get(('spell',101))==1001  # 索引缺失保留
    service.close()


def test_live_icon_registered_and_synced_then_cleared(tmp_path,monkeypatch):
    """实时主手图标登记后纳入同步清单；同步缓存命中后从待办移除；已缓存的不重复登记。"""
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.game_root=tmp_path
    service.local_identity=('wowf','71427'); service._apply_identity(service.local_identity)
    service.note_live_icon(135325)
    service.note_live_icon(135325)  # 去重
    service.note_live_icon(0)       # 非法 ID 忽略
    assert service.live_icon_ids==[135325]
    calls=[]
    monkeypatch.setattr(service.casc,'start',lambda tool,storage,identity,cache,entries,hashes:calls.append(entries))
    service._start_resource_sync('tool')
    assert any(e.get('fileDataID')==135325 and e.get('category')=='live' for e in calls[0])
    # 同步成功后 135325 进入哈希，待办清空。
    service._sync_finished({'identity':['wowf','71427'],'cache':str(service.cache.resolve()),
        'fileHashes':{135325:'d'*64},'failed':{}})
    assert service.live_icon_ids==[]
    service.note_live_icon(135325)  # 已缓存不再登记
    assert service.live_icon_ids==[]
    service.close()
