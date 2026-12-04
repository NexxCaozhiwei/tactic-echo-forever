import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from maintenance_dispatch import SingleAttempt

def test_arcane_specialist_scope_preserves_saved_plan():
    from maintenance_dispatch import arcane_only_config
    config,fields,actions=data()
    config['rows']={1:{'spellID':22783,'enabled':True},2:config['rows'][1]}
    scoped=arcane_only_config(config)
    assert list(config['rows'])==[1,2] and scoped['rows'][1]['spellID']==10157
    scoped['rows'][1]['enabled']=False
    assert config['rows'][2]['enabled'] is True

def data():
    config={'enabled':True,'rows':{1:{'spellID':10157,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','value':False,'spellID':10157}}}}}}}
    record={'index':1,'revision':1,'kind':'cdm','flags':2,'cooldownID':199349,'spellID':10157,'enabled':True,'value':False,'quality':'PUBLIC','observed_at':10.0}
    fields={'采集帧身份':{'session':1,'tick':1,'observed_at':10.0},'职业':8,'玩家存活':1,'战斗':0,'施法':0,'目标存在':0,'配置观察':[record],'配置观察质量':'VALID','配置观察诊断':{'total':1,'revision':1},'当前精确技能资格':{10157:True}}
    actions=[{'kind':'spell','id':10157,'key':6,'binding':'2','states':(False,True,False,None)}]
    return config,fields,actions

def test_one_shot_fails_closed_and_does_not_equate_send_with_success():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    decision=run.choose(fields,actions,10.2); assert decision and decision.binding=='2'
    assert run.seal(decision) and not run.seal(decision)
    assert run.choose(fields,actions,10.2) is None
    run.stop(); assert not run.arm(config,'MAGE') and run.phase=='LOCKED'

def test_unknown_condition_or_conflicting_input_blocks():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.6) is None
    fields['配置观察'][0]['value']=None; assert run.choose(fields,actions,10.2) is None
    fields['配置观察'][0]['value']=False; fields['当前精确技能资格']={}; assert run.choose(fields,actions,10.2) is None
    fields['当前精确技能资格']={10157:True}; actions.append({'kind':'item','id':1,'key':6}); assert run.choose(fields,actions,10.2) is None

def test_native_visual_is_not_an_input_condition():
    config,fields,actions=data()
    fields['配置观察'][0].update(quality='NATIVE_VISUAL',value=True)
    config['rows'][1]['strategies'][1]['conditions'][1]['value']=True
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None
    assert '未知' in run.reason

def test_unsupported_legacy_fields_do_not_get_ignored():
    config,fields,actions=data(); config['rows'][1]['unknownCondition']=True
    run=SingleAttempt(); assert run.arm(config,'MAGE'); assert run.choose(fields,actions,10.2) is None
    config,fields,actions=data(); config['rows'][1]['behavior']={'trigger':'edge'}
    run=SingleAttempt(); assert run.arm(config,'MAGE'); assert run.choose(fields,actions,10.2) is None

def test_dispatch_rechecks_and_seals_before_one_send():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Dispatcher:
        def __init__(self): self.calls=0
        def dispatch(self,plan):
            self.calls+=1; assert run.phase=='LOCKED'
            return SimpleNamespace(sent=True,reason='input_sent')
    class Protection:
        def __init__(self): self.dispatcher=Dispatcher()
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    p=Protection()
    result,reason=attempt_once(run,fields,actions,10.2,p,lambda:('VALID','',fields),lambda:10.2,lambda _:True,lambda:True)
    assert result is True and p.dispatcher.calls==1 and '未关联' in reason
    assert attempt_once(run,fields,actions,10.2,p,lambda:('VALID','',fields),lambda:10.2,lambda _:True,lambda:True)[0] is None
    assert p.dispatcher.calls==1

def test_dispatch_late_condition_change_never_sends():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    import copy
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
    changed=copy.deepcopy(fields); changed['配置观察'][0]['value']=True
    result,_=attempt_once(run,fields,actions,10.2,Protection(),lambda:('VALID','',changed),lambda:10.2,lambda _:True,lambda:True)
    assert result is None and run.phase=='ARMED'

def test_final_recheck_records_specific_state_changes_without_sending():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    import copy
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    changed=copy.deepcopy(fields); changed['当前精确技能资格']={}
    frames=iter([('VALID','',fields),('VALID','',changed)])
    sent,reason=attempt_once(run,fields,actions,10.2,Protection(),lambda:next(frames),lambda:10.2,lambda _:True,lambda:True)
    assert sent is False and '未发送' in reason and run.phase=='LOCKED'
    diag=run.diagnostic
    assert diag['stage']=='末次复核' and '可用性' in diag['detail']
    assert diag['before']['known_ready'] is True and diag['after']['known_ready'] is None
    assert diag['before']['cdm'][0]['cooldownID']==199349 and diag['after']['cdm'][0]['age_ms']==200.0

def test_dispatch_protection_failure_or_uncertain_partial_send_locks():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Dispatcher:
        def __init__(self): self.calls=0
        def dispatch(self,plan): self.calls+=1; return SimpleNamespace(sent=False,reason='sendinput_partial')
    class Protection:
        def __init__(self): self.dispatcher=Dispatcher(); self.allowed=False
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return self.allowed,'前台已变化'
    p=Protection()
    assert attempt_once(run,fields,actions,10.2,p,lambda:('VALID','',fields),lambda:10.2,lambda _:True,lambda:True)[0] is None
    assert p.dispatcher.calls==0 and run.phase=='ARMED'
    p.allowed=True
    assert attempt_once(run,fields,actions,10.2,p,lambda:('VALID','',fields),lambda:10.2,lambda _:True,lambda:True)[0] is False
    assert p.dispatcher.calls==1 and run.phase=='LOCKED'

def test_incomplete_configuration_and_revision_change_block_dispatch():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    fields['配置观察诊断']['total']=2
    assert run.choose(fields,actions,10.2) is None and '完整' in run.reason
    fields['配置观察诊断']['total']=1; fields['配置观察'][0]['revision']=2
    assert run.choose(fields,actions,10.2) is None and '完整' in run.reason

def test_log_failure_after_seal_blocks_input():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    result,reason=attempt_once(run,fields,actions,10.2,Protection(),lambda:('VALID','',fields),lambda:10.2,lambda _:False,lambda:True)
    assert result is False and run.phase=='LOCKED' and '未发送' in reason

def test_input_blocked_when_conditions_change_during_audit():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    import copy
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    changed=copy.deepcopy(fields); changed['配置观察'][0]['value']=True
    values=iter([('VALID','',fields),('VALID','',changed)])
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    result,reason=attempt_once(run,fields,actions,10.2,Protection(),lambda:next(values),lambda:10.2,lambda _:True,lambda:True)
    assert result is False and run.phase=='LOCKED' and '未发送' in reason
    assert {k:run.diagnostic[k] for k in ('stage','category','detail')}=={'stage':'末次复核','category':'条件不满足','detail':'没有符合策略的增益'}
    assert run.diagnostic['before']['cdm'][0]['value'] is False and run.diagnostic['after']['cdm'][0]['value'] is True

def test_recheck_preserves_unknown_reason_without_sending():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    import copy
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    changed=copy.deepcopy(fields); changed['当前精确技能资格']={}
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
    result,_=attempt_once(run,fields,actions,10.2,Protection(),lambda:('VALID','',changed),lambda:10.2,lambda _:True,lambda:True)
    assert result is None and run.diagnostic['category']=='状态未知'
    assert '可用性未知' in run.diagnostic['detail']

def test_formal_tek_blocks_before_any_input():
    from maintenance_dispatch import attempt_once
    from types import SimpleNamespace
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    p=SimpleNamespace(preflight=lambda _: (_ for _ in ()).throw(AssertionError('不应调用')))
    result,reason=attempt_once(run,fields,actions,10.2,p,lambda:None,lambda:10.2,lambda _:True,lambda:False)
    assert result is None and '正式 TEK' in reason

def test_invalid_config_page_and_ambiguous_boolean_state_are_blocked():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    fields['配置观察质量']='INVALID'; assert run.choose(fields,actions,10.2) is None
    fields['配置观察质量']='VALID'; fields['玩家存活']=True
    assert run.choose(fields,actions,10.2) is None

def test_priority_uses_numeric_order_and_next_enabled_skill():
    config,fields,actions=data()
    first={'spellID':10161,'enabled':True,'strategies':{}}
    second={'spellID':10157,'enabled':True,'strategies':{}}
    config['rows']={2:second,1:first}
    fields['当前精确技能资格'][10161]=True
    actions.append({'kind':'spell','id':10161,'key':7})
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    decision=run.choose(fields,actions,10.2)
    assert decision.spell_id==10161
    assert run.seal(decision) and run.attempted_spell_id==10161
    config['rows'][1]['enabled']=False
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2).spell_id==10157

def test_unknown_higher_priority_does_not_dispatch_lower_priority():
    config,fields,actions=data()
    config['rows']={1:{'spellID':10161,'enabled':True,'strategies':{}},2:config['rows'][1]}
    actions.append({'kind':'spell','id':10161,'key':7})
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None
    assert '资格未知' in run.reason or '可用性未知' in run.reason
