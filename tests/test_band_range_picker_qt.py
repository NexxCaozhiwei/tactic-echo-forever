"""HP／MP 档位区间控件的真实 PySide6 交互测试（QT_QPA_PLATFORM=offscreen）。"""
import pytest

PySide6 = pytest.importorskip('PySide6.QtWidgets', reason='需要 PySide6')
from PySide6.QtWidgets import QApplication

from qt_prototype.band_range_picker import BAND_STYLE, BandRangePicker
from qt_prototype.condition_dialog import ConditionDialog
from qt_prototype.inline_condition import InlineCondition


@pytest.fixture(scope='module')
def qt_app():
    return QApplication.instance() or QApplication([])


def test_picker_click_transitions_with_real_qt_buttons(qt_app):
    picker = BandRangePicker(5)
    emitted = []
    picker.selection_changed.connect(lambda lo, hi: emitted.append((lo, hi)))

    def click(index):
        emitted.clear()
        picker.buttons[index].click()
        return emitted

    assert click(0) == [(0, 19)]
    assert picker.selected() == [0] and '0–19%' in picker.caption.text()
    assert click(4) == [(0, 100)]
    assert picker.selected() == [0, 1, 2, 3, 4]
    assert click(0) == [(20, 100)]
    assert picker.selected() == [1, 2, 3, 4]
    assert click(4) == [(20, 79)]
    assert picker.selected() == [1, 2, 3]
    assert click(2) == [(40, 59)]
    assert picker.selected() == [2]
    assert click(2) == [(None, None)]
    assert picker.selected() == [] and '未选档位' in picker.caption.text()
    assert click(0) == [(0, 19)]
    assert '#ffffff' in BAND_STYLE and '#3578ca' in BAND_STYLE
    assert [b.isChecked() for b in picker.buttons] == [True, False, False, False, False]
    emitted.clear()
    picker.set_selection([], emit=True)
    assert picker.selected() == [] and emitted == [(None, None)]
    picker.close()


def test_picker_six_combo_point_bands_with_real_qt_buttons(qt_app):
    picker = BandRangePicker(6)
    emitted = []
    picker.selection_changed.connect(lambda lo, hi: emitted.append((lo, hi)))

    def click(index):
        emitted.clear()
        picker.buttons[index].click()
        return emitted

    assert [b.text() for b in picker.buttons] == ['0', '1', '2', '3', '4', '5']
    assert click(2) == [(2, 2)]
    assert picker.selected() == [2] and '连击点 2～2' in picker.caption.text()
    assert click(5) == [(2, 5)]
    assert picker.selected() == [2, 3, 4, 5]
    assert click(2) == [(3, 5)]
    assert click(5) == [(3, 4)]
    assert click(3) == [(4, 4)]
    assert picker.selected() == [4]
    assert click(4) == [(None, None)]
    assert picker.selected() == [] and '未选档位' in picker.caption.text()
    picker.close()


def test_inline_condition_band_picker_syncs_min_max_without_loop(qt_app):
    committed = []
    condition = {'kind': 'mana', 'min': 0, 'max': 39}
    editor = InlineCondition(condition, lambda c: committed.append(c), mode='priority')
    assert editor.band_picker.isVisibleTo(editor)
    assert editor.band_picker.count == 10
    assert editor.band_picker.selected() == [0, 1, 2, 3]
    assert editor.minimum.text() == '0' and editor.maximum.text() == '39'

    editor.band_picker.buttons[4].click()
    assert editor.band_picker.selected() == [0, 1, 2, 3, 4]
    assert editor.minimum.text() == '0' and editor.maximum.text() == '49'
    committed.clear()
    editor.apply()
    assert committed == [{'kind': 'mana', 'min': 0, 'max': 49}]

    # 清空选择不应被 textChanged 反向同步重新全选
    editor.band_picker.set_selection([], emit=True)
    assert editor.band_picker.selected() == []
    assert editor.minimum.text() == '' and editor.maximum.text() == ''
    editor.close()


def test_condition_dialog_ten_band_picker_and_accept(qt_app):
    condition = {'kind': 'targetHealth', 'min': 80, 'max': 100}
    dialog = ConditionDialog(None, condition=condition, mode='priority')
    dialog.show()
    assert dialog.band_picker.isVisible()
    assert dialog.band_picker.count == 10
    assert dialog.band_picker.selected() == [8, 9]
    assert dialog.minimum.text() == '80' and dialog.maximum.text() == '100'

    dialog.band_picker.buttons[0].click()
    assert dialog.band_picker.selected() == list(range(10))
    assert dialog.minimum.text() == '0' and dialog.maximum.text() == '100'
    dialog.accept_checked()
    assert dialog.result_condition == {'kind': 'targetHealth', 'min': 0, 'max': 100}
    dialog.close()
