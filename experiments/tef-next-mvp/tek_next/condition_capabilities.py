"""策略条件的统一能力声明，供校验、预览和 Qt 编辑器共用。"""


CLASS_IDS = {
    'WARRIOR': 1, 'PALADIN': 2, 'HUNTER': 3, 'ROGUE': 4, 'PRIEST': 5,
    'DEATHKNIGHT': 6, 'SHAMAN': 7, 'MAGE': 8, 'WARLOCK': 9, 'MONK': 10,
    'DRUID': 11, 'DEMONHUNTER': 12, 'EVOKER': 13,
}
CLASS_TOKENS = {value: key for key, value in CLASS_IDS.items()}
MAINTENANCE_SUPPORTED_CLASSES = ('MAGE',)
PUBLIC_OBSERVATION_MODES = ('public', 'priority', 'list', 'maintenance')
NATIVE_VISUAL_STRATEGY_MODES = ('priority', 'list')

MODE_NAMES = {
    'public': '公开状态只读预览',
    'priority': 'APL 优先级',
    'list': '固定列表／技能组',
    'maintenance': '增益维护',
}


def _cap(name, group, parameters, source, *, status='PUBLIC', classes=None,
         modes=('public', 'priority', 'list', 'maintenance'), source_modes=None, creatable=True,
         reason='', values=None, limits=None, radius_options=None, aliases=()):
    return {
        'name': name, 'group': group, 'parameters': tuple(parameters),
        'source': source, 'status': status,
        'source_modes': {key: tuple(value) for key, value in (source_modes or {}).items()},
        'classes': tuple(classes) if classes else None,
        'modes': tuple(modes), 'creatable': bool(creatable),
        'reason': reason, 'values': values, 'limits': limits,
        'radius_options': tuple(radius_options or ()),
        'aliases': tuple(aliases),
    }


CONDITION_CAPABILITIES = {
    'usable': _cap('技能可用性', '技能状态', ('value',), 'Format 10 公开动作目录：usable + power_ok'),
    'range': _cap('技能范围', '技能状态', ('value',), 'Format 10 公开动作目录：in_range'),
    'cooldown': _cap('技能冷却', '技能状态', ('value',), 'Format 10 公开动作目录：cooldown_ready'),
    'learned': _cap('已学技能', '技能状态', ('value', 'spellID'), 'Format 10 公开动作目录：learned'),
    'succeeded': _cap('成功记录', '技能状态', ('value', 'spellID'), 'Format 10 公开施法事件／TEK CastHistory'),
    'moving': _cap('移动状态', '自身状态', ('value',), 'Format 10 公开环境页'),
    'combat': _cap('战斗状态', '自身状态', ('value',), 'Format 10 公开环境页'),
    'lossOfControl': _cap('自身失控', '自身状态', ('value', 'control'), 'Format 10 公开失控页；仅已编码类型'),
    'distance': _cap('目标距离', '目标与环境', ('min', 'max', 'op', 'threshold'), 'Format 10 公开距离区间', limits=2000),
    'targetType': _cap('目标类型', '目标与环境', ('target',), 'Format 10 公开目标类型'),
    'enemies': _cap('可见敌人数', '目标与环境', ('min', 'max'), 'Format 10 公开可见敌人数；仅精确计数可比较', status='LIMITED',
                    reason='计数为区间时不能判断门槛，只有精确人数可比较。', limits=40),
    'nearbyEnemies': _cap('范围内敌人数', '目标与环境', ('min', 'max', 'radius'), 'Format 10 公开半径计数页',
                          status='LIMITED', reason='当前公开半径仅有 5、10、20、25、30、35 码；40 码旧值仅保留，不会伪造观察。',
                          limits=40, radius_options=(5, 10, 20, 25, 30, 35)),
    'cdmCooldown': _cap('CDM 冷却', 'CDM 状态', ('value', 'cdmSpellID', 'cooldownID', 'cdmCategory'),
                        'TEFN 配置观察分页；PUBLIC，或 APL／列表可用的 NATIVE_VISUAL', status='LIMITED',
                        source_modes={'PUBLIC':PUBLIC_OBSERVATION_MODES,
                                      'NATIVE_VISUAL':NATIVE_VISUAL_STRATEGY_MODES},
                        reason='必须在 TEFN 启用并观察精确 CDM 项；PUBLIC 与 NATIVE_VISUAL 保持不同来源和质量。'),
    'cdmBuff': _cap('CDM 增益', 'CDM 状态', ('value', 'cdmSpellID', 'cooldownID', 'cdmCategory'),
                    'TEFN 配置观察分页；PUBLIC，或 APL／列表可用的 NATIVE_VISUAL', status='LIMITED',
                    source_modes={'PUBLIC':PUBLIC_OBSERVATION_MODES,
                                  'NATIVE_VISUAL':NATIVE_VISUAL_STRATEGY_MODES},
                    reason='必须在 TEFN 启用并观察精确 CDM 项；PUBLIC 与 NATIVE_VISUAL 保持不同来源和质量。'),
    'auraPresence': _cap('光环存在状态', '光环状态', ('value', 'spellID'),
                         'TEFN 自身有益光环观察：NATIVE_VISUAL／OBSERVATION_ONLY', status='LIMITED',
                         modes=('priority', 'list'),
                         source_modes={'NATIVE_VISUAL':NATIVE_VISUAL_STRATEGY_MODES},
                         reason='可填写任意正整数 SpellID；必须在 TEFN 光环观察配置中添加并启用相同身份。APL／列表可消费通过身份、状态和新鲜度校验的结果；增益维护和普通公开预览未开放该来源。'),
    'internalCooldown': _cap('人工内置 CD', '技能状态', ('threshold',), 'TEK 本地精确尝试／成功历史', status='LIMITED',
                             creatable=False, reason='本地计时只用于已确认的工作台尝试历史，不是游戏公开冷却；由技能属性单独设置。'),
    'arcaneBlastStacks': _cap('奥冲层数', '职业专属', ('min', 'max'), '无公开 AP 数值映射', status='UNSUPPORTED',
                              classes=('MAGE',), modes=(), creatable=False,
                              reason='法师奥术冲击层数没有接入公开 AP 字段；现有配置保留并返回 UNKNOWN。', limits=4),
    'comboPoints': _cap('连击点', '职业专属', ('min', 'max'), '无公开 AP 数值映射', status='UNSUPPORTED',
                        classes=('ROGUE',), modes=(), creatable=False,
                        reason='潜行者连击点没有接入公开 AP 字段；现有配置保留并返回 UNKNOWN。', limits=10),
    'cdmStacks': _cap('CDM 层数', 'CDM 状态', ('min', 'max', 'spellID'), '当前未实现层数解码', status='UNSUPPORTED',
                      modes=(), creatable=False, reason='CDM 层数没有当前可用的观察字段；现有配置保留并返回 UNKNOWN。', limits=255),
    'rangedEnemies': _cap('旧版远程敌人别名', '目标与环境', ('min', 'max', 'radius'), '兼容字段，迁移为 nearbyEnemies',
                          status='LEGACY', modes=(), creatable=False,
                          reason='仅兼容旧配置；清理时会规范化为 nearbyEnemies。', limits=40, aliases=('nearbyEnemies',)),
}


def capability(kind):
    return CONDITION_CAPABILITIES.get(kind)


def supported_kinds():
    return frozenset(CONDITION_CAPABILITIES)


def observation_source_allowed(kind, source, mode):
    """依据条件能力表判断来源能否用于该入口；来源标签不代表数据已有效。"""
    item = capability(kind)
    if item is None:
        return False
    modes = item.get('source_modes', {}).get(source, ())
    return mode in modes


def creatable_kinds(mode='public', class_token=None):
    result = []
    for kind, item in CONDITION_CAPABILITIES.items():
        if not item['creatable'] or mode not in item['modes']:
            continue
        classes = item['classes']
        if classes and class_token not in classes:
            continue
        result.append(kind)
    return tuple(result)


def kind_status(kind, mode='public', class_token=None):
    item = capability(kind)
    if item is None:
        return 'UNKNOWN', '未知条件；旧配置将原样保留。'
    if item['classes'] and class_token is None:
        return 'CLASS_UNKNOWN', '职业身份未知，不能确认该条件适用于当前角色。'
    if item['classes'] and class_token not in item['classes']:
        return 'NOT_APPLICABLE', '仅适用于：' + '、'.join(item['classes'])
    if mode not in item['modes']:
        return 'UNAVAILABLE_IN_MODE', item['reason'] or ('当前模式不消费该条件来源：' + item['source'])
    return item['status'], item['reason']


def is_mode_value_supported(field, value, mode):
    """判断高级属性是否在当前实验入口实现；不更改也不清除旧值。"""
    supported = {
        'targetMode': {
            'priority': ('auto',), 'list': ('auto',),
            'maintenance': ('auto', 'self'),
        },
        'trigger': {
            'priority': ('continuous', 'edge', 'combat'),
            'list': ('continuous', 'edge', 'combat'),
            'maintenance': ('continuous',),
        },
        'scope': {'priority': ('entry', 'spell'), 'list': ('entry', 'spell'),
                  'maintenance': ('entry',)},
        'preempt': {'priority': (False,), 'list': (False,), 'maintenance': (False,)},
        'preemptChannel': {'priority': (False,), 'list': (False,), 'maintenance': (False,)},
        'emergency': {'priority': (False,), 'list': (False,), 'maintenance': (False,)},
        'after': {'priority': ('resume',), 'list': ('resume',), 'maintenance': ('resume',)},
    }
    return value in supported.get(field, {}).get(mode, ())
