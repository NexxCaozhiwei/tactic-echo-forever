"""仅供原版差分的公开策略候选模型，不连接真实执行。"""
from qualification_policy import passive_qualification_passes
from maintenance_preview import evaluate_row, distance_compare
from plan_model import sequence
from offline_lifecycle import OfflinePolicy
from qualification_policy import unknown_qualification_passes, range_qualification_passes

def check(row,action,state,index=None):
    if not isinstance(row,dict): return None
    owned=state.get('maintenance_owned',{})
    if row.get('group') is None and isinstance(owned,dict) and owned.get(row.get('spellID')): return False
    # CleanRows 默认启用；类型异常会被原版清理为 invalid 后阻断。
    enabled=row.get('enabled',True)
    if row.get('invalid') or type(enabled) is not bool or enabled is False: return False
    action=action if isinstance(action,dict) else {}
    if action.get('reason') in ('CUSTOM_SPELL_UNSUPPORTED','CUSTOM_PASSIVE_SPELL'): return False
    if action.get('reason') in ('CUSTOM_TARGET_UNKNOWN','CUSTOM_METADATA_UNKNOWN'): return None
    if not passive_qualification_passes(action.get('passive')): return False
    group=row.get('group')
    if group is not None:
        steps=group.get('steps',{}) if isinstance(group,dict) else {}
        if not isinstance(steps,dict): return None
        if not any(isinstance(s,dict) and s.get('enabled') is not False for s in steps.values()): return False
        consumed=state.get('group_consumed',set())
        if not isinstance(consumed,(set,dict)): return None
        if not row.get('behavior') and index in consumed:
            if state.get('read_only') is not True and isinstance(consumed,set) and evaluate_row(row,state)[0] is False: consumed.discard(index)
            return False
    strategy,_=evaluate_row(row,state)
    behavior=row.get('behavior')
    if behavior and state.get('engine_available') is True:
        policy=state.get('policy')
        if not isinstance(behavior,dict) or not isinstance(policy,OfflinePolicy): return None
        trigger=behavior.get('trigger','continuous'); scope=behavior.get('scope','entry')
        key=policy.key(index,scope,state.get('source','manual'),state.get('class_token','?'),state.get('scene','?'),row.get('spellID'),trigger)
        if trigger=='edge': policy.observe_edge(key,strategy,intent=state.get('intent') is True,settings_open=state.get('settings_open') is True,read_only=state.get('read_only') is True,identity_valid=state.get('identity_valid',True) is True)
        allowed=policy.allowed(key,trigger,row.get('spellID'),live_combat=state.get('live_combat'),target=state.get('target_identity'),progress=state.get('policy_progress'))
        if allowed is not True: return allowed
    if strategy is False: return False
    unknown=strategy is None
    for key in ('known','usable','power_ok'):
        if key=='known' and row.get('kind')=='item': continue
        value=action.get(key)
        if value is False: return False
        if value is not True and not unknown_qualification_passes(key,value): unknown=True
    # Format 10 尚无逐技能失控字段；缺失不构成默认资格，明确阻断仍保留。
    if action.get('loss_control_clear') is False: return False
    range_value=action.get('range_eligibility')
    if range_value is None:
        # 旧离线用例仍可直接传原始布尔；真实观察入口总会显式传分类状态。
        range_value=action.get('in_range')
    if row.get('spellID')!=6603:
        if not range_qualification_passes(range_value): return False
        if range_value in ('UNKNOWN',None) and not unknown_qualification_passes('in_range',None): unknown=True
    moving=row.get('moving','any')
    if moving!='any':
        actual=state.get('moving')
        if type(actual) is not bool: unknown=True
        elif actual!=(moving=='yes'): return False
    activity=row.get('activity','any')
    if activity!='any':
        actual=action.get('active')
        if type(actual) is not bool: unknown=True
        elif actual!=(activity=='active'): return False
    distance=distance_compare(state,row.get('distanceOp','any'),row.get('distanceValue'))
    if distance is False: return False
    if distance is None: unknown=True
    kind=row.get('cdmKind','none')
    if kind!='none':
        actual=action.get('cdmActive')
        if type(actual) is not bool: unknown=True
        elif actual!=(row.get('cdmState')=='active'): return False
    if row.get('enemyMin') is not None or row.get('enemyMax') is not None:
        if row.get('experimentalEnemies') is not True: return False
        count=state.get('enemy_count')
        if type(count) not in (int,float): unknown=True
        elif (row.get('enemyMin') is not None and count<row['enemyMin']) or (row.get('enemyMax') is not None and count>row['enemyMax']): return False
    return None if unknown else True

def select(rows,actions,state):
    try: sequence(rows,16)
    except ValueError: return None,[]
    trace=[]; candidate=None
    for index in sorted(rows):
        row=rows[index]; action=actions.get(index,{}) if isinstance(actions,dict) else {}
        outcome=check(row,action,state,index); trace.append((index,outcome))
        if outcome is True and candidate is None and type(action.get('spellID')) is int and action['spellID']>0:
            candidate={'index':index,'spellID':action['spellID']}
    return candidate,trace
