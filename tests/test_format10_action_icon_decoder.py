"""动作实时图标页 241：7 页重组、代次隔离与日志签名。"""
import sys
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]
from format10_observer import Format10Observer
from format10_wire import encode_frame, CELLS
from bridge import format10_log_signature


def _base():
    payload = bytearray(CELLS)
    payload[18:28] = bytes((8, 60, 1, 0, 0, 0, 255, 255, 0, 161))
    payload[952] = 184
    payload[953] = 7
    payload[954] = 1
    payload[160:163] = (20356).to_bytes(3, 'little')
    return payload


def _page(payload, page, icons=None, *, valid=1, revision=7):
    payload[2496] = 241
    payload[2497] = page
    payload[2498] = valid
    payload[2499] = revision
    for j in range(15):
        value = (icons or {}).get(j, 0)
        payload[2500 + 4 * j:2504 + 4 * j] = value.to_bytes(4, 'big')


def _observe_pages(payload, pages):
    obs = Format10Observer()
    # 预热新鲜度基线，避免首帧 WAITING 不解析图标页。
    obs.read(encode_frame(payload, 1, 1, 1, mode=1, size=1), 1, 0.1)
    result = None
    for step, item in enumerate(pages, start=2):
        page, icons, *rest = item
        _page(payload, page, icons, **(rest[0] if rest else {}))
        result = obs.read(encode_frame(payload, 1, step, 1, mode=1, size=1), 1, step * 0.1)
    return result


def test_complete_seven_pages_publish_public_action_icons():
    payload = _base()
    pages = [(page, {0: 135999} if page == 0 else {}) for page in range(7)]
    state, _reason, fields = _observe_pages(payload, pages)
    assert state == 'OBSERVING'
    assert fields['动作图标目录质量'] == 'COMPLETE'
    assert fields['动作图标代次'] == 7
    assert fields['动作图标目录'] == [
        {'button': 1, 'kind': 'spell', 'objectID': 20356,
         'fileDataID': 135999, 'quality': 'PUBLIC', 'source': 'PUBLIC'}]
    assert '动作图标目录' not in format10_log_signature(fields)


def test_incomplete_pages_do_not_publish_partial_catalog():
    payload = _base()
    state, _reason, fields = _observe_pages(payload, [(0, {0: 135999}), (1, {})])
    assert state == 'OBSERVING'
    assert fields['动作图标目录质量'] == 'VALID'
    assert '动作图标目录' not in fields


def test_sparse_action_buttons_publish_icons_by_button_number():
    """按钮 9 空缺导致动作目录稀疏时，按钮 15/16 的实时图标仍须按按钮号对齐发布。"""
    payload = _base()
    payload[160 + 14 * 8:160 + 14 * 8 + 3] = (20928).to_bytes(3, 'little')
    payload[160 + 15 * 8:160 + 15 * 8 + 3] = (20923).to_bytes(3, 'little')
    pages = [(0, {0: 135999, 14: 135960}), (1, {0: 135926})]
    pages += [(page, {}) for page in range(2, 7)]
    state, _reason, fields = _observe_pages(payload, pages)
    assert state == 'OBSERVING'
    assert fields['动作图标目录质量'] == 'COMPLETE'
    got = {(e['button'], e['objectID'], e['fileDataID']) for e in fields['动作图标目录']}
    assert (1, 20356, 135999) in got
    assert (15, 20928, 135960) in got
    assert (16, 20923, 135926) in got


def test_invalid_page_or_revision_or_unknown_flag_never_publishes():
    payload = _base()
    for page, icons, kwargs in (
        (8, {0: 135999}, {}),
        (0, {0: 135999}, {'revision': 6}),
        (0, {0: 135999}, {'valid': 0}),
    ):
        state, _reason, fields = _observe_pages(payload, [(page, icons, kwargs)])
        assert state == 'OBSERVING'
        assert fields['动作图标目录质量'] in ('INVALID', 'UNKNOWN')
        assert '动作图标目录' not in fields


def test_revision_change_discards_incomplete_previous_pages():
    payload = _base()
    pages = [(page, {0: 135999} if page == 0 else {}) for page in range(6)]
    obs = Format10Observer()
    obs.read(encode_frame(payload, 1, 1, 1, mode=1, size=1), 1, 0.1)
    for step, (page, icons) in enumerate(pages, start=2):
        _page(payload, page, icons)
        obs.read(encode_frame(payload, 1, step, 1, mode=1, size=1), 1, step * 0.1)
    payload[953] = 8
    _page(payload, 6, {}, revision=8)
    state, _reason, fields = obs.read(encode_frame(payload, 1, 8, 1, mode=1, size=1), 1, 0.8)
    assert state == 'OBSERVING'
    assert fields['动作图标目录质量'] == 'VALID'
    assert '动作图标目录' not in fields
