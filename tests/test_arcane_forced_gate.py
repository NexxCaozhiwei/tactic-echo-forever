"""强制候选复核 / 技能组回落路径的奥冲真值门槛回归。

背景：forced 候选（停止宏 followup / 读条尾部 intent）封存后跨 0.75 秒复核窗，
期间真值层数可能变化；技能组完成也会回落到普通 APL 重新 arm_priority。
这两条路径的 runtime 必须带真值门槛，否则复核时奥冲会越限派发，与 HUD 显示分叉。
"""
import os
import re
import sys
import time
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from arcane_stack_window import ArcaneStackWindow
from priority_preview import preview_priority

AB = 1239700
FROST = 10181
SID = 400573


def spell(sid, key):
    return {'kind': 'spell', 'id': sid, 'key': key, 'learned': True,
            'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                             'cooldown_ready': True, 'loss_control_clear': True}}


def make_fields(bits, stamp=None):
    stamp = stamp if stamp is not None else time.monotonic()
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
    }


def forced_runtime(window):
    """模拟 workbench.py 4412-4419 强制候选复核的 runtime 构造。"""
    return {'priority_usage_counts': {}, 'group_consumed': set(),
            'arcane_stack_window': window, 'arcane_gate_truth': True}


def test_强制候选复核_真值2层_奥冲被排除():
    """forced 候选是奥冲行、真值 2 层达 cap：复核必须排除奥冲，不再复核出第三发。"""
    fields = make_fields((True, True, False, False))  # 2 层
    window = ArcaneStackWindow(); window.observe(fields)
    assert window.value() == 2
    arcane_row = {1: {'spellID': AB, 'enabled': True, 'behavior': {'preempt': True},
                      'strategies': {1: {'mode': 'use', 'conditions': {1: {
                          'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2}}}}}}
    report = preview_priority(arcane_row, fields, time.monotonic(),
                              runtime_state=forced_runtime(window))
    assert report['candidate'] is None  # 达上限且无替代 → 放弃该强制派发


def test_强制候选复核_真值2层_有替代落寒冰箭():
    """forced 复核有非奥冲替代时，落到寒冰箭而非奥冲。"""
    fields = make_fields((True, True, False, False))  # 2 层
    window = ArcaneStackWindow(); window.observe(fields)
    rows = {1: {'spellID': AB, 'enabled': True,
                'strategies': {1: {'mode': 'use', 'conditions': {1: {
                    'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2}}}}},
            2: {'spellID': FROST, 'enabled': True}}
    report = preview_priority(rows, fields, time.monotonic(),
                              runtime_state=forced_runtime(window))
    assert report['candidate']['spellID'] == FROST


def test_强制候选复核_18秒到期清零后0层按0层放行奥冲():
    """用户 2026-12-20 裁定：不设抑制态。到期真值 0 层按 0 层策略放行奥冲。"""
    start = time.monotonic() - 20.0
    fields = make_fields((True, True, True, True), stamp=start)  # 4 层开窗
    window = ArcaneStackWindow(); window.observe(fields)
    fresh = make_fields((True, True, True, True))  # 20 秒后
    window.observe(fresh)  # 到期本帧硬清零
    assert window.value() == 0
    # 下一帧四格 NULL（观察失效）：战斗中沿用 0 层，无抑制态
    null_fields = make_fields((None, None, None, None))
    window.observe(null_fields)
    assert window.value() == 0
    arcane_row = {1: {'spellID': AB, 'enabled': True,
                      'strategies': {1: {'mode': 'use', 'conditions': {1: {
                          'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2}}}}}}
    report = preview_priority(arcane_row, null_fields, time.monotonic(),
                              runtime_state=forced_runtime(window))
    assert report['candidate']['spellID'] == AB


def test_强制候选复核_未达上限_奥冲正常放行():
    """门槛未触发时不得误伤：真值 1 层的强制奥冲仍可复核放行。"""
    fields = make_fields((True, False, False, False))  # 1 层
    window = ArcaneStackWindow(); window.observe(fields)
    arcane_row = {1: {'spellID': AB, 'enabled': True,
                      'strategies': {1: {'mode': 'use', 'conditions': {1: {
                          'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2}}}}}}
    report = preview_priority(arcane_row, fields, time.monotonic(),
                              runtime_state=forced_runtime(window))
    assert report['candidate']['spellID'] == AB


def test_强制候选复核_寒冰箭不受门槛影响():
    fields = make_fields((True, True, False, False))  # 2 层
    window = ArcaneStackWindow(); window.observe(fields)
    frost_row = {1: {'spellID': FROST, 'enabled': True}}
    report = preview_priority(frost_row, fields, time.monotonic(),
                              runtime_state=forced_runtime(window))
    assert report['candidate']['spellID'] == FROST


# ---- 结构回归：确保两处派发路径的门槛注入不被回退 ----

def test_源码_强制候选与技能组回落均注入真值门槛():
    src = (root / 'tactic_echo_console' / 'qt_prototype' / 'workbench.py').read_text(encoding='utf-8')
    # 强制候选复核块：从封存 forced['row'] 到读取 selected 之间必须注入门槛
    m = re.search(r"priority_rows=\{1:copy\.deepcopy\(forced\['row'\]\)\}(.*?)selected=selection\.get\('candidate'\)",
                  src, re.S)
    assert m, '未找到强制候选复核块'
    block = m.group(1)
    assert "runtime['arcane_gate_truth']=True" in block, '强制候选复核缺真值门槛'
    assert "runtime['arcane_stack_window']=self.arcane_stack_window" in block, '强制候选复核缺窗口'

    # 技能组完成回落到普通 APL：arm_priority(priority_rows...) 之后的 runtime 必须注入门槛
    m2 = re.search(r"if not self\.priority_run\.arm_priority\(priority_rows,self\.priority_config\[0\]\):"
                   r"(.*?)elif group_status=='STOPPED':", src, re.S)
    assert m2, '未找到技能组完成回落块'
    block2 = m2.group(1)
    assert "runtime['arcane_gate_truth']=True" in block2, '技能组回落缺真值门槛'
    assert "runtime['arcane_stack_window']=self.arcane_stack_window" in block2, '技能组回落缺窗口'
