"""6603 自动攻击默认图标：实验自带的近战图标固定显示，不随主手武器变化。

只验证图标选择与资源定位，不涉及游戏施法、派发或 SendInput。
"""
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from qt_prototype.assets import AssetService, DEFAULT_ATTACK_ICON_REL, DEFAULT_ATTACK_ICONS


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_default_icon_asset_present_and_loadable(app, tmp_path):
    """自带图标文件存在，且资源服务能加载出非空 QIcon。"""
    from app_resources import resource_path
    assert resource_path(DEFAULT_ATTACK_ICON_REL).is_file()
    s = AssetService(tmp_path)
    icon = s.default_attack_icon()
    assert isinstance(icon, QIcon) and not icon.isNull()
    s.close()


def test_new_build_inherits_cache_via_apply_identity(app, tmp_path):
    """切到新 build 时资源服务自动继承旧 build 的真实 PNG，索引状态为 ok。"""
    from PIL import Image
    from qt_prototype.casc_resources import _write_resource_index
    wowf = tmp_path / 'wowf'
    old = wowf / '71346'
    old.mkdir(parents=True)
    digest = 'a' * 64
    (old / 'objects').mkdir(parents=True, exist_ok=True)
    Image.new('RGBA', (4, 4), (30, 60, 90, 255)).save(old / 'objects' / f'{digest}.png', format='PNG')
    _write_resource_index(old, ('wowf', '71346'), {135735: digest})
    # 冻结布局下 base_cache 指向 tmp_path；用 non-frozen 的 base_cache 结构验证。
    s = AssetService(tmp_path)
    s.base_cache = tmp_path
    s.local_identity = ('wowf', '71542')
    s._apply_identity(s.local_identity)
    assert s.resource_index_status == 'ok'
    assert s.file_hashes.get(135735) == digest
    assert (tmp_path / 'wowf' / '71542' / 'objects' / f'{digest}.png').is_file()
    s.close()


def test_spell_icon_6603_uses_default_regardless_of_mapping(app, tmp_path):
    """icon('spell',6603) 固定返回实验默认图标，不受清单映射（旧拳头）影响。"""
    s = AssetService(tmp_path)
    s.mapping[('spell', 6603)] = 135642  # 旧默认：拳头
    def must_not_use_mapping(fid):
        raise AssertionError('6603 不应走清单映射 icon_file')
    s.icon_file = must_not_use_mapping
    icon = s.icon('spell', 6603)
    assert isinstance(icon, QIcon) and not icon.isNull()
    # 默认图标是 256x256 的本地图，不是异步占位。
    assert (256, 256) in [(s.width(), s.height()) for s in icon.availableSizes()]
    s.close()


def test_all_attack_default_icons_present_and_distinct(app, tmp_path):
    """三张攻击默认图标都存在、可加载、256×256，且三者互不相同的文件。"""
    from app_resources import resource_path
    assert set(DEFAULT_ATTACK_ICONS) == {6603, 5019, 75}
    rels = [DEFAULT_ATTACK_ICONS[s] for s in (6603, 5019, 75)]
    assert len(set(rels)) == 3  # 三种不同图标，不是同一张复用
    for rel in rels:
        assert resource_path(rel).is_file(), rel
    s = AssetService(tmp_path)
    for sid in (6603, 5019, 75):
        icon = s.attack_icon(sid)
        assert isinstance(icon, QIcon) and not icon.isNull()
        assert (256, 256) in [(sz.width(), sz.height()) for sz in icon.availableSizes()]
    s.close()


@pytest.mark.parametrize('sid', [5019, 75])
def test_attack_spell_icon_uses_own_default_regardless_of_mapping(app, tmp_path, sid):
    """5019/75 固定返回各自默认图标，不受清单映射影响，且不同于 6603。"""
    s = AssetService(tmp_path)
    s.mapping[('spell', sid)] = 135642
    def must_not_use_mapping(fid):
        raise AssertionError('%d 不应走清单映射 icon_file' % sid)
    s.icon_file = must_not_use_mapping
    icon = s.icon('spell', sid)
    assert isinstance(icon, QIcon) and not icon.isNull()
    assert (256, 256) in [(sz.width(), sz.height()) for sz in icon.availableSizes()]
    s.close()


def test_other_spell_icon_still_uses_mapping(app, tmp_path):
    """非 6603 技能仍走原清单映射，没有被默认图标逻辑误伤。"""
    s = AssetService(tmp_path)
    calls = []
    s.icon_file = lambda fid: calls.append(fid) or QIcon()
    s.icon('spell', 116)
    assert calls == [None]  # 映射缺失时沿用原占位路径
    s.close()


def test_hud_falls_back_to_default_icon_when_no_live_icon(app, tmp_path):
    """6603 无实时主手图标时，HUD 回落实验默认图标而非清单映射。"""
    from qt_prototype.workbench import Workbench

    class FakeAssets:
        def __init__(self):
            self.calls = []
            self.default = QIcon()
        def icon(self, category, object_id, *a, **k):
            self.calls.append(('icon', category, object_id))
            return QIcon()
        def icon_file(self, file_id):
            self.calls.append(('icon_file', file_id))
            return QIcon()
        def default_attack_icon(self):
            self.calls.append(('default_attack_icon',))
            return self.default
        def class_icon(self, token):
            return QIcon()
        def close(self):
            return True

    w = Workbench(tmp_path, observe=False)
    w.assets = FakeAssets()
    w.observation_status = 'VALID'
    w.latest_fields = {'观察帧时间': time.monotonic(), '自动攻击图标': {'质量': 'UNKNOWN'}}
    w._hud_recommendation_report = lambda f, now: {
        'status': 'CANDIDATE', 'candidate': {'spellID': 6603}, 'rows': []}
    w.sync_hud()
    assert ('default_attack_icon',) in w.assets.calls
    assert not any(c[0] == 'icon' and c[1] == 'spell' and c[2] == 6603 for c in w.assets.calls)
    assert not any(c[0] == 'icon_file' for c in w.assets.calls)
    w.close()


def test_hud_ignores_live_mainhand_icon_even_when_cached(app, tmp_path):
    """实时主手图标即使有效且已缓存，也不覆盖 6603 的固定默认图标。"""
    from qt_prototype.workbench import Workbench

    class FakeAssets:
        def __init__(self):
            self.calls = []
        def icon(self, category, object_id, *a, **k):
            self.calls.append(('icon', category, object_id))
            return QIcon()
        def icon_file(self, file_id):
            self.calls.append(('icon_file', file_id))
            return QIcon()
        def default_attack_icon(self):
            self.calls.append(('default_attack_icon',))
            return QIcon()
        def has_icon(self, file_id):
            return True
        def note_live_icon(self, file_id):
            self.calls.append(('note', file_id))
        def class_icon(self, token):
            return QIcon()
        def close(self):
            return True

    w = Workbench(tmp_path, observe=False)
    w.assets = FakeAssets()
    w.observation_status = 'VALID'
    w.latest_fields = {'观察帧时间': time.monotonic(), '自动攻击图标': {
        '质量': 'PUBLIC', '图标ID': 135999, '物品ID': 17237}}
    w._hud_recommendation_report = lambda f, now: {
        'status': 'CANDIDATE', 'candidate': {'spellID': 6603}, 'rows': []}
    w.sync_hud()
    assert ('default_attack_icon',) in w.assets.calls
    assert not any(c[0] == 'icon_file' for c in w.assets.calls)
    assert not any(c[0] == 'note' for c in w.assets.calls)
    w.close()
