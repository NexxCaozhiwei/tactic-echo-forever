"""奥冲层数染色信号接入 auraPresence 条件的模拟测试。

背景：奥冲真实层数来自游戏端 secret applications 染色的固定四格
（奥冲观察.CDM层数阈值，visual 1787-1790），而 TEFN 可配置光环观察槽
实测恒假。本测试用真实日志里观测到的四格序列，验证接入后：
- 1/2 层命中 min=1,max=2，3/4 层被阻断（用户诉求）；
- 恒假配置槽被权威四格覆盖，不再恒命中；
- 来源/质量不合规、顺序错乱时保持 UNKNOWN，不伪造层数；
- 同源信号不可用时保留配置通道结果；过期帧被 public_state 前置拒绝。
"""
from strategy_preview import public_state, arcane_stack_observations
from maintenance_preview import condition
from strategy_validation import clean_condition
from arcane_stack_hold import ArcaneStackHold

NOW = 1000.0
STAMP = NOW - 0.05
SID = 400573
RANGE_COND = clean_condition({'kind': 'auraPresence', 'spellID': SID, 'min': 1, 'max': 2})


def fields_with(bits, *, aura_rows=None, source='NATIVE_VISUAL',
                quality='OBSERVATION_ONLY', stamp=STAMP):
    fields = {
        '战斗': 1, '职业': 3, '观察帧时间': stamp,
        '奥冲观察': {
            'CDM层数阈值': list(bits),
            '来源': source, '质量': quality,
        },
    }
    if aura_rows is not None:
        fields['光环观察'] = aura_rows
    return fields


def config_rows(values, *, sid=SID, filter_='HARMFUL'):
    from maintenance_preview import aura_stack_state
    rows = []
    for threshold, value in enumerate(values, 1):
        rows.append({'spellID': sid, 'threshold': threshold, 'condition': 'threshold',
                     'unit': 'player', 'filter': filter_, 'enabled': True, 'reason_code': 9,
                     'value': value, 'source': 'NATIVE_VISUAL',
                     'quality': 'OBSERVATION_ONLY', 'observed_at': STAMP})
    return rows


def eval_range(fields):
    """走 public_state 构造 + condition 求值，返回 (结果, 理由, 层数记录)。"""
    state = public_state(fields, NOW, mode='priority')
    assert state is not None
    result, reason = condition(RANGE_COND, {'spellID': 99999}, state)
    return result, reason, state['aura_stacks'].get(SID)


def test_真实四格序列_一二层放行三四层阻断():
    cases = (
        ((True, False, False, False), 1, True),
        ((True, True, False, False), 2, True),
        ((True, True, True, False), 3, False),
        ((True, True, True, True), 4, False),
    )
    for bits, expected_stack, expected_result in cases:
        result, reason, record = eval_range(fields_with(bits))
        assert record is not None and record['value'] == expected_stack, (bits, record)
        assert record['source'] == 'NATIVE_VISUAL'
        assert record['quality'] == 'OBSERVATION_ONLY'
        assert result is expected_result, (bits, result, reason)


def test_恒假配置槽被权威四格覆盖():
    # 复现 bug 场景：配置四格全假（聚合出 0 层，恒命中），真实四格为 3 层
    fields = fields_with((True, True, True, False), aura_rows=config_rows([False] * 4))
    result, reason, record = eval_range(fields)
    assert record['value'] == 3
    assert result is False, (result, reason)


def test_顺序错乱保持未知不伪造():
    fields = fields_with((True, False, True, False))
    result, reason, record = eval_range(fields)
    assert result is None, (result, reason)
    assert record is None or record.get('value') is None


def test_来源或质量不合规时不注入():
    for source, quality in (('PUBLIC', 'OBSERVATION_ONLY'),
                            ('NATIVE_VISUAL', 'PUBLIC')):
        fields = fields_with((True, True, True, False), source=source, quality=quality)
        assert arcane_stack_observations(fields, NOW) == []
        result, reason, record = eval_range(fields)
        assert record is None or record.get('value') is None


def test_同源不可用时保留配置通道():
    # 四格含 None（未就绪）：不注入，配置通道的合法层数仍生效
    fields = fields_with((None, None, None, None), aura_rows=config_rows([True, True, False, False]))
    result, reason, record = eval_range(fields)
    assert result is True, (result, reason)
    assert record['value'] == 2


def test_过期帧被前置拒绝():
    fields = fields_with((True, True, False, False), stamp=NOW - 0.9)
    assert public_state(fields, NOW, mode='priority') is None


def test_min_zero语义未被改变():
    from maintenance_preview import condition
    fields = fields_with((False, False, False, False))
    state = public_state(fields, NOW, mode='priority')
    cond = clean_condition({'kind': 'auraPresence', 'spellID': SID, 'min': 0, 'max': 2})
    result, _ = condition(cond, {'spellID': 1239700}, state)
    assert result is True


def _fields_with_frame(bits, stamp, session=7, aura_rows=None):
    f = fields_with(bits, aura_rows=aura_rows, stamp=stamp)
    f['采集帧身份'] = {'session': session, 'tick': 1}
    return f


def _eval_with_hold(fields, hold, now=NOW):
    state = public_state(fields, now, mode='priority', arcane_stack_hold=hold)
    assert state is not None
    result, reason = condition(RANGE_COND, {'spellID': 1239700}, state)
    return result, reason, state['aura_stacks'].get(SID)


def test_四格全灭瞬间沿用最近层数_四层仍阻断():
    """复现 bug：4层读条时四格变 null，配置槽全假聚合出 0 层导致放行。"""
    hold = ArcaneStackHold()
    # t0：真实 4 层，更新缓存
    t0 = NOW - 0.2
    f4 = _fields_with_frame((True, True, True, True), t0)
    hold.observe(f4)
    # t1：四格全灭，同时配置槽全假（会聚合成 0 层）
    fnull = _fields_with_frame((None, None, None, None), NOW, aura_rows=config_rows([False] * 4))
    result, reason, record = _eval_with_hold(fnull, hold)
    assert record is not None and record['value'] == 4, record
    assert record['source'] == 'NATIVE_VISUAL' and record['quality'] == 'OBSERVATION_ONLY'
    assert result is False, (result, reason)  # 沿用 4 层 → min1/max2 阻断


def test_四格全灭沿用一层仍放行():
    hold = ArcaneStackHold()
    hold.observe(_fields_with_frame((True, False, False, False), NOW - 0.1))
    fnull = _fields_with_frame((None, None, None, None), NOW, aura_rows=config_rows([False] * 4))
    result, reason, record = _eval_with_hold(fnull, hold)
    assert record is not None and record['value'] == 1
    assert result is True, (result, reason)


def test_缓存超过新鲜度上限后失效保持未知():
    hold = ArcaneStackHold(max_age=0.5)
    hold.observe(_fields_with_frame((True, True, True, True), NOW - 0.6))
    fnull = _fields_with_frame((None, None, None, None), NOW, aura_rows=config_rows([False] * 4))
    # 超时：hold 不提供记录，配置全假聚合成 0 层，min1/max2 不满足 → False（0层不在1-2）
    result, reason, record = _eval_with_hold(fnull, hold)
    assert record is not None and record['value'] == 0
    assert result is False, (result, reason)


def test_会话切换后缓存失效():
    hold = ArcaneStackHold()
    hold.observe(_fields_with_frame((True, False, False, False), NOW - 0.1, session=7))
    fnull = _fields_with_frame((None, None, None, None), NOW, session=99)
    assert hold.held(fnull) is None


def test_真值帧不被缓存覆盖():
    """四格有真实 2 层时，直接用真值，缓存旧值不干扰。"""
    hold = ArcaneStackHold()
    hold.observe(_fields_with_frame((True, True, True, True), NOW - 0.1))  # 缓存 4 层
    f2 = _fields_with_frame((True, True, False, False), NOW)
    result, reason, record = _eval_with_hold(f2, hold)
    assert record is not None and record['value'] == 2, record
    assert result is True, (result, reason)
