"""持久化 spellID→名字目录与运行时/手动校准的离线反查。

覆盖 APL 导入条目无 name、旧等级ID离开动作栏后仍可反查名字的关键场景，
对齐原版 C_Spell.GetSpellInfo 的离线替代；含多义拒绝、写盘读取与隔离。
"""
import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from spell_name_catalog import SpellNameCatalog
from strategy_preview import resolve_runtime_spell_id, plan_bar_rank_preview


class FakeCatalog:
    def __init__(self, mapping):
        self.names = dict(mapping)

    def name_of(self, sid):
        return self.names.get(sid)


def _action(sid, name, key, *, learned=True, passive=False, kind='spell'):
    return {'kind': kind, 'id': sid, 'name': name, 'key': key,
            'learned': learned, 'passive': passive, 'public_state': {}}


def _row_no_name(sid):
    return {'spellID': sid, 'targetMode': 'auto'}


# --- 目录持久化 ---

def test_observe_then_reload_persists_old_id_name(tmp_path):
    path = tmp_path / 'catalog.json'
    first = SpellNameCatalog(str(path))
    assert first.observe_actions([_action(20116, '奉献', 4)]) is True
    assert first.name_of(20116) == '奉献'
    assert first.save() is True

    second = SpellNameCatalog(str(path))
    assert second.name_of(20116) == '奉献'


def test_catalog_never_overwrites_known_name(tmp_path):
    catalog = SpellNameCatalog(str(tmp_path / 'c.json'))
    catalog.observe_actions([_action(1, '完整技能名', 1)])
    assert catalog.observe_actions([_action(1, '名称未知', 1)]) is False
    assert catalog.name_of(1) == '完整技能名'


def test_catalog_skips_unknown_and_non_spell(tmp_path):
    catalog = SpellNameCatalog(str(tmp_path / 'c.json'))
    catalog.observe_actions([
        _action(2, '名称未知', 1),
        _action(3, '', 1),
        _action(4, '物品', 1, kind='item'),
    ])
    assert catalog.name_of(2) is None and catalog.name_of(3) is None and catalog.name_of(4) is None


# --- 运行时解析：无 name 条目靠目录反查（核心回归） ---

def test_no_name_row_resolves_old_id_via_catalog():
    actions = [_action(20922, '奉献', 4)]
    catalog = FakeCatalog({20116: '奉献'})
    sid, note = resolve_runtime_spell_id(actions, _row_no_name(20116), catalog)
    assert sid == 20922
    assert '20116' in note and '20922' in note and '奉献' in note


def test_no_name_row_no_catalog_entry_keeps_declared():
    actions = [_action(20922, '奉献', 4)]
    sid, note = resolve_runtime_spell_id(actions, _row_no_name(20116), FakeCatalog({}))
    assert sid == 20116 and note is None


def test_catalog_name_multiple_bar_candidates_rejects():
    actions = [_action(20922, '奉献', 4), _action(20923, '奉献', 5)]
    sid, note = resolve_runtime_spell_id(actions, _row_no_name(20116), FakeCatalog({20116: '奉献'}))
    assert sid == 20116 and note is None


# --- 手动校准 ---

def test_plan_preview_replaces_old_id_keeps_strategy():
    rows = {1: {'spellID': 20116, 'strategies': {1: {'mode': 'use'}}},
            2: {'spellID': 2495}}
    actions = [_action(20922, '奉献', 4), _action(2495, '神圣打击', 1)]
    catalog = FakeCatalog({20116: '奉献'})
    changes = plan_bar_rank_preview(rows, actions, catalog)
    assert changes == [{'path': (1, None), 'old': 20116, 'new': 20922, 'name': '奉献'}]
    assert rows[1]['spellID'] == 20116  # 检测不改写入参


def test_plan_preview_handles_group_steps():
    rows = {1: {'spellID': 0, 'group': {'steps': {1: {'spellID': 20116}}}}}
    actions = [_action(20922, '奉献', 4)]
    changes = plan_bar_rank_preview(rows, actions, FakeCatalog({20116: '奉献'}))
    assert changes == [{'path': (1, 1), 'old': 20116, 'new': 20922, 'name': '奉献'}]


def test_plan_preview_skips_exact_and_ambiguous():
    rows = {1: {'spellID': 2495}, 2: {'spellID': 20116}}
    actions = [_action(2495, '神圣打击', 1), _action(20116, '奉献', 4), _action(20117, '奉献', 5)]
    changes = plan_bar_rank_preview(rows, actions, FakeCatalog({20116: '奉献'}))
    assert changes == []


def test_observe_spellbook_expands_catalog_without_overwrite(tmp_path):
    """法术书快照持续扩大目录：新增低级/未来等级名，且不覆盖已有确定名。"""
    from spell_name_catalog import SpellNameCatalog
    cat = SpellNameCatalog(str(tmp_path / 'catalog.json'))
    assert cat.observe_spellbook([
        {'spellID': 20175, 'name': '智慧圣印'},
        {'spellID': 20922, 'name': '奉献'},
        {'spellID': 0, 'name': '无效'},
        {'spellID': 20927, 'name': '名称未知'},
    ]) is True
    assert cat.name_of(20175) == '智慧圣印'
    assert cat.name_of(20922) == '奉献'
    assert cat.name_of(0) is None and cat.name_of(20927) is None
    # 不覆盖已有确定名
    assert cat.observe_spellbook([{'spellID': 20175, 'name': '错误名'}]) is False
    assert cat.name_of(20175) == '智慧圣印'
    assert cat.save() is True
