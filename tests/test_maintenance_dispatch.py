import copy
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from maintenance_dispatch import SingleAttempt, configured_maintenance, attempt_once as _attempt_once

def attempt_once(*args,**kwargs):
    """为假输入器用例提供显式的测试持久层回调。"""
    kwargs.setdefault('before_send',lambda _:True)
    kwargs.setdefault('after_input_call',lambda *_:True)
    return _attempt_once(*args,**kwargs)

def test_arcane_specialist_scope_preserves_saved_plan():
    from maintenance_dispatch import arcane_only_config
    config,fields,actions=data()
    config['rows']={1:{'spellID':22783,'enabled':True},2:config['rows'][1]}
    scoped=arcane_only_config(config)
    assert list(config['rows'])==[1,2] and scoped['rows'][1]['spellID']==10157
    scoped['rows'][1]['enabled']=False
    assert config['rows'][2]['enabled'] is True

def test_continuous_maintenance_uses_all_saved_rows_in_list_order():
    config,_,_=data(); config['rows'][2]={'spellID':22783,'enabled':True}
    selected=configured_maintenance(config)
    assert list(selected['rows'])==[1,2]
    assert selected['rows'][1]['spellID']==10157 and selected['rows'][2]['spellID']==22783
    selected['rows'][1]['enabled']=False
    assert config['rows'][1]['enabled'] is True

def data():
    config={'enabled':True,'rows':{1:{'spellID':10157,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','value':False,'spellID':10157}}}}}}}
    record={'index':1,'revision':1,'kind':'cdm','flags':2,'cooldownID':199349,'spellID':10157,'enabled':True,'value':False,'quality':'PUBLIC','observed_at':10.0}
    fields={'采集帧身份':{'session':1,'tick':1,'observed_at':10.0},'观察帧时间':10.0,'环境观察原始页':{0:0,10:0},'职业':8,'玩家存活':1,'战斗':0,'施法':0,'目标存在':0,'游戏派发控制':{'quality':'VALID','permission':True,'signal':True,'mode':'manual','intent':True,'gate':1,'revision':1},'施法事件观察':{'序号':7,'事件':[],'身份版本':2},'配置观察':[record],'配置观察质量':'VALID','配置观察诊断':{'total':1,'revision':1},'当前精确技能资格':{10157:True},
            '技能属性目录':{sid:{'spellID':sid,'source':'C_SpellBook','passive':False}
                for sid in (10157,10161,10220,1459,20271,20925,22783,133,6603,7268)}}
    actions=[{'kind':'spell','id':10157,'key':6,'binding':'2','states':(False,True,False,None),
              'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,
                  'cooldown_ready':True,'loss_control_clear':True}}]
    return config,fields,actions


def test_priority_attempt_uses_same_namespaced_edge_history_as_apl_selection():
    from trigger_policy import TriggerPolicyState
    _,fields,actions=data()
    second={'kind':'spell','id':10220,'key':7,'binding':'3','learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,
                            'loss_control_clear':True}}
    actions=actions+[second]
    fields['动作目录']=actions
    fields['当前精确技能资格']={10157:True,10220:True}
    rows={
        1:{'spellID':10157,'enabled':True,'behavior':{'trigger':'edge'},
           'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}},
        2:{'spellID':10220,'enabled':True},
    }
    run=SingleAttempt(); assert run.arm_priority(rows,'MAGE')
    policy=TriggerPolicyState(); namespace=('MAGE','single','apl')
    consumed=('priority','MAGE','single','apl',1)
    assert policy.succeeded(consumed,'edge')
    class Protection:
        def __init__(self): self.bindings=[]
        def preflight(self,binding): self.bindings.append(binding); return None,'测试阻断，不调用输入器'
    protection=Protection()
    result,reason=attempt_once(run,fields,actions,10.2,protection,
        lambda:('OBSERVING','',fields),lambda:10.2,lambda _:True,
        trigger_policy=policy,trigger_namespace=namespace)
    assert result is None and protection.bindings==['3'], (reason,run.reason)
    assert '测试阻断' in reason

def test_one_shot_fails_closed_and_does_not_equate_send_with_success():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    decision=run.choose(fields,actions,10.2); assert decision and decision.binding=='2'
    assert run.seal(decision) and not run.seal(decision)
    assert run.choose(fields,actions,10.2) is None
    run.stop(); assert not run.arm(config,'MAGE') and run.phase=='LOCKED'

def test_format10_dispatch_accepts_full_width_session_and_tick_identity():
    for session,tick in ((1531727484,226),(1,300),(0xffffffff,0xffffffff)):
        config,fields,actions=data()
        fields['采集帧身份'].update(session=session,tick=tick)
        run=SingleAttempt(); assert run.arm(config,'MAGE')
        assert run.choose(fields,actions,10.2) is not None, (session,tick,run.reason)
    for session,tick in ((0,1),(0x100000000,1),(1,-1),(1,0x100000000)):
        config,fields,actions=data()
        fields['采集帧身份'].update(session=session,tick=tick)
        run=SingleAttempt(); assert run.arm(config,'MAGE')
        assert run.choose(fields,actions,10.2) is None and '身份未知' in run.reason

def test_single_attempt_only_blocks_when_explicitly_cooling():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    actions[0]['public_state']['cooldown_ready']=False
    assert run.choose(fields,actions,10.2) is None and '冷却中' in run.reason
    actions[0]['public_state'].pop('cooldown_ready')
    # 2026-12-10 策略：冷却 UNKNOWN 放行，但保留原始 UNKNOWN 诊断。
    assert run.choose(fields,actions,10.2) is not None
    assert run.diagnostic and '冷却状态' in run.diagnostic.get('detail','')

def test_unknown_condition_or_conflicting_input_blocks():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.6) is None
    fields['配置观察'][0]['value']=None; assert run.choose(fields,actions,10.2) is None
    # 精确动作目录承载逐技能资格；汇总字段用于诊断，不覆盖动作级状态。
    fields['配置观察'][0]['value']=False; fields['当前精确技能资格']={}; assert run.choose(fields,actions,10.2) is not None
    fields['当前精确技能资格']={10157:True}; actions.append({'kind':'item','id':1,'key':6}); assert run.choose(fields,actions,10.2) is None

def test_live_dispatch_policy_conditions_use_public_action_qualification():
    for kind,value in (('usable',True),('range',True),('cooldown',False),('learned',True)):
        config,fields,actions=data()
        actions[0]['learned']=True
        actions[0]['public_state']={'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}
        conditions=config['rows'][1]['strategies'][1]['conditions']
        conditions[2]={'kind':kind,'value':value,'spellID':10157}
        run=SingleAttempt(); assert run.arm(config,'MAGE')
        assert run.choose(fields,actions,10.2) is not None, (kind,run.reason)

def test_live_dispatch_policy_conditions_use_public_target_and_environment():
    cases=(
        ({'kind':'targetType','target':'none'}, {0:0,10:0}),
        ({'kind':'distance','min':12,'max':12}, {0:2,2:12*64+12,10:0}),
        ({'kind':'lossOfControl','control':'any','value':False}, {0:0,10:0}),
    )
    for condition,pages in cases:
        config,fields,actions=data()
        fields['环境观察原始页']=pages
        config['rows'][1]['strategies'][1]['conditions'][2]=condition
        run=SingleAttempt(); assert run.arm(config,'MAGE')
        assert run.choose(fields,actions,10.2) is not None, (condition,run.reason)

def test_aura_presence_and_cdm_buff_are_separate_observation_conditions():
    config,fields,actions=data()
    row=config['rows'][1]
    row['strategies'][1]['conditions']={1:{'kind':'auraPresence','value':False,'spellID':10157}}
    fields['光环观察']=[{'spellID':10157,'condition':'presence','value':False,'source':'NATIVE_VISUAL',
                         'quality':'OBSERVATION_ONLY','observed_at':10.0}]
    fields.pop('配置观察质量'); fields.pop('配置观察诊断'); fields.pop('配置观察')
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    decision=run.choose(fields,actions,10.2)
    assert decision is None and '仅供观察' in run.reason

    row['strategies'][1]['conditions']={1:{'kind':'cdmBuff','value':False,'spellID':10157}}
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None and '配置分页无效' in run.reason

def test_aura_unknown_identity_quality_or_stale_observation_blocks():
    from maintenance_preview import aura_presence_state, condition
    condition_row={'spellID':10157}
    for record in (
        {'spellID':10157,'condition':'presence','value':False,'source':'NATIVE_VISUAL','quality':'UNKNOWN','observed_at':10.0},
        {'spellID':10157,'condition':'presence','value':False,'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':9.0},
        {'spellID':10157,'condition':'threshold','value':False,'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':10.0},
    ):
        state={'aura_presence':aura_presence_state([record],10.2),'observed_at':10.2}
        result,reason=condition({'kind':'auraPresence','value':False,'spellID':10157},condition_row,state)
        assert result is None and '仅供观察' in reason

def test_priority_single_attempt_uses_selected_class_and_public_candidate():
    config,fields,actions=data(); fields['职业']=2
    fields['当前精确技能资格']={20271:True}
    row={'spellID':20271,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}
    action={'kind':'spell','id':20271,'key':6,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}
    fields['动作目录']=[action]; fields['CDM观察']=[]
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN:base')
    decision=run.choose(fields,[action],10.2)
    assert decision and decision.spell_id==20271 and decision.binding=='2'
    assert decision.source=='priority' and decision.event_baseline==7
    mismatch=SingleAttempt(); assert mismatch.arm_priority({1:row},'MAGE:base')
    assert mismatch.choose(fields,[action],10.2) is None and '职业' in mismatch.reason
    no_events=copy.deepcopy(fields); no_events.pop('施法事件观察')
    blocked=SingleAttempt(); assert blocked.arm_priority({1:row},'PALADIN')
    assert blocked.choose(no_events,[action],10.2) is None and '事件基线' in blocked.reason

def test_priority_dispatch_does_not_implicitly_require_cooldown_ready():
    config,fields,_=data(); fields['职业']=2
    row={'spellID':20271,'enabled':True}
    action={'kind':'spell','id':20271,'key':6,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':None,'loss_control_clear':True}}
    fields['动作目录']=[action]; fields['当前精确技能资格']={20271:None}; fields['CDM观察']=[]
    fields['目标存在']=1; fields['目标敌对']=1; fields['战斗']=1
    fields['环境观察原始页']={0:2,10:0}
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN')
    decision=run.choose(fields,[action],10.2)
    # 2026-12-10 策略：冷却 UNKNOWN 不再是默认阻断项。
    assert decision is not None and decision.spell_id==20271

def test_priority_dispatch_preflight_keeps_explicit_ready_gate_separate_from_apl():
    config,fields,_=data(); fields['职业']=2
    row={'spellID':20271,'enabled':True,'requireReady':True}
    action={'kind':'spell','id':20271,'key':6,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':None,'loss_control_clear':True}}
    fields['动作目录']=[action]; fields['当前精确技能资格']={20271:None}; fields['CDM观察']=[]
    fields['目标存在']=1; fields['目标敌对']=1; fields['战斗']=1
    fields['环境观察原始页']={0:2,10:0}
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN')
    # 旧 requireReady 字段不控制门禁；冷却 UNKNOWN 按 2026-12-10 策略放行。
    assert run.choose(fields,[action],10.2) is not None
    assert run.diagnostic['stage']=='技能资格复核'
    assert run.diagnostic['category']=='未知资格按约束放行'
    assert '冷却状态' in run.diagnostic['detail']

def test_priority_dispatch_uses_valid_native_visual_cdm_without_changing_its_provenance():
    _,fields,_=data(); fields['职业']=2
    fields['当前精确技能资格']={20271:True}
    fields['配置观察']=[{'index':1,'revision':1,'kind':'cdm','flags':2,'cooldownID':400647,
        'spellID':None,'enabled':True,'value':False,'quality':'OBSERVATION_ONLY','reason':8,'observed_at':10.0}]
    fields['配置观察质量']='VALID'; fields['配置观察诊断']={'total':1,'revision':1}
    fields['目标存在']=1; fields['目标敌对']=1; fields['战斗']=1
    fields['环境观察原始页']={0:2,10:0}
    action={'kind':'spell','id':20271,'key':6,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}
    fields['动作目录']=[action]
    row={'spellID':20271,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{
        'kind':'cdmBuff','value':False,'cooldownID':400647,'cdmCategory':2}}}}}
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN:base')
    decision=run.choose(fields,[action],10.2)
    assert decision is not None and decision.spell_id==20271
    assert run.diagnostic is not None and run.diagnostic['category']=='未知资格按约束放行'
    from strategy_preview import public_state
    state=public_state(fields,10.2,mode='priority')
    assert state['cdm_identity_quality'][(2,400647)]=='NATIVE_VISUAL'


def test_priority_dispatch_skip_strategy_uses_native_visual_and_falls_through():
    _,fields,_=data(); fields['职业']=2
    fields['当前精确技能资格']={20271:True,20925:True}
    fields['目标存在']=1; fields['目标敌对']=1; fields['战斗']=1
    fields['环境观察原始页']={0:2,10:0}
    fields['配置观察']=[{'index':1,'revision':1,'kind':'cdm','flags':2,'cooldownID':400647,
        'spellID':None,'enabled':True,'value':False,'quality':'OBSERVATION_ONLY','reason':8,'observed_at':10.0}]
    fields['配置观察质量']='VALID'; fields['配置观察诊断']={'total':1,'revision':1}
    first={'spellID':20271,'enabled':True,'strategies':{1:{'mode':'skip','conditions':{1:{
        'kind':'cdmBuff','value':False,'cooldownID':400647,'cdmCategory':2}}}}}
    second={'spellID':20925,'enabled':True}
    actions=[
        {'kind':'spell','id':20271,'key':6,'learned':True,
         'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}},
        {'kind':'spell','id':20925,'key':7,'learned':True,
         'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}},
    ]
    fields['动作目录']=actions
    run=SingleAttempt(); assert run.arm_priority({1:first,2:second},'PALADIN:base')
    decision=run.choose(fields,actions,10.2)
    assert decision is not None and decision.spell_id==20925
    assert run.diagnostic is not None and run.diagnostic['category']=='未知资格按约束放行'


def test_priority_dispatch_uses_valid_native_visual_aura_and_blocks_invalid_signal():
    _,fields,_=data(); fields['职业']=2
    fields['当前精确技能资格']={20271:True}
    fields['目标存在']=1; fields['目标敌对']=1; fields['战斗']=1
    fields['环境观察原始页']={0:2,10:0}
    fields['配置观察']=[]; fields['配置观察诊断']={'total':0,'revision':1}
    fields['光环观察']=[{'index':1,'enabled':True,'spellID':1459,'condition':'presence',
        'unit':'player','filter':'HELPFUL','reason_code':9,'value':False,
        'source':'NATIVE_VISUAL','quality':'OBSERVATION_ONLY','observed_at':10.0}]
    action={'kind':'spell','id':20271,'key':6,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}
    fields['动作目录']=[action]
    row={'spellID':20271,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{
        'kind':'auraPresence','value':False,'spellID':1459}}}}}
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN:base')
    decision=run.choose(fields,[action],10.2)
    assert decision is not None and decision.spell_id==20271

    fields['光环观察'][0].update(value=None,quality='UNKNOWN')
    blocked=SingleAttempt(); assert blocked.arm_priority({1:row},'PALADIN:base')
    assert blocked.choose(fields,[action],10.2) is None


def test_priority_attempt_uses_the_shared_edge_trigger_history():
    from trigger_policy import TriggerPolicyState
    _,fields,actions=data()
    row={'spellID':10157,'enabled':True,'behavior':{'trigger':'edge'},
         'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}
    policy=TriggerPolicyState()
    assert policy.succeeded(('priority',1),'edge')
    fields['动作目录']=actions
    run=SingleAttempt(); assert run.arm_priority({1:row},'MAGE:base')
    assert run.choose(fields,actions,10.2,trigger_policy=policy) is None
    assert '已由精确成功回执消耗' in run.diagnostic['rows'][0]['reason']

def test_priority_dispatch_consumes_manual_success_for_internal_cooldown():
    from cast_history import CastHistory
    from priority_preview import preview_priority
    _,fields,_=data(); fields['职业']=2
    fields['当前精确技能资格']={20271:True}
    row={'spellID':20271,'enabled':True,
         'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}
    action={'kind':'spell','id':20271,'key':6,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}
    fields['动作目录']=[action]; fields['CDM观察']=[]
    history=CastHistory()
    history.observe(fields,10.0)
    fields['施法事件观察']={'身份版本':2,'序号':8,
        '事件':[{'序号':8,'类型':8,'技能ID':20271,'施法身份':88}]}
    history.observe(fields,10.5)
    # 公开成功事件可以来自玩家手动施放；人工 CD 作为策略条件保存。
    row['strategies'][2]={'mode':'use','conditions':{1:{'kind':'internalCooldown','threshold':5}}}
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN')
    blocked_state=history.state_for_rows({1:row},10.5)
    blocked_preview=preview_priority({1:row},fields,10.5,runtime_state=blocked_state)
    assert blocked_preview['rows'][0]['result'] is False
    assert '内置 CD 未就绪' in blocked_preview['rows'][0]['reason']
    assert run.choose(fields,[action],10.5,runtime_state=blocked_state) is None
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN')
    ready_state=history.state_for_rows({1:row},15.5)
    fields['采集帧身份']['observed_at']=15.5; fields['观察帧时间']=15.5
    assert preview_priority({1:row},fields,15.5,runtime_state=ready_state)['candidate'] is not None
    assert run.choose(fields,[action],15.5,runtime_state=ready_state) is not None

def test_priority_single_attempt_reuses_protected_attempt_and_locks_unknown_receipt():
    from types import SimpleNamespace
    config,fields,_=data(); fields['职业']=2; fields['采集帧身份']['bounds']=(0,0,100,100)
    fields['当前精确技能资格']={20271:True}
    action={'kind':'spell','id':20271,'key':6,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}
    fields['动作目录']=[action]; fields['CDM观察']=[]
    row={'spellID':20271,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN')
    class Dispatcher:
        def __init__(self): self.calls=0
        def dispatch(self,plan): self.calls+=1; return SimpleNamespace(sent=True,reason='fake_sent')
    class Protection:
        def __init__(self): self.dispatcher=Dispatcher(); self.permit=SimpleNamespace(foreground=SimpleNamespace(hwnd=7))
        def preflight(self,binding): return self.permit,'fake_preflight'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'fake_recheck'
    protection=Protection()
    result,reason=attempt_once(run,fields,[action],10.2,protection,lambda:('OBSERVING','',fields),lambda:10.2,lambda _:True)
    assert result is True and protection.dispatcher.calls==1 and run.phase=='LOCKED' and run.external_call_started
    assert '未关联' in reason


def test_ordinary_priority_dispatch_requires_full_input_preflight_and_recheck():
    from types import SimpleNamespace
    config,fields,actions=data(); fields['采集帧身份']['bounds']=(0,0,100,100); fields['动作目录']=actions
    # 此用例只验证输入保护；策略条件由其他用例覆盖，避免依赖原生视觉观察。
    config['rows'][1].pop('strategies',None)
    run=SingleAttempt(); assert run.arm_priority(config['rows'],'MAGE')
    class Dispatcher:
        def __init__(self): self.calls=0
        def dispatch(self,plan): self.calls+=1; return SimpleNamespace(sent=True,reason='fake_sent')
    class Protection:
        def __init__(self,allow_preflight):
            self.dispatcher=Dispatcher(); self.allow_preflight=allow_preflight; self.rechecks=0
            self.permit=SimpleNamespace(foreground=SimpleNamespace(hwnd=7))
        def preflight(self,binding):
            return (self.permit,'ok') if self.allow_preflight else (None,'人工按键占用')
        def destination_preflight(self,bounds): return object(),'destination_ok'
        def destination_recheck(self,permit,bounds): return True,'destination_ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): self.rechecks+=1; return False,'人工按键状态已变化'
    blocked=Protection(False)
    result,reason=attempt_once(run,fields,actions,10.2,blocked,
        lambda:('OBSERVING','ok',fields),lambda:10.2,lambda _:True)
    assert result is None and '人工按键占用' in reason
    assert blocked.dispatcher.calls==0 and blocked.rechecks==0 and run.phase=='ARMED'

    run=SingleAttempt(); assert run.arm_priority(config['rows'],'MAGE')
    changed=Protection(True)
    result,reason=attempt_once(run,fields,actions,10.2,changed,
        lambda:('OBSERVING','ok',fields),lambda:10.2,lambda _:True)
    assert result is None and '人工按键状态已变化' in reason
    assert changed.dispatcher.calls==0 and changed.rechecks==1


def test_single_attempt_can_rearm_only_before_input_call():
    run=SingleAttempt(); run.phase='LOCKED'; run.attempted=True
    run.attempted_spell_id=10157; run.attempted_row_index=1
    assert run.rearm_if_input_not_called() and run.phase=='ARMED' and not run.attempted
    run.phase='LOCKED'; run.attempted=True; run.external_call_started=True
    assert not run.rearm_if_input_not_called() and run.phase=='LOCKED' and run.attempted

def test_live_dispatch_policy_does_not_guess_conflicting_action_qualification():
    config,fields,actions=data()
    actions[0]['public_state']={'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}
    actions.append({'kind':'spell','id':10157,'key':7,'learned':True,
                    'public_state':{'usable':True,'power_ok':True,'in_range':None,'cooldown_ready':True}})
    config['rows'][1]['strategies'][1]['conditions'][2]={'kind':'range','value':True,'spellID':10157}
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is not None
    assert run.diagnostic is not None and run.diagnostic['category']=='目标方式提示'

def test_native_visual_is_not_an_input_condition():
    config,fields,actions=data()
    fields['配置观察'][0].update(quality='NATIVE_VISUAL',value=True)
    config['rows'][1]['strategies'][1]['conditions'][1]['value']=True
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None
    assert '未知' in run.reason

def test_game_dispatch_controls_are_required_and_fail_closed():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    fields.pop('游戏派发控制')
    assert run.choose(fields,actions,10.2) is None and '未知' in run.reason
    for patch,reason in (({'quality':'UNKNOWN'},'未知'),({'permission':False},'许可'),
                         ({'signal':False},'信号'),({'mode':'stop'},'停止模式'),({'mode':'semi'},'半自动')):
        config,fields,actions=data(); fields['游戏派发控制'].update(patch)
        run=SingleAttempt(); assert run.arm(config,'MAGE')
        assert run.choose(fields,actions,10.2) is None and reason in run.reason
    # 战斗中 intent／gate 仍严格阻断。
    for patch,reason in (({'intent':False},'意图'),({'gate':0},'门禁已关闭'),({'gate':2},'等待进入战斗')):
        config,fields,actions=data(); fields['战斗']=1; fields['游戏派发控制'].update(patch)
        run=SingleAttempt(); assert run.arm(config,'MAGE')
        assert run.choose(fields,actions,10.2) is None and reason in run.reason

def test_auto_mode_requires_combat_for_priority_but_maintenance_allows_out_of_combat():
    # 增益维护脱战时补增益／使用物品：不依赖游戏端自动模式的运行意图与门禁状态。
    for patch in ({'mode':'auto','intent':False,'gate':2},
                  {'mode':'auto','intent':False,'gate':0},
                  {'mode':'auto','intent':True,'gate':1},
                  {'mode':'manual','intent':True,'gate':1}):
        config,fields,actions=data(); fields['游戏派发控制'].update(patch)
        run=SingleAttempt(); assert run.arm(config,'MAGE')
        assert run.choose(fields,actions,10.2) is not None, (patch,run.reason)
    config,fields,actions=data(); fields['战斗']=1; fields['游戏派发控制'].update(mode='auto',intent=False,gate=1)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None and '意图' in run.reason
    fields['游戏派发控制'].update(intent=True)
    assert run.choose(fields,actions,10.2) is not None
    # 2027-01-01 调整：战斗未知不推断为脱战；帧级校验对战斗∉{0,1} 即未知阻断，
    # 脱战旁路（免意图／免门禁）不会在未知战斗下生效。
    config,fields,actions=data(); fields['战斗']=None
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None and '未知' in run.reason
    # 普通 APL 自动模式脱战仍阻断，除非处于 HUD 15 秒拉怪窗口。
    _,fields,actions=data(); fields['动作目录']=actions
    fields['当前精确技能资格'][10157]=True
    fields['游戏派发控制'].update(mode='auto',intent=True,gate=1)
    rows={1:{'spellID':10157,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}}
    run=SingleAttempt(); assert run.arm_priority(rows,'MAGE')
    assert run.choose(fields,actions,10.2) is None and '公开战斗状态' in run.reason
    assert run.choose(fields,actions,10.2,outside_combat_allowed=lambda:True) is not None

def test_maintenance_accepts_all_classes_and_rejects_unknown_class():
    config,fields,actions=data(); fields['职业']=4
    run=SingleAttempt(); assert run.arm(config,'ROGUE') and run.class_token=='ROGUE'
    decision=run.choose(fields,actions,10.2)
    assert decision is not None and decision.spell_id==10157
    run=SingleAttempt(); assert not run.arm(config,'UNKNOWN') and '职业身份未知' in run.reason
    run=SingleAttempt(); assert not run.arm(config,'')
    config,fields,actions=data(); fields['职业']=8
    run=SingleAttempt(); assert run.arm(config,'ROGUE')
    assert run.choose(fields,actions,10.2) is None and '未知' in run.reason

def test_maintenance_item_row_uses_item_identity_and_qualification():
    config={'enabled':True,'rows':{1:{'kind':'item','spellID':50001,'enabled':True,'name':'治疗药水',
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}}}
    _,fields,actions=data()
    fields['游戏派发控制'].update(mode='auto',intent=False,gate=2)
    item={'kind':'item','id':50001,'key':7,'name':'治疗药水',
          'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}
    actions.append(item)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    decision=run.choose(fields,actions,10.2)
    assert decision is not None and decision.spell_id==50001 and decision.action_kind=='item'
    assert run.seal(decision) and run.attempted_action_kind=='item'
    item['public_state']['cooldown_ready']=False
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None and '冷却' in run.reason
    item['public_state'].update(cooldown_ready=True,usable=False)
    assert run.choose(fields,actions,10.2) is None and '未通过' in run.reason
    actions.pop()
    assert run.choose(fields,actions,10.2) is None and '物品' in run.reason

def test_maintenance_macro_row_binds_macro_action_and_rejects_unknown_kind():
    config,fields,actions=data()
    config['rows'][1]={'spellID':10157,'kind':'macro','enabled':True,'name':'奥术智慧',
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','value':False,'spellID':10157}}}}}
    actions=[{'kind':'macro','id':10157,'key':7,'learned':True,
              'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    decision=run.choose(fields,actions,10.2)
    assert decision is not None and decision.action_kind=='macro' and decision.spell_id==10157
    config['rows'][1]['kind']='bogus'
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2) is None and '动作类型无效' in run.reason

def test_semi_auto_requires_physical_trigger_ticket_and_consumes_it_before_send():
    from types import SimpleNamespace
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    fields['游戏派发控制'].update(mode='semi',semi_key='E')
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Trigger:
        key='E'
        def __init__(self,allow_consume=True): self.consumed=[]; self.allow_consume=allow_consume
        def ticket(self,hwnd): assert hwnd==7; return 11,None
        def consume(self,ticket,hwnd): self.consumed.append((ticket,hwnd)); return self.allow_consume and ticket==11 and hwnd==7
    class Dispatcher:
        def __init__(self): self.calls=0
        def dispatch(self,plan): self.calls+=1; return SimpleNamespace(sent=True,reason='input_sent')
    class Protection:
        def __init__(self,trigger):
            self.dispatcher=Dispatcher(); self.monitor=SimpleNamespace(semi_auto_trigger=trigger)
            self.permit=SimpleNamespace(foreground=SimpleNamespace(hwnd=7))
        def preflight(self,binding): return self.permit,'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    missing=Protection(None)
    assert attempt_once(run,fields,actions,10.2,missing,lambda:('OBSERVING','',fields),lambda:10.2,lambda _:True)[0] is None
    assert missing.dispatcher.calls==0
    run=SingleAttempt(); assert run.arm(config,'MAGE'); trigger=Trigger(); protection=Protection(trigger)
    sent,reason=attempt_once(run,fields,actions,10.2,protection,lambda:('OBSERVING','',fields),lambda:10.2,lambda _:True)
    assert sent is True and protection.dispatcher.calls==1 and trigger.consumed==[(11,7)]
    assert '未关联' in reason
    run=SingleAttempt(); assert run.arm(config,'MAGE'); trigger=Trigger(False); protection=Protection(trigger)
    sent,reason=attempt_once(run,fields,actions,10.2,protection,lambda:('OBSERVING','',fields),lambda:10.2,lambda _:True)
    assert sent is False and protection.dispatcher.calls==0 and '授权过期' in reason
    assert run.phase=='LOCKED'

def test_unsupported_legacy_fields_do_not_get_ignored():
    config,fields,actions=data(); config['rows'][1]['unknownCondition']=True
    run=SingleAttempt(); assert run.arm(config,'MAGE'); assert run.choose(fields,actions,10.2) is None
    config,fields,actions=data(); config['rows'][1]['behavior']={'trigger':'edge'}
    run=SingleAttempt(); assert run.arm(config,'MAGE'); assert run.choose(fields,actions,10.2) is None

def test_dispatch_rechecks_and_seals_before_one_send():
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
    result,reason=attempt_once(run,fields,actions,10.2,p,lambda:('OBSERVING','',fields),lambda:10.2,lambda _:True)
    assert result is True and p.dispatcher.calls==1 and '未关联' in reason
    assert attempt_once(run,fields,actions,10.2,p,lambda:('VALID','',fields),lambda:10.2,lambda _:True)[0] is None
    assert p.dispatcher.calls==1

def test_dispatch_late_condition_change_never_sends():
    from types import SimpleNamespace
    import copy
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
    changed=copy.deepcopy(fields); changed['配置观察'][0]['value']=True
    result,_=attempt_once(run,fields,actions,10.2,Protection(),lambda:('VALID','',changed),lambda:10.2,lambda _:True)
    assert result is None and run.phase=='ARMED'

def test_control_revision_change_during_final_recheck_blocks_input():
    from types import SimpleNamespace
    import copy
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        def __init__(self): self.dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    changed=copy.deepcopy(fields); changed['游戏派发控制']['revision']=2
    frames=iter([('OBSERVING','',fields),('OBSERVING','',changed)])
    sent,reason=attempt_once(run,fields,actions,10.2,Protection(),lambda:next(frames),lambda:10.2,lambda _:True)
    assert sent is False and '运行控制设置已更改' in reason
    assert run.diagnostic['category']=='运行状态变化' and run.phase=='LOCKED'

def test_priority_event_baseline_change_during_final_recheck_blocks_input():
    from types import SimpleNamespace
    import copy
    config,fields,_=data(); fields['职业']=2; fields['采集帧身份']['bounds']=(0,0,100,100)
    fields['当前精确技能资格']={20271:True}
    action={'kind':'spell','id':20271,'key':6,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}
    fields['动作目录']=[action]; fields['CDM观察']=[]
    row={'spellID':20271,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}
    run=SingleAttempt(); assert run.arm_priority({1:row},'PALADIN')
    class Protection:
        def __init__(self): self.dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    changed=copy.deepcopy(fields); changed['施法事件观察']['序号']=8
    frames=iter([('OBSERVING','',fields),('OBSERVING','',changed)])
    sent,reason=attempt_once(run,fields,[action],10.2,Protection(),lambda:next(frames),lambda:10.2,lambda _:True)
    assert sent is False and '施法事件序号' in reason
    assert run.diagnostic['category']=='运行状态变化' and run.phase=='LOCKED'

def test_final_recheck_records_specific_state_changes_without_sending():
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
    changed['动作目录'][0]['learned']=None
    frames=iter([('VALID','',fields),('VALID','',changed)])
    sent,reason=attempt_once(run,fields,actions,10.2,Protection(),lambda:next(frames),lambda:10.2,lambda _:True)
    assert sent is False and '未发送' in reason and run.phase=='LOCKED'
    diag=run.diagnostic
    assert diag['stage']=='末次复核' and '技能学习状态' in diag['detail']
    assert diag['before']['known_ready'] is True and diag['after']['known_ready'] is None
    assert diag['before']['cdm'][0]['cooldownID']==199349 and diag['after']['cdm'][0]['age_ms']==200.0

def test_dispatch_protection_failure_or_uncertain_partial_send_locks():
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
    assert attempt_once(run,fields,actions,10.2,p,lambda:('VALID','',fields),lambda:10.2,lambda _:True)[0] is None
    assert p.dispatcher.calls==0 and run.phase=='ARMED'
    p.allowed=True
    assert attempt_once(run,fields,actions,10.2,p,lambda:('VALID','',fields),lambda:10.2,lambda _:True)[0] is False
    assert p.dispatcher.calls==1 and run.phase=='LOCKED'

def test_incomplete_configuration_and_revision_change_block_dispatch():
    config,fields,actions=data(); run=SingleAttempt(); assert run.arm(config,'MAGE')
    fields['配置观察诊断']['total']=2
    assert run.choose(fields,actions,10.2) is None and '完整' in run.reason
    fields['配置观察诊断']['total']=1; fields['配置观察'][0]['revision']=2
    assert run.choose(fields,actions,10.2) is None and '完整' in run.reason

def test_log_failure_after_seal_blocks_input():
    from types import SimpleNamespace
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
        def observe_frame(self,*args,**kwargs): return True
        def recheck(self,permit): return True,'ok'
    result,reason=attempt_once(run,fields,actions,10.2,Protection(),lambda:('VALID','',fields),lambda:10.2,lambda _:False)
    assert result is False and run.phase=='LOCKED' and '未发送' in reason

def test_input_blocked_when_conditions_change_during_audit():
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
    result,reason=attempt_once(run,fields,actions,10.2,Protection(),lambda:next(values),lambda:10.2,lambda _:True)
    assert result is False and run.phase=='LOCKED' and '未发送' in reason
    assert {k:run.diagnostic[k] for k in ('stage','category','detail')}=={'stage':'末次复核','category':'条件不满足','detail':'没有符合策略的增益'}
    assert run.diagnostic['before']['cdm'][0]['value'] is False and run.diagnostic['after']['cdm'][0]['value'] is True

def test_recheck_preserves_unknown_reason_without_sending():
    from types import SimpleNamespace
    import copy
    config,fields,actions=data(); fields['动作目录']=actions; fields['采集帧身份']['bounds']=(0,0,100,100)
    changed=copy.deepcopy(fields); changed['当前精确技能资格']={}
    changed['动作目录'][0]['learned']=None
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    class Protection:
        dispatcher=SimpleNamespace(dispatch=lambda _: (_ for _ in ()).throw(AssertionError('禁止发送')))
        def preflight(self,binding): return object(),'ok'
        def observe_frame(self,*args,**kwargs): return True
    result,_=attempt_once(run,fields,actions,10.2,Protection(),lambda:('VALID','',changed),lambda:10.2,lambda _:True)
    assert result is None and run.diagnostic['category']=='状态未知'
    assert '公开技能资格未知' in run.diagnostic['detail']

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
    actions.append({'kind':'spell','id':10161,'key':7,'learned':True,
                    'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}})
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    decision=run.choose(fields,actions,10.2)
    assert decision.spell_id==10161
    assert run.seal(decision) and run.attempted_spell_id==10161
    config['rows'][1]['enabled']=False
    run=SingleAttempt(); assert run.arm(config,'MAGE')
    assert run.choose(fields,actions,10.2).spell_id==10157

def test_list_group_context_policy_is_rechecked_before_input_candidate():
    config,fields,actions=data(); fields['动作目录']=actions
    context={'spellID':10157,'enabled':True,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'cdmBuff','spellID':10157,'value':False}}}}}
    run=SingleAttempt()
    assert run.arm_sequence({1:{'spellID':10157}},'MAGE',1,context_rows=[context])
    assert run.choose(fields,actions,10.2) is not None
    fields['配置观察'][0]['value']=True
    assert run.choose(fields,actions,10.2) is None
    assert run.phase=='STOPPED' and '技能组维持策略' in run.reason

def test_list_group_stops_prepared_attempt_when_target_or_event_epoch_changes():
    _,fields,actions=data(); fields['动作目录']=actions
    fields['目标代次']=7
    run=SingleAttempt(); assert run.arm_sequence({1:{'spellID':10157}},'MAGE',1,
        target_generation=7,event_sequence=7)
    assert run.choose(fields,actions,10.2) is not None
    changed=copy.deepcopy(fields); changed['目标代次']=8
    assert run.choose(changed,actions,10.2) is None
    assert run.phase=='STOPPED' and '目标代次变化' in run.reason

    run=SingleAttempt(); assert run.arm_sequence({1:{'spellID':10157}},'MAGE',1,
        target_generation=7,event_sequence=7)
    fields['施法事件观察']['序号']=6
    assert run.choose(fields,actions,10.2) is None
    assert run.phase=='STOPPED' and '代次倒退' in run.reason

def test_unknown_higher_priority_row_is_diagnosed_then_lower_candidate_is_selected():
    config,fields,actions=data()
    config['rows']={1:{'spellID':10161,'enabled':True,'strategies':{}},
                    2:{'spellID':10157,'enabled':True,'strategies':{}}}
    actions.append({'kind':'spell','id':10161,'key':7})
    fields['动作目录']=actions
    run=SingleAttempt(); assert run.arm_priority(config['rows'],'MAGE:base')
    decision=run.choose(fields,actions,10.2)
    assert decision is not None and decision.spell_id==10157


def test_unknown_passive_non_veto_in_final_priority_and_maintenance_checks():
    for passive in (None,False,True):
        for priority in (False,True):
            config,fields,actions=data()
            fields['动作目录']=actions
            fields['技能属性目录'][10157]['passive']=passive
            run=SingleAttempt()
            if priority: assert run.arm_priority(config['rows'],'MAGE')
            else: assert run.arm(config,'MAGE')
            chosen=run.choose(fields,actions,10.1)
            assert (chosen is not None) is (passive is not True)
            assert fields['技能属性目录'][10157]['passive'] is passive
    config,fields,actions=data(); fields['动作目录']=actions
    fields.pop('技能属性目录'); actions[0]['public_state']['cooldown_ready']=False
    run=SingleAttempt(); assert run.arm_priority(config['rows'],'MAGE')
    assert run.choose(fields,actions,10.1) is None
