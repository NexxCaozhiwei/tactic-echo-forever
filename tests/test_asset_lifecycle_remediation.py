"""R6 资源任务生命周期收口（第二阶段）：隔离世代/缓存切换后的迟到图标结果。

不改变图标内容或映射结果；只保证旧任务结果不会应用到当前界面。
"""
import json
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QImage, QPixmapCache
from qt_prototype.assets import AssetService


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def _red_image():
    image = QImage(32, 32, QImage.Format_ARGB32)
    image.fill(QColor('red'))
    return image


def test_stale_icon_result_is_not_applied_after_generation_change(app, tmp_path):
    s = AssetService(tmp_path)
    s.game_root = tmp_path
    s.local_identity = ('wowf', '71346')
    s._apply_identity(s.local_identity)
    s.generation = 5
    stale_key = f'tefqt:{s.cache}:4:9:abc'
    current_key = f'tefqt:{s.cache}:5:9:abc'
    changes = []
    s.changed.connect(lambda: changes.append(True))
    s.pending.add(stale_key)

    s._finished('icon', (stale_key, _red_image()))

    assert stale_key not in s.pending  # 挂起槽照常释放，避免永久粘住
    assert not changes  # 过期结果不触发重绘
    assert QPixmapCache.find(stale_key) is None
    rows = [json.loads(line) for line in s.resource_audit.path.read_text(encoding='utf8').splitlines()]
    assert any(r['event'] == 'resource_icon_stale' for r in rows)

    s._finished('icon', (current_key, _red_image()))  # 当前世代结果仍正常应用
    assert len(changes) == 1
    assert QPixmapCache.find(current_key) is not None
    s.close()


def test_icon_result_for_old_cache_directory_is_ignored(app, tmp_path):
    s = AssetService(tmp_path)
    s._apply_identity(None)
    old_key = f'tefqt:{s.cache}/old:1:9:'
    changes = []
    s.changed.connect(lambda: changes.append(True))

    s._finished('icon', (old_key, _red_image()))

    assert not changes
    assert QPixmapCache.find(old_key) is None
    s.close()
