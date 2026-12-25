"""生命周期页解码：停止宏绑定与精确读条身份的公开质量标记。"""
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root/'tactic_echo_console'), str(root/'tek_lab')]
from format10_observer import Format10Observer
from format10_wire import encode_frame, CELLS


def _observe(payload):
    obs = Format10Observer()
    obs.read(encode_frame(payload, 1, 1, 1, mode=1, size=1), 1, 1)
    return obs.read(encode_frame(payload, 1, 2, 1, mode=1, size=1), 1, 1.1)


def _base():
    payload = bytearray(CELLS)
    payload[18:28] = bytes((8, 60, 1, 0, 0, 0, 255, 255, 0, 161))
    return payload


def _u32(payload, offset, value):
    payload[offset:offset+4] = value.to_bytes(4, 'big')


def test_stop_macro_and_precise_cast_decoded_as_public():
    payload = _base()
    payload[1472] = 239
    payload[1473] = 1          # 停止宏有效
    payload[1474] = 5          # token Q
    _u32(payload, 1475, 1)     # slot
    _u32(payload, 1479, 7)     # macroID
    payload[1483] = 1          # 普通读条
    _u32(payload, 1484, 133)   # spellID
    _u32(payload, 1488, 1000)  # startMS
    _u32(payload, 1492, 3000)  # endMS
    state, _reason, fields = _observe(payload)
    assert state == 'OBSERVING'
    life = fields['生命周期观察']
    assert life['质量'] == 'PUBLIC'
    assert life['停止宏'] == {'token': 5, 'slot': 1, 'macroID': 7, 'source': 'PUBLIC', 'quality': 'PUBLIC'}
    cast = life['当前施法']
    assert cast['kind'] == 'cast' and cast['spellID'] == 133
    assert cast['startMS'] == 1000 and cast['endMS'] == 3000


def test_idle_and_unknown_quality_kept_distinct():
    payload = _base()
    payload[1472] = 239
    payload[1473] = 0
    payload[1483] = 0          # 空闲
    _state, _reason, fields = _observe(payload)
    life = fields['生命周期观察']
    assert life['当前施法']['kind'] == 'idle' and life['停止宏'] is None

    payload[1483] = 255        # 施法接口未知
    _state, _reason, fields = _observe(payload)
    life = fields['生命周期观察']
    assert life['当前施法']['kind'] == 'unknown'
    assert life['当前施法']['quality'] == 'UNKNOWN'


def test_invalid_cast_identity_degrades_quality():
    payload = _base()
    payload[1472] = 239
    payload[1473] = 1
    payload[1474] = 5
    _u32(payload, 1475, 1)
    _u32(payload, 1479, 7)
    payload[1483] = 1          # 读条但 end<=start
    _u32(payload, 1484, 133)
    _u32(payload, 1488, 3000)
    _u32(payload, 1492, 1000)
    _state, _reason, fields = _observe(payload)
    assert fields['生命周期观察']['质量'] == 'INVALID'
    assert fields['生命周期观察']['当前施法'] is None


def test_absent_marker_leaves_no_lifecycle_field():
    payload = _base()
    _state, _reason, fields = _observe(payload)
    assert '生命周期观察' not in fields
