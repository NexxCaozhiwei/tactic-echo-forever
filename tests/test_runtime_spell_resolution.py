"""运行时技能身份解析：技能升级后 spellID 变化，用技能名锚点找到当前 ID 派发。

方案/APL 数据只读不改：精确匹配优先（原行为零回归），精确 ID 在动作栏缺失时
按技能名找当前已学、主动、有绑定的同名法术，取其当前 spellID 作为运行时身份；
状态按声明 ID 记录的值镜像到当前 ID，保证条件/资格/冷却查询一致。
"""
import copy
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from strategy_preview import (resolve_runtime_spell_id, mirror_state_for_runtime_id,
                              runtime_dispatch_context, select_direct_spell_action)


def _action(sid, name, key, *, kind='spell', learned=True, passive=False):
    return {'kind': kind, 'id': sid, 'name': name, 'key': key,
            'learned': learned, 'passive': passive, 'public_state': {}}


def _row(sid, name):
    return {'name': name, 'spellID': sid, 'targetMode': 'auto',
            'strategies': {1: {'mode': 'use', 'conditions': {
                1: {'kind': 'usable'}}}}}


# --- 精确匹配优先：原行为零回归 ---

def test_exact_id_present_returns_declared_even_if_name_differs():
    actions = [_action(100, '新名字', 1)]
    sid, note = resolve_runtime_spell_id(actions, _row(100, '旧名字'))
    assert sid == 100 and note is None


def test_exact_macro_id_present_is_kept():
    actions = [_action(100, '宏', 1, kind='macro')]
    sid, _ = resolve_runtime_spell_id(actions, _row(100, '任意'))
    assert sid == 100


# --- 升级场景：按技能名解析当前 ID ---

def test_rank_up_resolves_new_id_by_name():
    actions = [_action(20922, '圣光术', 5)]
    sid, note = resolve_runtime_spell_id(actions, _row(20116, '圣光术'))
    assert sid == 20922
    assert '20116' in note and '20922' in note and '圣光术' in note


def test_resolution_requires_learned_active_and_bound():
    actions = [
        _action(11, '未学', 1, learned=False),
        _action(12, '被动', 2, passive=True),
        _action(13, '无绑定', 0),
        _action(14, '物品', 3, kind='item'),
    ]
    for name in ('未学', '被动', '无绑定', '物品'):
        sid, note = resolve_runtime_spell_id(actions, _row(1, name))
        assert sid == 1 and note is None


def test_ambiguous_same_name_refuses_to_guess():
    actions = [_action(21, '同名', 1), _action(22, '同名', 2)]
    sid, note = resolve_runtime_spell_id(actions, _row(1, '同名'))
    assert sid == 1 and note is None


def test_missing_name_or_unknown_keeps_declared():
    actions = [_action(21, '技能', 1)]
    for name in (None, '', '名称未知'):
        sid, note = resolve_runtime_spell_id(actions, _row(1, name))
        assert sid == 1 and note is None


def test_no_candidate_and_empty_actions_keep_declared():
    assert resolve_runtime_spell_id([], _row(1, '技能')) == (1, None)
    assert resolve_runtime_spell_id(None, _row(1, '技能')) == (1, None)


# --- 状态镜像：声明 ID 的值映射到当前 ID ---

def test_mirror_copies_declared_qualification_to_current():
    state = {'usable': {1: True}, 'power_ok': {1: False},
             'learned': {1: True}, 'cooldown_active': {1: False}}
    out = mirror_state_for_runtime_id(state, 1, 9)
    assert out['usable'] == {1: True, 9: True}
    assert out['power_ok'] == {1: False, 9: False}
    assert out['learned'][9] is True and out['cooldown_active'][9] is False
    # 入参未被修改
    assert state['usable'] == {1: True}


def test_mirror_does_not_overwrite_existing_current_value():
    state = {'usable': {1: True, 9: False}}
    out = mirror_state_for_runtime_id(state, 1, 9)
    assert out['usable'][9] is False


def test_mirror_internal_cooldown_composite_key():
    state = {'internal_cooldown_ready': {(1, 30): True, (1, 60): False}}
    out = mirror_state_for_runtime_id(state, 1, 9)
    assert out['internal_cooldown_ready'][(9, 30)] is True
    assert out['internal_cooldown_ready'][(9, 60)] is False


# --- 统一上下文：运行时 row 副本，方案数据不动 ---

def test_context_replaces_spell_id_without_touching_source_row():
    row = _row(1, '技能')
    state = {'usable': {1: True}}
    runtime_row, runtime_state, note = runtime_dispatch_context(
        [_action(9, '技能', 1)], row, state)
    assert runtime_row['spellID'] == 9
    assert row['spellID'] == 1                       # 方案数据未改
    assert runtime_row['strategies'][1]['conditions'][1] == {'kind': 'usable'}  # 策略未改
    assert runtime_state['usable'][9] is True
    assert '→' in note


def test_context_noop_when_exact_id_present():
    row = _row(1, '技能')
    state = {'usable': {1: True}}
    runtime_row, runtime_state, note = runtime_dispatch_context(
        [_action(1, '技能', 1)], row, state)
    assert runtime_row is row and runtime_state is state and note is None


def test_runtime_id_feeds_exact_action_selection():
    """解析出的新 ID 能直接通过原有精确派发函数拿到动作栏按键。"""
    actions = [_action(20922, '圣光术', 5)]
    sid, _ = resolve_runtime_spell_id(actions, _row(20116, '圣光术'))
    action, identity_note = select_direct_spell_action(actions, sid)
    assert action is not None and action['key'] == 5
