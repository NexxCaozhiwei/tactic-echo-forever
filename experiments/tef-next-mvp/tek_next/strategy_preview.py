"""Format 10 公开字段与显式授权光环观察上的只读策略预览，不发送输入。"""
import math
from maintenance_preview import aura_presence_state, cdm_state, evaluate_row


def _boolean(value):
    return bool(value) if type(value) is int and value in (0, 1) else None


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


def action_public_state(actions):
    """读取 Format 10 动作目录中的公开资格；不使用原生视觉字段。"""
    result={'usable':{},'power_ok':{},'in_range':{},'learned':{},'cooldown_active':{}}
    if not isinstance(actions,list): return result
    grouped={}
    for action in actions:
        if not isinstance(action,dict) or action.get('kind')!='spell': continue
        sid=action.get('id')
        if type(sid) is not int or sid<=0: continue
        grouped.setdefault(sid,[]).append(action)

    def consistent(matches,getter):
        values=[getter(action) for action in matches]
        first=values[0] if values else None
        return first if type(first) is bool and all(type(value) is bool and value is first for value in values) else None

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
    return result


def public_state(fields, now):
    """仅转换 Format 10 中明确标为 PUBLIC 的字段；原生颜色不进入求值。"""
    if not isinstance(fields, dict) or type(now) not in (int, float) or not math.isfinite(now):
        return None
    stamp = fields.get('观察帧时间')
    if type(stamp) not in (int, float) or not math.isfinite(stamp) or now < stamp or now - stamp > 0.5:
        return None

    state = {
        'combat': _boolean(fields.get('战斗')),
        'moving': _boolean(fields.get('移动')),
        'usable': {}, 'power_ok': {}, 'in_range': {}, 'learned': {},
        'cooldown_active': {}, 'succeeded': {},
        'target_type': None, 'distance': None, 'enemy_count': None,
        'nearby_enemies': {}, 'control_probe': None,
        'cdm_buff': {}, 'cdm_cooldown': {}, 'cdm_identity': {}, 'cdm_identity_spell': {},
        'aura_presence': aura_presence_state(fields.get('光环观察'),now),
        'observed_at': now,
        'source': 'format10_observed_conditions', 'read_only': True,
    }

    pages = fields.get('环境观察原始页')
    if isinstance(pages, dict):
        target = pages.get(0)
        state['target_type'] = {0: 'none', 1: 'self', 2: 'enemy', 3: 'friendly', 4: 'neutral'}.get(target)
        details = pages.get(1)
        if type(details) is int and 0 <= details < 4095:
            classification, creature = details // 256, (details // 16) % 16
            player, dead = (details // 4) % 4, details % 4
            state['target_details'] = {
                'classification': {0:'normal',1:'rare',2:'elite',3:'rareelite',4:'worldboss',5:'minus',6:'trivial'}.get(classification),
                'creature_type': {1:'beast',2:'dragonkin',3:'demon',4:'elemental',5:'giant',6:'undead',7:'humanoid',8:'critter',9:'mechanical',10:'not_specified',11:'totem',12:'non_combat_pet',13:'gas_cloud',14:'aberration'}.get(creature),
                'is_player': _boolean(player), 'dead': _boolean(dead),
            }
        level = pages.get(11)
        if type(level) is int and 0 <= level <= 255:
            state.setdefault('target_details', {})['level'] = level if level < 255 else None
        reaction = pages.get(12)
        if type(reaction) is int and 0 <= reaction < 4095:
            state.setdefault('target_details', {}).update({
                'reaction': reaction // 64 if reaction // 64 <= 8 else None,
                'player_controlled': _boolean((reaction // 16) % 4),
                'pvp': _boolean((reaction // 4) % 4), 'tap_denied': _boolean(reaction % 4),
            })
        class_details = pages.get(13)
        if type(class_details) is int and 0 <= class_details < 4095:
            class_id = class_details // 16
            state.setdefault('target_details', {}).update({
                'class_id': class_id if 1 <= class_id <= 13 else None,
                'other_players_pet': _boolean((class_details // 4) % 4),
                'wild_battle_pet': _boolean(class_details % 4),
            })
        distance = _bounds(pages.get(2))
        if distance:
            low, high = distance
            if low == high:
                state['distance'] = low
            else:
                state['distance_low'], state['distance_high'] = low, high
        enemy = _bounds(pages.get(3), 40)
        if enemy and enemy[0] == enemy[1]:
            state['enemy_count'] = enemy[0]
        for page, radius in zip(range(4, 10), (5, 10, 20, 25, 30, 35)):
            bounds = _bounds(pages.get(page), 40)
            if bounds:
                state['nearby_enemies'][radius] = {
                    'state': 'PUBLIC_BOUNDS', 'lower': bounds[0], 'upper': bounds[1]
                }
        control = pages.get(10)
        if type(control) is int and 0 <= control <= 4094:
            raw = ((control // 16) % 4, (control // 4) % 4, control % 4)
            values = tuple(_boolean(value) for value in raw)
            state['control_probe'] = {
                'types': {'STUN': values[0], 'CONFUSE': values[1], 'FEAR': values[2]},
                'complete': all(value is not None for value in values),
            }

    state.update(action_public_state(fields.get('动作目录')))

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
                'quality': quality, 'observed_at': stamp,
            })
        observed = cdm_state(normalized, now, public_only=True)
        # 所有预览入口保留相同的精确分类／CooldownID身份，避免普通策略预览
        # 与完整优先级预览对同一份CDM分页得出不同结果。
        state.update(observed)
    return state


def preview_row(row, fields, now):
    state = public_state(fields, now)
    if state is None:
        return None, '等待有效且新鲜的 Format 10 公开帧'
    return evaluate_row(row, state)
