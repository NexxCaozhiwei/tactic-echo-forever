"""目标分类／生物类型／是否玩家／死亡状态四类公开条件的注册、校验与三态求值。"""
from condition_capabilities import CONDITION_CAPABILITIES, EDITOR_GROUPS, creatable_kinds
from maintenance_preview import condition, evaluate_row
from strategy_preview import public_state
from strategy_validation import clean_condition


KINDS = ('targetClassification', 'targetCreatureType', 'targetIsPlayer', 'targetDead')


def _fields(page1=560, now=10.0):
    fields = {
        '观察帧时间': now, '职业': 8, '战斗': 1, '移动': 0,
        '环境观察原始页': {0: 2, 1: page1, 2: 12 * 64 + 12, 3: 0, 10: 0},
        '动作目录': [], '技能属性目录': {},
        '采集帧身份': {'session': 1, 'tick': 1, 'observed_at': now, 'bounds': (0, 0, 100, 100)},
        '施法事件观察': {'身份版本': 2, '序号': 1, '事件': []},
    }
    return fields


def _state(page1=560, mode='priority'):
    return public_state(_fields(page1), 10.0, mode=mode)


def test_target_details_conditions_are_public_and_creatable_in_all_modes():
    for kind in KINDS:
        item = CONDITION_CAPABILITIES[kind]
        assert item['status'] == 'PUBLIC'
        assert item['group'] == '目标与环境'
        assert kind in EDITOR_GROUPS['目标与环境']
        for mode in ('public', 'priority', 'list', 'maintenance'):
            assert kind in creatable_kinds(mode, 'MAGE')
    assert len(dict(CONDITION_CAPABILITIES['targetClassification']['values'])) == 7
    assert len(dict(CONDITION_CAPABILITIES['targetCreatureType']['values'])) == 14
    assert dict(CONDITION_CAPABILITIES['targetClassification']['values'])['elite'] == '精英'
    assert dict(CONDITION_CAPABILITIES['targetCreatureType']['values'])['demon'] == '恶魔'


def test_target_details_condition_validation_keeps_enum_and_boolean_boundaries():
    assert clean_condition({'kind': 'targetClassification', 'classification': 'worldboss'}) == {
        'kind': 'targetClassification', 'classification': 'worldboss'}
    assert clean_condition({'kind': 'targetCreatureType', 'creatureType': 'aberration'}) == {
        'kind': 'targetCreatureType', 'creatureType': 'aberration'}
    assert clean_condition({'kind': 'targetIsPlayer', 'value': False}) == {
        'kind': 'targetIsPlayer', 'value': False}
    assert clean_condition({'kind': 'targetDead', 'value': True}) == {
        'kind': 'targetDead', 'value': True}
    for bad in (
        {'kind': 'targetClassification', 'classification': 'boss'},
        {'kind': 'targetClassification', 'value': True},
        {'kind': 'targetCreatureType', 'creatureType': 'unknown'},
        {'kind': 'targetIsPlayer', 'value': 'yes'},
        {'kind': 'targetDead', 'classification': 'elite'},
    ):
        try:
            clean_condition(bad)
        except ValueError:
            continue
        raise AssertionError('非法条件应被拒绝：%r' % (bad,))


def test_target_details_decode_and_evaluate_three_state_semantics():
    # 精英(2) + 恶魔(3) + NPC(0) + 存活(0)
    state = _state(2 * 256 + 3 * 16)
    assert state['target_details'] == {
        'classification': 'elite', 'creature_type': 'demon', 'is_player': False, 'dead': False}
    row = {'spellID': 20271}
    cases = (
        ({'kind': 'targetClassification', 'classification': 'elite'}, True),
        ({'kind': 'targetClassification', 'classification': 'worldboss'}, False),
        ({'kind': 'targetCreatureType', 'creatureType': 'demon'}, True),
        ({'kind': 'targetCreatureType', 'creatureType': 'undead'}, False),
        ({'kind': 'targetIsPlayer', 'value': False}, True),
        ({'kind': 'targetIsPlayer', 'value': True}, False),
        ({'kind': 'targetDead', 'value': False}, True),
        ({'kind': 'targetDead', 'value': True}, False),
    )
    for cond, expected in cases:
        assert condition(cond, row, state) == (expected, '')

    # 玩家(1) + 人型生物(7) + 死亡(1)
    player_state = _state(7 * 16 + 4 + 1)
    assert condition({'kind': 'targetIsPlayer', 'value': True}, row, player_state) == (True, '')
    assert condition({'kind': 'targetDead', 'value': True}, row, player_state) == (True, '')
    assert condition({'kind': 'targetCreatureType', 'creatureType': 'humanoid'}, row, player_state) == (True, '')


def test_target_details_stay_unknown_when_page_missing_or_invalid():
    row = {'spellID': 20271}
    for page1 in (None, 4095, -1, '未知'):
        fields = _fields()
        fields['环境观察原始页'].pop(1, None)
        if page1 is not None:
            fields['环境观察原始页'][1] = page1
        state = public_state(fields, 10.0, mode='priority')
        assert 'target_details' not in state
        for cond in (
            {'kind': 'targetClassification', 'classification': 'normal'},
            {'kind': 'targetCreatureType', 'creatureType': 'not_specified'},
            {'kind': 'targetIsPlayer', 'value': False},
            {'kind': 'targetDead', 'value': False},
        ):
            assert condition(cond, row, state)[0] is None

    # 页 1 为 0 时生物类型编码 0 未定义，必须保持 UNKNOWN，不能假装等于“未指定”。
    zero_state = _state(0)
    assert zero_state['target_details']['classification'] == 'normal'
    assert zero_state['target_details']['creature_type'] is None
    assert condition({'kind': 'targetCreatureType', 'creatureType': 'not_specified'}, row, zero_state)[0] is None
    assert condition({'kind': 'targetClassification', 'classification': 'normal'}, row, zero_state) == (True, '')
    assert condition({'kind': 'targetIsPlayer', 'value': False}, row, zero_state) == (True, '')
    assert condition({'kind': 'targetDead', 'value': False}, row, zero_state) == (True, '')

    # 条件参数无效时同样保持 UNKNOWN，不伪造为 FALSE。
    assert condition({'kind': 'targetClassification', 'classification': 'boss'}, row, _state())[0] is None


def test_target_details_conditions_participate_in_strategy_evaluation():
    state = _state(2 * 256 + 3 * 16)
    row = {
        'spellID': 20271,
        'strategies': {1: {'mode': 'use', 'conditions': {
            1: {'kind': 'targetClassification', 'classification': 'elite'},
            2: {'kind': 'targetIsPlayer', 'value': False},
            3: {'kind': 'targetDead', 'value': False},
        }}},
    }
    assert evaluate_row(row, state)[0] is True
    row['strategies'][1]['conditions'][2] = {'kind': 'targetIsPlayer', 'value': True}
    assert evaluate_row(row, state)[0] is False
    unknown_state = _state(4095)
    assert evaluate_row(row, unknown_state)[0] is None
