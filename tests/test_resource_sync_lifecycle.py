"""资源加载与同步时序、任务错误恢复及迟到结果隔离。"""
import sys,json
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'tactic_echo_console'),str(Path(__file__).resolve().parents[1]/'tek_lab')]
from PySide6.QtWidgets import QApplication
from qt_prototype.assets import AssetService
from qt_prototype.casc_resources import CascResourceService,CascSyncSignals,_CascSyncJob

def service(tmp_path):
    app=QApplication.instance() or QApplication([])
    s=AssetService(tmp_path);s.game_root=tmp_path;s.local_identity=('wowf','71346');s._apply_identity(s.local_identity)
    return app,s

def test_sync_waits_for_loaded_manifest_not_previous_snapshot(tmp_path,monkeypatch):
    app,s=service(tmp_path);calls=[];s._manifest_loads=1
    s.manifest_entries=[{'quality':'PUBLIC','category':'spell','objectID':1,'fileDataID':10}]
    monkeypatch.setattr(s.casc,'start',lambda *args:calls.append(args))
    s.sync_resources('tool');assert not calls
    s._finished('manifest',(None,{'client':{'product':'wowf','build':'71346'},'entries':[{'quality':'PUBLIC','category':'spell','objectID':2,'fileDataID':20}]}))
    assert len(calls)==1 and any(e['fileDataID']==20 for e in calls[0][4])
    assert s._manifest_loads==0 and s._queued_sync_tool is None;s.close()

def test_failed_job_releases_busy_state_and_allows_retry(tmp_path,monkeypatch):
    app,s=service(tmp_path);s.casc.job=object();failures=[];s.casc.failed.connect(failures.append)
    s.casc._failed('模拟工具失败');assert s.casc.job is None and failures==['模拟工具失败']
    started=[];monkeypatch.setattr(s.pool,'start',lambda job:started.append(job))
    s.casc.start('tool',tmp_path,('wowf','71346'),s.cache,[],{})
    assert len(started)==1;s.casc.job=None;s.close()

def test_stale_build_result_never_changes_current_hashes(tmp_path):
    app,s=service(tmp_path);s.file_hashes={1:'a'*64};reports=[];s.sync_finished.connect(reports.append)
    s._sync_finished({'identity':['wowf','71309'],'cache':str((tmp_path/'old').resolve()),'fileHashes':{2:'b'*64}})
    assert s.file_hashes=={1:'a'*64} and reports[-1]['stale']
    s._sync_finished({'identity':['wowf','71346'],'cache':str(s.cache.resolve()),'fileHashes':{3:'c'*64},'failed':{}})
    assert s.file_hashes=={3:'c'*64};s.close()

def test_manifest_failure_cancels_queued_sync_and_audits_reason(tmp_path,monkeypatch):
    app,s=service(tmp_path);s._manifest_loads=1;s._queued_sync_tool='tool';errors=[];s.sync_failed.connect(errors.append)
    monkeypatch.setattr(s,'_apply_manifest_result',lambda *args:(_ for _ in ()).throw(OSError('模拟映射写入失败')))
    s._finished('manifest',{'client':{},'entries':[]})
    assert s._manifest_loads==0 and s._queued_sync_tool is None and errors
    rows=[json.loads(l) for l in s.resource_audit.path.read_text(encoding='utf8').splitlines()]
    assert any(r['event']=='resource_load_error' for r in rows);s.close()

def test_worker_result_includes_exact_build_and_cache(tmp_path,monkeypatch):
    app=QApplication.instance() or QApplication([]);signals=CascSyncSignals();results=[];signals.finished.connect(results.append)
    j=_CascSyncJob(tmp_path/'tool',tmp_path,('wowf','71346'),tmp_path/'cache',[],{},signals)
    monkeypatch.setattr(j,'_run',lambda:{'fileHashes':{}});j.run()
    assert results[0]['identity']==['wowf','71346'] and results[0]['cache']==str((tmp_path/'cache').resolve())


def test_resource_sync_always_refreshes_catalog_and_queue_cancel_finishes(tmp_path,monkeypatch):
    app,s=service(tmp_path);loads=[];finished=[];s.sync_finished.connect(finished.append)
    def load():s._manifest_loads+=1;loads.append(True);return True
    monkeypatch.setattr(s,'load_probe_data',load)
    s.sync_resources('tool');assert loads==[True] and s._queued_sync_tool=='tool'
    assert s.cancel_sync() and finished[-1]['cancelled'] and s._queued_sync_tool is None
    s.close()


def test_pool_start_failure_never_sticks_the_busy_state(tmp_path,monkeypatch):
    app,s=service(tmp_path);failures=[];s.sync_failed.connect(failures.append)
    monkeypatch.setattr(s.pool,'start',lambda job:(_ for _ in ()).throw(RuntimeError('线程池已停止')))
    with pytest.raises(RuntimeError):
        s.casc.start('tool',tmp_path,('wowf','71346'),s.cache,[],{})
    assert s.casc.job is None
    s.sync_resources('tool')
    assert s._sync_active is False and s.casc.job is None and failures
    assert s.cancel_sync() is False
    s.close()


def test_cancel_sync_finishes_when_task_slot_already_released(tmp_path):
    app,s=service(tmp_path);finished=[];s.sync_finished.connect(finished.append)
    s._sync_active=True
    assert s.cancel_sync() is True
    assert finished[-1]['cancelled'] is True and s._sync_active is False
    s.close()


def test_manifest_load_start_failure_releases_pending_counter(tmp_path,monkeypatch):
    app,s=service(tmp_path);errors=[];s.failed.connect(errors.append)
    monkeypatch.setattr(s.pool,'start',lambda job:(_ for _ in ()).throw(RuntimeError('线程池已停止')))
    s.load_manifest(tmp_path/'manifest.json')
    assert s._manifest_loads==0 and errors
    s.close()


def test_manifest_missing_build_or_bad_entries_degrades_to_failure(tmp_path):
    app,s=service(tmp_path);errors=[];s.failed.connect(errors.append)
    s._finished('manifest',{'client':{'product':'wowf'},'entries':[1,{'category':'spell','objectID':5}]})
    assert s._manifest_loads==0 and ('spell',5) not in s.mapping and not errors
    s._finished('manifest',{'client':{'product':'wowf','build':'71346'},
        'entries':[1,{'category':'spell','objectID':5,'fileDataID':9,'quality':'PUBLIC'}]})
    assert s.mapping.get(('spell',5))==9 and s._manifest_loads==0
    s.close()
def test_resource_index_status_separates_missing_mismatch_and_corrupt(tmp_path):
    from qt_prototype.casc_resources import _write_resource_index,read_resource_index_report
    cache=tmp_path/'cache';cache.mkdir()
    assert read_resource_index_report(cache,('wowf','71346'))==({}, 'missing')
    _write_resource_index(cache,('wowf','71346'),{7:'a'*64})
    assert read_resource_index_report(cache,('wowf','71346'))==({7:'a'*64}, 'ok')
    assert read_resource_index_report(cache,('wowf','71309'))==({}, 'mismatch')
    (cache/'resource-index.json').write_text('{不是JSON',encoding='utf8')
    assert read_resource_index_report(cache,('wowf','71346'))==({}, 'corrupt')


def test_broken_index_is_audited_once_and_recovers_after_resync(tmp_path):
    from qt_prototype.casc_resources import _write_resource_index
    app,s=service(tmp_path);errors=[];s.failed.connect(errors.append)
    (s.cache/'resource-index.json').write_text('{不是JSON',encoding='utf8')
    manifest={'client':{'product':'wowf','build':'71346'},
        'entries':[{'quality':'PUBLIC','category':'spell','objectID':5,'fileDataID':9}]}
    s._finished('manifest',(None,manifest))
    assert s.mapping.get(('spell',5))==9 and not errors and s.resource_index_status=='corrupt'
    s._finished('manifest',(None,manifest))
    rows=[json.loads(l) for l in s.resource_audit.path.read_text(encoding='utf8').splitlines()]
    assert sum(1 for r in rows if r['event']=='resource_index_missing_for_mapping')==1
    _write_resource_index(s.cache,('wowf','71346'),{9:'b'*64});s._apply_identity(s.local_identity)
    assert s.resource_index_status=='ok' and s.file_hashes.get(9)=='b'*64
    s.close()


def test_convert_job_refreshes_generation_instead_of_being_dropped(tmp_path):
    app,s=service(tmp_path);before=s.generation
    s._finished('convert',('some/path.png',9))
    assert s.generation==before+1
    rows=[json.loads(l) for l in s.resource_audit.path.read_text(encoding='utf8').splitlines()]
    assert any(r['event']=='resource_convert_finished' for r in rows)
    s.close()


def test_close_cancels_running_sync_with_audit(tmp_path,monkeypatch):
    app,s=service(tmp_path)
    cancelled=[];s._sync_active=True;s._queued_sync_tool='tool'
    s.casc.job=SimpleNamespace(cancel=lambda:cancelled.append(True))
    monkeypatch.setattr(s.pool,'waitForDone',lambda ms:True)
    assert s.close() is True
    assert s._sync_active is False and s._queued_sync_tool is None and cancelled==[True]
    rows=[json.loads(l) for l in s.resource_audit.path.read_text(encoding='utf8').splitlines()]
    assert any(r['event']=='resource_sync_cancel_on_close' for r in rows)


def test_icon_start_failure_releases_pending_slot(tmp_path,monkeypatch):
    app,s=service(tmp_path);s.mapping[('spell',5)]=9
    monkeypatch.setattr(s.pool,'start',lambda job:(_ for _ in ()).throw(RuntimeError('线程池已停止')))
    s.icon('spell',5)
    assert s.pending==set()
    s.close()
