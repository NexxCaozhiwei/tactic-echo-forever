"""【临时探针·验证后删除】奥冲四格层数信号的只读观察与日志。

用途：验证第十版 Format10Arcane 的四格（1787–1790，表达 ≥1/≥2/≥3/≥4 层）
在桌面端是否能随游戏奥冲层数变化。只读取 fields['奥冲观察']，不参与
任何策略求值、候选选择或输入路径；验证成功后整个模块连同调用点一并删除。
"""
import time

# 四格对应 ≥1 / ≥2 / ≥3 / ≥4；逐级一致时可推断层数，否则未知。
THRESHOLDS = (1, 2, 3, 4)


def read_bits(fields):
    """从观察字段取四格原始布尔/未知，附带帧身份与来源，不改写任何值。"""
    fields = fields if isinstance(fields, dict) else {}
    observation = fields.get('奥冲观察') or {}
    observation = observation if isinstance(observation, dict) else {}
    raw = observation.get('CDM层数阈值') or ()
    bits = tuple(value if type(value) is bool else None for value in raw[:4])
    bits = bits + (None,) * (4 - len(bits))
    return {
        'bits': bits,
        'source': observation.get('来源', 'UNKNOWN'),
        'quality': observation.get('质量', 'UNKNOWN'),
        'observed_at': fields.get('观察帧时间'),
        'frame': fields.get('采集帧身份'),
    }


def inferred_stack(bits):
    """四格全明确且逐级一致（真在前、假在后）时推断层数；否则未知。

    这是四格阈值条件的组合结论，不是把 Secret 数值转成公开数值。
    """
    if any(value is None for value in bits):
        return None
    count = sum(1 for value in bits if value)
    if list(bits) != [True] * count + [False] * (len(bits) - count):
        return None
    return count


def describe(sample):
    """生成诊断面板单行文本。"""
    bits = sample['bits']
    shown = '／'.join('≥%d:%s' % (threshold, '亮' if value is True else '灭' if value is False else '?')
                     for threshold, value in zip(THRESHOLDS, bits))
    return '探针｜奥冲四格 %s → 推断 %s 层（来源 %s／质量 %s）' % (
        shown, inferred_stack(bits) if inferred_stack(bits) is not None else '未知',
        sample['source'], sample['quality'])


def log_details(sample, previous, now):
    """生成日志字段：记录每次四格变化，含帧身份、年龄和来源，便于对照实机。"""
    stamp = sample['observed_at']
    age_ms = round((now - stamp) * 1000) if type(stamp) in (int, float) and 0 <= now - stamp < 1e8 else None
    frame = sample['frame'] if isinstance(sample['frame'], dict) else {}
    return {
        'bits': list(sample['bits']),
        'bits_previous': list(previous) if previous is not None else None,
        'inferred_stack': inferred_stack(sample['bits']),
        'source': sample['source'],
        'quality': sample['quality'],
        'observed_at': stamp,
        'age_ms': age_ms,
        'frame_session': frame.get('session'),
        'frame_tick': frame.get('tick'),
    }


class Probe:
    """有界去重：仅当四格组合变化时落一条日志，避免每帧刷屏。"""

    def __init__(self, logger):
        self.logger = logger
        self.previous = None
        self.count = 0

    def observe(self, fields, now=None):
        now = time.monotonic() if now is None else now
        sample = read_bits(fields)
        bits = sample['bits']
        if bits == self.previous:
            return sample
        # 无有效观察帧时只在界面提示，不写日志，避免"等待中"污染证据。
        if not any(value is not None for value in bits):
            self.previous = None
            return sample
        details = log_details(sample, self.previous, now)
        if self.logger is not None:
            self.logger.write('arcane_stack_probe', **details)
        self.previous = bits
        self.count += 1
        return sample
