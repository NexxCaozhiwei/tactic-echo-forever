"""奥冲 18 秒窗口 + 预派发前瞻门槛测试（2026-12-18 裁定）。

覆盖：
- 首次 debuff 开窗、18 秒无条件清零、期间层数变化不刷新锚点；
- 四格 NULL 战斗中沿用、脱战/起步按 0，NULL 不刷新锚点；
- 4 层如实读取、会话切换重置；
- public_state 用窗口快照覆盖 400573，配置槽不再兜底；
- 前瞻门槛把 1 层读奥冲②时的奥冲③候选换成下一个非奥冲技能（用户第 3 条设想）；
- preview_priority 的 excluded_spell_id 排除指定行。
"""
import os
import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from arcane_stack_window import ArcaneStackWindow, predicted_stack, predispatch_cap
from strategy_preview import public_state
from maintenance_preview import condition
from strategy_validation import clean_condition

SID = 400573
AB = 1239700
RANGE_COND = clean_condition({'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2})


def make_fields(bits, stamp, *, combat=1, session=7, aura_rows=None):
    fields = {
        '战斗': combat, '职业': 3, '观察帧时间': stamp,
        '采集帧身份': {'session': session, 'tick': 1},
        '奥冲观察': {'CDM层数阈值': list(bits), '来源': 'NATIVE_VISUAL', '质量': 'OBSERVATION_ONLY'},
    }
    if aura_rows is not None:
        fields['光环观察'] = aura_rows
    return fields


def config_rows(values, stamp):
    rows = []
    for threshold, value in enumerate(values, 1):
        rows.append({'spellID': SID, 'threshold': threshold, 'condition': 'threshold',
                     'unit': 'player', 'filter': 'HARMFUL', 'enabled': True, 'reason_code': 9,
                     'value': value, 'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY',
                     'observed_at': stamp})
    return rows


# ---------- 窗口状态机 ----------

def test_首次一层开窗_18秒到期无条件清零():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, False, False, False), 100.0))
    assert window.value() == 1
    assert window.current()['window_start'] == 100.0
    window.observe(make_fields((True, True, True, True), 117.9))
    assert window.value() == 4
    assert window.current()['window_start'] == 100.0  # 锚点未被刷新
    window.observe(make_fields((True, True, True, True), 118.0))
    assert window.value() == 0  # 即使四格仍报 4 层，18 秒点强制清零
    assert window.current()['window_start'] is None


def test_窗口内层数变化不刷新锚点():
    window = ArcaneStackWindow()
    for t, bits in [(10.0, (True, False, False, False)),
                    (12.0, (True, True, False, False)),
                    (15.0, (True, True, True, True))]:
        window.observe(make_fields(bits, t))
    assert window.value() == 4
    assert window.current()['window_start'] == 10.0


def test_四格全false关窗():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, False, False), 5.0))
    window.observe(make_fields((False, False, False, False), 6.0))
    assert window.value() == 0
    assert window.current()['window_start'] is None


def test_null战斗中沿用且脱战按0():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, True, False), 20.0, combat=1))  # 3 层
    window.observe(make_fields((None, None, None, None), 21.0, combat=1))
    assert window.value() == 3  # 战斗中沿用
    assert window.current()['window_start'] == 20.0  # NULL 不刷新锚点
    window.observe(make_fields((None, None, None, None), 22.0, combat=0))
    assert window.value() == 0  # 脱战按 0


def test_会话切换重置():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, True, True), 30.0, session=1))
    assert window.value() == 4
    window.observe(make_fields((True, False, False, False), 30.1, session=2))
    assert window.value() == 1
    assert window.current()['window_start'] == 30.1


def test_来源质量不符视为未检测():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, True, True), 40.0))
    bad = make_fields((True, False, False, False), 40.1)
    bad['奥冲观察']['质量'] = 'PUBLIC'
    window.observe(bad)
    assert window.value() == 4  # 战斗中沿用上次层数


# ---------- 状态覆盖 ----------

def test_public_state_用窗口覆盖配置槽():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, True, False), 50.0))  # 真值 3 层
    fields = make_fields((True, True, True, False), 50.5,
                         aura_rows=config_rows([False] * 4, 50.5))  # 配置槽全假=0
    state = public_state(fields, 50.5, mode='priority', arcane_stack_window=window)
    assert state['aura_stacks'][SID]['value'] == 3
    result, reason = condition(RANGE_COND, {'spellID': AB}, state)
    assert result is False  # 3 层不命中 0..2


def test_public_state_窗口清零后即使四格仍报高层仍为0():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, True, True), 100.0))
    window.observe(make_fields((True, True, True, True), 118.0))  # 到期清零
    fields = make_fields((True, True, True, True), 118.1)
    state = public_state(fields, 118.1, mode='priority', arcane_stack_window=window)
    assert state['aura_stacks'][SID]['value'] == 0
    result, _ = condition(RANGE_COND, {'spellID': AB}, state)
    assert result is True  # 0 层命中


# ---------- 前瞻与门槛 ----------

def test_前瞻层数_在读奥冲加一():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, False, False, False), 60.0))  # 1 层
    assert predicted_stack(window, AB, AB) == 2  # 在读奥冲 → 1+1
    assert predicted_stack(window, 1240047, AB) == 1  # 在读冰枪 → 1


def test_门槛配置解析():
    rows = {
        1: {'spellID': AB, 'enabled': True,
            'strategies': {'use': {'conditions': {'a': {'kind': 'auraPresence',
                 'spellID': SID, 'min': 0, 'max': 2}}}}},
        2: {'spellID': 1240047, 'enabled': True, 'strategies': {}},
    }
    assert predispatch_cap(rows) == (2, AB)


def test_预览排除奥冲行后落到下一技能():
    from priority_preview import preview_priority

    def spell(sid, key):
        return {'kind': 'spell', 'id': sid, 'key': key, 'learned': True,
                'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                                 'cooldown_ready': True, 'loss_control_clear': True}}

    rows = {
        1: {'spellID': AB, 'enabled': True,
            'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'auraPresence',
                 'spellID': SID, 'min': 0, 'max': 2}}}}},
        2: {'spellID': 1240047, 'enabled': True},
    }
    actions = [spell(AB, 1), spell(1240047, 2)]
    fields = make_fields((True, False, False, False), 70.0)  # 真值 1 层
    fields['环境观察原始页'] = {0: 2, 2: 12 * 64 + 12, 3: 0, 10: 0}
    fields['CDM观察'] = []
    fields['动作目录'] = actions
    fields['技能属性目录'] = {a['id']: {'spellID': a['id'], 'source': 'C_SpellBook', 'passive': False}
                              for a in actions}
    runtime = {'arcane_stack_window': ArcaneStackWindow()}
    runtime['arcane_stack_window'].observe(fields)
    normal = preview_priority(rows, fields, 70.0, runtime_state=runtime)
    assert normal['candidate']['spellID'] == AB, normal
    gated = preview_priority(rows, fields, 70.0, runtime_state=runtime, excluded_spell_id=AB)
    assert gated['candidate']['spellID'] == 1240047, gated


# ---------- 18 秒到期后无抑制态（2026-12-20 用户裁定） ----------

def test_到期清零后四格NULL按0层_按0层策略放行奥冲():
    from arcane_stack_window import arcane_excluded_spell
    rows = {
        1: {'spellID': AB, 'enabled': True,
            'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'auraPresence',
                 'spellID': SID, 'min': 0, 'max': 2}}}}},
    }
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, True, False), 100.0))  # 开窗 3 层
    window.observe(make_fields((True, True, True, False), 118.0))  # 到期清零
    assert window.value() == 0
    # 到期后战斗中四格 NULL：沿用 0 层，不再有抑制态锁定
    window.observe(make_fields((None, None, None, None), 119.0, combat=1))
    assert window.value() == 0
    assert arcane_excluded_spell(rows, window) is None  # 0 层放行奥冲
    assert arcane_excluded_spell(rows, window, prediction=True, reading_spell_id=None) is None


def test_到期清零后四格真0层_按0层策略放行奥冲():
    from arcane_stack_window import arcane_excluded_spell
    rows = {
        1: {'spellID': AB, 'enabled': True,
            'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'auraPresence',
                 'spellID': SID, 'min': 0, 'max': 2}}}}},
    }
    window = ArcaneStackWindow()
    window.observe(make_fields((True, True, False, False), 100.0))
    window.observe(make_fields((False, False, False, False), 101.0))  # 光环真实结束
    assert window.value() == 0
    assert arcane_excluded_spell(rows, window) is None


def test_到期清零后四格仍报高层_视为新debuff重开窗口():
    window = ArcaneStackWindow()
    window.observe(make_fields((True, False, False, False), 100.0))  # 开窗
    window.observe(make_fields((True, True, True, True), 118.0))     # 到期点，仍报4层
    assert window.value() == 0  # 到期本帧硬清零
    assert window.current()['window_start'] is None
    # 无抑制态：下一帧若四格仍报高层，按新 debuff 重新开窗
    window.observe(make_fields((True, True, True, True), 118.1))
    assert window.value() == 4
    assert window.current()['window_start'] == 118.1


def test_到期点四格UNKNOWN_仍按帧时间硬清零_不会永久沿用4层():
    """四格 UNKNOWN 时到期判断不能失效，否则 0-4 配置下奥冲会被永久门槛排除。"""
    from arcane_stack_window import arcane_excluded_spell
    rows = {
        1: {'spellID': AB, 'enabled': True,
            'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'auraPresence',
                 'spellID': SID, 'min': 0, 'max': 4}}}}},
    }
    window = ArcaneStackWindow()
    window.observe(make_fields((True, False, False, False), 100.0))  # 开窗
    window.observe(make_fields((True, True, True, True), 110.0))     # 4 层
    assert window.value() == 4
    assert arcane_excluded_spell(rows, window) == AB
    # 四格在 18 秒前变 UNKNOWN，战斗中沿用 4 层
    window.observe(make_fields((None, None, None, None), 115.0, combat=1))
    assert window.value() == 4
    assert window.current()['window_start'] == 100.0
    # 到期点四格仍为 UNKNOWN：必须按帧时间硬清零
    window.observe(make_fields((None, None, None, None), 118.0, combat=1))
    assert window.value() == 0
    assert window.current()['window_start'] is None
    window.observe(make_fields((None, None, None, None), 119.0, combat=1))
    assert window.value() == 0
    assert arcane_excluded_spell(rows, window) is None
    assert arcane_excluded_spell(rows, window, prediction=True, reading_spell_id=None) is None
