"""预派发奥冲前瞻门槛集成测试（用户 2026-12-18 第 3 条设想）。

核心场景：真值 1 层、正在读奥冲②、下一跳候选是奥冲③ → 门槛必须把候选换成
下一个非奥冲技能（寒冰箭），避免叠到 2 层时奥冲③已在读条。
"""
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tek_next'), str(root / 'tek_lab')]

from PySide6.QtWidgets import QApplication
from qt_prototype.workbench import Workbench
from arcane_stack_window import ArcaneStackWindow

AB = 1239700
FROST = 10181  # 寒冰箭
SID = 400573


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def make_fields(stamp, bits, reading_spell):
    def spell(sid, key):
        return {'kind': 'spell', 'id': sid, 'key': key, 'learned': True,
                'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                                 'cooldown_ready': True, 'loss_control_clear': True}}
    actions = [spell(AB, 1), spell(FROST, 2)]
    return {
        '观察帧时间': stamp, '战斗': 1, '移动': 0,
        '采集帧身份': {'session': 7, 'tick': 1},
        '环境观察原始页': {0: 2, 2: 12 * 64 + 12, 3: 0, 10: 0},
        'CDM观察': [],
        '动作目录': actions,
        '技能属性目录': {a['id']: {'spellID': a['id'], 'source': 'C_SpellBook', 'passive': False}
                          for a in actions},
        '奥冲观察': {'CDM层数阈值': list(bits), '来源': 'NATIVE_VISUAL', '质量': 'OBSERVATION_ONLY'},
        '生命周期观察': {'质量': 'PUBLIC',
                    '当前施法': {'quality': 'PUBLIC', 'kind': 'cast', 'spellID': reading_spell,
                             'startMS': 100000, 'endMS': 102000}},
    }


def build_workbench(app, tmp_path, fields):
    w = Workbench(tmp_path, observe=False)
    rows = {
        1: {'spellID': AB, 'enabled': True,
            'strategies': {1: {'mode': 'use', 'conditions': {1: {
                'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2}}}}},
        2: {'spellID': FROST, 'enabled': True},
    }
    w.dispatch_kind = 'priority'
    w.priority_active = True
    w.priority_config = ('MAGE', 'single', rows, 'MAGE:base')
    w.priority_group_consumed = set()
    w.arcane_stack_window = ArcaneStackWindow()
    w.arcane_stack_window.observe(fields)  # 真值 1 层
    w.latest_fields = fields
    return w


def close(w):
    w.workspace.saved = __import__('copy').deepcopy(w.workspace.data)
    w.close()


def test_一层读奥冲二_候选奥冲三被换成寒冰箭(app, tmp_path):
    fields = make_fields(time.monotonic(), (True, False, False, False), AB)  # 1 层，读奥冲
    w = build_workbench(app, tmp_path, fields)
    candidate = {'index': 1, 'spellID': AB, 'key': 1, 'binding': 'Q', 'group': False}
    try:
        result, row, info = w._arcane_predispatch_gate(fields, time.monotonic(), candidate, {'index': 1, 'group': False})
        assert result['spellID'] == FROST, (result, row)
        assert row['spellID'] == FROST
        assert info['group'] is False
    finally:
        close(w)


def test_零层读奥冲一_候选奥冲二放行(app, tmp_path):
    fields = make_fields(time.monotonic(), (False, False, False, False), AB)  # 0 层，读奥冲
    w = build_workbench(app, tmp_path, fields)
    candidate = {'index': 1, 'spellID': AB, 'key': 1, 'binding': 'Q', 'group': False}
    try:
        result, row, info = w._arcane_predispatch_gate(fields, time.monotonic(), candidate, {'index': 1, 'group': False})
        assert result['spellID'] == AB  # 前瞻 1 < 2，放行
        assert row is None  # 未触发门槛
    finally:
        close(w)


def test_达上限且无替代技能_放弃预派不放第三发奥冲(app, tmp_path):
    from arcane_stack_window import ArcaneStackWindow
    fields = make_fields(time.monotonic(), (True, False, False, False), AB)  # 1 层
    w = Workbench(tmp_path, observe=False)
    rows = {1: {'spellID': AB, 'enabled': True,
                'strategies': {1: {'mode': 'use', 'conditions': {1: {
                    'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2}}}}}}
    w.dispatch_kind = 'priority'
    w.priority_active = True
    w.priority_config = ('MAGE', 'single', rows, 'MAGE:base')
    w.priority_group_consumed = set()
    w.arcane_stack_window = ArcaneStackWindow()
    w.arcane_stack_window.observe(fields)
    w.latest_fields = fields
    candidate = {'index': 1, 'spellID': AB, 'key': 1, 'binding': 'Q', 'group': False}
    try:
        result = w._arcane_predispatch_gate(fields, time.monotonic(), candidate, {'index': 1, 'group': False})
        assert result is None  # 没有下一技能 → 放弃预派，绝不预派第 3 发奥冲
    finally:
        close(w)


def test_候选已是寒冰箭_门槛不干预(app, tmp_path):
    fields = make_fields(time.monotonic(), (True, False, False, False), AB)  # 1 层
    w = build_workbench(app, tmp_path, fields)
    candidate = {'index': 2, 'spellID': FROST, 'key': 2, 'binding': 'W', 'group': False}
    try:
        result, row, info = w._arcane_predispatch_gate(fields, time.monotonic(), candidate, {'index': 2, 'group': False})
        assert result['spellID'] == FROST
        assert row is None  # 候选非奥冲，门槛不介入
    finally:
        close(w)


def test_18秒到期抑制态_前瞻门槛也排除奥冲(app, tmp_path):
    """回归：到期后真值锁 0，前瞻 predicted=0+读寒冰箭=0<cap。
    若门槛只看 predicted 会放行奥冲；抑制态必须强制排除。"""
    start = time.monotonic() - 20.0
    fields = make_fields(start, (True, True, True, True), FROST)  # 4层开窗，读寒冰箭
    w = Workbench(tmp_path, observe=False)
    rows = {
        1: {'spellID': AB, 'enabled': True,
            'strategies': {1: {'mode': 'use', 'conditions': {1: {
                'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2}}}}},
        2: {'spellID': FROST, 'enabled': True},
    }
    w.dispatch_kind = 'priority'
    w.priority_active = True
    w.priority_config = ('MAGE', 'single', rows, 'MAGE:base')
    w.priority_group_consumed = set()
    w.arcane_stack_window = ArcaneStackWindow()
    w.arcane_stack_window.observe(fields)  # 开窗于 start
    fresh = make_fields(time.monotonic(), (True, True, True, True), FROST)  # 20 秒后，仍报4层
    w.arcane_stack_window.observe(fresh)  # 到期清零 + 抑制
    w.latest_fields = fresh
    assert w.arcane_stack_window.value() == 0
    assert w.arcane_stack_window.is_suppressed() is True
    candidate = {'index': 1, 'spellID': AB, 'key': 1, 'binding': 'Q', 'group': False}
    try:
        result, row, info = w._arcane_predispatch_gate(fresh, time.monotonic(), candidate,
                                                       {'index': 1, 'group': False})
        assert result['spellID'] == FROST  # 抑制态：奥冲被排除，落到寒冰箭
        assert row['spellID'] == FROST
    finally:
        close(w)
