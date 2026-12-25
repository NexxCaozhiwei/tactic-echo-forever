"""目标详情四类条件在 Qt 弹窗与内联编辑器中的真实 PySide6 交互测试。"""
import pytest

PySide6 = pytest.importorskip('PySide6.QtWidgets', reason='需要 PySide6')
from PySide6.QtWidgets import QApplication

from qt_prototype.condition_dialog import ConditionDialog
from qt_prototype.inline_condition import InlineCondition


@pytest.fixture(scope='module')
def qt_app():
    return QApplication.instance() or QApplication([])


def test_dialog_creates_and_edits_target_detail_conditions(qt_app):
    dialog = ConditionDialog(None, mode='priority')
    dialog.show()
    dialog.kind.setCurrentIndex(dialog.kind.findData('targetClassification'))
    assert dialog.classification.isVisible() and not dialog.value.isVisible()
    assert not dialog.creature_type.isVisible()
    dialog.classification.setCurrentIndex(dialog.classification.findData('elite'))
    dialog.accept_checked()
    assert dialog.result_condition == {'kind': 'targetClassification', 'classification': 'elite'}

    dialog = ConditionDialog(None, condition={'kind': 'targetCreatureType', 'creatureType': 'demon'}, mode='priority')
    dialog.show()
    assert dialog.creature_type.isVisible() and dialog.creature_type.currentData() == 'demon'
    assert not dialog.classification.isVisible() and not dialog.value.isVisible()
    dialog.creature_type.setCurrentIndex(dialog.creature_type.findData('undead'))
    dialog.accept_checked()
    assert dialog.result_condition == {'kind': 'targetCreatureType', 'creatureType': 'undead'}

    for kind in ('targetIsPlayer', 'targetDead'):
        dialog = ConditionDialog(None, mode='priority')
        dialog.show()
        dialog.kind.setCurrentIndex(dialog.kind.findData(kind))
        assert dialog.value.isVisible() and not dialog.classification.isVisible()
        dialog.value.setCurrentIndex(dialog.value.findData(False))
        dialog.accept_checked()
        assert dialog.result_condition == {'kind': kind, 'value': False}


def test_inline_condition_commits_target_detail_changes(qt_app):
    committed = []
    condition = {'kind': 'targetClassification', 'classification': 'elite'}
    editor = InlineCondition(condition, committed.append, mode='priority')
    editor.show()
    assert editor.classification.isVisible() and editor.classification.currentData() == 'elite'
    assert not editor.value.isVisible() and not editor.creature_type.isVisible()
    editor.classification.setCurrentIndex(editor.classification.findData('worldboss'))
    editor.apply()
    assert committed[-1] == {'kind': 'targetClassification', 'classification': 'worldboss'}

    committed.clear()
    editor = InlineCondition({'kind': 'targetIsPlayer', 'value': True}, committed.append, mode='priority')
    editor.show()
    assert editor.value.isVisible() and editor.value.currentData() is True
    editor.value.setCurrentIndex(editor.value.findData(False))
    editor.apply()
    assert committed[-1] == {'kind': 'targetIsPlayer', 'value': False}

    committed.clear()
    editor = InlineCondition({'kind': 'targetDead', 'value': False}, committed.append, mode='priority')
    editor.show()
    assert editor.value.isVisible() and editor.value.currentData() is False
    editor.value.setCurrentIndex(editor.value.findData(True))
    editor.apply()
    assert committed[-1] == {'kind': 'targetDead', 'value': True}
