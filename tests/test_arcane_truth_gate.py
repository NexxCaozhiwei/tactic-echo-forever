"""奥冲真值门槛：显示层与正式派发层统一（用户 2026-12-19 派发修复）。

问题回顾：门槛原先只装在预派发尾窗，导致真值 2 层时
- HUD 显示按 APL 行条件（400573 max=2）显示奥术冲击，
- 预派发按前瞻（真值+读奥冲=3）换成寒冰箭，
- 正式派发/重评又按原始 APL 回到奥冲③ —— 形成“寒冰箭闪一下就回奥冲”的循环。

修复：显示 / 正式派发 / PENDING 重算统一走真值门槛（arcane_gate_truth），
当前层数已达配置上限即排除奥冲行；预派发仍用前瞻口径（不写回真值）。
"""
import os
import sys
import time
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
root = Path(__file__).resolve().parents[1]
repo = root.parents[1]
sys.path[:0] = [str(repo), str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from arcane_stack_window import ArcaneStackWindow
from priority_preview import preview_priority

AB = 1239700
FROST = 10181
SID = 400573


def make_fields(bits, *, reading=0, stamp=None):
    def spell(sid, key):
        return {'kind': 'spell', 'id': sid, 'key': key, 'learned': True,
                'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                                 'cooldown_ready': True, 'loss_control_clear': True}}
    actions = [spell(AB, 1), spell(FROST, 2)]
    fields = {
        '观察帧时间': stamp if stamp is not None else time.monotonic(),
        '战斗': 1, '移动': 0,
        '采集帧身份': {'session': 11, 'tick': 1},
        '环境观察原始页': {0: 2, 2: 12 * 64 + 12, 3: 0, 10: 0},
        'CDM观察': [], '动作目录': actions,
        '技能属性目录': {a['id']: {'spellID': a['id'], 'source': 'C_SpellBook', 'passive': False}
                        for a in actions},
        '奥冲观察': {'CDM层数阈值': list(bits), '来源': 'NATIVE_VISUAL', '质量': 'OBSERVATION_ONLY'},
    }
    if reading:
        fields['生命周期观察'] = {
            '质量': 'PUBLIC',
            '当前施法': {'quality': 'PUBLIC', 'kind': 'cast', 'spellID': reading,
                     'startMS': 100000, 'endMS': 102000}}
    return fields


def rows(with_frost=True, *, cap=2):
    value = {1: {'spellID': AB, 'enabled': True,
                 'strategies': {1: {'mode': 'use', 'conditions': {1: {
                     'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': cap}}}}}}
    if with_frost:
        value[2] = {'spellID': FROST, 'enabled': True}
    return value


def evaluate(bits, gate, *, with_frost=True, reading=0):
    fields = make_fields(bits, reading=reading)
    window = ArcaneStackWindow()
    window.observe(fields)
    runtime = {'arcane_stack_window': window}
    if gate:
        runtime['arcane_gate_truth'] = True
    report = preview_priority(rows(with_frost), fields, time.monotonic(), runtime_state=runtime)
    return report, window


def test_真值2层_开门槛_显示与派发都排除奥冲落到寒冰箭():
    report, window = evaluate((True, True, False, False), gate=True)
    assert window.value() == 2
    assert report['candidate']['spellID'] == FROST
    arcane_trace = next(i for i in report['rows'] if i.get('spellID') == AB)
    assert '门槛' in arcane_trace['reason']


def test_真值2层_不开门槛_奥冲仍是候选_证明门槛是切换点():
    report, _ = evaluate((True, True, False, False), gate=False)
    assert report['candidate']['spellID'] == AB


def test_真值1层_开门槛_仍放行奥冲():
    report, window = evaluate((True, False, False, False), gate=True)
    assert window.value() == 1
    assert report['candidate']['spellID'] == AB


def test_真值2层_无替代技能_候选为空_不硬派奥冲():
    report, _ = evaluate((True, True, False, False), gate=True, with_frost=False)
    assert report['candidate'] is None


def test_18秒到期清零后0层_真值门槛按0层放行奥冲():
    """用户 2026-12-20 裁定：不设抑制态。到期真值 0 层按 0 层策略放行奥冲。"""
    start = time.monotonic() - 20.0
    fields = make_fields((True, True, True, True), stamp=start)
    window = ArcaneStackWindow()
    window.observe(fields)  # 4 层，开窗于 start
    fresh = make_fields((True, True, True, True), stamp=time.monotonic())
    window.observe(fresh)  # 距开窗 20 秒：到期硬清零
    assert window.value() == 0
    # 下一帧四格 NULL：战斗中沿用 0 层，无抑制态
    null_fields = make_fields((None, None, None, None), stamp=time.monotonic())
    window.observe(null_fields)
    assert window.value() == 0
    runtime = {'arcane_stack_window': window, 'arcane_gate_truth': True}
    report = preview_priority(rows(), null_fields, time.monotonic(), runtime_state=runtime)
    assert report['candidate']['spellID'] == AB  # 0 层放行奥冲


def test_显式前瞻门槛优先_不被真值门槛重复裁决():
    """预派发传显式 excluded_spell_id 时，真值标志不得覆盖它。"""
    fields = make_fields((True, False, False, False), reading=AB)  # 真值1，读奥冲→前瞻2
    window = ArcaneStackWindow()
    window.observe(fields)
    runtime = {'arcane_stack_window': window, 'arcane_gate_truth': True}
    # 真值未达上限，显式排除奥冲仍应生效（前瞻口径）
    report = preview_priority(rows(), fields, time.monotonic(), runtime_state=runtime,
                              excluded_spell_id=AB)
    assert report['candidate']['spellID'] == FROST


def test_UI只读预览面板_真值门槛与HUD一致(app, tmp_path):
    """回归：update_strategy_preview（用户可见的策略条件预览面板）必须与
    HUD/实发共用真值门槛。真值 2 层时面板当前候选应是寒冰箭而非奥冲。"""
    from PySide6.QtWidgets import QApplication
    from qt_prototype.workbench import Workbench
    _ = QApplication.instance() or QApplication([])
    fields = make_fields((True, True, False, False))  # 真值 2 层
    plan = rows()
    w = Workbench(str(tmp_path), observe=False)
    w.dispatch_kind = 'priority'
    w.priority_active = True
    w.priority_config = ('MAGE', 'single', plan, 'MAGE:base')
    w.priority_group_consumed = set()
    w.arcane_stack_window = ArcaneStackWindow()
    w.arcane_stack_window.observe(fields)
    w.latest_fields = fields
    w.selected = ('优先级推荐', 'MAGE:base', 'single', plan)
    try:
        w.update_strategy_preview()
        text = w.strategy_preview.text()
        assert '当前候选：第 2 项 · ID '+str(FROST) in text, text
        arcane_line = next(line for line in text.split('\n') if ('ID '+str(AB)) in line)
        assert 'False' in arcane_line and '门槛' in arcane_line, arcane_line
    finally:
        import copy
        w.workspace.saved = copy.deepcopy(w.workspace.data)
        w.close()


def test_四格NULL帧_预览与末次复核共用层数窗口_不因光环层数未知阻断():
    """回归：战斗中奥冲观察为 PUB_NIL 时，HUD 按窗口推荐奥术冲击，
    末次复核也必须复用同一状态构造，不能报「光环层数未知：没有连续阈值观察槽」。"""
    from condition_capabilities import CLASS_IDS
    from maintenance_dispatch import SingleAttempt
    from strategy_preview import runtime_public_state
    from maintenance_preview import evaluate_row

    fields = make_fields((None, None, None, None))
    fields.update({
        '职业': CLASS_IDS['MAGE'], '玩家存活': 1, '施法': 0,
        '采集帧身份': {'session': 11, 'tick': 1, 'observed_at': fields['观察帧时间']},
        '游戏派发控制': {'quality': 'VALID', 'revision': 1, 'permission': True,
                     'signal': True, 'intent': True, 'mode': 'auto', 'gate': 1},
        '施法事件观察': {'身份版本': 2, '序号': 1, '事件': []},
    })
    window = ArcaneStackWindow()
    window.observe(fields)
    runtime = {'arcane_stack_window': window, 'arcane_gate_truth': True}
    now = fields['观察帧时间'] + 0.01
    report = preview_priority(rows(), fields, now, runtime_state=runtime)
    assert report['candidate']['spellID'] == AB
    state = runtime_public_state(fields, now, mode='priority', runtime_state=runtime)
    assert state['aura_stacks'][SID]['value'] == 0
    assert evaluate_row(rows()[1], state)[0] is True
    run = SingleAttempt()
    assert run.arm_priority(rows(), 'MAGE')
    decision = run.choose(fields, fields['动作目录'], now, runtime_state=runtime)
    assert decision is not None and decision.spell_id == AB, run.reason


@pytest.fixture(scope='module')
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
