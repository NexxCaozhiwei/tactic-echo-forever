"""切换技能时策略列表与编辑区的联动：默认选中第一个条件、保存当前技能编辑、无策略不展示。"""
import copy
import os
from pathlib import Path
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PySide6')
root=Path(__file__).resolve().parents[1]
import sys
sys.path[:0]=[str(root/'tactic_echo_console'),str(root/'tek_lab')]
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from qt_prototype.workbench import Workbench

@pytest.fixture(scope='module')
def app(): return QApplication.instance() or QApplication([])

def _rows():
    return {
        1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
            1:{'kind':'distance','min':20,'max':30},
            2:{'kind':'moving','value':False}}}}},
        2:{'spellID':10158,'strategies':{1:{'mode':'use','conditions':{
            1:{'kind':'distance','min':10,'max':15}}}}},
        3:{'spellID':10159},  # 无策略
    }

def _workbench(tmp_path,app):
    w=Workbench(tmp_path,observe=False)
    rows=_rows()
    # 优先级推荐（排序后第一个方案）的 rows 来自 apl.custom['MAGE']['single']
    data={'classProfiles':{'MAGE:base':{'single':copy.deepcopy(rows)}},
          'apl':{'schema':3,'template':'custom','custom':{'MAGE':{'single':copy.deepcopy(rows)}}}}
    w.workspace.data=copy.deepcopy(data)
    w.workspace.saved=copy.deepcopy(data)
    w.browse='MAGE'  # class_plans 用 'MAGE' 匹配 'MAGE:base'
    w.refresh_plans()
    assert w.plan_model.rowCount()>=1
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0))  # 优先级推荐
    return w

def _select_skill(w,key):
    w.rows.setCurrentIndex(w._row_index_for_path((key,)))

def test_switch_skill_selects_first_strategy_condition(app,tmp_path):
    """点击技能后策略列表默认选中该技能第一个策略的第一个条件，编辑区展示它。"""
    w=_workbench(tmp_path,app)
    _select_skill(w,2)
    idx=w.strategy_tree.currentIndex()
    assert idx.isValid() and tuple(idx.data(Qt.ItemDataRole.UserRole))==(1,1)
    editor=w.inline_area.widget()
    assert editor is not None
    assert int(editor.controls['max'].text())==15  # 技能2的第一个条件
    _select_skill(w,1)
    idx=w.strategy_tree.currentIndex()
    assert idx.isValid() and tuple(idx.data(Qt.ItemDataRole.UserRole))==(1,1)
    editor=w.inline_area.widget()
    assert editor is not None and int(editor.controls['max'].text())==30  # 技能1的第一个条件
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_switch_skill_saves_pending_edit_before_switching(app,tmp_path):
    """切换技能前把编辑器里尚未提交的编辑按原技能 path 写回（editingFinished 延迟提交兜底）。"""
    w=_workbench(tmp_path,app)
    _select_skill(w,1)
    editor=w.inline_area.widget()
    editor.controls['max'].setText('35')  # pending：只改文本，不触发 apply
    cond=lambda: w.workspace.data['apl']['custom']['MAGE']['single'][1]['strategies'][1]['conditions'][1]
    assert cond()['max']==30
    _select_skill(w,2)  # 切换触发 flush
    saved=cond()
    assert saved['max']==35, '切换技能前未保存当前技能的条件编辑'
    # 切换后编辑区展示新技能的第一个条件
    editor2=w.inline_area.widget()
    assert editor2 is not None and int(editor2.controls['max'].text())==15
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_switch_to_skill_without_strategy_hides_lists(app,tmp_path):
    """切到没有策略的技能：策略树为空、编辑区不展示。"""
    w=_workbench(tmp_path,app)
    _select_skill(w,1)
    assert w.inline_area.widget() is not None
    _select_skill(w,3)
    assert w.strategy_model.rowCount()==0
    assert w.inline_area.widget() is None
    assert w.inline_area.height()==0
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()
