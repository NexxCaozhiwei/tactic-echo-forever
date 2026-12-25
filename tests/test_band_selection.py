"""档位连续多选映射与唯一档位边界语义测试。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))

from band_selection import (band_bounds, band_in_range, band_label, bands_for_kind,
                            bounds_from_selection, next_selection, selection_from_bounds)
from strategy_preview import preview_row


def test_band_bounds_and_labels_are_half_open_except_last_band():
    assert band_bounds(2, 5) == (40, 59)
    assert band_bounds(4, 5) == (80, 100)
    assert band_bounds(3, 10) == (30, 39)
    assert band_bounds(9, 10) == (90, 100)
    assert band_label(1, 5) == '20–40'
    assert band_label(9, 10) == '90–100'
    assert bands_for_kind('health') == 10
    assert bands_for_kind('resource') == 10
    assert bands_for_kind('mana') == 10
    assert bands_for_kind('targetHealth') == 10
    assert bands_for_kind('distance') is None
    assert band_bounds(5, 5) is None
    assert band_bounds(0, 7) is None


def test_contiguous_selection_maps_to_min_max_and_rejects_legacy_non_aligned():
    assert bounds_from_selection([0, 1], 5) == (0, 39)
    assert bounds_from_selection([4], 5) == (80, 100)
    assert bounds_from_selection([2, 3], 10) == (20, 39)
    assert bounds_from_selection([], 5) == (None, None)
    assert bounds_from_selection([0, 2], 5) is None
    assert bounds_from_selection([5], 5) is None
    assert selection_from_bounds(0, 39, 5) == [0, 1]
    assert selection_from_bounds(0, 39, 10) == [0, 1, 2, 3]
    assert selection_from_bounds(80, 100, 5) == [4]
    assert selection_from_bounds(80, 100, 10) == [8, 9]
    assert selection_from_bounds(40, 100, 5) == [2, 3, 4]
    assert selection_from_bounds(0, 50, 5) == []
    assert selection_from_bounds(1, 39, 5) == []
    assert selection_from_bounds(None, None, 5) == []
    assert selection_from_bounds(None, 39, 5) == [0, 1]
    assert selection_from_bounds(80, None, 5) == [4]


def test_next_selection_click_transitions_use_post_click_checked_state():
    # checked=True 表示点击前未选（Qt 先翻转按钮再发出 clicked）
    assert next_selection([], 0, True, 5) == [0]
    assert next_selection([0], 2, True, 5) == [0, 1, 2]
    assert next_selection([0, 1], 2, True, 5) == [0, 1, 2]
    assert next_selection([0, 1, 2], 4, True, 5) == [0, 1, 2, 3, 4]
    # checked=False 表示点击前已选：端点缩回、内部段重选、唯一段清空
    assert next_selection([0, 1, 2], 0, False, 5) == [1, 2]
    assert next_selection([0, 1, 2], 2, False, 5) == [0, 1]
    assert next_selection([0, 1, 2], 1, False, 5) == [1]
    assert next_selection([0], 0, False, 5) == []
    assert next_selection([3, 4], 3, False, 10) == [4]
    assert next_selection([0], 0, False, 10) == []
    # 状态与点击前选择不一致或参数非法时拒绝
    assert next_selection([0], 0, True, 5) is None
    assert next_selection([], 0, False, 5) is None
    assert next_selection([5], 0, True, 5) is None
    assert next_selection([0], 0, True, 7) is None


def test_each_percentage_belongs_to_exactly_one_band_and_thresholds_are_decisive():
    low_bands = [band_bounds(i, 5) for i in range(5)]
    assert [band_in_range(lo, hi, hi < 100, 0, 39) for lo, hi in low_bands] == [
        True, True, False, False, False]
    assert [band_in_range(lo, hi, hi < 100, 80, 100) for lo, hi in low_bands] == [
        False, False, False, False, True]
    # 40 只属于第 3 档 [40,59]；20 只属于第 2 档 [20,39]
    assert [lo <= 40 <= hi for lo, hi in low_bands].count(True) == 1
    assert [lo <= 20 <= hi for lo, hi in low_bands].count(True) == 1
    assert band_in_range(20, 39, True, 0, 39) is True
    assert band_in_range(40, 59, True, 0, 39) is False
    assert band_in_range(60, 79, True, 80, 100) is False
    assert band_in_range(80, 100, False, 80, 100) is True
    assert band_in_range(20, 39, True, None, 10) is False
    assert band_in_range(20, 39, True, None, 30) is None


def test_combo_points_six_integer_bands_and_click_transitions():
    assert bands_for_kind('comboPoints') == 6
    assert [band_bounds(i, 6) for i in range(6)] == [(i, i) for i in range(6)]
    assert [band_label(i, 6) for i in range(6)] == ['0', '1', '2', '3', '4', '5']
    assert band_bounds(6, 6) is None
    assert bounds_from_selection([2, 3, 4], 6) == (2, 4)
    assert bounds_from_selection([5], 6) == (5, 5)
    assert bounds_from_selection([], 6) == (None, None)
    assert bounds_from_selection([1, 3], 6) is None
    assert selection_from_bounds(2, 4, 6) == [2, 3, 4]
    assert selection_from_bounds(0, 5, 6) == [0, 1, 2, 3, 4, 5]
    assert selection_from_bounds(None, 3, 6) == [0, 1, 2, 3]
    assert selection_from_bounds(3, None, 6) == [3, 4, 5]
    assert selection_from_bounds(None, None, 6) == []
    # 超出 0～5 的旧配置不擅自高亮半段，保留数值输入
    assert selection_from_bounds(5, 10, 6) == []
    assert selection_from_bounds(0, 10, 6) == []
    assert selection_from_bounds(1, 2.5, 6) == []
    assert next_selection([], 2, True, 6) == [2]
    assert next_selection([2], 5, True, 6) == [2, 3, 4, 5]
    assert next_selection([2, 3, 4, 5], 2, False, 6) == [3, 4, 5]
    assert next_selection([2, 3, 4, 5], 5, False, 6) == [2, 3, 4]
    assert next_selection([2, 3, 4, 5], 3, False, 6) == [3]
    assert next_selection([3], 3, False, 6) == []
    assert next_selection([6], 0, True, 6) is None


def test_preview_hysteresis_thresholds_never_return_unknown_on_any_band():
    fields = {
        '观察帧时间': 10.0, '职业': 8, '战斗': 1, '移动': 0,
        '环境观察原始页': {0: 2, 2: 12 * 64 + 12, 3: 6 * 64 + 24, 10: 0},
        '动作目录': [], '技能属性目录': {},
        '采集帧身份': {'session': 1, 'tick': 1, 'observed_at': 10.0, 'bounds': (0, 0, 100, 100)},
        '施法事件观察': {'身份版本': 2, '序号': 1, '事件': []},
    }
    low = {'kind': 'mana', 'min': 0, 'max': 39}
    high = {'kind': 'mana', 'min': 80, 'max': 100}
    for index in range(10):
        lo, hi = band_bounds(index, 10)
        fields['生命和资源观察'] = {'法力': {'区间': (lo, hi + (1 if hi < 100 else 0)),
                                           '来源': 'NATIVE_VISUAL', '质量': 'OBSERVATION_ONLY'}}
        expected_low = index < 4
        expected_high = index >= 8
        assert preview_row({'strategies': {1: {'mode': 'use', 'conditions': {1: low}}}},
                           fields, 10.1, mode='priority')[0] is expected_low
        assert preview_row({'strategies': {1: {'mode': 'use', 'conditions': {1: high}}}},
                           fields, 10.1, mode='priority')[0] is expected_high
