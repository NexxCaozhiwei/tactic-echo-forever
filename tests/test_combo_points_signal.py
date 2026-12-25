"""连击点公开 AP 信号：Format 10 观察页、来源质量与防伪造边界。"""
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root/'tactic_echo_console'), str(root/'tek_lab')]
from format10_observer import Format10Observer
from format10_wire import encode_frame, CELLS, VISUAL_INDICES
from strategy_preview import public_state
from maintenance_preview import evaluate_row
from strategy_validation import clean_condition
from condition_capabilities import creatable_kinds
from format10_lua_env import ensure_codec

ROOT = root


def _base(class_id=4):
    payload = bytearray(CELLS)
    payload[18:28] = bytes((class_id, 60, 1, 0, 0, 0, 255, 255, 0, 161))
    return payload


def _combo_page(payload, *, valid=1, value=5, maximum=5, reason=0, class_id=4, version=1):
    payload[1506:1513] = bytes((242, version, valid, value, maximum, reason, class_id))
    return payload


def _observe(payload):
    obs = Format10Observer()
    obs.read(encode_frame(payload, 1, 1, 1, mode=1, size=1), 1, 1)
    return obs.read(encode_frame(payload, 1, 2, 1, mode=1, size=1), 1, 1.1)


def _row(condition):
    return {'spellID': 25780, 'strategies': {1: {'mode': 'use', 'conditions': {1: condition}}}}


def test_public_combo_points_drive_integer_range_condition():
    quality, _description, fields = _observe(_combo_page(_base()))
    assert quality == 'OBSERVING'
    obs = fields['连击点观察']
    assert (obs['质量'], obs['数值'], obs['最大值'], obs['职业码'], obs['原因']) == ('PUBLIC', 5, 5, 4, 'PUBLIC')
    state = public_state(fields, 1.1, mode='priority')
    assert state['class_token'] == 'ROGUE'
    assert state['combo_point_observation'] == {
        'value': 5, 'maximum': 5, 'source': 'PUBLIC', 'quality': 'PUBLIC', 'class_token': 'ROGUE'}
    assert evaluate_row(_row({'kind': 'comboPoints', 'min': 5, 'max': 5}), state) == (
        True, '策略满足；仍需资格、优先级与运行门禁；连击点来源 PUBLIC')
    assert evaluate_row(_row({'kind': 'comboPoints', 'min': 6}), state)[0] is False
    assert evaluate_row(_row({'kind': 'comboPoints', 'max': 4}), state)[0] is False


def test_unknown_combo_points_stay_unknown_and_never_fall_back_to_zero():
    for reason in (1, 2, 3, 4, 5):
        quality, _description, fields = _observe(_combo_page(_base(), valid=0, value=255, maximum=255, reason=reason))
        assert quality == 'OBSERVING'
        assert fields['连击点观察']['质量'] == 'UNKNOWN'
        assert fields['连击点观察']['数值'] is None
        state = public_state(fields, 1.1, mode='priority')
        assert state['combo_point_observation'] is None
        assert evaluate_row(_row({'kind': 'comboPoints', 'min': 0}), state)[0] is None


def test_conflicting_or_non_rogue_combo_page_is_rejected():
    for payload in (
        _combo_page(_base(), valid=1, value=5, reason=4),
        _combo_page(_base(), valid=0, value=5, reason=4),
        _combo_page(_base(), valid=1, value=11, maximum=11),
        _combo_page(_base(), valid=1, value=5, maximum=4),
        _combo_page(_base(), valid=1, value=5, class_id=8),
        _combo_page(_base(), valid=1, value=5, version=2),
    ):
        quality, _description, fields = _observe(payload)
        assert quality == 'INVALID' and fields is None


def test_injected_combo_value_cannot_bypass_public_observation():
    obs = {'value': 5, 'source': 'PUBLIC', 'quality': 'PUBLIC', 'class_token': 'ROGUE'}
    for extra in (
        {'combo_points': 5, 'class_token': 'ROGUE'},
        {'combo_point_observation': {'value': 5}, 'class_token': 'ROGUE'},
        {'combo_point_observation': {**obs, 'quality': 'OBSERVATION_ONLY'}, 'class_token': 'ROGUE'},
        {'combo_point_observation': {**obs, 'source': 'NATIVE_VISUAL'}, 'class_token': 'ROGUE'},
        {'combo_point_observation': {**obs, 'class_token': 'MAGE'}, 'class_token': 'ROGUE'},
        {'combo_point_observation': obs, 'class_token': 'MAGE'},
    ):
        assert evaluate_row(_row({'kind': 'comboPoints', 'min': 5}), extra)[0] is None


def test_combo_points_validation_and_class_menu():
    assert clean_condition({'kind': 'comboPoints', 'min': 5}) == {'kind': 'comboPoints', 'min': 5}
    assert clean_condition({'kind': 'comboPoints', 'min': 0, 'max': 10}) == {'kind': 'comboPoints', 'min': 0, 'max': 10}
    for invalid in ({'kind': 'comboPoints', 'min': -1}, {'kind': 'comboPoints', 'max': 11},
                    {'kind': 'comboPoints', 'min': 1.5}, {'kind': 'comboPoints', 'min': 8, 'max': 5}):
        try:
            clean_condition(invalid)
        except ValueError:
            continue
        raise AssertionError('应拒绝无效连击点条件：%s' % invalid)
    for mode in ('public', 'priority', 'list', 'maintenance'):
        assert 'comboPoints' in creatable_kinds(mode, 'ROGUE')
        assert 'comboPoints' not in creatable_kinds(mode, 'MAGE')


def test_lua_and_wire_agree_on_combo_page_layout():
    lua = (ROOT/'Tactic Echo Forever/Format10ComboPoints.lua').read_text(encoding='utf-8')
    codec = (ROOT/'Tactic Echo Forever/Format10Codec.lua').read_text(encoding='utf-8')
    probe = (ROOT/'Tactic Echo Forever/Probe.lua').read_text(encoding='utf-8')
    toc = (ROOT/'Tactic Echo Forever/Tactic Echo Forever.toc').read_text(encoding='utf-8')
    assert 'local BASE=1506' in lua and 'payload[b+1]=242' in lua
    assert 'power.ComboPoints' in lua and 'pcall(UnitPower,"player",id)' in lua
    assert 'Format10ComboPoints.lua' in toc and 'lab.Format10ComboPoints.update' in probe
    assert 'lab.Format10ComboPoints.write' in probe
    assert all(1506 + i not in VISUAL_INDICES for i in range(7))
    assert 'for i=1600,1689 do visual[i]=true end' in codec


def test_lua_reads_english_class_token_and_keeps_secret_unknown():
    """UnitClass 第一返回值是本地化职业名，必须取第二返回值；Secret 不得伪造为零。"""
    from lupa.lua51 import LuaRuntime

    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().lab = lua.table()
    lua.execute('''
        local secret={}
        function issecretvalue(v) return v==secret end
        function UnitClass(unit)
            if class_token=="ROGUE" then return "潜行者","ROGUE" end
            return "法师","MAGE"
        end
        Enum={PowerType={ComboPoints=4}}
        function UnitPower(unit,id)
            if power_secret then return secret end
            return combo_value
        end
        function UnitPowerMax(unit,id) return 5 end
    ''')
    source = (ROOT / 'Tactic Echo Forever/Format10ComboPoints.lua').read_text(encoding='utf-8')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)', source)
    module = lua.globals().lab.Format10ComboPoints

    lua.globals().class_token = 'ROGUE'
    lua.globals().power_secret = False
    lua.globals().combo_value = 4
    assert module.update() is True
    snap = module.snapshot()
    assert (snap['quality'], snap['value'], snap['maximum'], snap['class_token'], snap['reason_code']) == (
        'PUBLIC', 4, 5, 'ROGUE', 0)
    payload = lua.table()
    module.write(payload)
    assert [int(payload[i]) for i in range(1507, 1514)] == [242, 1, 1, 4, 5, 0, 4]
    frame = _base()
    frame[1506:1513] = bytes(int(payload[i] or 0) for i in range(1507, 1514))
    obs = _observe(frame)[2]['连击点观察']
    assert (obs['质量'], obs['数值'], obs['职业码'], obs['原因']) == ('PUBLIC', 4, 4, 'PUBLIC')

    lua.globals().power_secret = True
    assert module.update() is False
    assert (module.snapshot()['quality'], module.snapshot()['reason_code']) == ('UNKNOWN', 4)
    payload = lua.table()
    module.write(payload)
    assert [int(payload[i]) for i in range(1507, 1514)] == [242, 1, 0, 255, 255, 4, 4]

    lua.globals().power_secret = False
    lua.globals().class_token = 'MAGE'
    assert module.update() is False
    assert (module.snapshot()['quality'], module.snapshot()['reason_code']) == ('UNKNOWN', 1)
