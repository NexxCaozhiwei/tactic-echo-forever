"""资源加载与同步时序、任务错误恢复及迟到结果隔离。"""
import sys,json
from pathlib import Path
from types import SimpleNamespace
import pytest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'tek_next'),str(Path(__file__).resolve().parents[1]/'tek_lab')]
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
