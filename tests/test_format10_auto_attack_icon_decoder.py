"""自动攻击实时图标页解码：主手武器图标走公开质量，未知不猜测。"""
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


def _icon_page(payload, *, flag=1, item=17237, icon=135999):
    payload[1496] = 240
    payload[1497] = flag
    _u32(payload, 1498, item)
    _u32(payload, 1502, icon)


def test_live_mainhand_icon_decoded_as_public():
    payload = _base()
    _icon_page(payload)
    state, _reason, fields = _observe(payload)
    assert state == 'OBSERVING'
    info = fields['自动攻击图标']
    assert info['质量'] == 'PUBLIC'
    assert info['物品ID'] == 17237 and info['图标ID'] == 135999
    assert info['来源'] == 'PUBLIC'


def test_unknown_flag_does_not_fabricate_icon():
    payload = _base()
    _icon_page(payload, flag=0, item=0, icon=0)
    _state, _reason, fields = _observe(payload)
    info = fields['自动攻击图标']
    assert info['质量'] == 'UNKNOWN'
    assert info['图标ID'] is None and info['物品ID'] is None


def test_out_of_range_identity_degrades_quality():
    payload = _base()
    _icon_page(payload, icon=0)
    _state, _reason, fields = _observe(payload)
    assert fields['自动攻击图标']['质量'] == 'UNKNOWN'
    assert fields['自动攻击图标']['图标ID'] is None


def test_absent_marker_leaves_no_icon_field():
    payload = _base()
    _state, _reason, fields = _observe(payload)
    assert '自动攻击图标' not in fields
