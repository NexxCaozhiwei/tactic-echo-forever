"""TEF Next 技能公开资格的未知状态放行约束。"""


# 用户指定：这些补充资格字段未知时不否决候选，但仍保留原始 UNKNOWN。
UNKNOWN_PASS_FIELDS = frozenset(('usable', 'power_ok', 'in_range'))
UNKNOWN_PASS_CONDITIONS = frozenset(('usable', 'range'))
TARGET_MODES = frozenset(('auto', 'self', 'friendly', 'enemy', 'ground'))


def unknown_qualification_passes(field, value):
    """调用方归一为 None 的已授权字段不作否决；显式 False 仍否决。"""
    return (value is None or value == 'UNKNOWN') and field in UNKNOWN_PASS_FIELDS


def range_qualification_passes(value):
    """NOT_APPLICABLE 不表示已确认技能真实射程。"""
    if value in ('TRUE', 'NOT_APPLICABLE', True):
        return True
    if value in ('FALSE', False):
        return False
    if value in ('UNKNOWN', None):
        return unknown_qualification_passes('in_range', None)
    return False


def _boolean(value):
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    return None


def target_mode_decision(raw_mode, fields):
    """返回 (允许, 规范模式, 诊断)。未知目标信息放行，但不主动改选目标。"""
    mode = raw_mode
    note = ''
    if mode is None or (isinstance(mode, str) and mode.strip().lower() in ('', 'unknown', '未知')):
        mode = 'auto'
        note = '目标方式未知，按 auto 透传；不主动切换游戏目标'
    elif isinstance(mode, str):
        mode = mode.strip().lower()

    if not isinstance(mode, str) or mode not in TARGET_MODES:
        return False, None, 'APL 目标方式配置无效'
    if mode == 'auto':
        return True, mode, note

    fields = fields if isinstance(fields, dict) else {}
    exists = _boolean(fields.get('目标存在'))
    hostile = _boolean(fields.get('目标敌对'))
    if mode == 'enemy':
        if exists is False or hostile is False:
            return False, mode, '已知目标不是可确认的敌对目标'
        if exists is None or hostile is None:
            note = '敌对目标关系未知，按约束放行；不主动切换目标'
        else:
            note = '敌对目标已确认；沿用当前目标'
    elif mode == 'friendly':
        if exists is False or hostile is True:
            return False, mode, '已知目标不是可确认的友方目标'
        if exists is None or hostile is None:
            note = '友方目标关系未知，按约束放行；不主动切换目标'
        else:
            note = '友方目标已确认；沿用当前目标'
    elif mode == 'self':
        note = '自身目标方式不执行主动选目标；沿用客户端当前施法行为'
    elif mode == 'ground':
        note = '地面目标方式不执行鼠标点地；仅透传已绑定按键'
    return True, mode, note


def cooldown_qualification_passes(value):
    """冷却门禁：仅明确冷却中才阻断，UNKNOWN 与明确就绪都放行。

    2026-12-10 用户确认的策略调整：NATIVE_VISUAL 的冷却就绪此前已被
    Format10Observer 写入 public_state 并当作 PUBLIC 资格使用；现明确这是
    实际运行后的产品决定，TEFN 实验统一改为「只有冷却中才阻断」。原始
    UNKNOWN 仍原样保留在字段与诊断中，不转写成已就绪或 PUBLIC。
    """
    return value is not True


def passive_qualification_passes(value):
    """仅公开明确被动才否决；未知不等于主动。"""
    return value is not True
