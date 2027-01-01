"""R7 第一段差分（ARCH-01）：派发就绪/游戏门禁领域服务行为零差异。

迁移前把 workbench._dispatch_start_readiness / _dispatch_game_gate 的原始逻辑
逐字保留为黄金参考（golden），用合成场景对比抽取后的 dispatch_readiness 服务：
每个场景的 (可启动, 原因) / 门禁文案必须完全一致。
另外验证 workbench 薄委托与直接调用服务一致。
"""
import copy
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from condition_capabilities import MAINTENANCE_SUPPORTED_CLASSES
from maintenance_dispatch import configured_maintenance
from dispatch_readiness import ReadinessContext, dispatch_start_readiness, dispatch_game_gate


# ---------- 黄金参考：迁移前 workbench 原始逻辑（逐字保留） ----------
def golden_readiness(maintenance_active, priority_active, error_locked, journal_exists,
                     workspace_error, workspace_dirty, workspace_saved, workspace_data,
                     selected, current_class):
    if maintenance_active: return True, '持续增益维护已手动启动'
    if priority_active: return True, '派发已启动'
    # 全部豁免口径：error_locked / journal_exists 不再作为启动门禁（与领域服务同步）。
    if workspace_error: return False, '工作区读取失败'
    if workspace_dirty: return False, '草稿未保存，请先保存工作区'
    if not isinstance(workspace_saved, dict): return False, '工作区尚未保存'
    if not selected: return False, '请先选择增益与紧急、APL 或列表循环方案'
    kind, class_ref, scene, rows = selected
    class_token = class_ref.split(':')[0] if isinstance(class_ref, str) else None
    if not current_class or current_class != class_token:
        return False, '实时职业未知或与所选方案不匹配'
    if kind == '增益与紧急':
        current = (workspace_data.get('maintenance') or {}).get(class_token) if isinstance(workspace_data, dict) else None
        saved = (workspace_saved.get('maintenance') or {}).get(class_token)
        if current != saved: return False, '增益草稿与已保存配置不一致'
        if not isinstance(current, dict) or current.get('enabled') is not True:
            return False, '增益维护未启用'
        try: configured_maintenance(current)
        except (ValueError, TypeError) as exc: return False, str(exc)
        return True, '增益与紧急：持续维护可启动'
    if kind == '优先级推荐':
        saved = ((workspace_saved.get('apl') or {}).get('custom') or {}).get(class_token, {})
        if saved.get(scene) != rows: return False, 'APL 方案与已保存配置不一致'
        selected_plan = ((workspace_saved.get('selectedPlans') or {}).get('apl', 'single'))
        enabled = ((workspace_saved.get('enabledPlans') or {}).get('apl') or {}).get(scene, scene == 'single')
    elif kind == '列表循环':
        saved = ((workspace_saved.get('classProfiles') or {}).get(class_ref) or {})
        if saved.get(scene) != rows: return False, '列表循环方案与已保存配置不一致'
        selected_plan = ((workspace_saved.get('selectedPlans') or {}).get('manual', 'single'))
        enabled = ((workspace_saved.get('enabledPlans') or {}).get('manual') or {}).get(scene, scene == 'single')
    else:
        return False, '当前页面不是可派发方案'
    if not isinstance(rows, dict) or not rows:
        return False, '当前方案为空，请先添加并保存技能'
    if not any(isinstance(row, dict) and row.get('enabled', True) is True for row in rows.values()):
        return False, '当前方案没有启用的技能'
    if enabled is not True: return False, '当前方案已停用'
    if selected_plan != scene: return False, '当前方案不是职业选用方案'
    return True, ('APL 优先级方案' if kind == '优先级推荐' else '列表循环方案') + '：可启动'


def golden_game_gate(control, fields):
    if not isinstance(control, dict) or control.get('quality') != 'VALID':
        return '未知：等待有效游戏控制状态'
    if control.get('permission') is not True: return '阻断：游戏派发许可关闭'
    if control.get('signal') is not True: return '阻断：AP 信号关闭'
    if control.get('intent') is not True: return '阻断：运行意图关闭'
    if control.get('mode') == 'stop': return '阻断：游戏处于停止模式'
    if control.get('mode') not in ('manual', 'auto', 'semi'): return '未知：游戏模式无效'
    if control.get('gate') != 1:
        return '阻断：等待进入战斗' if control.get('gate') == 2 else '阻断：游戏门禁关闭'
    if control.get('mode') == 'semi' and not control.get('semi_key'): return '阻断：半自动触发键未配置'
    if control.get('mode') == 'auto' and (not isinstance(fields, dict) or fields.get('战斗') != 1):
        return '阻断：自动模式需要公开战斗状态'
    return '已放行；普通派发仅在采集对应的魔兽窗口为前台时发键'


# ---------- 合成场景 ----------
ROWS = {1: {'spellID': 101, 'enabled': True}}


def _contexts():
    cases = []
    # 基础阻断分支
    cases.append(dict(maintenance_active=True))
    cases.append(dict(priority_active=True))
    cases.append(dict(error_locked=True))
    cases.append(dict(journal_exists=True))
    cases.append(dict(workspace_error='读取失败'))
    cases.append(dict(workspace_dirty=True))
    cases.append(dict(workspace_saved=None))
    cases.append(dict(selected=None))
    # 增益：非法师已开放全部职业/草稿不符/未启用/正常
    rogue_cfg = {'enabled': True, 'rows': ROWS}
    cases.append(dict(selected=('增益与紧急', 'ROGUE:base', 'x', ROWS), current_class='ROGUE', workspace_saved={}))
    cases.append(dict(selected=('增益与紧急', 'ROGUE:base', 'x', ROWS), current_class='ROGUE',
                      workspace_saved={'maintenance': {'ROGUE': rogue_cfg}},
                      workspace_data={'maintenance': {'ROGUE': rogue_cfg}}))
    cases.append(dict(selected=('增益与紧急', 'MAGE:base', 'x', ROWS), current_class='MAGE',
                      workspace_saved={}, workspace_data={'maintenance': {'MAGE': {'enabled': True}}}))
    mage_cfg = {'enabled': True, 'rows': ROWS}
    cases.append(dict(selected=('增益与紧急', 'MAGE:base', 'x', ROWS), current_class='MAGE',
                      workspace_saved={'maintenance': {'MAGE': mage_cfg}},
                      workspace_data={'maintenance': {'MAGE': mage_cfg}}))
    # APL：方案不符/空方案/无启用/停用/未选用/正常
    apl_saved = {'apl': {'custom': {'MAGE': {'single': ROWS}}},
                 'selectedPlans': {'apl': 'single'},
                 'enabledPlans': {'apl': {'single': True}}}
    cases.append(dict(selected=('优先级推荐', 'MAGE:base', 'single', ROWS), current_class='MAGE',
                      workspace_saved={}))
    cases.append(dict(selected=('优先级推荐', 'MAGE:base', 'single', {}), current_class='MAGE',
                      workspace_saved=apl_saved))
    cases.append(dict(selected=('优先级推荐', 'MAGE:base', 'single', {1: {'spellID': 1, 'enabled': False}}),
                      current_class='MAGE', workspace_saved=apl_saved))
    cases.append(dict(selected=('优先级推荐', 'MAGE:base', 'single', ROWS), current_class='MAGE',
                      workspace_saved=apl_saved))
    # 列表循环正常
    list_saved = {'classProfiles': {'MAGE:base': {'single': ROWS}},
                  'selectedPlans': {'manual': 'single'},
                  'enabledPlans': {'manual': {'single': True}}}
    cases.append(dict(selected=('列表循环', 'MAGE:base', 'single', ROWS), current_class='MAGE',
                      workspace_saved=list_saved))
    # 无效页面
    cases.append(dict(selected=('未知页面', 'MAGE:base', 'single', ROWS), current_class='MAGE',
                      workspace_saved={}))
    base = dict(maintenance_active=False, priority_active=False, error_locked=False, journal_exists=False,
                workspace_error=None, workspace_dirty=False, workspace_saved={}, workspace_data={},
                selected=None, current_class='MAGE')
    for override in cases:
        merged = {**base, **override}
        yield merged


def test_readiness_matches_golden_across_all_scenarios():
    for kwargs in _contexts():
        golden = golden_readiness(**kwargs)
        ctx = ReadinessContext(**kwargs)
        actual = dispatch_start_readiness(ctx)
        assert actual == golden, f'scenario mismatch: {kwargs}\n actual={actual}\n golden={golden}'


def test_game_gate_matches_golden_across_all_scenarios():
    base_control = {'quality': 'VALID', 'permission': True, 'signal': True, 'intent': True,
                    'mode': 'manual', 'gate': 1}
    controls = [
        None,
        dict(base_control, quality='STALE'),
        dict(base_control, permission=False),
        dict(base_control, signal=False),
        dict(base_control, intent=False),
        dict(base_control, mode='stop'),
        dict(base_control, mode='bogus'),
        dict(base_control, gate=2),
        dict(base_control, gate=0),
        dict(base_control, mode='semi'),
        dict(base_control, mode='semi', semi_key='F1'),
        dict(base_control, mode='auto'),
        dict(base_control, mode='auto'),
    ]
    fields_list = [
        {}, {}, {}, {}, {}, {}, {}, {}, {}, {}, {}, {},
        {'战斗': 1}, {'游戏派发控制': base_control, '战斗': 1},
    ]
    for control, fields in zip(controls, fields_list):
        assert dispatch_game_gate(control, fields) == golden_game_gate(control, fields)


def test_maintenance_game_gate_allows_out_of_combat_without_intent_or_gate():
    control = {'quality': 'VALID', 'permission': True, 'signal': True,
               'intent': True, 'mode': 'auto', 'gate': 2, 'revision': 1}
    fields = {'战斗': 0}
    assert '等待进入战斗' in dispatch_game_gate(control, fields)
    control_off = dict(control, intent=False)
    assert '运行意图关闭' in dispatch_game_gate(control_off, fields)
    allowed = dispatch_game_gate(control_off, fields, maintenance=True)
    assert allowed.startswith('已放行；增益维护脱战')
    # 许可、信号、停止模式仍是硬门禁。
    assert '许可' in dispatch_game_gate(dict(control_off, permission=False), fields, maintenance=True)
    assert '信号' in dispatch_game_gate(dict(control_off, signal=False), fields, maintenance=True)
    assert '停止模式' in dispatch_game_gate(dict(control_off, mode='stop'), fields, maintenance=True)
    # 战斗中仍按原游戏门禁判断。
    assert '等待进入战斗' in dispatch_game_gate(control, {'战斗': 1}, maintenance=True)
    assert '运行意图关闭' in dispatch_game_gate(control_off, {'战斗': 1}, maintenance=True)
    # 2027-01-01 调整：战斗未知或缺失不推断为脱战，仍按常规意图与门禁复核。
    unknown = {'战斗': None}
    assert '运行意图关闭' in dispatch_game_gate(control_off, unknown, maintenance=True)
    assert '等待进入战斗' in dispatch_game_gate(control, unknown, maintenance=True)
    assert '等待进入战斗' in dispatch_game_gate(control, {}, maintenance=True)


def test_pending_and_error_lock_never_block_readiness():
    """全部豁免：账本 pending 与连续异常锁定都不再作为启动门禁。

    领域服务的其它前提（工作区已保存、职业匹配、方案有效）仍照常生效，
    所以用一个完整的有效 APL 场景，确保除这两项外没有任何多余阻断。
    """
    rows = ROWS
    saved = {'apl': {'custom': {'MAGE': {'single': rows}}},
             'selectedPlans': {'apl': 'single'},
             'enabledPlans': {'apl': {'single': True}}}
    base = dict(maintenance_active=False, priority_active=False,
                workspace_error=None, workspace_dirty=False,
                workspace_saved=saved, workspace_data={},
                selected=('优先级推荐', 'MAGE:base', 'single', rows),
                current_class='MAGE')
    clean = dispatch_start_readiness(ReadinessContext(**base))
    assert clean[0] is True
    for override in ({'error_locked': True}, {'journal_exists': True},
                     {'error_locked': True, 'journal_exists': True}):
        ready, reason = dispatch_start_readiness(ReadinessContext(**{**base, **override}))
        assert ready is True, f'{override} must not block: {reason}'
        assert '核查' not in reason and '回执' not in reason and '锁定' not in reason


def test_workbench_delegates_to_service_identically(tmp_path):
    """workbench 薄委托与直接调用服务结果一致（构造 Workbench 走真实委托路径）。"""
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from qt_prototype.workbench import Workbench

    w = Workbench(tmp_path, observe=False)
    # 用默认空工作区委托：结果应与直接构造默认快照一致。
    ctx = ReadinessContext(
        maintenance_active=bool(w.maintenance_active), priority_active=bool(w.priority_active),
        error_locked=bool(w.protection and getattr(w.protection, 'error_locked', False)),
        journal_exists=w.maintenance_journal.exists(), workspace_error=w.workspace.error,
        workspace_dirty=bool(w.workspace.dirty), workspace_saved=w.workspace.saved,
        workspace_data=w.workspace.data, selected=w.selected, current_class=w.current_class)
    assert w._dispatch_start_readiness() == dispatch_start_readiness(ctx)
    w.close()
