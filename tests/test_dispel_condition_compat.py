"""自身／目标可驱散条件在旧兼容层与方案包校验中的同步回归。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))

from editors import KINDS, condition_text
from plan_model import CONDITION_KINDS, replace_strategies
import tef_share


def _plan(condition):
    return {
        'schema': 1, 'class': 'PALADIN', 'source': 'manual', 'name': '测试',
        'rows': {1: {'name': '清洁术', 'spellID': 4987, 'matchIDs': {1: 4987},
                     'repeatCount': 1, 'usagePolicy': 'target', 'enabled': True,
                     'strategies': {1: {'mode': 'use', 'conditions': {1: condition}}}}},
    }


def test_old_compat_whitelists_dispel_conditions():
    for kind, label in (('selfDispellable', '自身可驱散减益'), ('targetDispellable', '目标可驱散减益')):
        assert kind in CONDITION_KINDS
        assert KINDS.get(kind) == label
        assert condition_text({'kind': kind, 'value': True}) == f'{label}：是'
        assert condition_text({'kind': kind, 'value': False}) == f'{label}：否'
        row = _plan({'kind': kind, 'value': True})['rows'][1]
        updated = replace_strategies(row, row['strategies'])
        assert updated['strategies'][1]['conditions'][1] == {'kind': kind, 'value': True}
        # 旧条件与未知条件仍不得新建，避免顺带放宽兼容边界。
        for forbidden in ('cdmStacks', 'rangedEnemies', 'unknownKind'):
            bad = {'kind': forbidden}
            try:
                replace_strategies(row, {1: {'mode': 'use', 'conditions': {1: bad}}})
            except ValueError:
                pass
            else:
                raise AssertionError(f'不应放行新建条件：{forbidden}')


def test_plan_share_keeps_dispel_conditions():
    for kind in ('selfDispellable', 'targetDispellable'):
        plan = tef_share.validate_plan(_plan({'kind': kind, 'value': True}))
        assert plan['rows'][1]['strategies'][1]['conditions'][1] == {'kind': kind, 'value': True}
        encoded = tef_share.dumps('TEFPLAN', plan)
        tag, decoded = tef_share.loads(encoded)
        assert tag == 'TEFPLAN'
        assert decoded['rows'][1]['strategies'][1]['conditions'][1] == {'kind': kind, 'value': True}
