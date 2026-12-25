from test_hud_class_icons import QApplication,AssetService

def test_local_mappings_loaded_into_runtime_when_manifest_build_mismatch(tmp_path):
    """客户端 build 与游戏清单不一致（走 cross_build 分支）时，磁盘上当前 build 的
    icon-mappings.json 仍必须加载进运行时 self.mapping，否则所有列表/HUD 图标显示 ?。
    复现用户现场：71542 有映射+PNG，游戏清单 71427，_apply_manifest_result 不被调用。"""
    import json
    from qt_prototype.casc_resources import _write_resource_index, write_icon_mappings
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.game_root=tmp_path
    service.local_identity=('wowf','71542')
    service.cache=service.base_cache/'wowf'/'71542'; service.cache.mkdir(parents=True,exist_ok=True)
    digest='a'*64
    write_icon_mappings(service.cache,('wowf','71542'),[
        {'quality':'PUBLIC','category':'spell','objectID':18809,'fileDataID':135808},
        {'quality':'PUBLIC','category':'spell','objectID':116,'fileDataID':135846}])
    _write_resource_index(service.cache,('wowf','71542'),{135808:digest,135846:digest})
    # 应用身份：继承/索引就绪后应把本地映射加载进运行时字典。
    service._apply_identity(('wowf','71542'))
    assert service.mapping.get(('spell',18809))==135808
    assert service.mapping.get(('spell',116))==135846
    # 随后同产品旧清单只提供图标来源，不覆盖权威映射。
    candidates=[{'path':'old.lua','modified':1,'manifest':{'client':{'product':'wowf','build':'71427'},
        'entries':[{'quality':'PUBLIC','category':'spell','objectID':999,'fileDataID':7000}]}}]
    assert service._apply_probe_candidates(candidates) is True
    assert service.mapping.get(('spell',18809))==135808
    assert ('spell',999) not in service.mapping
    service.close()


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


def test_icon_mappings_inherited_when_index_exists_but_mapping_absent(tmp_path,monkeypatch):
    """新 build 索引已由旧版本继承（仅哈希）但映射文件缺失时仍补继承映射；图标不再全 ?。"""
    import json
    from qt_prototype.casc_resources import _write_resource_index
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.local_identity=('wowf','71542')
    # 模拟用户现场：71542 有哈希索引和 PNG，但没有 icon-mappings.json。
    from qt_prototype.casc_resources import write_icon_mappings
    old=service.base_cache/'wowf'/'71346'; old.mkdir(parents=True,exist_ok=True)
    digest='a'*64
    from PIL import Image
    (old/'objects').mkdir(parents=True,exist_ok=True)
    Image.new('RGBA',(4,4),(9,9,9,255)).save(old/'objects'/f'{digest}.png',format='PNG')
    write_icon_mappings(old,('wowf','71346'),[
        {'quality':'PUBLIC','category':'spell','objectID':101,'fileDataID':1001}])
    service.cache=service.base_cache/'wowf'/'71542'; service.cache.mkdir(parents=True,exist_ok=True)
    _write_resource_index(service.cache,('wowf','71542'),{1001:digest})
    (service.cache/'objects').mkdir(parents=True,exist_ok=True)
    Image.new('RGBA',(4,4),(9,9,9,255)).save(service.cache/'objects'/f'{digest}.png',format='PNG')
    service._apply_identity(service.local_identity)
    saved=json.loads((service.cache/'icon-mappings.json').read_text(encoding='utf8'))
    assert saved['client']==['wowf','71542'] and saved['entries'][0]['objectID']==101
    rows=[json.loads(l) for l in service.resource_audit.path.read_text(encoding='utf8').splitlines()]
    assert any(r['event']=='resource_mappings_inherited' for r in rows)
    service.close()


def test_cross_build_manifest_only_feeds_icons_not_mapping(tmp_path,monkeypatch):
    """产品相同、build 不同的清单：仅提供图标 FileDataID 供同步，不写 mapping、不伪造 client。"""
    import json
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.game_root=tmp_path
    service.local_identity=('wowf','71542'); service._apply_identity(service.local_identity)
    candidates=[{'path':'old.lua','modified':1,'manifest':{'client':{'product':'wowf','build':'71427'},
        'entries':[{'quality':'PUBLIC','category':'spell','objectID':7,'fileDataID':7000}]}}]
    assert service._apply_probe_candidates(candidates) is True
    assert service.cross_build_icon_ids==[7000]
    assert ('spell',7) not in service.mapping  # 不写权威映射
    calls=[]
    monkeypatch.setattr(service.casc,'start',lambda tool,storage,identity,cache,entries,hashes:calls.append(entries))
    service._start_resource_sync('tool')
    assert any(e.get('fileDataID')==7000 and e.get('category')=='cross_build_icon' for e in calls[0])
    rows=[json.loads(l) for l in service.resource_audit.path.read_text(encoding='utf8').splitlines()]
    assert any(r['event']=='resource_manifest_cross_build_icons' for r in rows)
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


def test_live_action_icons_override_without_writing_manifest_mapping(tmp_path,monkeypatch):
    """实时动作图标页覆盖显示映射并登记同步，但不污染 icon-mappings.json。"""
    import json
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.game_root=tmp_path
    service.local_identity=('wowf','71427'); service._apply_identity(service.local_identity)
    service._apply_manifest_result(None,{'client':{'product':'wowf','build':'71427'},'entries':[
        {'quality':'PUBLIC','category':'spell','objectID':20356,'fileDataID':10324}]})
    catalog_path=service.cache/'icon-mappings.json'
    before=json.loads(catalog_path.read_text(encoding='utf8'))
    live=[{'button':1,'kind':'spell','objectID':20356,'fileDataID':135999,'quality':'PUBLIC'},
          {'button':2,'kind':'spell','objectID':20772,'fileDataID':222222,'quality':'PUBLIC'},
          {'button':3,'kind':'spell','objectID':111,'fileDataID':0,'quality':'PUBLIC'}]
    assert service.apply_live_icons(live) is True
    assert service.live_icon_mapping[('spell',20356)]==135999
    assert service.mapping[('spell',20356)]==10324   # 权威磁盘映射未被改写
    assert json.loads(catalog_path.read_text(encoding='utf8'))==before
    assert set(service.live_icon_ids)=={135999,222222}
    assert service.apply_live_icons(live) is False    # 幂等不刷世代
    calls=[]
    monkeypatch.setattr(service.casc,'start',lambda tool,storage,identity,cache,entries,hashes:calls.append(entries))
    service._start_resource_sync('tool')
    assert any(e.get('fileDataID')==135999 and e.get('category')=='live' for e in calls[0])
    # 全量替换：已离开实时目录的覆盖失效，不残留过期图标。
    assert service.apply_live_icons([live[0]]) is True
    assert ('spell',20772) not in service.live_icon_mapping
    # 身份切换清空实时覆盖层。
    service._apply_identity(('wowf','71542'))
    assert service.live_icon_mapping=={}
    service.close()


def test_decorate_observation_applies_live_action_icons(tmp_path):
    """工作台装饰观察帧时接入实时图标覆盖层，只作用于显示映射。"""
    from qt_prototype.workbench import Workbench
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path); service.local_identity=('wowf','71427')
    service._apply_identity(service.local_identity)
    class Host:
        def __init__(self,assets):
            self.assets=assets; self.skill_attribute_diagnostics={}
        def _skill_attribute_catalog(self,token): return {}
        _decorate_observation=Workbench._decorate_observation
    host=Host(service)
    live=[{'button':1,'kind':'spell','objectID':20356,'fileDataID':135999,'quality':'PUBLIC'}]
    result=('VALID','ok',{'职业':2,'动作图标目录':live})
    fields=host._decorate_observation(result)[2]
    assert service.live_icon_mapping[('spell',20356)]==135999
    assert fields['动作图标目录']==live
    service.close()
