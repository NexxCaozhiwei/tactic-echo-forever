"""环境观察页整数键／字符串键兼容回归：只验证只读解释，不产生输入。"""
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))
from strategy_preview import public_state


def fields_with_pages(pages, now=100.0):
    return {
        '观察帧时间': now,
        '战斗': 1,
        '移动': 0,
        '环境观察原始页': dict(pages),
        'CDM观察': [],
        '动作目录': [],
    }


def json_round_trip(fields):
    return json.loads(json.dumps(fields, ensure_ascii=False))


def test_distance_page_survives_json_round_trip():
    pages = {0: 2, 2: 10 * 64 + 20, 3: 2 * 64 + 2}
    runtime = public_state(fields_with_pages(pages), 100.0)
    replayed = public_state(json_round_trip(fields_with_pages(pages)), 100.0)
    assert runtime['distance_low'] == 10 and runtime['distance_high'] == 20
    assert replayed['distance_low'] == runtime['distance_low']
    assert replayed['distance_high'] == runtime['distance_high']
    assert replayed['target_type'] == runtime['target_type'] == 'enemy'
    assert replayed['enemy_count'] == runtime['enemy_count'] == 2


def test_exact_distance_round_trip():
    fields = fields_with_pages({2: 12 * 64 + 12})
    assert public_state(json_round_trip(fields), 100.0)['distance'] == 12


def test_missing_or_sentinel_page_stays_unknown():
    missing = public_state(fields_with_pages({0: 2}), 100.0)
    sentinel = public_state(fields_with_pages({2: 4095}), 100.0)
    for state in (missing, sentinel):
        assert state['distance'] is None
        assert 'distance_low' not in state
        assert 'distance_high' not in state
    invalid = public_state(fields_with_pages({2: 63 * 64 + 5}), 100.0)
    assert invalid['distance'] is None and 'distance_low' not in invalid


def test_all_environment_pages_round_trip():
    pages = {0: 2, 1: 752, 2: 660, 3: 65, 4: 0, 5: 65, 6: 65, 7: 65, 8: 65,
             9: 65, 10: 0, 11: 62, 12: 136, 13: 1008, 14: 3}
    runtime = public_state(fields_with_pages(pages), 100.0)
    replayed = public_state(json_round_trip(fields_with_pages(pages)), 100.0)
    assert runtime == replayed
    assert replayed['target_details']['level'] == 62
    assert replayed['control_probe']['complete'] is True
    assert len(replayed['nearby_enemies']) == 6


def test_real_log_replay_when_available():
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'TEKNextQtWorkspace' / 'logs'
    if not base.is_dir():
        pytest.skip('无运行日志')
    frames = []
    for path in sorted(base.glob('tef-lab-*.jsonl'), key=lambda p: p.stat().st_mtime, reverse=True):
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if record.get('event') == 'format10_public_state' and '2' in record.get('fields', {}).get('环境观察原始页', {}):
                frames.append(record['fields'])
                break
        if frames:
            break
    if not frames:
        pytest.skip('日志中无有效距离页')
    state = public_state(frames[0], frames[0].get('观察帧时间', 0.0))
    assert 'distance' in state or 'distance_low' in state
