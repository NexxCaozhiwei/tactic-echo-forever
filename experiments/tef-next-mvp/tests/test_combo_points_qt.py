"""连击点 0～5 六档区间在 Qt 弹窗与内联编辑器中的真实 PySide6 交互测试。"""
import pytest

PySide6 = pytest.importorskip('PySide6.QtWidgets', reason='需要 PySide6')
from PySide6.QtWidgets import QApplication

from qt_prototype.condition_dialog import ConditionDialog
from qt_prototype.inline_condition import InlineCondition


@pytest.fixture(scope='module')
def qt_app():
    return QApplication.instance() or QApplication([])


def test_dialog_creates_combo_points_six_bands_only_for_rogue(qt_app, monkeypatch):
    monkeypatch.setattr('qt_prototype.condition_dialog.QMessageBox.warning', lambda *args: None)
    rogue = ConditionDialog(None, mode='priority', class_token='ROGUE')
    rogue.show()
    assert rogue.kind.findData('comboPoints') >= 0
    rogue.kind.setCurrentIndex(rogue.kind.findData('comboPoints'))
    assert rogue.minimum.isVisible() and rogue.maximum.isVisible()
    assert not rogue.value.isVisible()
    assert rogue.band_picker.isVisible() and rogue.band_picker.count == 6
    assert '连击点区间' in rogue.band_label.text()

    rogue.band_picker.buttons[3].click()
    rogue.band_picker.buttons[5].click()
    assert rogue.band_picker.selected() == [3, 4, 5]
    assert rogue.minimum.text() == '3' and rogue.maximum.text() == '5'
    rogue.accept_checked()
    assert rogue.result_condition == {'kind': 'comboPoints', 'min': 3, 'max': 5}

    # 旧配置超出 0～5 时不擅自改写，也不高亮半段
    legacy = ConditionDialog(None, condition={'kind': 'comboPoints', 'min': 5, 'max': 10},
                             mode='priority', class_token='ROGUE')
    legacy.show()
    assert legacy.band_picker.count == 6 and legacy.band_picker.selected() == []
    assert legacy.minimum.text() == '5' and legacy.maximum.text() == '10'
    legacy.accept_checked()
    assert legacy.result_condition == {'kind': 'comboPoints', 'min': 5, 'max': 10}

    mage = ConditionDialog(None, mode='priority', class_token='MAGE')
    mage.show()
    index = mage.kind.findData('comboPoints')
    assert index >= 0 and not mage.kind.model().item(index).isEnabled()
    mage.kind.setCurrentIndex(index)
    mage.accept_checked()
    assert mage.result_condition is None


def test_inline_condition_commits_combo_points_band_selection(qt_app):
    committed = []
    editor = InlineCondition({'kind': 'comboPoints', 'min': 2, 'max': 4},
                             committed.append, mode='priority', class_token='ROGUE')
    editor.show()
    assert editor.minimum.isVisible() and editor.maximum.isVisible()
    assert not editor.value.isVisible()
    assert editor.band_picker.isVisibleTo(editor) and editor.band_picker.count == 6
    assert editor.band_picker.selected() == [2, 3, 4]
    assert '连击点区间' in editor.labels[editor.band_picker][0].text()

    editor.band_picker.buttons[0].click()
    assert editor.band_picker.selected() == [0, 1, 2, 3, 4]
    editor.apply()
    assert committed[-1] == {'kind': 'comboPoints', 'min': 0, 'max': 4}

    editor.band_picker.buttons[5].click()
    assert editor.band_picker.selected() == [0, 1, 2, 3, 4, 5]
    editor.apply()
    assert committed[-1] == {'kind': 'comboPoints', 'min': 0, 'max': 5}
    editor.close()
