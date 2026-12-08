"""优先级候选求值；按能力表消费有效的公开与原生视觉观察，不发输入。"""
import copy
from binding_codes import binding_from_token
from offline_priority import check as check_row
from maintenance_preview import evaluate_row
from plan_model import sequence
from strategy_preview import action_public_state, public_state
from trigger_policy import TriggerPolicyState
from strategy_validation import clean_behavior, clean_strategies


def _control_clear(probe):
    if not isinstance(probe, dict) or not isinstance(probe.get('types'), dict):
        return None
    values=tuple(probe['types'].get(name) for name in ('STUN','FEAR','CONFUSE'))
    if any(value is True for value in values): return False
    if probe.get('complete') is True and all(value is False for value in values): return True
    return None


def _trigger_key(scope,index,spell_id,trigger,namespace=None):
    """运行实例内按行或按技能共享；命名空间对应原版 source/class/scene。"""
    if namespace is None:
        return ('priority-spell',spell_id) if scope=='spell' else ('priority',index)
    if not isinstance(namespace,tuple) or any(not isinstance(part,str) for part in namespace):
        return None
    return (('priority-spell',)+namespace+(spell_id,trigger) if scope=='spell'
            else ('priority',)+namespace+(index,))


def reset_combat_usage_on_entry(rows, counts, previous_combat, current_combat):
    """只在已知脱战转为已知战斗时重置每战斗一次的条目计数。"""
    result=dict(counts) if isinstance(counts,dict) else {}
    if previous_combat is not False or current_combat is not True:
        return result
    try: normalized=sequence(rows,16)
    except ValueError: return result
    for index,row in normalized.items():
        if isinstance(row,dict) and row.get('usagePolicy','always')=='combat':
            result.pop(index,None)
    return result


def reconcile_group_consumed_target(consumed, previous_generation, observed_generation):
    """目标代次明确变化时清除本目标已完成组；UNKNOWN 不改写历史身份。"""
    if (type(observed_generation) is int
            and 0 <= observed_generation <= 0xFFFFFFFF):
        if previous_generation is not None and observed_generation != previous_generation:
            if hasattr(consumed,'clear'):
                consumed.clear()
        return observed_generation
    return previous_generation


def record_finished_group_previews(report, consumed):
    """运行入口收取只读首轮检查中已明确耗尽的组；不结算父成功额度。"""
    if not isinstance(report,dict) or not hasattr(consumed,'add'):
        return ()
    recorded=[]
    for item in report.get('rows',()):
        if not isinstance(item,dict):
            continue
        terminal=item.get('group_terminal')
        index=item.get('index')
        if (isinstance(terminal,dict) and terminal.get('finished') is True
                and type(index) is int and index>0):
            consumed.add(index)
            recorded.append(index)
    return tuple(recorded)


def preview_priority(rows, fields, now, runtime_state=None, trigger_policy=None, observe_triggers=False,
                     selection_mode='priority', trigger_namespace=None):
    """求值优先级 APL；固定列表末次复核可显式选择 list 模式。"""
    if selection_mode not in ('priority','list'):
        return {'status':'UNKNOWN','reason':'APL 求值入口未知','candidate':None,'rows':[]}
    try: rows=sequence(rows,16)
    except ValueError: return {'status':'UNKNOWN','reason':'优先级列表格式未知','candidate':None,'rows':[]}
    state=public_state(fields,now,mode=selection_mode)
    if state is None: return {'status':'UNKNOWN','reason':'等待有效且新鲜的 Format 10 公开帧','candidate':None,'rows':[]}
    if not isinstance(fields,dict): return {'status':'UNKNOWN','reason':'观察字段未知','candidate':None,'rows':[]}
    state['read_only']=True; state['engine_available']=False
    if isinstance(runtime_state,dict): state.update(runtime_state)
    trigger_policy = trigger_policy if isinstance(trigger_policy, TriggerPolicyState) else TriggerPolicyState()
    state['loss_control_clear']=_control_clear(state.get('control_probe'))
    qualifications=action_public_state(fields.get('动作目录'))
    actions=fields.get('动作目录') if isinstance(fields.get('动作目录'),list) else []
    by_spell={}
    for action in actions:
        if isinstance(action,dict) and action.get('kind')=='spell' and type(action.get('id')) is int:
            by_spell.setdefault(action['id'],[]).append(action)
    trace=[]; candidate=None; unknown=[]
    for index,row in sorted(rows.items()):
        if not isinstance(row,dict):
            trace.append({'index':index,'result':None,'reason':'条目格式未知'}); unknown.append(index); continue
        enabled=row.get('enabled',True)
        if enabled is False:
            trace.append({'index':index,'spellID':row.get('spellID'),'result':False,'reason':'条目已停用'}); continue
        if type(enabled) is not bool:
            trace.append({'index':index,'spellID':row.get('spellID'),'result':False,'reason':'条目启用配置无效'}); continue
        if row.get('invalid'):
            trace.append({'index':index,'spellID':row.get('spellID'),'result':False,'reason':'APL 条目配置无效：'+str(row.get('invalid'))}); continue
        try:
            clean_strategies(row.get('strategies'))
            behavior=clean_behavior(row)
        except (ValueError,TypeError):
            trace.append({'index':index,'spellID':row.get('spellID'),'result':False,'reason':'APL 条目配置无效'}); continue
        # Profiles 的 repeatCount／usagePolicy 只属于固定列表。
        # 普通 APL 按 Custom.lua 每次重评；不使用这两个列表字段。
        if selection_mode=='list':
            usage_policy=row.get('usagePolicy','always')
            if usage_policy not in ('always','target','combat'):
                trace.append({'index':index,'spellID':row.get('spellID'),'result':None,'reason':'使用轮次配置未知'}); unknown.append(index); continue
        else:
            usage_policy='always'
        if selection_mode=='list' and usage_policy in ('target','combat'):
            limit=row.get('repeatCount',1)
            counts=state.get('priority_usage_counts',{})
            used=counts.get(index,0) if isinstance(counts,dict) else None
            if type(limit) is not int or not 1<=limit<=99 or type(used) is not int or used<0:
                trace.append({'index':index,'spellID':row.get('spellID'),'result':None,'reason':'使用次数进度未知'}); unknown.append(index); continue
            if used>=limit:
                trace.append({'index':index,'spellID':row.get('spellID'),'result':False,'reason':'本方案使用次数已完成'}); continue
        if selection_mode=='list' and usage_policy=='target':
            trace.append({'index':index,'spellID':row.get('spellID'),'result':None,'reason':'每目标一次需要精确目标身份；当前 AP 未提供目标身份信号'}); unknown.append(index); continue
        if selection_mode=='list' and usage_policy=='combat':
            if state.get('combat') is None:
                trace.append({'index':index,'spellID':row.get('spellID'),'result':None,'reason':'战斗状态未知，无法确定每战斗一次的轮次'}); unknown.append(index); continue
            if state.get('combat') is False:
                trace.append({'index':index,'spellID':row.get('spellID'),'result':False,'reason':'每战斗一次：等待进入战斗'}); continue
        sid=row.get('spellID')
        if type(sid) is not int or sid<=0:
            trace.append({'index':index,'result':None,'reason':'技能 ID 未知'}); unknown.append(index); continue
        matches=by_spell.get(sid,[])
        if len(matches)!=1:
            reason='动作身份缺失' if not matches else '技能动作身份重复，无法确定按键'
            trace.append({'index':index,'spellID':sid,'result':None,'reason':reason}); unknown.append(index); continue
        behavior=behavior or {}
        trigger=behavior.get('trigger','continuous') if isinstance(behavior,dict) else None
        scope=behavior.get('scope','entry') if isinstance(behavior,dict) else None
        if (not isinstance(behavior,dict) or trigger not in ('continuous','edge','combat')
                or scope not in ('entry','spell') or (trigger=='edge' and scope!='entry')
                or (row.get('group') is not None and scope!='entry') or behavior.get('preempt',False)
                or behavior.get('preemptChannel',False) or behavior.get('emergency',False)
                or behavior.get('after','resume')!='resume'):
            trace.append({'index':index,'spellID':sid,'result':None,'reason':'触发／抢占生命周期尚未接入'}); unknown.append(index); continue
        target_mode=row.get('targetMode','auto')
        if target_mode not in ('auto','self','friendly','enemy','ground'):
            trace.append({'index':index,'spellID':sid,'result':False,'reason':'APL 目标方式配置无效'}); continue
        if target_mode!='auto':
            trace.append({'index':index,'spellID':sid,'result':None,'reason':'指定目标方式尚未接入执行候选'}); unknown.append(index); continue
        strategy_result,strategy_reason=evaluate_row(row,state)
        trigger_key=_trigger_key(scope,index,sid,trigger,trigger_namespace)
        if trigger_key is None:
            trace.append({'index':index,'spellID':sid,'result':None,'reason':'触发额度运行范围未知'}); unknown.append(index); continue
        trigger_allowed,trigger_reason=trigger_policy.check(
            trigger_key,trigger,strategy_result,observe=observe_triggers,combat=state.get('combat'))
        if strategy_result is False:
            trace.append({'index':index,'spellID':sid,'result':False,'reason':strategy_reason or '策略条件未满足'}); continue
        if strategy_result is None:
            trace.append({'index':index,'spellID':sid,'result':None,'reason':strategy_reason or trigger_reason}); unknown.append(index); continue
        if trigger_allowed is None:
            trace.append({'index':index,'spellID':sid,'result':None,'reason':trigger_reason}); unknown.append(index); continue
        if trigger_allowed is False:
            trace.append({'index':index,'spellID':sid,'result':False,'reason':trigger_reason}); continue
        group_consumed=state.get('group_consumed')
        if (row.get('group') is not None and not behavior and isinstance(group_consumed,(set,dict))
                and index in group_consumed):
            trace.append({'index':index,'spellID':sid,'result':False,
                          'reason':'技能组已在当前目标完成；等待组条件明确变假后重新开放'})
            continue
        if row.get('group') is not None:
            # 复用固定列表技能组状态机做只读入口检查，确保预览与实际执行
            # 使用同一套组条件、步骤策略、资格和跳过语义。
            from list_loop import ListLoopRun
            active_runner = runtime_state.get('priority_group_run') if isinstance(runtime_state,dict) else None
            active_index = runtime_state.get('priority_group_index') if isinstance(runtime_state,dict) else None
            if isinstance(active_runner,ListLoopRun) and active_index==index:
                # 预览克隆当前运行状态，展示正在执行的子步骤；只读副本不得推进实际运行器。
                runner=copy.deepcopy(active_runner)
                # 手动暂停仅阻止执行；只读预览仍展示保留的组步骤。会话待核查期间继续失败关闭。
                if runner.phase=='PAUSED' and not runner.session_review_required:
                    runner.phase='ARMED'
            else:
                group_row=copy.deepcopy(row)
                group_row['repeatCount']=1
                # priority APL 父条目不继承固定列表的按战斗/按目标额度。
                group_row['usagePolicy']='always'
                runner=ListLoopRun()
                if not runner.arm({1:group_row}):
                    group_reason=runner.reason
                    group_status='UNKNOWN'
                    group_candidate=None
                else:
                    group_runtime=dict(runtime_state) if isinstance(runtime_state,dict) else {}
                    group_runtime.pop('priority_group_run',None)
                    group_runtime.pop('priority_group_index',None)
                    group_runtime['priority_usage_counts']=runner.usage_counts()
                    group_report=runner.prepare(fields,actions,now,group_runtime)
                    group_status=group_report.get('status')
                    group_reason=group_report.get('reason','技能组入口状态未知')
                    group_candidate=group_report.get('candidate')
            if isinstance(active_runner,ListLoopRun) and active_index==index:
                group_runtime=dict(runtime_state) if isinstance(runtime_state,dict) else {}
                group_runtime.pop('priority_group_run',None)
                group_runtime.pop('priority_group_index',None)
                group_runtime['priority_usage_counts']=runner.usage_counts()
                group_report=runner.prepare(fields,actions,now,group_runtime)
                group_status=group_report.get('status')
                group_reason=group_report.get('reason','技能组入口状态未知')
                group_candidate=group_report.get('candidate')
            if group_status=='CANDIDATE' and isinstance(group_candidate,dict):
                key=group_candidate.get('key')
                binding=binding_from_token(key)
                if type(key) is not int or not binding:
                    item={'index':index,'spellID':group_candidate.get('spellID'),'result':None,'reason':'技能组步骤的按键身份未知'}
                    unknown.append(index)
                elif sum(1 for action in actions if isinstance(action,dict) and action.get('key')==key)!=1:
                    item={'index':index,'spellID':group_candidate.get('spellID'),'result':None,'reason':'技能组步骤按键与其他动作冲突'}
                    unknown.append(index)
                else:
                    dispatch={key:group_candidate[key] for key in ('dispatch_rows','dispatch_index','context_rows','target_generation','event_sequence','trigger_key','trigger') if key in group_candidate}
                    item={'index':index,'spellID':group_candidate['spellID'],'result':True,
                          'reason':'技能组首个可用步骤满足策略和公开资格','key':key,'binding':binding}
                    if candidate is None:
                        candidate={'index':index,'spellID':group_candidate['spellID'],'key':key,'binding':binding,
                                   'group':True,'group_dispatch':dispatch}
                        if trigger in ('edge','combat'):
                            candidate.update({'trigger_key':trigger_key,'trigger':trigger,
                                              'trigger_epoch':trigger_policy.combat_epoch if trigger=='combat' else None})
            elif (group_status=='WAIT' and isinstance(runner.group_run,dict)
                    and isinstance(runner.group_run.get('adopted_cast'),dict)):
                item={'index':index,'spellID':sid,'result':True,
                      'reason':'技能组已精确匹配当前施法；等待公开成功或失败回执'}
                if candidate is None:
                    candidate={'index':index,'spellID':sid,'group':True,
                               'group_dispatch':{'adopt_current_cast':True}}
                    if trigger in ('edge','combat'):
                        candidate.update({'trigger_key':trigger_key,'trigger':trigger,
                                          'trigger_epoch':trigger_policy.combat_epoch if trigger=='combat' else None})
            elif group_status in ('COMPLETED','NO_CANDIDATE','SKIP'):
                item={'index':index,'spellID':sid,'result':False,'reason':group_reason or '技能组当前没有可执行步骤'}
                terminal=runner.last_group_terminal
                if isinstance(terminal,dict) and terminal.get('finished') is True:
                    item['group_terminal']=copy.deepcopy(terminal)
            elif group_status=='WAIT':
                item={'index':index,'spellID':sid,'result':False,'reason':group_reason or '技能组步骤不可用，等待'}
            else:
                item={'index':index,'spellID':sid,'result':None,'reason':group_reason or '技能组策略或公开状态未知'}
                unknown.append(index)
            trace.append(item)
            continue
        action=matches[0]
        normalized={
            'spellID':sid,
            'known':qualifications['learned'].get(sid),
            'usable':qualifications['usable'].get(sid),
            'power_ok':qualifications['power_ok'].get(sid),
            'in_range':qualifications['in_range'].get(sid),
            'cooldown_active':qualifications['cooldown_active'].get(sid),
            'loss_control_clear':state.get('loss_control_clear'),
            # 旧版 activity 条件表达的是“是否处于冷却”，复用 Format 10
            # 已验证的公开冷却状态，避免 legacy 条件永久落入 UNKNOWN。
            'active':qualifications['cooldown_active'].get(sid),
            'cdmActive':None,
            'reason':action.get('reason'),
        }
        kind=row.get('cdmKind','none')
        observed_id=row.get('cdmSpellID') or sid
        if kind=='buff': normalized['cdmActive']=state.get('cdm_buff',{}).get(observed_id)
        elif kind=='cooldown': normalized['cdmActive']=state.get('cdm_cooldown',{}).get(observed_id)
        row_for_eval=copy.deepcopy(row); row_for_eval.setdefault('enabled',True)
        outcome=check_row(row_for_eval,normalized,state,index)
        unavailable=next((label for key,label in (
            ('known','技能未学'),('usable','技能当前不可用'),('power_ok','当前资源不足'),('in_range','目标超出技能范围'),
            ('loss_control_clear','自身失控状态不满足'))
            if normalized.get(key) is False and not (key=='in_range' and sid==6603)),None)
        if strategy_result is True and unavailable:
            # 原版 APL 按序扫描规则：单项公开资格不满足时继续评估下一项。
            # skipUnavailable 属于固定序列语义，不改变优先级推荐语义。
            outcome=False
            reason='策略满足，但%s；继续检查下一优先级条目' % unavailable
        elif strategy_result is True and outcome is None:
            unknown_qualifications=(('known','技能学习状态'),('usable','技能可用状态'),
                                    ('power_ok','资源状态'),('in_range','技能范围状态'),
                                    ('loss_control_clear','自身失控状态'))
            unknown_qualification=next((label for key,label in unknown_qualifications
                          if normalized.get(key) is None and not (key=='in_range' and sid==6603)),None)
            if unknown_qualification:
                reason='公开%s未知；保留未知诊断并继续检查下一项' % unknown_qualification
        if trigger_allowed is False:
            outcome=False; reason=trigger_reason
        elif trigger_allowed is None:
            outcome=None; reason=trigger_reason
        binding=binding_from_token(action.get('key'))
        if outcome is True and (type(action.get('key')) is not int or not binding):
            outcome=None; reason='技能条件满足，但按键身份未知'
        elif outcome is True and sum(1 for item in actions if isinstance(item,dict) and item.get('key')==action.get('key'))!=1:
            outcome=None; reason='候选按键与其他动作冲突'
        else:
            if outcome is True:
                reason='策略、技能资格及公开状态均满足'
                if 'CDM 来源 NATIVE_VISUAL' in strategy_reason:
                    reason='策略、技能资格及状态均满足；CDM 来源 NATIVE_VISUAL'
            elif strategy_result is True and unavailable: reason='策略满足，但%s；继续检查下一优先级条目' % unavailable
            elif strategy_result is False: reason=strategy_reason
            elif normalized['known'] is False: reason='技能未学'
            elif normalized['usable'] is False: reason='技能当前不可用'
            elif normalized['power_ok'] is False: reason='当前资源不足'
            elif normalized['in_range'] is False: reason='目标超出技能范围'
            elif strategy_result is True and outcome is None:
                unknown_qualification=next((label for key,label in (
                    ('known','技能学习状态'),('usable','技能可用状态'),('power_ok','资源状态'),
                    ('in_range','技能范围状态'),('loss_control_clear','自身失控状态'))
                    if normalized.get(key) is None and not (key=='in_range' and sid==6603)),None)
                reason=('公开%s未知；保留未知诊断并继续检查下一项' % unknown_qualification
                        if unknown_qualification else '至少一项公开资格未知')
            elif outcome is False: reason='条目停用或明确不满足'
            else: reason=strategy_reason if strategy_result is None else '至少一项公开资格未知'
        item={'index':index,'spellID':sid,'result':outcome,'reason':reason}
        if outcome is True:
            item['key']=action.get('key'); item['binding']=binding
            if candidate is None:
                candidate={key:item[key] for key in ('index','spellID','key','binding')}
                if trigger in ('edge','combat'):
                    candidate.update({'trigger_key':trigger_key,'trigger':trigger,
                                      'trigger_epoch':trigger_policy.combat_epoch if trigger=='combat' else None})
        if outcome is None:
            unknown.append(index)
            if not reason: reason='技能策略或公开资格未知'
        trace.append(item)
    if candidate:
        status='CANDIDATE'; reason='找到首个明确满足策略和公开资格的条目；前序不满足或未知项已保留诊断；仍需运行全局门禁与输入保护'
    elif unknown:
        status='UNKNOWN'; reason='没有明确候选；存在状态未知的条目：'+', '.join(map(str,unknown))
    else:
        status='NO_CANDIDATE'; reason='当前没有满足条件的优先级条目'
    return {'status':status,'reason':reason,'candidate':candidate,'rows':trace}


def observe_priority_edges(rows, fields, now, trigger_policy, runtime_state=None,trigger_namespace=None):
    """派发等待精确回执期间，只观察明确的条件不满足并重新武装边沿。"""
    if not isinstance(trigger_policy, TriggerPolicyState):
        return
    # 重触发观察与实际求值使用相同的来源能力及状态校验，避免边沿状态分叉。
    state=public_state(fields,now,mode='priority')
    if state is None:
        return
    if isinstance(runtime_state,dict): state.update(runtime_state)
    trigger_policy.observe_combat(state.get('combat'))
    try: normalized=sequence(rows,16)
    except ValueError: return
    group_consumed=runtime_state.get('group_consumed') if isinstance(runtime_state,dict) else None
    for index,row in normalized.items():
        if not isinstance(row,dict) or row.get('enabled',True) is False: continue
        try:
            # Custom.CleanRows stores an explicit normalized behavior table even
            # when the source config contains behavior={}; mirror its truthiness.
            behavior=clean_behavior(row)
        except (TypeError,ValueError):
            continue
        strategy,_=evaluate_row(row,state)
        if isinstance(behavior,dict) and behavior.get('trigger','continuous')=='edge':
            key=_trigger_key(behavior.get('scope','entry'),index,row.get('spellID'),
                             behavior.get('trigger','continuous'),trigger_namespace)
            if key is not None: trigger_policy.observe_false(key,strategy)
        if (row.get('group') is not None and not behavior and isinstance(group_consumed,set)
                and index in group_consumed and strategy is False):
            group_consumed.discard(index)
