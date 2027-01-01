"""策略条件的统一能力声明，供校验、预览和 Qt 编辑器共用。"""


CLASS_IDS = {
    'WARRIOR': 1, 'PALADIN': 2, 'HUNTER': 3, 'ROGUE': 4, 'PRIEST': 5,
    'DEATHKNIGHT': 6, 'SHAMAN': 7, 'MAGE': 8, 'WARLOCK': 9, 'MONK': 10,
    'DRUID': 11, 'DEMONHUNTER': 12, 'EVOKER': 13,
}
CLASS_TOKENS = {value: key for key, value in CLASS_IDS.items()}
# 2026-12-25 用户要求：增益维护对全部职业开放；保留常量名兼容既有调用点。
MAINTENANCE_SUPPORTED_CLASSES = tuple(CLASS_IDS)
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
    'usable': _cap('技能可用性', '技能状态', ('value',), 'Format 10 公开动作目录：usable + power_ok', creatable=False, reason='本技能默认资格自动管理；旧显式条件保留求值。'),
    'range': _cap('技能范围', '技能状态', ('value',), 'Format 10 公开动作目录：in_range', creatable=False, reason='默认资格按范围适用性处理；旧条件读取原始范围，不能自动清理。'),
    'cooldown': _cap('技能冷却', '技能状态', ('value',), 'Format 10 公开动作目录：cooldown_ready', creatable=False, reason='冷却默认资格自动管理；旧显式条件保留求值。'),
    'learned': _cap('指定技能已学状态', '技能状态', ('value', 'spellID'), 'Format 10 公开动作目录：learned'),
    'succeeded': _cap('成功记录', '技能状态', ('value', 'spellID'), 'Format 10 公开施法事件／TEK CastHistory'),
    'moving': _cap('移动状态', '自身状态', ('value',), 'Format 10 公开环境页'),
    'combat': _cap('战斗状态', '自身状态', ('value',), 'Format 10 公开环境页'),
    'lossOfControl': _cap('自身失控', '自身状态', ('value', 'control'), 'Format 10 公开失控页；仅已编码类型'),
    'distance': _cap('目标距离', '目标与环境', ('min', 'max', 'op', 'threshold'), 'Format 10 公开距离区间', limits=2000),
    'targetType': _cap('目标类型', '目标与环境', ('target',), 'Format 10 公开目标类型'),
    'targetClassification': _cap(
        '目标分类', '目标与环境', ('classification',), 'Format 10 公开环境页 1：目标分类',
        values=(('normal', '普通'), ('rare', '稀有'), ('elite', '精英'), ('rareelite', '稀有精英'),
                ('worldboss', '首领'), ('minus', '弱小'), ('trivial', '低威胁')),
        reason='仅在公开环境页 1 给出已编码分类时求值；未知、过期或目标变化导致页失效时保持 UNKNOWN。'),
    'targetCreatureType': _cap(
        '目标生物类型', '目标与环境', ('creatureType',), 'Format 10 公开环境页 1：生物类型',
        values=(('beast', '野兽'), ('dragonkin', '龙类'), ('demon', '恶魔'), ('elemental', '元素生物'),
                ('giant', '巨人'), ('undead', '亡灵'), ('humanoid', '人型生物'), ('critter', '小动物'),
                ('mechanical', '机械'), ('not_specified', '未指定'), ('totem', '图腾'),
                ('non_combat_pet', '非战斗宠物'), ('gas_cloud', '气体云雾'), ('aberration', '可畏之物')),
        reason='仅在公开环境页 1 给出已编码生物类型时求值；未指定或编码未知保持 UNKNOWN，不推断。'),
    'targetIsPlayer': _cap('目标是否玩家', '目标与环境', ('value',),
                           'Format 10 公开环境页 1：玩家／NPC 身份',
                           reason='读取公开玩家身份；未知或页失效保持 UNKNOWN，不由目标类型或分类推断。'),
    'targetDead': _cap('目标死亡状态', '目标与环境', ('value',),
                       'Format 10 公开环境页 1：存活／死亡状态',
                       reason='读取公开死亡状态；未知或页失效保持 UNKNOWN，不由目标类型或分类推断。'),
    'enemies': _cap('可见敌人数', '目标与环境', ('min', 'max'), 'Format 10 公开可见敌人数区间',
                    reason='公开计数为上下界区间；区间完全落在条件范围内为真，完全在外为假，交叉时保持未知。', limits=40),
    'health': _cap('自身生命档位', '自身状态', ('min', 'max'),
                   'Format 10 生命和资源观察：自身生命 NATIVE_VISUAL／OBSERVATION_ONLY',
                   status='LIMITED', modes=('priority', 'list'),
                   source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                   reason='按公开染色十档区间比较百分比，不是精确生命数值；区间完全落在条件范围内为真，完全在外为假，交叉为未知。来源与质量保持 NATIVE_VISUAL／OBSERVATION_ONLY，不得改标为 PUBLIC。',
                   limits=100),
    'resource': _cap('当前资源档位', '自身状态', ('min', 'max'),
                     'Format 10 生命和资源观察：当前资源 NATIVE_VISUAL／OBSERVATION_ONLY',
                     status='LIMITED', modes=('priority', 'list'),
                     source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                     reason='按公开染色十档区间比较百分比，资源类型由游戏端当前专精决定；区间交叉时保持未知。来源与质量保持 NATIVE_VISUAL／OBSERVATION_ONLY。',
                     limits=100),
    'mana': _cap('法力档位', '自身状态', ('min', 'max'),
                 'Format 10 生命和资源观察：法力 NATIVE_VISUAL／OBSERVATION_ONLY',
                 status='LIMITED', modes=('priority', 'list'),
                 source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                 reason='按公开染色十档区间比较百分比，不是精确法力数值；区间交叉时保持未知。来源与质量保持 NATIVE_VISUAL／OBSERVATION_ONLY。',
                 limits=100),
    'targetHealth': _cap('目标生命档位', '目标与环境', ('min', 'max'),
                         'Format 10 生命和资源观察：目标生命 NATIVE_VISUAL／OBSERVATION_ONLY',
                         status='LIMITED', modes=('priority', 'list'),
                         source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                         reason='按公开染色十档区间比较百分比；无目标、颜色异常或区间交叉时保持未知。来源与质量保持 NATIVE_VISUAL／OBSERVATION_ONLY。',
                         limits=100),
    'targetCasting': _cap('目标施法状态', '目标与环境', ('value',),
                          'Format 10 施法观察：目标状态 NATIVE_VISUAL／OBSERVATION_ONLY',
                          status='LIMITED', modes=('priority', 'list'),
                          source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                          reason='目标处于施法或引导为活动，明确空闲为非活动；颜色不可确认时保持未知。来源保持原生视觉观察标签。'),
    'targetInterruptible': _cap('目标可打断', '目标与环境', ('value',),
                                'Format 10 施法观察：目标可打断 NATIVE_VISUAL／OBSERVATION_ONLY',
                                status='LIMITED', modes=('priority', 'list'),
                                source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                                reason='仅在目标施法且游戏端公开染色可打断状态时求值；空闲或颜色不可确认时保持未知。'),
    'targetCastDuration': _cap('目标施法总时长', '目标与环境', ('min', 'max'),
                               'Format 10 施法观察：目标总时长阈值 NATIVE_VISUAL／OBSERVATION_ONLY',
                               status='LIMITED', modes=('priority', 'list'),
                               source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                               reason='按阈值区间比较总时长（秒），不是精确时长；区间交叉或未施法时保持未知。支持小数秒。',
                               limits=10),
    'targetCastRemaining': _cap('目标施法剩余时长', '目标与环境', ('min', 'max'),
                                'Format 10 施法观察：目标剩余阈值 NATIVE_VISUAL／OBSERVATION_ONLY',
                                status='LIMITED', modes=('priority', 'list'),
                                source_modes={'NATIVE_VISUAL': NATIVE_VISUAL_STRATEGY_MODES},
                                reason='按阈值区间比较剩余时长（秒），不是精确时长；区间交叉或未施法时保持未知。支持小数秒。',
                                limits=10),
    'nearbyEnemies': _cap('范围内敌人数', '目标与环境', ('min', 'max', 'radius'), 'Format 10 公开半径计数页',
                          status='LIMITED', reason='当前公开半径仅有 5、10、20、25、30、35 码；40 码旧值仅保留，不会伪造观察。',
                          limits=40, radius_options=(5, 10, 20, 25, 30, 35)),
    'cdmCooldown': _cap('指定CDM冷却状态', 'CDM 状态', ('value', 'cdmSpellID', 'cooldownID', 'cdmCategory'),
                        'TEFN 配置观察分页；PUBLIC，或 APL／列表可用的 NATIVE_VISUAL', status='LIMITED',
                        source_modes={'PUBLIC':PUBLIC_OBSERVATION_MODES,
                                      'NATIVE_VISUAL':NATIVE_VISUAL_STRATEGY_MODES},
                        reason='必须在 TEFN 启用并观察精确 CDM 项；PUBLIC 与 NATIVE_VISUAL 保持不同来源和质量。'),
    'cdmBuff': _cap('CDM 增益', 'CDM 状态', ('value', 'cdmSpellID', 'cooldownID', 'cdmCategory'),
                    'TEFN 配置观察分页；PUBLIC，或 APL／列表可用的 NATIVE_VISUAL', status='LIMITED',
                    source_modes={'PUBLIC':PUBLIC_OBSERVATION_MODES,
                                  'NATIVE_VISUAL':NATIVE_VISUAL_STRATEGY_MODES},
                    reason='必须在 TEFN 启用并观察精确 CDM 项；PUBLIC 与 NATIVE_VISUAL 保持不同来源和质量。'),
    'auraPresence': _cap('光环存在状态', '光环状态', ('value', 'spellID', 'min', 'max'),
                         'TEFN 自身光环存在／阈值观察：NATIVE_VISUAL／OBSERVATION_ONLY', status='LIMITED',
                         modes=('priority', 'list'),
                         source_modes={'NATIVE_VISUAL':NATIVE_VISUAL_STRATEGY_MODES},
                         reason='可填写任意正整数 SpellID，不限职业与光环；必须在 TEFN 光环观察配置中添加并启用相同身份。不填层数时按“存在”观察求值；填写最小／最大层数时按同一 SpellID 的连续阈值 1..N 聚合为精确层数求值，增益与减益均可。层数需从阈值 1 连续配置，错乱或缺项按未知处理；增益维护和普通公开预览未开放该来源。'),
    'selfDispellable': _cap('自身可驱散减益', '增益与光环', ('value',),
                            'Format 10 自身可驱散原生视觉格：NATIVE_VISUAL／OBSERVATION_ONLY',
                            status='LIMITED', modes=('public', 'priority', 'list', 'maintenance'),
                            source_modes={'NATIVE_VISUAL': ('public', 'priority', 'list', 'maintenance')},
                            reason='按当前职业已学驱散技能编译原生 HARMFUL 候选类型，由客户端二态染色；可用于自身保护型维护与 APL 条件。未知、过期或颜色不稳定保持 UNKNOWN，不推断。'),
    'targetDispellable': _cap('目标可驱散减益', '增益与光环', ('value',),
                              'Format 10 目标可驱散原生视觉格：NATIVE_VISUAL／OBSERVATION_ONLY',
                              status='LIMITED', modes=('public', 'priority', 'list'),
                              source_modes={'NATIVE_VISUAL': ('public', 'priority', 'list')},
                              reason='按当前职业已学驱散技能编译目标 HARMFUL 原生候选类型；目标切换或代次不一致立即失效，仅供 APL／列表求值，不进入增益维护入口，也不提供每目标额度。'),
    'internalCooldown': _cap('人工内置 CD', '技能状态', ('threshold',), 'TEK 本地精确尝试／成功历史', status='LIMITED',
                             creatable=False, reason='本地计时只用于已确认的工作台尝试历史，不是游戏公开冷却；由技能属性单独设置。'),
    'arcaneBlastStacks': _cap('奥冲层数', '职业专属', ('min', 'max'), '无公开 AP 数值映射', status='UNSUPPORTED',
                              classes=('MAGE',), modes=(), creatable=False,
                              reason='法师奥术冲击层数没有接入公开 AP 字段；现有配置保留并返回 UNKNOWN。', limits=4),
    'comboPoints': _cap('连击点', '职业专属', ('min', 'max'), 'Format 10 连击点公开观察：UnitPower(ComboPoints) PUBLIC',
                        classes=('ROGUE',), limits=10,
                        reason='按原版 1.1.11／1.1.12 读取潜行者公开 UnitPower(ComboPoints) 整数，含边界；界面提供 0～5 六个单值档位连续多选，旧配置 0～10 阈值保留兼容。Secret、缺失、非整数、越界或职业身份未知保持 UNKNOWN，不从残留连击点推断目标有效。'),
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
            'priority': ('continuous', 'edge', 'target', 'combat'),
            'list': ('continuous', 'edge', 'target', 'combat'),
            'maintenance': ('continuous',),
        },
        'scope': {'priority': ('entry', 'spell'), 'list': ('entry', 'spell'),
                  'maintenance': ('entry',)},
        # 2026-12-11 用户取消"不得扩大外部自动输入"限制，要求对齐原版停止宏／抢占／尾部派发。
        # 值域放开为原版允许集合；实际能否形成候选仍由公开停止宏绑定、精确读条身份与输入保护门禁决定。
        'preempt': {'priority': (False, True), 'list': (False, True), 'maintenance': (False,)},
        'preemptChannel': {'priority': (False, True), 'list': (False, True), 'maintenance': (False,)},
        'emergency': {'priority': (False, True), 'list': (False, True), 'maintenance': (False, True)},
        'after': {'priority': ('resume', 'exit'), 'list': ('resume', 'exit'), 'maintenance': ('resume', 'exit')},
        # 2027-01-01 用户要求：APL／列表高级选项显式开启后，该条目允许公开脱战派发
        # （绕过游戏端 intent／gate，仍须前台、输入保护与动作身份复核）；默认关闭。
        'outsideCombat': {'priority': (False, True), 'list': (False, True), 'maintenance': (False, True)},
    }
    return value in supported.get(field, {}).get(mode, ())


# 新增菜单只消费此统一分类；旧条件使用独立兼容入口。
EDITOR_GROUPS = {
    '自身状态': ('moving','combat','lossOfControl','health','resource','mana'),
    '目标与环境': ('targetType','targetClassification','targetCreatureType','targetIsPlayer',
                   'targetDead','distance','nearbyEnemies','enemies','targetHealth',
                   'targetCasting','targetInterruptible','targetCastDuration','targetCastRemaining'),
    '增益与光环': ('cdmBuff','auraPresence','selfDispellable','targetDispellable'),
    '技能联动': ('cdmCooldown','succeeded'),
    '职业专属': ('comboPoints',),
    '高级条件': ('learned',),
}

def validate_editor_identity(condition, parent_spell_id=None, original=None):
    if condition.get('kind')!='learned': return
    if isinstance(original,dict) and original.get('kind')=='learned' and original.get('spellID')==condition.get('spellID'): return
    sid=condition.get('spellID')
    if type(sid) is not int or sid<=0 or sid==parent_spell_id:
        raise ValueError('指定技能已学状态必须填写其他技能的精确 ID；本技能已学由默认资格管理。')

def legacy_qualification_notes(row):
    notes=[]
    strategies=row.get('strategies',{}) if isinstance(row,dict) else {}
    for group in strategies.values() if isinstance(strategies,dict) else ():
        if not isinstance(group,dict): continue
        conditions=group.get('conditions',{})
        for condition in conditions.values() if isinstance(conditions,dict) else ():
            if not isinstance(condition,dict): continue
            kind=condition.get('kind'); mode=group.get('mode'); value=condition.get('value')
            if kind=='cooldown' and type(value) is bool and mode in ('use','skip'):
                compatible=(mode=='use' and value is False) or (mode=='skip' and value is True)
                notes.append('旧冷却条件：'+('与默认冷却门禁重复，可检查后手动清理。' if compatible else '可能与默认冷却门禁冲突；需结合整个条件组手动检查。'))
            elif kind=='range': notes.append('旧范围条件读取原始 in_range，与默认范围适用性不等价；保持原逻辑。')
            elif kind=='usable': notes.append('旧可用性条件仍参与原有组逻辑；与默认资格可能重复或相互限制，不自动清理。')
            elif kind=='learned' and condition.get('spellID',row.get('spellID'))==row.get('spellID'):
                notes.append('旧本技能已学条件保留；本技能已学也由默认资格检查。')
    return list(dict.fromkeys(notes))
