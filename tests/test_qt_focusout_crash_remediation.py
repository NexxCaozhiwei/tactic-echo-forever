"""Qt 工作台 focusOutEvent 原生崩溃（0xc0000005）回归防护。

根因：InlineCondition 的输入框 editingFinished 在 QLineEdit::focusOutEvent
内同步发出，原槽直接 commit → refresh_rows → QScrollArea.setWidget 同步
销毁正在失焦的控件树，Qt 返回后访问已释放内存触发 Windows 访问冲突。
修复：提交排入下一事件循环，且控件替换先 takeWidget 再 setWidget。
"""
import copy
import os
import sys
from pathlib import Path

import pytest
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope='module')
def app(): return QApplication.instance() or QApplication([])


def test_editing_finished_defers_commit_out_of_focus_event(app):
    """editingFinished 触发时不得在 focusOutEvent 栈内同步提交。"""
    from qt_prototype.inline_condition import InlineCondition
    commits = []
    editor = InlineCondition({'kind': 'auraPresence', 'spellID': 10157, 'min': 2, 'max': 4},
                             lambda value: commits.append(value))
    field = editor.controls['max']
    field.setText('6')
    field.editingFinished.emit()
    assert commits == [], 'editingFinished 仍同步提交，会在焦点事件内销毁控件'
    app.processEvents()
    assert len(commits) == 1 and commits[0]['max'] == 6
    editor.close()


def test_direct_apply_keeps_synchronous_semantics(app):
    """直接调用 apply 的路径（现有测试/调用方）仍保持同步提交。"""
    from qt_prototype.inline_condition import InlineCondition
    commits = []
    editor = InlineCondition({'kind': 'auraPresence', 'spellID': 10157, 'min': 2, 'max': 4},
                             lambda value: commits.append(value))
    editor.controls['max'].setText('9')
    editor.apply()
    assert len(commits) == 1 and commits[0]['max'] == 9
    editor.close()


def test_queued_commit_skips_destroyed_editor(app):
    """isValid 守卫确保延迟回调不访问已销毁的编辑器。"""
    from shiboken6 import delete, isValid
    from qt_prototype.inline_condition import InlineCondition
    commits = []
    editor = InlineCondition({'kind': 'auraPresence', 'spellID': 10157, 'min': 2, 'max': 4},
                             lambda value: commits.append(value))
    delete(editor)
    assert not isValid(editor)
    # 模拟定时器到期后的回调：不得访问已销毁控件，也不得提交。
    editor._apply_when_valid()
    assert commits == [], '已销毁编辑器的延迟回调仍提交了数据'


def test_condition_reselection_removes_old_editor_before_set(app, tmp_path):
    """切换条件时旧编辑器先摘下并延迟删除，避免 setWidget 同步析构。"""
    from qt_prototype.workbench import Workbench
    w = Workbench(tmp_path, observe=False)
    w.browse = '全部'
    condition = {'kind': 'distance', 'min': 20, 'max': 30}
    w.workspace.data = {'classProfiles': {'MAGE:base': {'single': {
        1: {'spellID': 10157, 'strategies': {1: {'mode': 'use', 'conditions': {
            1: condition, 2: {'kind': 'moving', 'value': False}}}}}}}}}
    w.workspace.saved = copy.deepcopy(w.workspace.data)
    w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0, 0))
    w.rows.setCurrentIndex(w.row_model.index(0, 0))
    w.strategy_tree.setCurrentIndex(w._condition_index_for_path((1, 1)))
    first = w.inline_area.widget()
    assert first is not None
    w.strategy_tree.setCurrentIndex(w._condition_index_for_path((1, 2)))
    assert w.inline_area.widget() is not first, '旧编辑器未被替换'
    app.processEvents()
    w.workspace.saved = copy.deepcopy(w.workspace.data)
    w.close()
