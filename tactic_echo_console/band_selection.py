"""生命／资源／法力／目标生命／连击点档位的连续多选与 min/max 双向映射。

Format 10 阶梯曲线把每个百分比归入且有且仅归入一个档位：count 个等分中
第 i 档覆盖 [i*100//count, (i+1)*100//count)，末档包含 100。例如 10 档时
实际值 40 只属于第 4 档 [40,49]，不属于 [30,39]。
连击点使用 6 个整数单值档位（0～5），第 i 档即 [i, i]。

本模块只处理纯数值映射，不含 Qt 依赖；既供 Qt 区间选择控件使用，也供
求值器核对档位上界是否包含 100。
"""

BAND_COUNT = {'health': 10, 'resource': 10, 'mana': 10, 'targetHealth': 10, 'comboPoints': 6}
VALID_COUNTS = (5, 6, 10)


def bands_for_kind(kind):
    """返回该条件对应的档位数；非档位条件返回 None。"""
    return BAND_COUNT.get(kind)


def band_bounds(index, count):
    """返回第 index 档的整数闭区间 (low, high_inclusive)。"""
    if type(index) is not int or type(count) is not int or count not in VALID_COUNTS or not 0 <= index < count:
        return None
    if count == 6:
        return index, index
    low = index * 100 // count
    high = (index + 1) * 100 // count - 1 if index < count - 1 else 100
    return low, high


def band_label(index, count):
    """界面标签：百分比档位显示阶梯边界（如 20–40），连击点显示点数。"""
    bounds = band_bounds(index, count)
    if bounds is None:
        return ''
    if count == 6:
        return str(bounds[0])
    upper = (index + 1) * 100 // count
    return '%d–%d' % (bounds[0], upper)


def bounds_from_selection(indices, count):
    """连续多选档位索引 → (min, max)；空选返回 (None, None)；非连续或越界返回 None。"""
    if count not in VALID_COUNTS:
        return None
    if not indices:
        return (None, None)
    try:
        ordered = sorted(set(indices))
    except TypeError:
        return None
    if ordered != list(range(ordered[0], ordered[-1] + 1)):
        return None
    first = band_bounds(ordered[0], count)
    last = band_bounds(ordered[-1], count)
    if first is None or last is None:
        return None
    return first[0], last[1]


def selection_from_bounds(minimum, maximum, count):
    """只把与档位边界完全对齐的 min/max 映射为连续选中段；其余返回空列表。

    旧配置中落在档位内部的阈值（如 0..50）不会擅自改写或高亮半段，
    保留数值输入，直到用户显式点击档位段。
    """
    if count not in VALID_COUNTS:
        return []
    if minimum is None and maximum is None:
        return []
    lo = 0 if minimum is None else minimum
    hi = (5 if count == 6 else 100) if maximum is None else maximum
    if (type(lo) not in (int, float) or type(hi) not in (int, float)
            or lo < 0 or hi > (5 if count == 6 else 100) or lo > hi or lo % 1 != 0 or hi % 1 != 0):
        return []
    lo, hi = int(lo), int(hi)
    start = next((i for i in range(count) if band_bounds(i, count)[0] == lo), None)
    end = next((i for i in range(count) if band_bounds(i, count)[1] == hi), None)
    if start is None or end is None or start > end:
        return []
    return list(range(start, end + 1))


def next_selection(before, index, checked, count):
    """根据点击前的选中段与点击后按钮状态计算连续多选结果。

    before 为点击前已选档位索引；index 为被点击档位；checked 为 Qt clicked
    信号给出的点击后状态（True 表示原本未选，False 表示原本已选）。返回新选中
    索引列表；参数与状态不一致时返回 None。
    """
    if count not in VALID_COUNTS or type(index) is not int or not 0 <= index < count or type(checked) is not bool:
        return None
    try:
        prior = sorted(set(before))
    except TypeError:
        return None
    if any(type(i) is not int or not 0 <= i < count for i in prior):
        return None
    if checked:
        if index in prior:
            return None
        if not prior:
            return [index]
        return list(range(min(prior[0], index), max(prior[-1], index) + 1))
    if index not in prior:
        return None
    if len(prior) == 1:
        return []
    if index == prior[0] or index == prior[-1]:
        return [i for i in prior if i != index]
    return [index]


def band_in_range(low, high, upper_exclusive, minimum, maximum):
    """单个档位与用户条件区间的保守三态比较。

    upper_exclusive 为真时，该档实际整数上界为 high-1（末档为 100 时传 False）。
    完全在条件内为 True、完全在条件外为 False、交叉或参数非法为 None。
    """
    if (any(type(v) not in (int, float) or v != v or v in (float('inf'), float('-inf'))
            for v in (low, high))
            or any(v is not None and (type(v) not in (int, float) or v != v
                                      or v in (float('inf'), float('-inf')))
                   for v in (minimum, maximum))):
        return None
    top = high - 1 if upper_exclusive and high > 0 else high
    if low < 0 or top < low or top > 100 or high > 100:
        return None
    if (minimum is not None and top < minimum) or (maximum is not None and low > maximum):
        return False
    if (minimum is None or low >= minimum) and (maximum is None or top <= maximum):
        return True
    return None
