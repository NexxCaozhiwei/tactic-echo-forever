"""无控制台源码启动器路径与共享图标缓存一致性。"""
import runpy
import sys
from pathlib import Path

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tactic_echo_console'), str(ROOT / 'tek_lab')]

from PySide6.QtWidgets import QApplication
from qt_prototype.assets import AssetService


def test_no_console_launcher_repository_is_repo_root():
    module = runpy.run_path(str(ROOT / 'tactic_echo_console' / 'qt_workbench_launcher.py'))
    assert module['REPO'] == ROOT
    assert module['LOG'] == ROOT / 'build' / 'tek-next-qt-launcher.log'


def test_repository_icon_cache_contains_shared_builds():
    assert (ROOT / 'local-data' / 'resource-cache' / 'wowf').is_dir()


def test_source_service_uses_shared_repository_icon_cache(tmp_path):
    app = QApplication.instance() or QApplication([])
    workspace = tmp_path / 'TEKNextQtWorkspace'
    service = AssetService(workspace)
    try:
        assert service.base_cache == ROOT / 'local-data' / 'resource-cache'
    finally:
        service.close()
