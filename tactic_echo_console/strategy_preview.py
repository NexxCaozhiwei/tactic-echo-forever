"""Format 10 状态与能力表允许的原生视觉观察；策略预览不发送输入。"""
import math
from maintenance_preview import aura_presence_state, aura_stack_state, cdm_state, dispel_state, evaluate_row
from condition_capabilities import CLASS_TOKENS, observation_source_allowed
from skill_eligibility import (metadata_target_profile, effect_relation,
                               player_only_effect_status, unit_range_eligibility)
from binding_codes import binding_from_token


def _boolean(value):
    return bool(value) if type(value) is int and value in (0, 1) else None


def configured_cdm_page(fields, *, require_index_set=False, require_total_range=False):
    """校验 TEFN 配置观察分页的公共结构，返回 (诊断, 分页) 或 None。

    所有预览入口共用整份分页、代次、长度和逐项身份的基线校验；各调用点
    额外的 index 集合或 total 取值约束通过参数显式声明，避免三份拷贝演进不一致。
    """
    if not isinstance(fields, dict) or fields.get('配置观察质量') != 'VALID':
        return None
    metadata = fields.get('配置观察诊断')
    configured = fields.get('配置观察')
    if not isinstance(metadata, dict) or type(metadata.get('total')) is not int or type(metadata.get('revision')) is not int:
        return None
    total = metadata['total']
    if require_total_range and not 1 <= total <= 255:
        return None
    if not isinstance(configured, (list, tuple)) or len(configured) != total:
        return None
    if any(not isinstance(item, dict) or item.get('revision') != metadata['revision']
           or (require_index_set and type(item.get('index')) is not int) for item in configured):
        return None
    if require_index_set and {item['index'] for item in configured} != set(range(1, total + 1)):
        return None
    return metadata, configured


def _environment_page(pages, index):
    """读取环境观察页；运行时整数键与日志／诊断包字符串键等价。"""
    if not isinstance(pages, dict):
        return None
    value = pages.get(index)
    if value is not None:
        return value
    return pages.get(str(index))


def _band_records(fields):
    """把生命／资源／目标生命染色档位转成严格带来源质量的百分比区间。

    只接受 Format 10 明确解码的 NATIVE_VISUAL／OBSERVATION_ONLY 档位；
    区间表示「落在其中的百分比范围」，不是精确数值，来源和质量原样保留。
    """
    raw = fields.get('生命和资源观察') if isinstance(fields, dict) else None
    if not isinstance(raw, dict):
        return {}
    mapping = {'health': '自身生命', 'resource': '当前资源',
               'mana': '法力', 'target_health': '目标生命'}
    result = {}
    for key, label in mapping.items():
        item = raw.get(label)
        if not isinstance(item, dict):
            continue
        bounds = item.get('区间')
        if (item.get('来源') == 'NATIVE_VISUAL' and item.get('质量') == 'OBSERVATION_ONLY'
                and isinstance(bounds, (list, tuple)) and len(bounds) == 2
                and all(type(v) is int and 0 <= v <= 100 for v in bounds)
                and bounds[0] < bounds[1]):
            result[key] = {'low': bounds[0], 'high': bounds[1],
                           'count': 10,
                           'upper_exclusive': bounds[1] < 100,
                           'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY'}
    return result


def _cast_observation(fields):
    """读取施法观察中的目标状态、可打断和时长阈值区间；来源与质量不改写。"""
    raw = fields.get('施法观察') if isinstance(fields, dict) else None
    if (not isinstance(raw, dict) or raw.get('来源') != 'NATIVE_VISUAL'
            or raw.get('质量') != 'OBSERVATION_ONLY'):
        return None
    return {key: raw.get(key) for key in ('目标状态', '目标可打断', '目标总时长', '目标剩余')}


def _combo_point_record(fields):
    """把 Format 10 连击点公开观察转为带来源质量的记录；未知不伪造为零。"""
    raw = fields.get('连击点观察') if isinstance(fields, dict) else None
    if (not isinstance(raw, dict) or raw.get('质量') != 'PUBLIC'
            or raw.get('来源') != 'PUBLIC' or raw.get('职业码') != 4):
        return None
    value = raw.get('数值')
    if type(value) is not int or not 0 <= value <= 10:
        return None
    maximum = raw.get('最大值')
    if maximum is not None and (type(maximum) is not int or not value <= maximum <= 10):
        return None
    return {'value': value, 'maximum': maximum,
            'source': 'PUBLIC', 'quality': 'PUBLIC', 'class_token': 'ROGUE'}


def _bounds(raw, maximum=None):
    if type(raw) is not int or not 0 <= raw <= 4095:
        return None
    low, high = divmod(raw, 64)
    if low == 63 or high == 63 or (high != 62 and low > high):
        return None
    if high == 62:
        low += 1
        high = maximum
    if maximum is not None:
        if low > maximum:
            return None
        if high is None:
            high = maximum
        elif high > maximum:
            return None
    return low, high


def action_public_state(actions, skill_metadata=None):
    """读取 Format 10 资格及与AP帧分离的精确公开技能属性。"""
    result={'usable':{},'power_ok':{},'in_range':{},'range_eligibility':{},
            'target_profile':{},'effect_relation':{},'self_effect_only':{},
            'passive':{},'learned':{},'cooldown_active':{},'loss_control_clear':{}}
    if not isinstance(actions,list): return result
    grouped={}
    for action in actions:
        if not isinstance(action,dict) or action.get('kind') not in ('spell','macro'): continue
        sid=action.get('id')
        if type(sid) is not int or sid<=0: continue
        grouped.setdefault(sid,[]).append(action)

    def consistent(matches,getter):
        values=[getter(action) for action in matches]
        first=values[0] if values else None
        return first if type(first) is bool and all(type(value) is bool and value is first for value in values) else None

    skill_metadata=skill_metadata if isinstance(skill_metadata,dict) else {}
    for sid,matches in grouped.items():
        result['learned'][sid]=consistent(matches,lambda action:action.get('learned'))
        def public(action):
            value=action.get('public_state')
            return value if isinstance(value,dict) else {}
        result['usable'][sid]=consistent(matches,lambda action:public(action).get('usable'))
        result['power_ok'][sid]=consistent(matches,lambda action:public(action).get('power_ok'))
        result['in_range'][sid]=consistent(matches,lambda action:public(action).get('in_range'))
        ready=consistent(matches,lambda action:public(action).get('cooldown_ready'))
        result['cooldown_active'][sid]=None if ready is None else not ready
        result['loss_control_clear'][sid]=consistent(matches,lambda action:public(action).get('loss_control_clear'))
        metadata=skill_metadata.get(sid)
        profile=metadata_target_profile(metadata,sid)
        result['target_profile'][sid]=profile
        result['effect_relation'][sid]=effect_relation(metadata,sid)
        result['self_effect_only'][sid]=player_only_effect_status(metadata,sid)
        passive=(metadata.get('passive') if isinstance(metadata,dict)
                 and metadata.get('source')=='C_SpellBook' and metadata.get('spellID')==sid else None)
        result['passive'][sid]=passive if type(passive) is bool else None
        result['range_eligibility'][sid]=unit_range_eligibility(
            result['in_range'][sid],metadata,sid)
    return result


def select_direct_spell_action(actions, spell_id):
    """复用原版按动作栏顺序寻找精确法术（含已解析宏）且有绑定的动作。"""
    matches=[(index,action) for index,action in enumerate(actions if isinstance(actions,list) else [])
             if isinstance(action,dict) and action.get('kind') in ('spell','macro')
             and action.get('id')==spell_id]
    if not matches: return None,'动作目录中没有精确技能身份'
    matches.sort(key=lambda pair:(pair[1].get('button') if type(pair[1].get('button')) is int else 1_000_000,
                                  pair[0]))
    for _,action in matches:
        token=action.get('key')
        if type(token) is int and token>0 and binding_from_token(token):
            return action,('重复技能身份；沿用动作栏中首个有绑定项' if len(matches)>1 else None)
    return None,'精确技能存在，但没有可用绑定'


def item_public_state(actions, item_id):
    """读取动作栏物品的公开资格；物品没有已学／被动属性，未知保持 None。"""
    result = {'usable': None, 'power_ok': None, 'in_range': None,
              'cooldown_active': None, 'loss_control_clear': None}
    if not isinstance(actions, list) or type(item_id) is not int or item_id <= 0:
        return result
    matches = [action for action in actions if isinstance(action, dict)
               and action.get('kind') == 'item' and action.get('id') == item_id]
    if not matches:
        return result

    def consistent(getter):
        values = [getter(action) for action in matches]
        first = values[0]
        return first if type(first) is bool and all(type(value) is bool and value is first for value in values) else None

    def public(action):
        value = action.get('public_state')
        return value if isinstance(value, dict) else {}

    result['usable'] = consistent(lambda action: public(action).get('usable'))
    result['power_ok'] = consistent(lambda action: public(action).get('power_ok'))
    result['in_range'] = consistent(lambda action: public(action).get('in_range'))
    ready = consistent(lambda action: public(action).get('cooldown_ready'))
    result['cooldown_active'] = None if ready is None else not ready
    result['loss_control_clear'] = consistent(lambda action: public(action).get('loss_control_clear'))
    return result


def with_item_state(state, actions, item_id):
    """返回仅供单个物品条目求值使用的状态视图；不污染同 ID 法术状态。"""
    if not isinstance(state, dict) or type(item_id) is not int or item_id <= 0:
        return state
    info = item_public_state(actions, item_id)
    merged = dict(state)
    for key in ('usable', 'power_ok', 'in_range', 'cooldown_active', 'loss_control_clear'):
        table = dict(state.get(key)) if isinstance(state.get(key), dict) else {}
        table[item_id] = info.get(key)
        merged[key] = table
    for key in ('learned', 'passive', 'succeeded'):
        table = dict(state.get(key)) if isinstance(state.get(key), dict) else {}
        table[item_id] = None
        merged[key] = table
    return merged


def select_direct_action(actions, kind, action_id):
    """按动作身份查找直接动作：物品只匹配物品动作，法术／宏沿用既有规则。"""
    if kind != 'item':
        return select_direct_spell_action(actions, action_id)
    matches = [(index, action) for index, action in enumerate(actions if isinstance(actions, list) else [])
               if isinstance(action, dict) and action.get('kind') == 'item'
               and action.get('id') == action_id]
    if not matches:
        return None, '动作目录中没有精确物品身份'
    matches.sort(key=lambda pair: (pair[1].get('button') if type(pair[1].get('button')) is int else 1_000_000,
                                   pair[0]))
    for _, action in matches:
        token = action.get('key')
        if type(token) is int and token > 0 and binding_from_token(token):
            return action, ('重复物品身份；沿用动作栏中首个有绑定项' if len(matches) > 1 else None)
    return None, '精确物品存在，但没有可用绑定'


def resolve_runtime_spell_id(actions, row, catalog=None):
    """把方案条目声明的 spellID 解析成动作栏当前 spellID（运行时身份解析，不改方案）。

    技能升级后游戏把动作栏该技能的 spellID 换成新等级 ID，而方案（含用户 APL）
    里存的仍是旧 ID；所有资格字典、策略条件与精确派发都按 spellID 索引，旧 ID
    在每一环都会落空。本函数以「技能名」为稳定锚点：只要声明 ID 在动作栏仍有
    精确身份就原样返回（原行为零回归）；否则用技能名在当前动作栏里找
    已学、主动（非被动）、有可用绑定、且技能名唯一的法术，返回它的当前 ID。

    技能名来源优先级：条目自身 name → 持久化 spell_name_catalog 反查旧 ID。
    APL 导入的方案条目往往没有 name，旧 ID 又已离开动作栏，必须靠历史名字目录
    才能反查到名字（等价原版 C_Spell.GetSpellInfo 的离线持久化替代）。

    返回 (runtime_id, note)：
    - runtime_id 是下游派发链真正使用的 spellID；找不到可靠替代时原样返回声明 ID，
      保持原有失败语义，绝不猜测身份。
    - note 为诊断说明（含旧→新映射）或 None。
    纯函数：不改 row、不访问 Qt、不触发输入；catalog 为只读依赖，缺省惰性取常驻单例。
    """
    declared = row.get('spellID') if isinstance(row, dict) else None
    if type(declared) is not int or declared <= 0:
        return declared, None
    action_list = actions if isinstance(actions, list) else []
    # 精确身份仍在动作栏（不论绑定）：交给原链路判断，行为完全不变。
    if any(isinstance(a, dict) and a.get('id') == declared
           and a.get('kind') in ('spell', 'macro') for a in action_list):
        return declared, None
    name = row.get('name') if isinstance(row, dict) else None
    if not isinstance(name, str) or not name or name == '名称未知':
        if catalog is None:
            from spell_name_catalog import get_catalog
            catalog = get_catalog()
        name = catalog.name_of(declared) if catalog is not None else None
    if not isinstance(name, str) or not name or name == '名称未知':
        return declared, None
    resolved = set()
    for action in action_list:
        if not isinstance(action, dict) or action.get('kind') != 'spell':
            continue
        if action.get('name') != name or action.get('learned') is not True:
            continue
        if action.get('passive') is True:
            continue
        token = action.get('key')
        if type(token) is not int or token <= 0 or not binding_from_token(token):
            continue
        sid = action.get('id')
        if type(sid) is int and sid > 0:
            resolved.add(sid)
    # 技能名唯一且指向同一个新 ID 才采用；多义或无候选一律不猜测。
    if len(resolved) == 1:
        current = next(iter(resolved))
        if current != declared:
            return current, '技能名锚点解析：%s → %s（技能名「%s」）' % (declared, current, name)
    return declared, None


_MIRROR_QUALIFICATION_FIELDS = ('usable', 'power_ok', 'in_range', 'range_eligibility',
                                'target_profile', 'effect_relation', 'self_effect_only',
                                'passive', 'learned', 'cooldown_active',
                                'loss_control_clear', 'succeeded')


def mirror_state_for_runtime_id(state, declared, current):
    """把声明 spellID 名下的状态项镜像到当前 spellID 键（纯函数，不改入参）。

    资格字典按动作栏当前 ID 建立，策略条件却按方案声明 ID 查询；技能升级后
    声明 ID 在这些字典里不存在。把声明 ID 的值复制到当前 ID 键（仅当当前键
    缺失），使运行时 row（spellID 已换成当前 ID）能在同一份状态里读到原本按
    声明 ID 记录的值，包括人工内置 CD 的 (sid, threshold) 复合键。
    """
    if (not isinstance(state, dict) or type(declared) is not int
            or type(current) is not int or declared == current):
        return state
    mirrored = dict(state)
    for field in _MIRROR_QUALIFICATION_FIELDS:
        table = mirrored.get(field)
        if isinstance(table, dict) and declared in table and current not in table:
            updated = dict(table)
            updated[current] = table[declared]
            mirrored[field] = updated
    readiness = mirrored.get('internal_cooldown_ready')
    if isinstance(readiness, dict):
        additions = {}
        for key, value in readiness.items():
            if (isinstance(key, tuple) and len(key) == 2 and key[0] == declared
                    and (current, key[1]) not in readiness):
                additions[(current, key[1])] = value
        if additions:
            updated = dict(readiness)
            updated.update(additions)
            mirrored['internal_cooldown_ready'] = updated
    return mirrored


def runtime_dispatch_context(actions, row, state, catalog=None):
    """运行时身份解析的统一入口：返回 (运行时 row, 运行时 state, 解析说明)。

    仅当声明 spellID 在动作栏缺失且技能名锚点唯一命中当前 ID 时，构造一份
    spellID 已替换的 row 副本并镜像状态；否则原样返回。方案/APL 数据不受影响，
    所有改动只作用于本次求值。catalog 为持久化名字目录，缺省惰性取常驻单例。
    """
    declared = row.get('spellID') if isinstance(row, dict) else None
    current, note = resolve_runtime_spell_id(actions, row, catalog)
    if (not isinstance(row, dict) or type(declared) is not int or current == declared):
        return row, state, note
    runtime_row = dict(row)
    runtime_row['spellID'] = current
    return runtime_row, mirror_state_for_runtime_id(state, declared, current), note


def plan_bar_rank_preview(rows, actions, catalog=None):
    """手动校准检测：返回可替换项，语义对齐原版 DetectPlanBarRanks。

    每项为 {'path': (外层序号, 组内序号或 None), 'old', 'new', 'name'}。
    对每个声明 spellID：精确身份仍在动作栏则跳过；否则从条目 name 或持久化目录
    反查技能名，在当前动作栏找已学、主动、有绑定、同名的唯一技能。多义、未知、
    无候选一律跳过（保守，不改错）。rows 可为 dict(index->row) 或 list[row]。
    """
    if catalog is None:
        from spell_name_catalog import get_catalog
        catalog = get_catalog()
    action_list = actions if isinstance(actions, list) else []
    changes = []

    def resolve(declared, name):
        if any(isinstance(a, dict) and a.get('id') == declared
               and a.get('kind') in ('spell', 'macro') for a in action_list):
            return None
        if (not isinstance(name, str) or not name or name == '名称未知') and catalog is not None:
            name = catalog.name_of(declared)
        if not isinstance(name, str) or not name or name == '名称未知':
            return None
        resolved = set()
        for action in action_list:
            if (not isinstance(action, dict) or action.get('kind') != 'spell'
                    or action.get('name') != name or action.get('learned') is not True
                    or action.get('passive') is True):
                continue
            token = action.get('key')
            if type(token) is not int or token <= 0 or not binding_from_token(token):
                continue
            sid = action.get('id')
            if type(sid) is int and sid > 0:
                resolved.add(sid)
        if len(resolved) == 1:
            current = next(iter(resolved))
            if current != declared:
                return current, name
        return None

    seq = rows.values() if isinstance(rows, dict) else (rows if isinstance(rows, list) else [])
    for index, row in enumerate(seq, 1):
        if not isinstance(row, dict):
            continue
        declared = row.get('spellID')
        if type(declared) is int and declared > 0:
            result = resolve(declared, row.get('name'))
            if result:
                current, name = result
                changes.append({'path': (index, None), 'old': declared, 'new': current, 'name': name})
        group = row.get('group')
        if isinstance(group, dict) and isinstance(group.get('steps'), dict):
            for step_index, step in enumerate(group['steps'].values(), 1):
                if not isinstance(step, dict):
                    continue
                sid = step.get('spellID')
                if type(sid) is int and sid > 0:
                    result = resolve(sid, step.get('name'))
                    if result:
                        current, name = result
                        changes.append({'path': (index, step_index), 'old': sid,
                                        'new': current, 'name': name})
    return changes


def action_key_conflicts(actions, selected):
    """同键的重复同技能身份不算冲突；不同或未知动作身份仍阻断。"""
    if not isinstance(selected,dict) or type(selected.get('key')) is not int:
        return True
    identity=action_identity(selected)
    if identity is None:
        return True
    for action in actions if isinstance(actions,list) else ():
        if not isinstance(action,dict) or action.get('key')!=selected['key']:
            continue
        other=action_identity(action)
        if other!=identity:
            return True
    return False


def action_identity(action):
    if not isinstance(action,dict) or type(action.get('id')) is not int:
        return None
    kind=action.get('kind')
    if kind in ('spell','macro'):
        return ('spell',action['id'])
    if kind=='item':
        return ('item',action['id'])
    return None


def arcane_stack_observations(fields, now):
    """把游戏端已染色的奥冲层数四格转成标准 threshold 观察记录。

    奥冲层数的真实信号来自 Format10Arcane 的固定四格（visual 1787-1790，
    表达 >=1/>=2/>=3/>=4 层），由 BuffIconCooldownViewer 的 secret applications
    经 SetValue 染色成 NATIVE_VISUAL 像素；桌面在 format10_observer 解码为
    fields['奥冲观察']['CDM层数阈值']。该通道不依赖 TEFN 可配置光环槽，
    因此当用户配置的光环观察槽恒为假时，它是唯一能反映层数的已授权观察。

    只在四格全为明确布尔、来源/质量合规且时间新鲜时返回四条记录；
    否则返回空列表，保持 UNKNOWN 语义，绝不伪造层数或写 PUBLIC 精确值。
    """
    arcane = fields.get('奥冲观察') if isinstance(fields, dict) else None
    if not isinstance(arcane, dict):
        return []
    if arcane.get('来源') != 'NATIVE_VISUAL' or arcane.get('质量') != 'OBSERVATION_ONLY':
        return []
    bits = arcane.get('CDM层数阈值')
    if not isinstance(bits, (list, tuple)) or len(bits) < 4:
        return []
    bits = tuple(bits[:4])
    if any(type(value) is not bool for value in bits):
        return []
    stamp = fields.get('观察帧时间')
    if type(stamp) not in (int, float) or not math.isfinite(stamp) or now < stamp or now - stamp > 0.5:
        return []
    # 身份用观察条件登记的 spellID 400573（官方配置为 HARMFUL）；来源/质量
    # 沿用 NATIVE_VISUAL／OBSERVATION_ONLY，交回通用聚合器按同一套规则处理。
    return [
        {'spellID': 400573, 'threshold': index + 1, 'condition': 'threshold',
         'unit': 'player', 'filter': 'HARMFUL', 'enabled': True, 'reason_code': 9,
         'value': value, 'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY',
         'observed_at': stamp}
        for index, value in enumerate(bits)
    ]


def public_state(fields, now, *, mode='public', arcane_stack_hold=None, arcane_stack_window=None):
    """根据统一能力表构造状态来源权限，再独立验证身份、质量与新鲜度。

    arcane_stack_window（可选，实例级 18 秒窗口）存在时无条件以其快照覆盖
    aura_stacks[400573]：四格有效取真值，NULL 战斗中沿用/脱战按 0，18 秒到期
    清零；禁止配置光环槽为 400573 兜底。旧参数 arcane_stack_hold 仅在没有
    window 时保持既有行为（向后兼容旧调用方/测试）。默认均为 None 时与既有
    实现完全一致。
    """
    if not isinstance(fields, dict) or type(now) not in (int, float) or not math.isfinite(now):
        return None
    cdm_native_allowed = all(observation_source_allowed(kind, 'NATIVE_VISUAL', mode)
                             for kind in ('cdmBuff', 'cdmCooldown'))
    aura_native_allowed = observation_source_allowed('auraPresence', 'NATIVE_VISUAL', mode)
    allow_native_cdm = cdm_native_allowed
    allow_native_aura = aura_native_allowed
    stamp = fields.get('观察帧时间')
    if type(stamp) not in (int, float) or not math.isfinite(stamp) or now < stamp or now - stamp > 0.5:
        return None

    # 奥冲层数的权威信号是游戏端已染色的固定四格（secret applications →
    # NATIVE_VISUAL），而非 TEFN 可配置光环槽：实测同帧四格随层数 1→4 真实
    # 变化、配置槽却恒假。四格可用时以其聚合结果为准覆盖 400573；不可用时
    # 保留配置通道结果（含 UNKNOWN），不伪造层数。
    # 接入点放在状态构造，condition／通用聚合器零改动，来源质量与新鲜度仍由
    # 通用聚合器按同一套规则校验。
    aura_rows = fields.get('光环观察')
    aura_stacks = aura_stack_state(aura_rows, now)
    if arcane_stack_window is not None and hasattr(arcane_stack_window, 'current'):
        # 18 秒窗口是 400573 层数的唯一授权来源：无论配置槽报什么，都用窗口快照
        # 覆盖，根除"配置槽全假聚合成 0 层兜底"导致的 3/4 层误放行。
        record = arcane_stack_window.current(fields)
        if isinstance(record, dict) and type(record.get('value')) is int and record.get('value') >= 0 \
                and record.get('source') == 'NATIVE_VISUAL' and record.get('quality') == 'OBSERVATION_ONLY':
            aura_stacks[400573] = record
    else:
        # 无 window 时保持旧行为（向后兼容）：四格真值覆盖，hold 仅在瞬间全灭沿用。
        arcane_rows = arcane_stack_observations(fields, now)
        if arcane_rows:
            arcane_stack = aura_stack_state(arcane_rows, now).get(400573)
            if isinstance(arcane_stack, dict) and type(arcane_stack.get('value')) is int:
                aura_stacks[400573] = arcane_stack
        elif arcane_stack_hold is not None:
            held = arcane_stack_hold.held(fields) if hasattr(arcane_stack_hold, 'held') else None
            if isinstance(held, dict) and type(held.get('value')) is int and held.get('value') >= 0 \
                    and held.get('source') == 'NATIVE_VISUAL' and held.get('quality') == 'OBSERVATION_ONLY':
                aura_stacks[400573] = held

    state = {
        'combat': _boolean(fields.get('战斗')),
        'moving': _boolean(fields.get('移动')),
        'usable': {}, 'power_ok': {}, 'in_range': {}, 'learned': {},
        'cooldown_active': {}, 'succeeded': {},
        'target_type': None, 'distance': None, 'enemy_count': None,
        'enemy_bounds': None, 'nearby_enemies': {}, 'control_probe': None,
        'allow_native_bands': observation_source_allowed('health', 'NATIVE_VISUAL', mode),
        'allow_native_casts': observation_source_allowed('targetCasting', 'NATIVE_VISUAL', mode),
        'bands': _band_records(fields), 'cast_observation': _cast_observation(fields),
        'combo_point_observation': _combo_point_record(fields),
        'cdm_buff': {}, 'cdm_cooldown': {}, 'cdm_identity': {}, 'cdm_identity_spell': {},
        'cdm_buff_quality': {}, 'cdm_cooldown_quality': {}, 'cdm_identity_quality': {},
        'cdm_buff_reason': {}, 'cdm_cooldown_reason': {}, 'cdm_identity_reason': {},
        'aura_presence': aura_presence_state(aura_rows,now),
        'aura_stacks': aura_stacks,
        'dispel_observation': dispel_state(fields.get('可驱散观察'),now),
        'allow_native_cdm': allow_native_cdm,
        'allow_native_aura': allow_native_aura,
        'allow_native_dispel': observation_source_allowed('selfDispellable', 'NATIVE_VISUAL', mode),
        'evaluation_mode': mode,
        'class_token': CLASS_TOKENS.get(fields.get('职业')) if type(fields.get('职业')) is int else None,
        'target_generation': fields.get('目标代次') if type(fields.get('目标代次')) is int and 0 <= fields.get('目标代次') <= 0xffffffff else None,
        'configured_cdm_entries': [], 'configured_cdm_valid': False,
        'observed_at': now,
        'source': 'format10_observed_conditions', 'read_only': True,
    }

    pages = fields.get('环境观察原始页')
    if isinstance(pages, dict):
        target = _environment_page(pages, 0)
        state['target_type'] = {0: 'none', 1: 'self', 2: 'enemy', 3: 'friendly', 4: 'neutral'}.get(target)
        details = _environment_page(pages, 1)
        if type(details) is int and 0 <= details < 4095:
            classification, creature = details // 256, (details // 16) % 16
            player, dead = (details // 4) % 4, details % 4
            state['target_details'] = {
                'classification': {0:'normal',1:'rare',2:'elite',3:'rareelite',4:'worldboss',5:'minus',6:'trivial'}.get(classification),
                'creature_type': {1:'beast',2:'dragonkin',3:'demon',4:'elemental',5:'giant',6:'undead',7:'humanoid',8:'critter',9:'mechanical',10:'not_specified',11:'totem',12:'non_combat_pet',13:'gas_cloud',14:'aberration'}.get(creature),
                'is_player': _boolean(player), 'dead': _boolean(dead),
            }
        level = _environment_page(pages, 11)
        if type(level) is int and 0 <= level <= 255:
            state.setdefault('target_details', {})['level'] = level if level < 255 else None
        reaction = _environment_page(pages, 12)
        if type(reaction) is int and 0 <= reaction < 4095:
            state.setdefault('target_details', {}).update({
                'reaction': reaction // 64 if reaction // 64 <= 8 else None,
                'player_controlled': _boolean((reaction // 16) % 4),
                'pvp': _boolean((reaction // 4) % 4), 'tap_denied': _boolean(reaction % 4),
            })
        class_details = _environment_page(pages, 13)
        if type(class_details) is int and 0 <= class_details < 4095:
            class_id = class_details // 16
            state.setdefault('target_details', {}).update({
                'class_id': class_id if 1 <= class_id <= 13 else None,
                'other_players_pet': _boolean((class_details // 4) % 4),
                'wild_battle_pet': _boolean(class_details % 4),
            })
        distance = _bounds(_environment_page(pages, 2))
        if distance:
            low, high = distance
            if low == high:
                state['distance'] = low
            else:
                state['distance_low'], state['distance_high'] = low, high
        enemy = _bounds(_environment_page(pages, 3), 40)
        if enemy:
            state['enemy_bounds'] = {'state': 'PUBLIC_BOUNDS', 'lower': enemy[0], 'upper': enemy[1]}
            if enemy[0] == enemy[1]:
                state['enemy_count'] = enemy[0]
        for page, radius in zip(range(4, 10), (5, 10, 20, 25, 30, 35)):
            bounds = _bounds(_environment_page(pages, page), 40)
            if bounds:
                state['nearby_enemies'][radius] = {
                    'state': 'PUBLIC_BOUNDS', 'lower': bounds[0], 'upper': bounds[1]
                }
        control = _environment_page(pages, 10)
        if type(control) is int and 0 <= control <= 4094:
            raw = ((control // 16) % 4, (control // 4) % 4, control % 4)
            values = tuple(_boolean(value) for value in raw)
            state['control_probe'] = {
                'types': {'STUN': values[0], 'CONFUSE': values[1], 'FEAR': values[2]},
                'complete': all(value is not None for value in values),
            }

    state.update(action_public_state(fields.get('动作目录'),fields.get('技能属性目录')))

    # CDM 条件必须依赖完整的 TEFN 配置观察分页；AP 的局部颜色值本身
    # 不构成身份授权，也不能替代配置中的启用项。
    page=configured_cdm_page(fields,require_index_set=True,require_total_range=True)
    if page is not None:
        configured=page[1]
        state['configured_cdm_valid']=True
        state['configured_cdm_entries']=[item for item in configured if item.get('kind')=='cdm']

    records = fields.get('CDM观察')
    if isinstance(records, list):
        normalized = []
        for record in records:
            if not isinstance(record, dict):
                continue
            # 只有客户端明示为公开的 CDM 值可进入策略预览。
            quality = 'PUBLIC' if record.get('source') == 'PUBLIC' and record.get('quality') == 'PUBLIC' else 'UNKNOWN'
            normalized.append({
                'kind': 'cdm', 'index': record.get('slot'), 'spellID': record.get('spellID'),
                'cooldownID': record.get('cooldownID'), 'flags': record.get('category'),
                'enabled': record.get('enabled'), 'value': record.get('value'),
                'quality': quality, 'reason': record.get('reason'), 'observed_at': stamp,
            })
        observed = cdm_state(normalized, now, public_only=True)
        # 所有预览入口保留相同的精确分类／CooldownID身份，避免普通策略预览
        # 与完整优先级预览对同一份CDM分页得出不同结果。
        state.update(observed)

    # 独立配置观察分页的 NATIVE_VISUAL 仅由显式授权的策略调用方读取。
    # 先检查整份分页、代次、顺序和精确槽身份；颜色值还须由桌面端稳定帧确认，
    # 且 cdm_state 会再次检查启用状态、布尔类型、分类／冷却 ID 唯一性及新鲜度。
    page=configured_cdm_page(fields) if allow_native_cdm else None
    if page is not None:
        metadata,configured=page
        observed=cdm_state(configured,now,expected_total=metadata['total'],allow_native_visual=True)
        # 公开值优先；独立配置颜色只填补尚无公开值的精确身份。
        for key in ('cdm_buff','cdm_cooldown','cdm_identity','cdm_identity_spell',
                    'cdm_buff_quality','cdm_cooldown_quality','cdm_identity_quality',
                    'cdm_buff_reason','cdm_cooldown_reason','cdm_identity_reason'):
            for identity,value in observed[key].items():
                state[key].setdefault(identity,value)
    return state


def runtime_public_state(fields, now, *, mode='public', runtime_state=None, builder=None):
    """预览、优先级求值、列表循环与单次派发复核共用的状态构造入口。

    runtime_state 中的 arcane_stack_window / arcane_stack_hold 是实例级层数窗口，
    必须参与 public_state 构造；只做 state.update 不会触发 400573 覆盖，
    会造成「HUD 按窗口推荐奥术冲击，末次复核却因层数未知不派发」的分叉。
    """
    state_builder = builder or public_state
    runtime = runtime_state if isinstance(runtime_state, dict) else {}
    kwargs = {'mode': mode}
    window = runtime.get('arcane_stack_window')
    hold = runtime.get('arcane_stack_hold')
    if window is not None:
        kwargs['arcane_stack_window'] = window
    elif hold is not None:
        kwargs['arcane_stack_hold'] = hold
    state = state_builder(fields, now, **kwargs)
    if state is not None and runtime:
        state.update({key: value for key, value in runtime.items()
                      if key not in ('arcane_stack_window', 'arcane_stack_hold')})
    return state


def preview_row(row, fields, now, *, mode='public', runtime_state=None):
    state = runtime_public_state(fields, now, mode=mode, runtime_state=runtime_state)
    if state is None:
        return None, '等待有效且新鲜的 Format 10 公开帧'
    if isinstance(row, dict) and row.get('kind') == 'item':
        state = with_item_state(state, fields.get('动作目录'), row.get('spellID'))
    return evaluate_row(row, state)
