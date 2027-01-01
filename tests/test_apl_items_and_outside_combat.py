"""主工作台仅保留 APL／列表：物品／宏条目、脱战可用高级选项与新增条件接入。"""
import copy
import json
import os
import sys
from pathlib import Path
import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from bridge import encode
from qt_prototype.workspace import Workspace
from qt_prototype.workbench import Workbench
from condition_capabilities import is_mode_value_supported, creatable_kinds
from dispatch_readiness import dispatch_game_gate, dispatch_mode_auto_action
from maintenance_dispatch import SingleAttempt
from priority_preview import preview_priority
from plan_model import set_behavior
from strategy_validation import clean_behavior

@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def _workspace_with_maintenance(tmp_path):
    data = {'maintenance': {'MAGE': {'enabled': True, 'rows': {1: {'spellID': 10157}}}},
            'classProfiles': {'MAGE:base': {'single': {1: {'spellID': 10157}}}},
            'apl': {'schema': 3, 'template': 'custom', 'custom': {'MAGE': {'single': {1: {'spellID': 10157}}}}},
            'planNames': {}, 'selectedPlans': {'manual': 'single', 'apl': 'single'},
            'enabledPlans': {'manual': {'single': True}, 'apl': {'single': True}}}
    path = tmp_path / 'workspace.json'
    path.write_text(json.dumps({'version': 1, 'workspace_name': 'Qt 工作区', 'imported': encode(data)}), encoding='utf-8')
    return path


def test_workspace_ignores_and_clears_maintenance_section(tmp_path):
    path = _workspace_with_maintenance(tmp_path)
    ws = Workspace(path)
    assert ws.error is None
    assert 'maintenance' not in ws.data
    assert set(plan[0] for plan in ws.plans()) == {'优先级推荐', '列表循环'}
    ws.save()
    assert 'maintenance' not in Workspace(path).data


def test_workbench_only_exposes_apl_and_list_plans(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    w.current_class = 'MAGE'
    w.browse = 'MAGE'
    w.refresh_plans()
    assert {plan[0] for plan in w.plans} == {'优先级推荐', '列表循环'}
    assert not hasattr(w, 'maintenance_start')
    assert not hasattr(w, 'maintenance_priority_check')
    assert not hasattr(w, 'maintenance_diagnostic')
    with pytest.raises(ValueError, match='入口已移除'):
        w.arm_maintenance()
    w.workspace.saved = copy.deepcopy(w.workspace.data)
    w.close()


def test_apl_library_adds_items_and_macros(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    w.current_class = 'ROGUE'
    w.browse = 'ROGUE'
    w.workspace.data = {'classProfiles': {'ROGUE:base': {'single': {}}},
                        'apl': {'schema': 3, 'template': 'custom', 'custom': {'ROGUE': {'single': {}}}}}
    w.workspace.saved = copy.deepcopy(w.workspace.data)
    w.refresh_plans()
    w.actions = [
        {'kind': 'item', 'id': 50001, 'name': '治疗药水', 'key': 7, 'button': 1,
         'public_state': {'usable': True, 'power_ok': True, 'in_range': True, 'cooldown_ready': True}},
        {'kind': 'macro', 'id': 133, 'name': '火球宏', 'key': 6, 'button': 2, 'learned': True,
         'public_state': {'usable': True, 'power_ok': True, 'in_range': True, 'cooldown_ready': True}},
    ]
    index = next(i for i, plan in enumerate(w.plans) if plan[0] == '优先级推荐')
    w.plan_tree.setCurrentIndex(w.plan_model.index(index, 0))
    w.library_source.setCurrentIndex(w.library_source.findData('全部'))
    w.refresh_library()

    def library_index(kind, action_id):
        for row in range(w.library_model.rowCount()):
            action = w.library_model.item(row).data(Qt.ItemDataRole.UserRole)
            if isinstance(action, dict) and action.get('kind') == kind and action.get('id') == action_id:
                return w.library_model.index(row, 0)
        raise AssertionError((kind, action_id))

    w.add_library_skill(library_index('item', 50001))
    w.add_library_skill(library_index('macro', 133))
    rows = w.workspace.data['apl']['custom']['ROGUE']['single']
    assert rows[1]['kind'] == 'item' and rows[1]['spellID'] == 50001
    assert rows[1]['strategies'][1]['conditions'][1] == {'kind': 'usable', 'value': True}
    assert rows[2]['spellID'] == 133 and rows[2].get('kind', 'spell') == 'spell'
    w.workspace.saved = copy.deepcopy(w.workspace.data)
    w.close()


def test_outside_combat_advanced_option_capability_and_roundtrip():
    for mode in ('priority', 'list'):
        assert is_mode_value_supported('outsideCombat', False, mode)
        assert is_mode_value_supported('outsideCombat', True, mode)
    row = {'spellID': 50001, 'enabled': True}
    enabled = set_behavior(row, {'outsideCombat': True})
    assert enabled['behavior']['outsideCombat'] is True
    assert clean_behavior(enabled)['outsideCombat'] is True
    assert 'outsideCombat' not in (clean_behavior(row) or {})
    assert {'selfDispellable', 'targetDispellable'} <= set(creatable_kinds('priority', 'PALADIN'))


def test_dispatch_gate_and_auto_mode_honor_outside_combat_option():
    control = {'quality': 'VALID', 'permission': True, 'signal': True,
               'mode': 'auto', 'intent': False, 'gate': 2, 'revision': 1, 'semi_key': None}
    fields = {'战斗': 0}
    assert dispatch_game_gate(control, fields).startswith('阻断：')
    assert '已放行' in dispatch_game_gate(control, fields, outside_combat_allowed=True)
    assert dispatch_mode_auto_action('auto', 0, True, True, False)[0] == 'pause'
    assert dispatch_mode_auto_action('auto', 0, False, True, False, outside_combat_allowed=True)[0] == 'start'
    assert dispatch_mode_auto_action('auto', None, False, True, False, outside_combat_allowed=True)[0] == 'none'


def _item_fields():
    fields = {'采集帧身份': {'session': 1, 'tick': 1, 'observed_at': 10.0},
              '观察帧时间': 10.0, '环境观察原始页': {0: 0, 10: 0},
              '职业': 4, '玩家存活': 1, '战斗': 0, '施法': 0, '目标存在': 0,
              '施法事件观察': {'序号': 7, '事件': [], '身份版本': 2},
              '游戏派发控制': {'quality': 'VALID', 'permission': True, 'signal': True,
                               'mode': 'auto', 'intent': False, 'gate': 2, 'revision': 1},
              '技能属性目录': {}}
    actions = [{'kind': 'item', 'id': 50001, 'key': 7, 'binding': '4',
                'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                                 'cooldown_ready': True, 'loss_control_clear': True}}]
    fields['动作目录'] = actions
    return fields, actions


def test_apl_item_candidate_and_out_of_combat_dispatch():
    fields, actions = _item_fields()
    row = {'kind': 'item', 'spellID': 50001, 'enabled': True,
           'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'usable', 'value': True}}}}}
    report = preview_priority({1: row}, fields, 10.1)
    assert report['candidate'] and report['candidate']['spellID'] == 50001

    # 未开启「脱战可用」时：APL 物品候选在脱战且 intent/gate 关闭下必须被门禁阻断。
    run = SingleAttempt()
    assert run.arm_priority({1: row}, 'ROGUE')
    assert run.choose(fields, actions, 10.1) is None
    assert '运行意图' in run.reason or '门禁' in run.reason

    # 开启「脱战可用」后：同一脱战帧允许物品候选，精确绑定为物品动作栏按键。
    enabled = copy.deepcopy(row)
    enabled['behavior'] = {'outsideCombat': True}
    run = SingleAttempt()
    assert run.arm_priority({1: enabled}, 'ROGUE')
    decision = run.choose(fields, actions, 10.1)
    from binding_codes import binding_from_token
    assert decision is not None and decision.spell_id == 50001 and decision.binding == binding_from_token(7)
    assert decision.action_kind == 'item'

    # 混合方案：脱战时仅「脱战可用」条目参与 APL 候选，普通条目不绕过门禁。
    ordinary = {'spellID': 10157, 'enabled': True,
                'strategies': {1: {'mode': 'use', 'conditions': {1: {'kind': 'combat', 'value': False}}}}}
    ordinary_action = {'kind': 'spell', 'id': 10157, 'key': 6, 'binding': '2', 'learned': True,
                       'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                                        'cooldown_ready': True, 'loss_control_clear': True}}
    fields['动作目录'] = actions + [ordinary_action]
    fields['技能属性目录'] = {10157: {'spellID': 10157, 'source': 'C_SpellBook', 'passive': False}}
    run = SingleAttempt()
    assert run.arm_priority({1: ordinary, 2: enabled}, 'ROGUE')
    decision = run.choose(fields, fields['动作目录'], 10.1)
    assert decision is not None and decision.spell_id == 50001
