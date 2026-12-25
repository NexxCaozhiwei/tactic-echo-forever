"""HUD 键位字号与九方向设置、动作栏技能显示宏及标题文案。"""
import os
import sys
from pathlib import Path
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPainter
from qt_prototype.hud import ObservationHud
from qt_prototype.software_settings import SoftwareSettingsDialog
from qt_prototype.workbench import Workbench


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_title_has_no_independent_draft_label(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    assert w.title.text() == 'Tactic Echo Console'
    assert '独立草稿' not in w.title.text()
    w.close()


def test_keycap_font_size_range_and_height(app):
    h = ObservationHud()
    h.set_details(binding='CTRL+MOUSEWHEELUP')
    p = QPainter()
    assert h.keycap_font_size == 11 and h.keycap_position == 'top_left'
    for size in (6, 11, 20):
        h.set_keycap_options(font_size=size)
        assert h.keycap_font().pointSize() == size
        short, rect = h.keycap(p)
        assert short == 'C-MwU' and rect.height() == size + 9
        assert h.diagnostic_state()['键位字号'] == size
    for bad in (5, 21, 0, True, '12', 11.5):
        with pytest.raises(ValueError):
            h.set_keycap_options(font_size=bad)
    with pytest.raises(ValueError):
        h.set_keycap_options(position='unknown')
    p.end()


@pytest.mark.parametrize('position', list(ObservationHud.KEYCAP_POSITIONS))
def test_keycap_nine_positions_within_primary_icon(app, position):
    h = ObservationHud()
    h.set_details(binding='1')
    p = QPainter()
    h.set_keycap_options(position=position)
    short, rect = h.keycap(p)
    r = h.primary_rect()
    assert short == '1'
    assert rect.left() >= r.left() and rect.top() >= r.top()
    assert rect.right() <= r.right() and rect.bottom() <= r.bottom()
    assert h.diagnostic_state()['键位位置'] == position
    p.end()


def test_keycap_top_right_anchors_to_primary_icon_without_avoidance(app):
    h = ObservationHud()
    h.set_details(binding='1')
    p = QPainter()
    h.set_keycap_options(position='top_right')
    _, rect = h.keycap(p)
    r = h.primary_rect()
    assert rect.top() == r.top() + 2 and rect.right() == r.right() - 2
    p.end()


def test_software_settings_hud_keycap_controls_and_persistence(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    d = SoftwareSettingsDialog(w.app_settings, {}, hud=w.hud, parent=w)
    assert d.hud_keycap_size.minimum() == 6 and d.hud_keycap_size.maximum() == 20
    assert d.hud_keycap_position.count() == 9
    d.hud_keycap_size.setValue(20)
    d.hud_keycap_position.setCurrentIndex(d.hud_keycap_position.findData('bottom_right'))
    w.hud_controller.apply_dialog(d)
    assert w.hud.keycap_font_size == 20 and w.hud.keycap_position == 'bottom_right'
    assert w.settings.value('hud/keycap_font_size', type=int) == 20
    assert w.settings.value('hud/keycap_position') == 'bottom_right'
    w.close()
    restored = Workbench(tmp_path, observe=False)
    assert restored.hud.keycap_font_size == 20 and restored.hud.keycap_position == 'bottom_right'
    restored.close()


def test_actionbar_library_shows_macros_and_separate_macro_category(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    w.browse = '全部'
    w.actions = [
        {'kind': 'spell', 'id': 6603, 'name': '攻击', 'key': 1, 'source': 'actionbar_spell'},
        {'kind': 'macro', 'id': 1, 'name': '爆发宏', 'key': 2, 'source': 'macro'},
        {'kind': 'item', 'id': 12345, 'name': None, 'key': 3, 'source': 'item'},
    ]
    w.library_source.setCurrentIndex(w.library_source.findData('actionbar_spell'))
    w.refresh_library()
    texts = [w.library_model.item(i).text() for i in range(w.library_model.rowCount())]
    assert any('攻击 · 6603' in t and '动作栏' in t for t in texts)
    assert any('爆发宏 · 1' in t and '宏' in t for t in texts)
    assert not any('12345' in t for t in texts)
    w.library_source.setCurrentIndex(w.library_source.findData('macro'))
    w.refresh_library()
    texts = [w.library_model.item(i).text() for i in range(w.library_model.rowCount())]
    assert len(texts) == 1 and '爆发宏 · 1' in texts[0]
    w.close()
