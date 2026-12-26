"""路径与图标自检的通用防线回归。"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tactic_echo_console'), str(ROOT / 'tek_lab')]

pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from qt_prototype.assets import AssetService


def _service(tmp_path):
    app = QApplication.instance() or QApplication([])
    return app, AssetService(tmp_path)


def test_repository_root_is_marker_based_not_depth_based():
    """仓库根凭 VERSION + tactic_echo_console 标记向上查找，不依赖固定层级数。"""
    from app_resources import repository_root, resource_path
    assert repository_root() == ROOT
    assert resource_path('VERSION').is_file()


def test_icon_health_reports_ready_missing_png_and_no_mapping(tmp_path):
    _app, service = _service(tmp_path)
    try:
        (service.cache / 'objects').mkdir(parents=True, exist_ok=True)
        (service.cache / 'objects' / ('a' * 64 + '.png')).write_bytes(b'png')
        service.mapping = {('spell', 1): 1001, ('spell', 2): 1002, ('spell', 3): None}
        service.file_hashes = {1001: 'a' * 64, 1002: 'b' * 64}
        health = service.icon_health()
        mapping = health['mapping']
        assert mapping['total'] == 3
        assert mapping['ready'] == 1
        assert mapping['missing_png'] == 1
        assert mapping['no_mapping'] == 1
        assert mapping['missing_index'] == 0
        reasons = {(tuple(item['key']), item['reason']) for item in mapping['samples']}
        assert (('spell', '2'), 'missing_png') in reasons
        assert (('spell', '3'), 'no_mapping') in reasons
    finally:
        service.close()


def test_live_icon_health_and_audit_written_once(tmp_path):
    _app, service = _service(tmp_path)
    try:
        changed = service.apply_live_icons([
            {'quality': 'PUBLIC', 'kind': 'spell', 'objectID': 20356, 'fileDataID': 135999}])
        assert changed is True
        live = service.icon_health()['live']
        assert live['total'] == 1 and live['missing_index'] == 1
        rows = [json.loads(line) for line in service.resource_audit.path.read_text(encoding='utf8').splitlines()]
        events = [row for row in rows if row['event'] == 'resource_icon_health']
        assert events and events[-1]['live'] == 1
        # 映射未变化时重复应用不应追加审计。
        service.apply_live_icons([
            {'quality': 'PUBLIC', 'kind': 'spell', 'objectID': 20356, 'fileDataID': 135999}])
        rows = [json.loads(line) for line in service.resource_audit.path.read_text(encoding='utf8').splitlines()]
        assert len([row for row in rows if row['event'] == 'resource_icon_health']) == len(events)
    finally:
        service.close()


def test_diagnostic_snapshot_contains_icon_health():
    from diagnostics_bundle import runtime_diagnostic_snapshot
    health = {'mapping': {'total': 2, 'ready': 2}, 'live': {'total': 0, 'ready': 0}}
    snapshot = runtime_diagnostic_snapshot(SimpleNamespace(assets=SimpleNamespace(icon_health=lambda: health)))
    assert snapshot['图标资源自检'] == health
