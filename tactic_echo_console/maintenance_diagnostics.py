"""增益维护候选的只读逐项诊断；不会封存或执行输入。"""
from qualification_policy import passive_qualification_passes, cooldown_qualification_passes
import time

from binding_codes import binding_from_token
from maintenance_preview import evaluate_row, preview as preview_rows
from strategy_preview import action_public_state, item_public_state, public_state, with_item_state
from plan_model import sequence
from condition_capabilities import CLASS_IDS


def trace_maintenance(config, class_token, fields, now=None, runtime_state=None):
    """列出每条增益从策略到动作键位的当前证据与首个阻断原因。"""
    now = time.monotonic() if now is None else now
    if not isinstance(config, dict):
        return {'status': 'UNKNOWN', 'reason': '当前职业没有增益维护配置', 'rows': []}
    enabled = config.get('enabled')
    if enabled is not True:
        reason = '增益方案已停用' if enabled is False else '增益方案启用状态未知'
        return {'status': 'DISABLED' if enabled is False else 'UNKNOWN', 'reason': reason, 'rows': []}
    try:
        rows = sequence(config.get('rows'), 16)
    except (ValueError, TypeError):
        return {'status': 'UNKNOWN', 'reason': '增益列表格式无效', 'rows': []}

    state = public_state(fields, now, mode='maintenance')
    if state is None:
        return {'status': 'WAITING', 'reason': '等待有效且新鲜的 Format 10 公开帧', 'rows': []}
    if isinstance(runtime_state,dict): state.update(runtime_state)
    strategy = preview_rows(rows, state, True)
    actions = fields.get('动作目录') if isinstance(fields, dict) else None
    result = []
    for index, row in rows.items():
        if not isinstance(row, dict):
            result.append({'index': index, 'spellID': None, 'status': 'UNKNOWN', 'reason': '条目格式无效'})
            continue
        spell_id = row.get('spellID')
        row_kind = row.get('kind', 'spell')
        row_state = with_item_state(state, actions, spell_id) if row_kind == 'item' else state
        strategy_result, strategy_reason = evaluate_row(row, row_state)
        if row.get('enabled', True) is False:
            result.append({'index': index, 'spellID': spell_id, 'status': 'DISABLED', 'reason': '条目已停用', 'strategy_result': strategy_result, 'strategy_reason': strategy_reason})
            continue
        if strategy_result is False:
            result.append({'index': index, 'spellID': spell_id, 'status': 'BLOCKED', 'reason': strategy_reason, 'strategy_result': False, 'strategy_reason': strategy_reason})
            continue
        if strategy_result is None:
            result.append({'index': index, 'spellID': spell_id, 'status': 'UNKNOWN', 'reason': strategy_reason, 'strategy_result': None, 'strategy_reason': strategy_reason})
            continue

        blockers = []
        if class_token not in CLASS_IDS:
            blockers.append('增益维护职业身份未知：' + str(class_token))
        qualifications = fields.get('当前精确技能资格')
        qualification = qualifications.get(spell_id) if isinstance(qualifications, dict) and type(spell_id) is int else None
        if row_kind == 'item':
            item_info = item_public_state(actions, spell_id) if type(spell_id) is int else {}
            qualification_components = {
                'learned': None, 'usable': item_info.get('usable'), 'power_ok': item_info.get('power_ok'),
                'in_range': item_info.get('in_range'), 'passive': None,
                'cooldown_active': item_info.get('cooldown_active')}
        else:
            action_qualifications = action_public_state(actions, fields.get('技能属性目录'))
            qualification_components = {
                field: action_qualifications.get(field, {}).get(spell_id) if type(spell_id) is int else None
                for field in ('learned', 'usable', 'power_ok', 'in_range', 'passive', 'cooldown_active')
            }
        passed_unknown = []
        if row_kind == 'item':
            matches = [a for a in actions if isinstance(a, dict) and a.get('kind') == 'item' and a.get('id') == spell_id] if isinstance(actions, list) else []
        else:
            matches = [a for a in actions if isinstance(a, dict) and a.get('kind') == 'spell' and a.get('id') == spell_id] if isinstance(actions, list) else []
            if not matches:
                matches = [a for a in actions if isinstance(a, dict) and a.get('kind') == 'macro' and a.get('id') == spell_id] if isinstance(actions, list) else []
        if len(matches) == 1:
            qualification_fields = (('usable', '物品可用性'), ('power_ok', '资源状态')) if row_kind == 'item' else (
                ('learned', '技能学习状态'), ('usable', '技能可用性'), ('power_ok', '资源状态'))
            for field, label in qualification_fields:
                value = qualification_components[field]
                if value is False:
                    blockers.append('公开物品资格未通过：' + label if row_kind == 'item' else '公开技能资格未通过：' + label)
                elif value is not True:
                    if field in ('usable', 'power_ok'):
                        passed_unknown.append(label)
                    else:
                        blockers.append(('公开物品资格未知：' if row_kind == 'item' else '公开技能资格未知：') + label)
            if row_kind != 'item':
                if not passive_qualification_passes(qualification_components['passive']):
                    blockers.append('法术书公开标记为被动技能')
                elif qualification_components['passive'] is not False:
                    passed_unknown.append('被动属性')
            cooldown_active = qualification_components['cooldown_active']
            if not cooldown_qualification_passes(cooldown_active):
                blockers.append('物品处于公开冷却中；默认禁止派发' if row_kind == 'item' else '技能处于公开冷却中；默认禁止派发')
            elif cooldown_active is not False:
                passed_unknown.append('冷却状态')
        if not isinstance(fields.get('采集帧身份'), dict):
            blockers.append('输入保护要求的帧会话、序号或采集窗口身份未知')
        if len(matches) != 1:
            blockers.append('精确技能动作身份%s' % ('未知' if not matches else '不唯一'))
            key = None
        else:
            key = matches[0].get('key')
            binding = binding_from_token(key)
            if type(key) is not int or key <= 0 or not binding:
                blockers.append('动作按键身份未知')
            elif sum(1 for a in actions if isinstance(a, dict) and a.get('key') == key) != 1:
                blockers.append('动作按键存在冲突')
        if not isinstance(actions, list):
            blockers.append('动作目录未知')

        if blockers:
            state_name = 'UNKNOWN' if any('未知' in item for item in blockers) else 'BLOCKED'
            result.append({'index': index, 'spellID': spell_id, 'status': state_name,
                           'reason': '；'.join(blockers), 'binding': binding if len(matches) == 1 and binding else None,
                           'strategy_result': True, 'strategy_reason': strategy_reason,
                           'learned': matches[0].get('learned') if len(matches) == 1 else None,
                           'qualification': qualification, 'qualification_components': qualification_components,
                           'passed_unknown': passed_unknown,
                           'action_count': len(matches), 'key': key})
            continue
        reason = ('策略、物品可用性／冷却状态、动作及唯一按键通过；仍需输入保护门禁' if row_kind == 'item'
                  else '策略、必要学习／冷却状态、动作及唯一按键通过；仍需输入保护门禁')
        if passed_unknown:
            reason += '；资格未知按约束放行：' + '、'.join(passed_unknown)
        result.append({'index': index, 'spellID': spell_id, 'status': 'READY_FOR_GATES',
                       'reason': reason,
                       'strategy_result': True, 'strategy_reason': strategy_reason,
                       'binding': binding, 'learned': matches[0].get('learned'),
                       'qualification': qualification, 'qualification_components': qualification_components,
                       'passed_unknown': passed_unknown,
                       'action_count': len(matches), 'key': key})

    priority={'status':'NO_CANDIDATE','index':None,'spellID':None,'reason':'没有满足的增益策略'}
    for item in result:
        if item.get('status')=='DISABLED': continue
        if item.get('strategy_result') is False: continue
        if item.get('strategy_result') is None:
            priority={'status':'UNKNOWN','index':item.get('index'),'spellID':item.get('spellID'),
                      'reason':'较高优先级条目状态未知，不能安全跳过：'+item.get('reason','原因未知')}
            break
        if item.get('status')=='READY_FOR_GATES':
            priority={'status':'CANDIDATE','index':item.get('index'),'spellID':item.get('spellID'),
                      'reason':'按列表优先级选中首个明确满足的条目；仍须通过输入保护门禁'}
            break
        priority={'status':item.get('status','UNKNOWN'),'index':item.get('index'),'spellID':item.get('spellID'),
                  'reason':'首个满足策略的条目尚未通过公开资格、动作目录或按键检查：'+item.get('reason','原因未知')}
        break
    ready = any(item['status'] == 'READY_FOR_GATES' for item in result)
    unknown = any(item['status'] == 'UNKNOWN' for item in result)
    status = 'READY_FOR_GATES' if ready else 'UNKNOWN' if unknown else 'BLOCKED'
    return {
        'status': status,
        'reason': '只读诊断；不代表输入保护通过或派发成功',
        'rows': result,
        'priority':priority,
        'strategy_status': strategy.get('status'),
        'actions_count': len(actions) if isinstance(actions, list) else None,
    }
