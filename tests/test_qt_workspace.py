import json
import copy
import os
import sys
from pathlib import Path
import pytest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tactic_echo_console'),str(root/'tek_lab')]
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from bridge import encode
from qt_prototype.workspace import Workspace
from qt_prototype.workbench import Workbench
from qt_prototype.condition_dialog import ConditionDialog

@pytest.fixture(scope='module')
def app(): return QApplication.instance() or QApplication([])

def _set_known_active_skills(fields,actions):
    """为离线运行测试提供独立、精确身份的技能书与逐技能资格。"""
    catalog={}
    for action in actions:
        if not isinstance(action,dict) or type(action.get('id')) is not int: continue
        action.setdefault('public_state',{})['loss_control_clear']=True
        catalog[action['id']]={'source':'C_SpellBook','spellID':action['id'],'passive':False}
    fields['技能属性目录']=catalog
    return fields

def test_import_uses_independent_draft_and_preserves_unknown_fields(tmp_path):
    original=tmp_path/'tk.json'; target=tmp_path/'qt'/'workspace.json'
    data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'unknownField':{'x':7}}}}}}
    original.write_text(json.dumps({'version':1,'workspace_name':'原始','imported':encode(data)}),encoding='utf8')
    before=original.read_bytes(); w=Workspace(target); w.import_workspace(original)
    assert w.dirty and w.plans()[0][3][1]['unknownField']=={'x':7}
    w.save(); assert original.read_bytes()==before and not w.dirty
    assert Workspace(target).data==data

def test_save_validates_changed_sequences_but_preserves_existing_legacy(tmp_path):
    w=Workspace(tmp_path/'workspace.json')
    old={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'strategies':{1:{'legacy':True}}}}}}}
    w.data=__import__('copy').deepcopy(old); w.reference=__import__('copy').deepcopy(old)
    w.data['classProfiles']['MAGE:base']['single'][1]['enabled']=False
    w.save(); assert Workspace(w.path).data['classProfiles']['MAGE:base']['single'][1]['strategies']=={1:{'legacy':True}}
    w.data['classProfiles']['MAGE:base']['single'][3]={'spellID':1}
    with pytest.raises(ValueError,match='列表循环 / MAGE:base / single'): w.save()
    assert Workspace(w.path).data['classProfiles']['MAGE:base']['single'].get(3) is None

def test_qt_observation_does_not_create_input_or_overwrite_draft(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157}}}}}
    w.workspace.saved={}; old=w.workspace.data.copy(); w.refresh_plans(); w.poll()
    assert w.workspace.data==old and w.workspace.dirty and w.observer is None
    assert w.protection is None and w.maintenance_run.phase=='STOPPED'
    w.workspace.saved=w.workspace.data.copy(); w.close()

def test_lifecycle_notice_reports_read_only_boundaries_without_gate_side_effects(app,tmp_path):
    w=Workbench(tmp_path,observe=False)
    text=w.lifecycle_notice.text()
    assert '物理输入保护：未启动' in text
    assert 'takeover' in text
    # 2026-12-11 停止宏与读条改由第十版 AP 公开观察发现，不再显示未保留字段文案。
    assert '停止宏' in text and '精确读条' in text
    assert not w.priority_active
    w.priority_receipt.foreign_cast_observed=True
    w.update_lifecycle_notice()
    assert '其他技能事件：已观察到（仅诊断，非本次输入归因，不自动暂停运行意图）' in w.lifecycle_notice.text()
    assert not w.priority_active
    w.close()

def test_global_dispatch_toggle_starts_and_stops_the_selected_plan(app,tmp_path):
    import copy
    from maintenance_journal import PendingJournal
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    rows={1:{'spellID':10157,'enabled':True}}
    saved={'apl':{'custom':{'MAGE':{'single':rows}}},'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}}}
    w.workspace.data=copy.deepcopy(saved); w.workspace.saved=copy.deepcopy(saved); w.current_class='MAGE'
    w.selected=('优先级推荐','MAGE:base','single',rows)
    calls=[]
    def start_priority():
        calls.append('priority_start'); w.priority_active=True; w.dispatch_kind='priority'; w.sync_dispatch_toggle()
    def pause_priority(reason='手动暂停',**kwargs):
        calls.append(('pause',reason,kwargs.get('clear_group_consumed',False))); w.priority_active=False; w.sync_dispatch_toggle()
    w.arm_priority_once=start_priority; w.pause_priority=pause_priority; w.sync_dispatch_toggle()
    assert w.dispatch_toggle.isEnabled() and not w.dispatch_toggle.isChecked()
    assert w.dispatch_toggle.text()=='派发待命'
    w.dispatch_toggle.click()
    assert calls==['priority_start'] and w.dispatch_toggle.isChecked()
    assert w.dispatch_toggle.text()=='正在派发'
    w.dispatch_toggle.click()
    assert calls[-1]==('pause','手动暂停',False) and not w.dispatch_toggle.isChecked()
    w.dispatch_toggle.click()
    assert calls[-1]=='priority_start' and w.dispatch_toggle.isChecked()
    w.dispatch_toggle.click()
    assert calls[-1]==('pause','手动暂停',False) and not w.dispatch_toggle.isChecked()
    sequence_rows={1:{'spellID':10157,'enabled':True}}
    w.workspace.data['classProfiles']={'MAGE:base':{'single':sequence_rows}}
    w.workspace.data['selectedPlans']={'apl':'single','manual':'single'}
    w.workspace.data['enabledPlans']={'apl':{'single':True},'manual':{'single':True}}
    w.workspace.saved=copy.deepcopy(w.workspace.data)
    w.selected=('列表循环','MAGE:base','single',sequence_rows); w.sync_dispatch_toggle()
    assert w.dispatch_toggle.text()=='派发待命'
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_unresolved_attempt_never_blocks_runtime_readiness(app,tmp_path):
    """全部豁免口径：账本未决输入只独立留证，不再阻挡任何派发入口的就绪。

    用户明确要求“永远不要因为输入回执这种事情暂停派发”。未决记录仍然存在
    （exists() 为真、可查证），但就绪判定与按钮启用不再因它而锁死。
    """
    import copy
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    rows={1:{'spellID':10157,'enabled':True}}
    saved={'apl':{'custom':{'MAGE':{'single':rows}}},
           'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}}}
    w.workspace.data=copy.deepcopy(saved); w.workspace.saved=copy.deepcopy(saved); w.current_class='MAGE'
    w.selected=('优先级推荐','MAGE:base','single',rows)
    decision=SimpleNamespace(spell_id=10157,token=6,session=3,tick=12,observed_at=10.0,
        control_revision=4,row_index=1,source='priority',event_baseline=81)
    assert w.maintenance_journal.seal(decision,'old-request')
    assert w.maintenance_journal.mark_input_calling('old-request')
    assert w.maintenance_journal.exists()  # 留证仍在，可被查证
    w.sync_dispatch_toggle()
    ready,reason=w._dispatch_start_readiness()
    assert ready is True
    assert '待人工核查' not in reason and '回执待定' not in reason
    assert w.dispatch_toggle.isEnabled()
    assert '不可启动' not in w.dispatch_toggle.text()
    # 同一条未决记录也不阻挡列表循环入口。
    sequence_rows={1:{'spellID':10157,'enabled':True}}
    w.workspace.data['classProfiles']={'MAGE:base':{'single':sequence_rows}}
    w.workspace.data['selectedPlans']['manual']='single'
    w.workspace.data['enabledPlans']['manual']={'single':True}
    w.workspace.saved=copy.deepcopy(w.workspace.data)
    w.selected=('列表循环','MAGE:base','single',sequence_rows); w.sync_dispatch_toggle()
    assert w._dispatch_start_readiness()[0] is True
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_priority_single_attempt_observes_exact_cast_identity_but_keeps_lock(app,tmp_path):
    from types import SimpleNamespace
    from receipt_matcher import Attempt
    from maintenance_journal import PendingJournal
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=10157; w.priority_input_sent=True
    w.priority_receipt=__import__('receipt_matcher').ReceiptMatcher()
    assert w.priority_receipt.begin(Attempt('request-1',7,10,10157,100.0))
    w.priority_receipt_epoch=4; w.priority_request_id='request-1'; w.priority_audit=Audit()
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    w.maintenance_journal.path.write_text('{"locked":true}',encoding='utf8')
    guard=SimpleNamespace(epoch=lambda:4)
    w.protection=SimpleNamespace(guard=guard)
    start={'序号':11,'类型':3,'技能ID':10157,'施法身份':5}
    success={'序号':12,'类型':8,'技能ID':10157,'施法身份':5}
    fields={'采集帧身份':{'session':7},'施法事件观察':{'身份版本':2,'序号':11,'事件':[start]}}
    w.tick_priority(fields,[]); assert w.priority_receipt.state=='PENDING'
    fields['施法事件观察']={'身份版本':2,'序号':12,'事件':[start,success]}
    w.tick_priority(fields,[])
    assert w.priority_receipt.state=='SUCCEEDED'
    assert w.maintenance_journal.exists()
    assert any(event[0]=='priority_receipt_state' for event in w.priority_audit.events)
    w.protection=None; w.workspace.saved=w.workspace.data; w.close()

def test_priority_success_receipt_reassesses_on_formal_sample_interval(app,tmp_path):
    import copy
    import time
    from types import SimpleNamespace
    from receipt_matcher import Attempt, ReceiptMatcher
    class Audit:
        error=None; stopped=False
        def write(self,name,**data): return True
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def resolve(self,*args): return True
        def exists(self): return False
    w=Workbench(tmp_path,observe=False)
    w.current_class='MAGE'; w.cast_history.begin_runtime('MAGE')
    rows={1:{'spellID':10157}}
    saved={'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}},
           'apl':{'custom':{'MAGE':{'single':rows}}}}
    w.workspace.data=copy.deepcopy(saved); w.workspace.saved=copy.deepcopy(saved)
    w.priority_active=True; w.dispatch_kind='priority'; w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.selected=('优先级推荐','MAGE:base','single',rows)
    w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=10157; w.priority_run.attempted_row_index=1
    w.priority_input_sent=True; w.priority_request_id='request-1'; w.priority_receipt_epoch=4
    w.priority_receipt=ReceiptMatcher(); assert w.priority_receipt.begin(Attempt('request-1',7,10,10157,100.0))
    w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.protection=SimpleNamespace(guard=SimpleNamespace(epoch=lambda:4),started=True)
    start={'序号':11,'类型':3,'技能ID':10157,'施法身份':5}
    success={'序号':12,'类型':8,'技能ID':10157,'施法身份':5}
    fields={'采集帧身份':{'session':7},'施法事件观察':{'身份版本':2,'序号':11,'事件':[start]}}
    w.tick_priority(fields,[])
    fields['施法事件观察']={'身份版本':2,'序号':12,'事件':[start,success]}
    w.tick_priority(fields,[])
    assert w.priority_retry_at is not None
    assert 0 < w.priority_retry_at-time.monotonic() <= 0.05
    assert '上次尝试成功' in w.priority_status.text() and '下一次工作台轮询' in w.priority_status.text()
    w.protection=None; w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_priority_ambiguous_receipt_logs_public_event_identity_without_resending(app,tmp_path):
    from types import SimpleNamespace
    from maintenance_dispatch import SingleAttempt
    from receipt_matcher import Attempt, ReceiptMatcher
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def exists(self): return True
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.dispatch_kind='priority'; w.priority_active=True; w.priority_input_sent=True
    w.priority_run=SingleAttempt(); w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=10157; w.priority_run.attempted_row_index=1
    w.priority_run.external_call_started=True
    w.priority_request_id='request-1'; w.priority_receipt_epoch=4
    w.priority_receipt=ReceiptMatcher(); assert w.priority_receipt.begin(Attempt('request-1',7,10,10157,100.0))
    w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.protection=SimpleNamespace(guard=SimpleNamespace(epoch=lambda:4))
    terminal={'序号':11,'类型':8,'技能ID':10157,'施法身份':9}
    fields={'采集帧身份':{'session':7},'施法事件观察':{'身份版本':2,'序号':11,'事件':[terminal]}}
    w.tick_priority(fields,[])
    assert w.priority_receipt.state=='AMBIGUOUS'
    assert not w.priority_active
    assert w.priority_run.phase=='LOCKED' and w.priority_run.external_call_started
    assert w.maintenance_journal.exists()
    state=next(data for name,data in w.priority_audit.events if name=='priority_receipt_state')
    assert state['receipt_failure_code']=='TERMINAL_WITHOUT_MATCHED_START'
    assert state['receipt_observed_events']==[{'sequence':11,'kind':8,'spellID':10157,'castToken':9}]
    assert any(name=='priority_attempt_unconfirmed' for name,_ in w.priority_audit.events)
    count=len(w.priority_audit.events); w.tick_priority(fields,[])
    assert len(w.priority_audit.events)==count
    w.protection=None; w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_priority_ambiguous_result_never_retries_even_when_ap_is_idle(app,tmp_path):
    import time
    from types import SimpleNamespace
    from maintenance_dispatch import SingleAttempt
    from receipt_matcher import Attempt, ReceiptMatcher
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def exists(self): return True
        def state(self): return 'INPUT_CALLING'
    rows={1:{'spellID':10157,'enabled':True}}
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.dispatch_kind='priority'; w.priority_active=True; w.priority_input_sent=True
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.selected=('优先级推荐','MAGE:base','single',rows)
    w.priority_run=SingleAttempt(); w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=10157; w.priority_run.attempted_row_index=1
    w.priority_run.external_call_started=True; w.priority_row_index=1
    w.priority_request_id='request-1'
    w.priority_receipt=ReceiptMatcher()
    assert w.priority_receipt.begin(Attempt('request-1',7,10,10157,time.monotonic()-1.0))
    w.priority_receipt._ambiguous('MANUAL_INPUT_CHANGED','人工输入期间回执变为未知')
    w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.protection=SimpleNamespace(preflight=lambda binding:(object(),'保护检查通过'))
    stamp=time.monotonic()
    fields={'采集帧身份':{'session':7,'tick':20,'observed_at':stamp},'施法':0,
            '动作目录':[{'kind':'spell','id':10157,'key':6}]}
    assert w._no_start_retry_block(fields,None)=='施法回执状态不允许安全重评'
    assert not w.retry_after_no_start_timeout(fields,None)
    w.wait_or_retry_unconfirmed_dispatch(event_sequence=11,fields=fields)
    assert not w.priority_active and w.priority_run.phase=='LOCKED'
    assert w.priority_input_sent is False
    assert any(name=='priority_attempt_unconfirmed' for name,_ in w.priority_audit.events)
    assert not any('retry' in name for name,_ in w.priority_audit.events)
    assert '不重发' in w.priority_status.text()
    w.priority_active=False; w.protection=None
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


@pytest.mark.parametrize('with_group',[False,True])
def test_priority_and_group_receipt_journal_failure_both_stop_before_progress(app,tmp_path,with_group):
    from types import SimpleNamespace
    from maintenance_dispatch import SingleAttempt
    from receipt_matcher import Attempt, ReceiptMatcher

    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True

    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.resolve_calls=0
        def exists(self): return True
        def state(self): return 'INPUT_UNKNOWN'
        def resolve(self,*args): self.resolve_calls+=1; return False

    class Group:
        def __init__(self): self.success_calls=0; self.pause_calls=0
        def succeeded(self,*args): self.success_calls+=1; return True
        def pause(self,*args): self.pause_calls+=1

    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.dispatch_kind='priority'; w.priority_active=False
    w.priority_config=('MAGE','single',{1:{'spellID':10157,'enabled':True}},'MAGE:base')
    w.selected=('优先级推荐','MAGE:base','single',w.priority_config[2])
    w.priority_run=SingleAttempt(); w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=10157; w.priority_run.attempted_row_index=1
    w.priority_run.external_call_started=True
    w.priority_input_sent=True; w.priority_request_id='request-1'; w.priority_row_index=1
    w.priority_receipt=ReceiptMatcher(); assert w.priority_receipt.begin(Attempt('request-1',7,10,10157,100.0))
    w.priority_receipt_epoch=4; w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.priority_combat_session=7; w.priority_target_generation=1
    group=Group() if with_group else None
    w.priority_group_run=group; w.priority_group_index=1 if with_group else None
    w.priority_group_step_index=1 if with_group else None
    w.protection=SimpleNamespace(guard=SimpleNamespace(epoch=lambda:4))

    start={'序号':11,'类型':3,'技能ID':10157,'施法身份':5}
    success={'序号':12,'类型':8,'技能ID':10157,'施法身份':5}
    stamp=__import__('time').monotonic()
    fields={'采集帧身份':{'session':7,'observed_at':stamp},'战斗':0,'目标代次':1,
            '施法事件观察':{'身份版本':2,'序号':12,'事件':[start,success]}}
    w.tick_priority(fields,[])

    assert w.priority_receipt.state=='SUCCEEDED'
    assert w.maintenance_journal.resolve_calls==1
    assert w.priority_run.phase=='LOCKED' and not w.priority_active and not w.priority_input_sent
    assert not any(name=='priority_trigger_consumed' for name,_ in w.priority_audit.events)
    if group is not None:
        assert group.success_calls==0 and group.pause_calls==1
    w.protection=None; w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_receipt_state_log_failure_keeps_apl_and_group_locked(app,tmp_path):
    from types import SimpleNamespace
    from maintenance_dispatch import SingleAttempt
    from receipt_matcher import Attempt, ReceiptMatcher

    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data):
            self.events.append((name,data))
            return name!='priority_receipt_state'

    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.resolve_calls=0
        def exists(self): return True
        def state(self): return 'INPUT_UNKNOWN'
        def resolve(self,*args): self.resolve_calls+=1; return True

    class Group:
        success_calls=0
        def succeeded(self,*args): self.success_calls+=1; return True
        def pause(self,*args): pass

    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.dispatch_kind='priority'; w.priority_run=SingleAttempt()
    w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.external_call_started=True; w.priority_run.attempted_spell_id=10157
    w.priority_input_sent=True; w.priority_request_id='request-1'; w.priority_row_index=1
    w.priority_receipt=ReceiptMatcher(); assert w.priority_receipt.begin(Attempt('request-1',7,10,10157,100.0))
    w.priority_receipt_epoch=4; w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.priority_combat_session=7; w.priority_target_generation=1; w.priority_group_run=Group()
    w.priority_group_index=1; w.priority_group_step_index=1
    w.protection=SimpleNamespace(guard=SimpleNamespace(epoch=lambda:4))
    start={'序号':11,'类型':3,'技能ID':10157,'施法身份':5}
    success={'序号':12,'类型':8,'技能ID':10157,'施法身份':5}
    stamp=__import__('time').monotonic()
    fields={'采集帧身份':{'session':7,'observed_at':stamp},'战斗':0,'目标代次':1,
            '施法事件观察':{'身份版本':2,'序号':12,'事件':[start,success]}}
    w.tick_priority(fields,[])
    assert w.priority_receipt.state=='SUCCEEDED'
    assert w.maintenance_journal.resolve_calls==0
    assert w.priority_group_run.success_calls==0 and not w.priority_active
    w.protection=None; w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_priority_no_start_retry_requires_all_public_identity_checks(app,tmp_path):
    import time
    from types import SimpleNamespace
    from maintenance_dispatch import SingleAttempt
    from receipt_matcher import Attempt,ReceiptMatcher
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.resolutions=[]
        def exists(self): return True
        def state(self): return 'INPUT_CALLING'
        def resolve(self,*args): self.resolutions.append(args); return True
    rows={1:{'spellID':10157,'enabled':True}}
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.dispatch_kind='priority'; w.priority_active=True; w.priority_input_sent=True
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.workspace.saved={'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}},
        'apl':{'custom':{'MAGE':{'single':rows}}}}
    w.selected=('优先级推荐','MAGE:base','single',rows)
    w.priority_run=SingleAttempt(); w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=10157; w.priority_run.attempted_row_index=1
    w.priority_run.external_call_started=True; w.priority_row_index=1
    w.priority_request_id='request-1'; w.priority_receipt_epoch=4
    w.priority_receipt=ReceiptMatcher()
    assert w.priority_receipt.begin(Attempt('request-1',7,10,10157,time.monotonic()-1.0))
    w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.protection=SimpleNamespace(guard=SimpleNamespace(epoch=lambda:4),
        preflight=lambda binding:(object(),'保护检查通过'))
    stamp=time.monotonic()
    fields={'采集帧身份':{'session':7,'tick':20,'observed_at':stamp},'施法':0,
        '施法事件观察':{'身份版本':2,'序号':10,'事件':[]},
        '动作目录':[{'kind':'spell','id':10157,'key':6}]}
    assert w._no_start_retry_block(fields,10) is None
    stale_fields=dict(fields); stale_fields['采集帧身份']=dict(fields['采集帧身份'])
    stale_fields['采集帧身份'].pop('observed_at')
    assert w._no_start_retry_block(stale_fields,10)=='WAIT：当前 AP 帧过期，等待新鲜状态'
    assert w.retry_after_no_start_timeout(fields,10)
    assert w.priority_active and not w.priority_input_sent and w.priority_run.phase=='ARMED'
    assert w.maintenance_journal.resolutions[0][1]=='NO_START_TIMEOUT'
    assert any(name=='priority_attempt_no_start_timeout' for name,_ in w.priority_audit.events)
    w.priority_active=False; w.protection=None
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_priority_running_config_is_independent_of_browsed_draft(app,tmp_path):
    rows={1:{'spellID':10157,'enabled':True}}
    w=Workbench(tmp_path,observe=False)
    w.dispatch_kind='priority'; w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.workspace.saved={'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}},
        'apl':{'custom':{'MAGE':{'single':rows,'third':{2:{'spellID':20163}}}}}}
    w.workspace.data['draftMarker']=True
    assert w.workspace.dirty
    w.selected=('优先级推荐','MAGE:base','third',{2:{'spellID':20163}})
    assert w.saved_run_configuration_matches('priority')
    w.workspace.saved['selectedPlans']['apl']='third'
    assert not w.saved_run_configuration_matches('priority')
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_live_identity_refresh_does_not_discard_strategy_draft(app,tmp_path):
    import copy
    from qt_prototype.workspace import empty_workspace
    w=Workbench(tmp_path,observe=False)
    draft=empty_workspace()
    draft['apl']['custom']['MAGE']={'single':{1:{'spellID':10157,'enabled':True,
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':True}}}}}},
        'multi':{},'third':{}}
    w.workspace.data=copy.deepcopy(draft); w.workspace.saved=copy.deepcopy(draft)
    w.browse='自动'; w.current_class='MAGE'; w.historical_class='MAGE'
    w.refresh_plans(preserve=False)
    w.workspace.data['apl']['custom']['MAGE']['single'][1]['strategies'][1]['conditions'][1]['value']=False
    expected=copy.deepcopy(w.workspace.data)
    assert w.workspace.dirty
    w.current_class=None; w.historical_class=None
    w.refresh_plans(preserve=False)
    assert w.workspace.data==expected and w.workspace.dirty
    w.current_class='MAGE'; w.historical_class='MAGE'
    w.refresh_plans(preserve=False)
    assert w.workspace.data==expected and w.workspace.dirty
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_priority_failed_terminal_without_start_retries_same_top_candidate(app,tmp_path,monkeypatch):
    import time
    from types import SimpleNamespace
    import qt_prototype.workbench as module
    from maintenance_dispatch import SingleAttempt
    from receipt_matcher import Attempt, ReceiptMatcher
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.resolutions=[]
        def resolve(self,request_id,status,receipt):
            self.resolutions.append((request_id,status,receipt)); return True
    rows={1:{'spellID':101,'enabled':True},2:{'spellID':102,'enabled':True}}
    w=Workbench(tmp_path,observe=False)
    w.current_class='PALADIN'
    saved={'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}},
        'apl':{'custom':{'PALADIN':{'single':rows}}}}
    w.workspace.data=__import__('copy').deepcopy(saved); w.workspace.saved=__import__('copy').deepcopy(saved)
    w.dispatch_kind='priority'; w.priority_active=True; w.priority_input_sent=True
    w.priority_config=('PALADIN','single',rows,'PALADIN:base'); w.selected=('优先级推荐','PALADIN:base','single',rows)
    w.priority_run=SingleAttempt(); w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=101; w.priority_run.attempted_row_index=1; w.priority_run.external_call_started=True
    w.priority_row_index=1; w.priority_request_id='request-1'; w.priority_receipt_epoch=4
    receipt=ReceiptMatcher(); w.priority_receipt=receipt
    assert w.priority_receipt.begin(Attempt('request-1',7,10,101,time.monotonic()))
    w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.protection=SimpleNamespace(guard=SimpleNamespace(epoch=lambda:4),started=True)
    failed={'序号':11,'类型':9,'技能ID':101,'施法身份':9}
    fields={'采集帧身份':{'session':7,'tick':12},'战斗':0,
            '施法事件观察':{'身份版本':2,'序号':11,'事件':[failed]}}
    w.tick_priority(fields,[])
    assert receipt.state=='FAILED'
    assert w.maintenance_journal.resolutions[0][0:2]==('request-1','FAILED')
    assert w.maintenance_journal.resolutions[0][2]['basis']=='PUBLIC_FAILED_TERMINAL_WITHOUT_START'
    assert w.priority_active and w.priority_run.phase=='ARMED'
    assert w.priority_retry_at is not None
    assert 0 < w.priority_retry_at-time.monotonic() <= 0.15
    assert not any(name=='priority_attempt_unconfirmed' for name,_ in w.priority_audit.events)
    stamp=time.monotonic()
    actions=[{'kind':'spell','id':101,'key':1,'learned':True,
              'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}},
             {'kind':'spell','id':102,'key':2,'learned':True,
              'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]
    fields.update({'观察帧时间':stamp,'移动':0,'环境观察原始页':{0:0,10:0},'动作目录':actions,
                   '采集帧身份':{'session':7,'tick':13,'observed_at':stamp,'bounds':(0,0,100,100)}})
    _set_known_active_skills(fields,actions)
    w.priority_retry_at=None
    attempted=[]
    def fake_attempt(run,fields,actions,*args,runtime_state=None,**kwargs):
        from priority_preview import preview_priority
        report=preview_priority(run.rows,fields,time.monotonic(),runtime_state=runtime_state)
        attempted.append(report['candidate']['index'] if report.get('candidate') else None)
        return None,'离线回退候选检查'
    monkeypatch.setattr(module,'attempt_once',fake_attempt)
    w.tick_priority(fields,actions)
    assert attempted==[1]
    w.priority_active=False; w.priority_run.stop(); w.protection=None
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_pending_input_lock_hidden_under_continue_on_problem(app,tmp_path):
    """全部自动继续：未知输入不再向用户弹“待人工核查/核查并解除旧锁定”横幅。"""
    from maintenance_journal import PendingJournal
    w=Workbench(tmp_path,observe=False)
    journal=PendingJournal(tmp_path/'pending.json')
    journal.path.write_text(json.dumps({'version':2,'history':[],'active':{
        'request_id':'old-request','status':'PENDING','stage':'INPUT_CALLING','spellID':10181}}),encoding='utf8')
    w.maintenance_journal=journal
    # 默认口径（自动继续）：横幅与人工解锁按钮都隐藏。
    w.sync_dispatch_toggle()
    assert w.pending_lock_banner.isHidden()
    assert w.pending_lock_action.isHidden()
    assert journal.exists()  # 账本事实仍在，仅不再打扰用户
    # 全部豁免：即使关闭 continue 口径，也不回退到“人工核查”界面——永不因回执介入。
    w.app_settings['continue_dispatch_on_problem']=False
    w.sync_dispatch_toggle()
    assert w.pending_lock_banner.isHidden()
    assert w.pending_lock_action.isHidden()
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_row_edit_undo_and_empty_plan_insertion(app,tmp_path):
    w=Workbench(tmp_path,observe=False)
    w.browse='全部'; w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'name':'奥术智慧','unknown':42}}}}}
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w.row_model.index(0,0))
    w.update_field('enabled',False)
    assert w.workspace.data['classProfiles']['MAGE:base']['single'][1]['unknown']==42
    assert w.workspace.data['classProfiles']['MAGE:base']['single'][1]['enabled'] is False
    w.undo(); assert 'enabled' not in w.workspace.data['classProfiles']['MAGE:base']['single'][1]
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_internal_cooldown_spin_value_survives_save_and_reload(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    data={'apl':{'custom':{'MAGE':{'single':{1:{'spellID':10157}}}}},
          'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}}}
    w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data); w.refresh_plans()
    plan_index=next(i for i,plan in enumerate(w.plans) if plan[0]=='优先级推荐' and plan[2]=='single')
    w.plan_tree.setCurrentIndex(w.plan_model.index(plan_index,0))
    w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    # 模拟点击 QDoubleSpinBox 上下箭头：value 已变化，但文本修改标记仍为 false。
    w.cd.setValue(45.0); w.cd.lineEdit().setModified(False)
    assert not w.cd.lineEdit().isModified()
    w.save()
    reloaded=Workspace(tmp_path/'workspace.json')
    row=reloaded.data['apl']['custom']['MAGE']['single'][1]
    assert row['strategies'][1]['conditions'][1]=={'kind':'internalCooldown','threshold':45.0}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()


def test_internal_cd_event_watchlist_covers_all_sources_of_only_the_live_class(app,tmp_path):
    w=Workbench(tmp_path,observe=False)
    def row(sid,threshold=None,group=None):
        result={'spellID':sid}
        if threshold is not None:
            result['strategies']={1:{'mode':'use','conditions':{1:{'kind':'internalCooldown','threshold':threshold}}}}
        if group is not None: result['group']=group
        return result
    w.workspace.saved={
        'classProfiles':{
            'MAGE:base':{'single':{1:row(10157,5)},'multi':{1:row(10220,group={'steps':{1:row(22783,3)}})}},
            'PALADIN:base':{'single':{1:row(20271,4)}},
        },
        'apl':{'custom':{'MAGE':{'third':{1:row(460939,8)},
                                  'multi':{1:row(10937)}}}},
        'maintenance':{'MAGE':{'rows':{1:row(14818,2)}},
                       'PALADIN':{'rows':{1:row(19850,2)}}},
    }
    invalid=row(460940,1); invalid['invalid']='非法旧配置'
    w.workspace.saved['classProfiles']['MAGE:base']['third']={1:invalid}
    assert w._configured_internal_cooldown_spell_ids('MAGE')=={10157,22783,460939,14818}
    assert w._configured_internal_cooldown_spell_ids('PALADIN')=={20271,19850}
    refreshed=copy.deepcopy(w.workspace.saved)
    refreshed['maintenance']['MAGE']['rows'][2]=row(400670,1)
    w.workspace.saved=refreshed
    assert w._configured_internal_cooldown_spell_ids('MAGE')=={10157,22783,460939,14818,400670}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_unavailable_skip_option_is_disabled_for_apl_priority_rows(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={
        'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'skipUnavailable':True}}}},
        'apl':{'custom':{'MAGE':{'single':{1:{'spellID':10212,'skipUnavailable':True}}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    apl_index=next(i for i,plan in enumerate(w.plans) if plan[0]=='优先级推荐')
    w.plan_tree.setCurrentIndex(w.plan_model.index(apl_index,0))
    w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    assert not w.skip.isEnabled() and w.skip.isChecked()
    assert 'APL 优先级' in w.skip.toolTip()
    list_index=next(i for i,plan in enumerate(w.plans) if plan[0]=='列表循环')
    w.plan_tree.setCurrentIndex(w.plan_model.index(list_index,0))
    w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    assert w.skip.isEnabled() and w.skip.isChecked()
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_strategy_save_preserves_unknown_existing_condition(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    condition={'kind':'legacy_unknown','extra':77}
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:condition}}}}}}}}
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w.row_model.index(0,0))
    strategies={1:{'mode':'use','conditions':{1:condition,2:{'kind':'moving','value':False}}}}
    w.save_strategies(strategies)
    assert w.workspace.data['classProfiles']['MAGE:base']['single'][1]['strategies'][1]['conditions'][1]==condition
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_condition_editor_does_not_invent_default_condition(app):
    dialog=ConditionDialog(None); assert dialog.kind.currentData() is None
    dialog.kind.setCurrentIndex(dialog.kind.findData('distance'))
    dialog.minimum.setText('20'); dialog.maximum.setText('30'); dialog.accept_checked()
    assert dialog.result_condition=={'kind':'distance','min':20,'max':30}

def test_inline_condition_edits_known_value_and_preserves_selection(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    c={'kind':'distance','min':20,'max':30}
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:c}}}}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w.row_model.index(0,0))
    w.strategy_tree.setCurrentIndex(w._condition_index_for_path((1,1)))
    editor=w.inline_area.widget(); editor.controls['max'].setText('35'); editor.apply()
    assert w.workspace.data['classProfiles']['MAGE:base']['single'][1]['strategies'][1]['conditions'][1]['max']==35
    assert w.rows.currentIndex().isValid() and w.strategy_tree.currentIndex().isValid()
    assert tuple(w.strategy_tree.currentIndex().data(Qt.ItemDataRole.UserRole))==(1,1)
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_condition_dialog_preserves_skill_identity_when_hidden(app):
    dialog=ConditionDialog(None,{'kind':'cdmBuff','value':False,'spellID':400588})
    dialog.accept_checked(); assert dialog.result_condition['spellID']==400588

def test_new_cdm_condition_takes_tooltip_spellid_and_autofills_internal_identity(app):
    dialog=ConditionDialog(None,cdm_entries=[{'spellID':25780,'category':2,'cooldownID':200289,'enabled':True,'name':'正义之怒'}])
    dialog.kind.setCurrentIndex(dialog.kind.findData('cdmBuff'))
    dialog.value.setCurrentIndex(dialog.value.findData(False))
    dialog.identity.setText('25780')
    dialog.accept_checked()
    assert dialog.result_condition=={'kind':'cdmBuff','value':False,'cdmSpellID':25780,
                                     'cdmCategory':2,'cooldownID':200289}

def test_new_cdm_condition_can_select_current_ap_entry(app):
    dialog=ConditionDialog(None,cdm_entries=[{'spellID':25780,'category':2,'cooldownID':200289,'enabled':True,'name':'正义之怒'}])
    dialog.kind.setCurrentIndex(dialog.kind.findData('cdmBuff'))
    dialog.value.setCurrentIndex(dialog.value.findData(False))
    dialog.select_cdm_entry(1)
    dialog.accept_checked()
    assert dialog.result_condition['cdmSpellID']==25780
    assert (dialog.result_condition['cdmCategory'],dialog.result_condition['cooldownID'])==(2,200289)

def test_cdm_condition_picker_does_not_assume_missing_enabled_state(app,monkeypatch):
    from qt_prototype.condition_dialog import normalize_cdm_entries, cdm_identity_candidates
    from PySide6.QtWidgets import QMessageBox
    entries=normalize_cdm_entries([{'spellID':25780,'category':2,'cooldownID':200289}])
    assert entries[0]['enabled'] is False
    assert cdm_identity_candidates(25780,entries,'cdmBuff')==[]
    duplicates=[{'spellID':25780,'category':2,'cooldownID':200289,'enabled':True,'index':index}
                for index in (1,2)]
    normalized=normalize_cdm_entries(duplicates)
    assert len(cdm_identity_candidates(25780,normalized,'cdmBuff'))==2
    warnings=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda *args,**kwargs:warnings.append(args))
    dialog=ConditionDialog(None,cdm_entries=duplicates)
    dialog.kind.setCurrentIndex(dialog.kind.findData('cdmBuff'))
    dialog.value.setCurrentIndex(dialog.value.findData(False))
    dialog.select_cdm_entry(1); dialog.accept_checked()
    assert dialog.result_condition is None and warnings
    from qt_prototype.inline_condition import InlineCondition
    saved=[]; editor=InlineCondition({'kind':'cdmBuff','value':False},saved.append,cdm_entries=duplicates)
    editor._select_cdm_entry(1)
    assert not saved and '重复的完全相同 CDM 身份' in editor.message.text()

def test_any_positive_aura_spellid_can_be_added_and_old_identity_is_preserved(app,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from qt_prototype.inline_condition import InlineCondition
    warnings=[]; monkeypatch.setattr(QMessageBox,'warning',lambda *args,**kwargs:warnings.append(args))
    dialog=ConditionDialog(None,mode='priority',class_token='MAGE')
    dialog.kind.setCurrentIndex(dialog.kind.findData('auraPresence'))
    dialog.value.setCurrentIndex(dialog.value.findData(False)); dialog.identity.setText('999999')
    dialog.accept_checked()
    assert dialog.result_condition=={'kind':'auraPresence','value':False,'spellID':999999}
    saved=[]; editor=InlineCondition({'kind':'auraPresence','value':False,'spellID':10157},saved.append,
                                    mode='priority',class_token='MAGE')
    editor.identity.setText('999999'); editor.apply()
    assert saved==[{'kind':'auraPresence','value':False,'spellID':999999}]
    legacy=ConditionDialog(None,{'kind':'auraPresence','value':False,'spellID':999999},
                           mode='priority',class_token='MAGE')
    legacy.accept_checked()
    assert legacy.result_condition=={'kind':'auraPresence','value':False,'spellID':999999}

def test_inline_cdm_condition_uses_tooltip_spellid_not_internal_ids(app):
    from qt_prototype.inline_condition import InlineCondition
    saved=[]
    editor=InlineCondition({'kind':'cdmBuff','value':False},saved.append,
        cdm_entries=[{'spellID':25780,'category':2,'cooldownID':200289,'enabled':True,'name':'正义之怒'}])
    editor.cdm_identity.setText('25780'); editor.apply()
    assert saved==[{'kind':'cdmBuff','value':False,'cdmSpellID':25780,'cdmCategory':2,'cooldownID':200289}]

def test_workbench_resolves_cdm_tooltip_spellid_from_current_ap_entries(app,tmp_path):
    w=Workbench(tmp_path,observe=False)
    w.latest_fields={'配置观察质量':'VALID','配置观察诊断':{'revision':2,'total':1},
        '配置观察':[{'index':1,'revision':2,'kind':'cdm','flags':2,'cooldownID':200289,'spellID':25780,'enabled':True}],
        'CDM观察':[]}
    w.spellbook_rows=[{'spellID':25780,'name':'正义之怒'}]
    assert w.cdm_condition_entries()==[{'category':2,'cooldownID':200289,'spellID':25780,
                                       'enabled':True,'index':1,'name':'正义之怒'}]
    w.latest_fields['配置观察诊断']['total']=2
    w.latest_fields['配置观察'].append({'index':2,'revision':2,'kind':'cdm','flags':2,
        'cooldownID':200289,'spellID':25780,'enabled':True})
    assert [entry['index'] for entry in w.cdm_condition_entries()]==[1,2]
    w.latest_fields=None; w.close()

def test_inline_condition_can_change_known_type_without_carrying_old_values(app):
    from qt_prototype.inline_condition import InlineCondition
    saved=[]; editor=InlineCondition({'kind':'cdmBuff','value':False,'spellID':400588},saved.append)
    editor.kind.setCurrentIndex(editor.kind.findData('targetType'))
    editor.apply(); assert not saved  # 类型改变后须先填写新条件参数
    editor.target.setCurrentIndex(editor.target.findData('friendly'))
    editor.apply()
    assert saved==[{'kind':'targetType','target':'friendly'}]

def test_workbench_strategy_preview_is_explicitly_read_only(app,tmp_path):
    import copy, time
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    w.latest_fields={'观察帧时间':time.monotonic(),'战斗':1}
    w.update_strategy_preview()
    assert '不满足' in w.strategy_preview.text() and '已验证的 NATIVE_VISUAL 可参与此模式求值' in w.strategy_preview.text()

def test_qt_maintenance_diagnostic_explains_format10_blockers(app,tmp_path):
    import copy, time
    w=Workbench(tmp_path,observe=False)
    w.workspace.data={'maintenance':{'MAGE':{'enabled':True,'rows':{1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','spellID':10157,'value':False}}}}}}}}}
    fields={'观察帧时间':time.monotonic(),'战斗':0,'移动':0,'环境观察原始页':{0:0},
            'CDM观察':[{'slot':1,'enabled':True,'category':2,'spellID':10157,'cooldownID':199349,'value':False,'source':'PUBLIC','quality':'PUBLIC'}],
            '动作目录':[{'kind':'spell','id':10157,'key':6,'learned':True,
                         'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True,'loss_control_clear':True}}]}
    _set_known_active_skills(fields,fields['动作目录'])
    w.update_maintenance_diagnostic('MAGE',fields)
    text=w.maintenance_diagnostic.toPlainText()
    assert 'TEFN' in text and '配置分页' in text
    assert '策略状态未知' in text or '策略' in text
    assert 'CDM 依赖未满足' in text
    assert 'UNKNOWN' in text
    assert '资格' not in text
    assert '输入保护帧' not in text
    w.latest_fields=None; w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_condition_picker_search_groups_cover_every_supported_condition():
    from qt_prototype.condition_dialog import KINDS, GROUPS
    from condition_capabilities import creatable_kinds
    # 下拉分组含职业专属条件，因此按潜行者核对全集；法师不可新建连击点。
    assert set(creatable_kinds('priority','ROGUE'))=={kind for kinds in GROUPS.values() for kind in kinds}
    assert 'comboPoints' not in creatable_kinds('priority','MAGE')
    # 2026-12-09 为 12 种；2026-12-25 新增 8 种档位／施法条件、4 种目标详情条件与已接入的连击点，共 25 种；
    # 2027-01-01 新增自身／目标可驱散二态条件，共 27 种。
    assert len({kind for kinds in GROUPS.values() for kind in kinds})==27
    assert 'internalCooldown' in KINDS  # 由技能属性设置，不作为普通条件新建
    dialog=ConditionDialog(None)
    assert dialog.kind.isEditable()
    assert all(dialog.kind.findData(kind)>=0 for kinds in GROUPS.values() for kind in kinds)
    assert dialog.kind.findData('internalCooldown')<0
    assert dialog.kind.findData('auraPresence')>=0
    dialog.kind.setCurrentIndex(dialog.kind.findData('combat'))
    assert '公开' in dialog.description.text()


def test_native_visual_aura_condition_accepts_arbitrary_identity_and_is_editable(app):
    from PySide6.QtWidgets import QLabel
    from qt_prototype.condition_dialog import ConditionDialog
    from qt_prototype.inline_condition import InlineCondition
    new_dialog=ConditionDialog(None)
    assert new_dialog.kind.findData('auraPresence')>=0
    new_dialog.kind.setCurrentIndex(new_dialog.kind.findData('auraPresence'))
    assert '任意正整数 SpellID' in new_dialog.description.text()
    dialog=ConditionDialog(None,{'kind':'auraPresence','value':False,'spellID':10157})
    assert dialog.kind.currentData()=='auraPresence'
    assert not dialog.kind.isEnabled() and 'NATIVE_VISUAL' in dialog.description.text()
    saved=[]; editor=InlineCondition({'kind':'auraPresence','value':False,'spellID':10157},saved.append)
    assert hasattr(editor,'kind')
    assert not any('不参与策略求值或派发' in label.text() for label in editor.findChildren(QLabel))
    assert not saved


def test_exact_cdm_condition_matches_single_priority_offline_editor_and_workspace_roundtrip(app,tmp_path):
    from copy import deepcopy
    from maintenance_preview import cdm_state
    from offline_priority import check as check_offline
    from priority_preview import preview_priority
    from qt_prototype.condition_dialog import ConditionDialog
    from qt_prototype.workspace import Workspace, empty_workspace
    from strategy_preview import preview_row, public_state

    now=5.1
    condition={'kind':'cdmBuff','value':False,'cooldownID':199349,'cdmCategory':2}
    row={'spellID':101,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:deepcopy(condition)}}}}
    action={'kind':'spell','id':101,'key':17,'name':'测试技能','learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}
    observed_at=5.0
    cdm_record={'kind':'cdm','index':1,'revision':4,'flags':2,'cooldownID':199349,
                'spellID':None,'enabled':True,'value':False,'quality':'PUBLIC','observed_at':observed_at}
    config_page=[deepcopy(cdm_record)]+[
        {'kind':'unused','index':index,'revision':4,'enabled':False,'value':None,
         'quality':'UNKNOWN','spellID':None,'cooldownID':None,'flags':None,'observed_at':observed_at}
        for index in range(2,17)]
    fields={'观察帧时间':observed_at,'战斗':1,'移动':0,
            '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},'动作目录':[action],
            'CDM观察':[{'slot':1,'enabled':True,'category':2,'spellID':None,
                        'cooldownID':199349,'value':False,'source':'PUBLIC','quality':'PUBLIC'}],
            '配置观察质量':'VALID','配置观察诊断':{'revision':4,'total':16},'配置观察':config_page}
    _set_known_active_skills(fields,[action])

    single=preview_row(row,fields,now)
    priority=preview_priority({1:row},fields,now)
    assert single==(True,'策略满足；仍需资格、优先级与运行门禁')
    assert priority['candidate']['index']==1 and priority['rows'][0]['result'] is True

    state=public_state(fields,now)
    state.update(cdm_state(config_page,now,expected_total=16,public_only=True))
    state['loss_control_clear']=True
    offline_action={**action,'known':True,'usable':True,'power_ok':True,'in_range':True,'loss_control_clear':True}
    assert check_offline(row,offline_action,state,index=1) is True

    editor=ConditionDialog(None,condition)
    editor.accept_checked()
    assert editor.result_condition==condition
    editor.close()

    workspace=Workspace(tmp_path/'workspace.json')
    workspace.data=empty_workspace()
    workspace.data['classProfiles']['MAGE:base']={'single':{1:row},'multi':{},'third':{}}
    workspace.save()
    reloaded=Workspace(tmp_path/'workspace.json')
    restored=reloaded.data['classProfiles']['MAGE:base']['single'][1]
    assert restored['strategies'][1]['conditions'][1]==condition
    assert preview_row(restored,fields,now)==single

def test_drag_reorder_is_bounded_and_preserves_unknown_fields(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':1,'extra':'甲'},2:{'spellID':2},3:{'spellID':3}}}}}
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.refresh_plans(); w.plan_tree.setCurrentIndex(w.plan_model.index(0,0))
    assert w.reorder_path((1,),(3,),True)
    assert [r['spellID'] for r in w.selected[3].values()]==[2,3,1]
    assert w.selected[3][3]['extra']=='甲' and not w.reorder_path((1,),(2,1),False)
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_profession_bundle_includes_maintenance_and_roundtrips(app,tmp_path):
    from tef_share import dumps, loads
    w=Workbench(tmp_path,observe=False)
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{}}},'maintenance':{'MAGE':{'rows':{1:{'spellID':10157,'enabled':True}}}}}
    bundle=w.make_bundle('MAGE:base'); tag,decoded=loads(dumps('TEFBUNDLE',bundle))
    assert tag=='TEFBUNDLE' and decoded['maintenance']['rows'][1]['spellID']==10157
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_list_loop_mode_is_saved_only_to_workspace_draft(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False)
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':101}}}},'loopMode':'none','loop':False}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.browse='全部'; w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0))
    assert w.sequence_loop.isEnabled() and w.sequence_loop.currentData()=='none'
    w.sequence_loop.setCurrentIndex(w.sequence_loop.findData('combat'))
    assert w.workspace.data['loopMode']=='combat' and w.workspace.data['loop'] is True
    assert w.workspace.saved['loopMode']=='none' and w.workspace.dirty
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_list_loop_exact_success_receipt_advances_once_and_keeps_run_armed(app,tmp_path):
    import copy
    from types import SimpleNamespace
    from receipt_matcher import Attempt, ReceiptMatcher
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def resolve(self,*args): return True
        def exists(self): return False
    w=Workbench(tmp_path,observe=False)
    w.current_class='MAGE'; w.cast_history.begin_runtime('MAGE')
    rows={1:{'spellID':101},2:{'spellID':202}}
    assert w.sequence_run.arm(rows,'normal')
    w.dispatch_kind='sequence'; w.priority_active=True
    w.priority_config=('MAGE','single',copy.deepcopy(rows))
    w.selected=('列表循环','MAGE:base','single',copy.deepcopy(rows))
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':copy.deepcopy(rows)}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data)
    w.priority_run.phase='LOCKED'; w.priority_run.attempted=True; w.priority_run.attempted_spell_id=101
    w.priority_input_sent=True; w.priority_row_index=1; w.priority_request_id='request-1'; w.priority_receipt_epoch=4
    w.priority_receipt=ReceiptMatcher(); assert w.priority_receipt.begin(Attempt('request-1',7,10,101,100.0))
    w.priority_audit=Audit(); w.maintenance_journal=Journal()
    w.protection=SimpleNamespace(guard=SimpleNamespace(epoch=lambda:4),started=True)
    start={'序号':11,'类型':3,'技能ID':101,'施法身份':55}
    success={'序号':12,'类型':8,'技能ID':101,'施法身份':55}
    fields={'采集帧身份':{'session':7},'施法事件观察':{'身份版本':2,'序号':11,'事件':[start]}}
    w.tick_sequence(fields,[]); assert w.priority_receipt.state=='PENDING'
    fields['施法事件观察']={'身份版本':2,'序号':12,'事件':[start,success]}
    w.tick_sequence(fields,[])
    assert w.sequence_run.index==2 and w.sequence_run.step_successes==0
    assert w.priority_active and w.priority_run.phase=='STOPPED'
    assert any(name=='list_attempt_resolved' for name,_ in w.priority_audit.events)
    w.protection=None; w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_visual_refresh_keeps_library_selection_and_draft(app,tmp_path):
    import queue
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'name':'奥术智慧'}}}}}
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.refresh_plans()
    class Observer:
        def __init__(self): self.events=queue.Queue(); self.stop_event=__import__('threading').Event()
    w.observer=Observer()
    action={'kind':'spell','id':10157,'name':'奥术智慧','key':17,'visual':{'范围内':True}}
    w.observer.events.put(('OBSERVING','正常',{'职业':8,'动作目录':[action]})); w.poll()
    index=w.library_model.index(0,0); w.library.setCurrentIndex(w.proxy.mapFromSource(index)); item=w.library_model.item(0,0)
    action=dict(action,visual={'范围内':False}); w.observer.events.put(('OBSERVING','正常',{'职业':8,'动作目录':[action]})); w.poll()
    assert w.library_model.item(0,0) is item and w.library.currentIndex().isValid() and not w.workspace.dirty
    w.observer.events.put(('DISCONNECTED','未连接',None)); w.poll()
    assert w.current_class is None and not w.workspace.dirty
    w.observer=None; w.close()


def test_action_catalog_late_arrival_refreshes_plan_binding_column(app,tmp_path):
    """动作目录晚于方案列表到达时，当前方案行的键位列必须同步刷新。"""
    import copy, queue, threading
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'name':'奥术智慧'}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    w.select_plan(w.plan_model.index(0,0),w.plan_model.index(-1,0))
    assert w.row_model.item(0,1).text()=='—'
    class Observer:
        def __init__(self): self.events=queue.Queue(); self.stop_event=threading.Event()
    w.observer=Observer()
    action={'kind':'spell','id':10157,'name':'奥术智慧','key':17}
    w.observer.events.put(('OBSERVING','正常',{'职业':8,'动作目录':[action]})); w.poll()
    assert w.row_model.item(0,1).text()!='—'
    w.observer=None; w.close()

def test_plan_toggle_updates_only_draft_and_selection_is_read_only(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(1,0))  # 默认未保存的方案二
    assert not w.workspace.dirty
    w.toggle_plan(); assert w.workspace.data['enabledPlans']['manual']['multi'] is True
    assert w.selected is not None and w.selected[2]=='multi'
    assert 'multi' not in w.workspace.data['classProfiles']['MAGE:base']
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_group_rename_and_child_reorder_keep_group_data(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    group={'name':'旧组','rounds':1,'steps':{1:{'spellID':1,'name':'甲'},2:{'spellID':2,'name':'乙'}},'unknown':'保留'}
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':1,'group':group}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans(); w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w.row_model.index(0,0))
    w.update_group('name','新组'); parent=w.selected[3][1]; assert parent['group']['unknown']=='保留' and parent['group']['name']=='新组'
    assert w.reorder_path((1,1),(1,2),True); assert w.selected[3][1]['group']['steps'][1]['spellID']==2
    assert w.selected[3][1]['spellID']==2
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_other_class_does_not_show_current_class_actions(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.current_class='MAGE'; w.browse='PALADIN'
    w.actions=[{'kind':'spell','id':10157,'name':'奥术智慧','key':17}]
    w.refresh_library(); assert w.library_model.rowCount()==0
    w.close()


def test_qt_explicit_priority_stop_cancels_group_progress(app,tmp_path):
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_config=('MAGE','single',{1:{'spellID':101}},'MAGE:base')
    w.priority_group_run=SimpleNamespace(group_run={'step_index':2,'round':2})
    w.priority_group_index=1; w.priority_group_step_index=2
    w.priority_pending_trigger={'key':('priority',1),'trigger':'edge','group':True}
    w.priority_paused_config=('MAGE','single',{1:{'spellID':101}})

    w.stop_priority('用户显式停止')

    assert not w.priority_active
    assert w.priority_group_run is None and w.priority_group_index is None
    assert w.priority_group_step_index is None and w.priority_pending_trigger is None
    assert w.priority_paused_config is None
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_pause_preserves_group_quota_and_stop_is_not_reset(app,tmp_path):
    from trigger_policy import TriggerPolicyState
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    rows={1:{'spellID':101,'enabled':True}}
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.priority_group_consumed={1}; w.priority_group_consumed_target=9
    w.priority_usage_counts={1:2}
    policy=TriggerPolicyState(); key=('priority','MAGE','single','apl',1)
    policy.succeeded(key,'edge'); w.priority_trigger_policy=policy
    group=SimpleNamespace(phase='ARMED',pause=lambda reason:setattr(group,'phase','PAUSED'),
                          stop=lambda reason:setattr(group,'phase','STOPPED'))
    w.priority_group_run=group

    assert w.pause_priority('测试暂停')
    assert not w.priority_active and w.priority_group_run is group and group.phase=='PAUSED'
    assert not w.priority_group_consumed and w.priority_group_consumed_target==9
    assert w.priority_usage_counts=={1:2} and key in w.priority_trigger_policy.consumed

    w.priority_active=True
    assert w.stop_priority('测试结束')
    assert not w.priority_active and w.priority_group_run is None
    assert not w.priority_group_consumed and w.priority_group_consumed_target is None
    assert w.priority_usage_counts=={1:2} and key in w.priority_trigger_policy.consumed
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_problem_pause_continues_by_default_but_manual_pause_still_stops(app,tmp_path):
    w=Workbench(tmp_path,observe=False)
    rows={1:{'spellID':101,'enabled':True}}
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.priority_run.arm_priority(rows,'MAGE')
    w.app_settings['continue_dispatch_on_problem']=True

    assert w.pause_priority('内部异常：UnboundLocalError') is False
    assert w.priority_active is True
    assert w.priority_run.phase=='ARMED'
    assert '问题已记录' in w.priority_status.text()

    w.app_settings['continue_dispatch_on_problem']=False
    assert w.pause_priority('手动暂停') is True
    assert w.priority_active is False
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_pending_priority_receipt_without_active_intent_does_not_raise(app,tmp_path):
    import time
    from types import SimpleNamespace
    from maintenance_dispatch import SingleAttempt
    from maintenance_journal import PendingJournal
    from receipt_matcher import ReceiptMatcher
    w=Workbench(tmp_path,observe=False)
    rows={1:{'spellID':101,'enabled':True}}
    w.dispatch_kind='priority'; w.priority_active=False
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.current_class='MAGE'
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    w.priority_audit=SimpleNamespace(write=lambda *args,**kwargs: True,error=False,stopped=False)
    w.priority_run=SingleAttempt(); w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=101
    w.priority_input_sent=True; w.priority_receipt=ReceiptMatcher()
    fields={'施法':0,'采集帧身份':{'session':1,'tick':1,'observed_at':time.monotonic()},
            '施法事件观察':{'序号':1,'身份版本':2,'事件':[]}}
    w.tick_priority(fields,[])
    assert 'UnboundLocalError' not in w.priority_status.text()
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_priority_target_boundary_uses_fresh_same_session_data_and_keeps_manual_cd(app,tmp_path):
    import time
    from maintenance_journal import PendingJournal
    from trigger_policy import TriggerPolicyState
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    rows={1:{'spellID':10157,'enabled':True}}
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.priority_combat_session=7; w.priority_target_generation=4
    w.priority_usage_counts={1:2}; w.priority_group_consumed={1}; w.priority_group_consumed_target=4
    policy=TriggerPolicyState(); key=('priority','MAGE','single','apl',1)
    policy.succeeded(key,'edge'); w.priority_trigger_policy=policy
    w.priority_pending_trigger={'key':key,'trigger':'edge','index':1}
    w.cast_history.runtime_class='MAGE'; w.cast_history.strategy_success_known=True
    w.cast_history.strategy_successes={10157}
    w.cast_history.last_success={10157:time.monotonic()}
    internal_cd_history=dict(w.cast_history.last_success)
    w.priority_run.arm_priority(rows,'MAGE')

    stale={'采集帧身份':{'session':7,'observed_at':time.monotonic()-1},'目标代次':5}
    assert not w.observe_priority_target_generation(stale)
    assert w.priority_target_generation==4 and w.priority_trigger_policy.consumed
    missing={'采集帧身份':{'session':7,'observed_at':time.monotonic()},'目标代次':None}
    assert not w.observe_priority_target_generation(missing)
    same={'采集帧身份':{'session':7,'observed_at':time.monotonic()},'目标代次':4}
    assert not w.observe_priority_target_generation(same)

    changed={'采集帧身份':{'session':7,'observed_at':time.monotonic()},'目标代次':5}
    assert w.observe_priority_target_generation(changed)
    w.priority_run.attempted=True
    assert not w.apply_priority_target_boundary()
    assert w.priority_target_change_pending==5 and w.priority_usage_counts=={1:2}
    w.priority_run.attempted=False
    assert w.apply_priority_target_boundary()
    assert w.priority_target_change_pending is None
    assert w.priority_trigger_policy.consumed==set() and w.priority_pending_trigger is None
    assert w.priority_usage_counts=={} and w.priority_group_consumed==set()
    assert w.cast_history.strategy_successes==set()
    assert w.cast_history.last_success==internal_cd_history
    assert w.priority_run.phase=='ARMED'
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_ap_session_rebase_does_not_reset_target_scoped_run_history(app,tmp_path):
    import time
    from maintenance_journal import PendingJournal
    from trigger_policy import TriggerPolicyState
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    rows={1:{'spellID':10157,'enabled':True}}
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.priority_combat_session=7; w.priority_target_generation=4
    w.priority_group_consumed={1}; w.priority_group_consumed_target=4
    w.priority_usage_counts={1:1}
    policy=TriggerPolicyState(); key=('priority','MAGE','single','apl',1)
    policy.succeeded(key,'edge'); w.priority_trigger_policy=policy

    reconnected={'采集帧身份':{'session':8,'observed_at':time.monotonic()},'战斗':0,'目标代次':1}
    assert not w.update_priority_combat_lifecycle(reconnected)
    assert w.priority_target_generation is None and w.priority_target_rebase_pending
    assert w.priority_group_consumed=={1} and w.priority_usage_counts=={1:1}
    assert key in w.priority_trigger_policy.consumed
    assert not w.observe_priority_target_generation(reconnected)
    assert w.priority_target_generation==1 and not w.priority_target_rebase_pending
    assert w.priority_group_consumed=={1} and w.priority_group_consumed_target==1
    assert key in w.priority_trigger_policy.consumed
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_stopped_plan_ignores_target_generation_changes(app,tmp_path):
    import time
    from maintenance_journal import PendingJournal
    from trigger_policy import TriggerPolicyState
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    w.priority_combat_session=3; w.priority_target_generation=10
    w.priority_usage_counts={1:2}
    policy=TriggerPolicyState(); key=('priority','MAGE','single','apl',1)
    policy.succeeded(key,'edge'); w.priority_trigger_policy=policy
    fields={'采集帧身份':{'session':3,'observed_at':time.monotonic()},'目标代次':11}

    assert not w.observe_priority_target_generation(fields)
    assert w.priority_target_generation==10 and w.priority_target_change_pending is None
    assert w.priority_usage_counts=={1:2} and key in w.priority_trigger_policy.consumed
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_reset_progress_button_clears_run_history_but_keeps_manual_cd(app,tmp_path,monkeypatch):
    import time
    from maintenance_journal import PendingJournal
    from trigger_policy import TriggerPolicyState
    from PySide6.QtWidgets import QMessageBox
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    w.current_class='MAGE'; w.dispatch_kind='priority'; w.priority_active=True
    rows={1:{'spellID':10157,'enabled':True}}
    w.priority_config=('MAGE','single',rows,'MAGE:base')
    w.priority_group_consumed={1}; w.priority_group_consumed_target=4
    w.priority_usage_counts={1:2}
    policy=TriggerPolicyState(); policy.succeeded(('row-1',),'edge')
    w.priority_trigger_policy=policy
    w.priority_pending_trigger={'key':('row-1',),'trigger':'edge','index':1}
    w.cast_history.strategy_successes={10157}; w.cast_history.strategy_success_known=True
    w.cast_history.last_success={10157:time.monotonic()}
    internal_cd=dict(w.cast_history.last_success)
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs: QMessageBox.StandardButton.Yes)
    w.sync_dispatch_toggle()
    assert w.dispatch_reset_button.isEnabled()

    w.dispatch_reset_button.click()
    assert not w.priority_active and w.priority_config is None
    assert w.priority_usage_counts=={} and not w.priority_group_consumed
    assert w.priority_trigger_policy.consumed==set() and w.priority_pending_trigger is None
    assert w.cast_history.strategy_successes==set()
    assert w.cast_history.last_success==internal_cd
    assert w.priority_target_generation is None and w.priority_target_change_pending is None
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_workspace_save_pauses_and_keeps_resume_identity_only_when_unchanged(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False)
    rows={1:{'spellID':10157,'enabled':True}}
    data={'apl':{'custom':{'MAGE':{'single':rows}}},
          'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}}}
    w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data)
    w.selected=('优先级推荐','MAGE:base','single',rows)
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_config=('MAGE','single',copy.deepcopy(rows),'MAGE:base')

    transition=w.prepare_workspace_save()
    assert transition and not w.priority_active
    assert w.priority_paused_config==('MAGE','single',rows)
    w.finish_workspace_save(transition,True)
    assert w.priority_paused_config==('MAGE','single',rows)

    w.priority_active=True; w.priority_config=('MAGE','single',copy.deepcopy(rows),'MAGE:base')
    transition=w.prepare_workspace_save()
    w.workspace.data['selectedPlans']['apl']='multi'
    w.workspace.saved=copy.deepcopy(w.workspace.data)
    w.finish_workspace_save(transition,True)
    assert w.priority_paused_config is None
    assert '身份变化' in w.priority_paused_reason
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_live_profession_restores_per_class_plan_and_disconnect_keeps_historical_editing(app,tmp_path):
    import copy, queue, threading
    from types import SimpleNamespace
    data={
        'classProfiles':{
            'MAGE:base':{'single':{1:{'spellID':10157}}},
            'PALADIN:base':{'single':{1:{'spellID':20271}}},
        },
        'apl':{'custom':{'MAGE':{'multi':{1:{'spellID':133}}}}},
        'selectedPlans':{'apl':'multi'},
        'enabledPlans':{'apl':{'multi':False}},
    }
    w=Workbench(tmp_path,observe=False); w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data); w.workspace.reference=copy.deepcopy(data)
    w.settings.setValue('view/MAGE/kind','优先级推荐'); w.settings.setValue('view/MAGE/scene','multi')
    w.settings.setValue('view/PALADIN/kind','列表循环'); w.settings.setValue('view/PALADIN/scene','single')
    w.observer=SimpleNamespace(events=queue.Queue(),stop_event=threading.Event(),thread=None)
    w.observer.events.put(('OBSERVING','正常',{'职业':8,'动作目录':[]})); w.poll()
    assert w.current_class=='MAGE' and w.selected[:3]==('优先级推荐','MAGE:base','multi')
    assert w.priority_active is False and w.protection is None
    w.observer.events.put(('OBSERVING','正常',{'职业':2,'动作目录':[]})); w.poll()
    assert w.current_class=='PALADIN' and w.selected[:3]==('列表循环','PALADIN:base','single')
    w.observer.events.put(('OBSERVING','正常',{'职业':8,'动作目录':[]})); w.poll()
    assert w.current_class=='MAGE' and w.selected[:3]==('优先级推荐','MAGE:base','multi')
    w.observer.events.put(('DISCONNECTED','未连接',None)); w.poll()
    assert w.current_class is None and w.historical_class=='MAGE'
    assert w.plan_model.rowCount()>0 and w.selected is not None and w.selected[1].startswith('MAGE:')
    assert '实时身份未知' in w.state.toolTip() and '角色身份 未提供' in w.state.toolTip() and '实时职业 未知' in w.state.toolTip()
    assert '实时职业 未知' not in w.state.text()
    assert w.priority_active is False and w.workspace.saved==data
    assert w.workspace.data['classProfiles']['MAGE:base']['single']==data['classProfiles']['MAGE:base']['single']
    assert w.workspace.data['apl']['custom']['MAGE']['multi']==data['apl']['custom']['MAGE']['multi']
    assert w.workspace.data['selectedPlans']['apl']=='multi' and w.workspace.data['enabledPlans']['apl']['multi'] is False
    assert set(w.workspace.data['apl']['custom']['PALADIN'])=={'single','multi','third'}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.observer=None; w.close()

def test_assets_use_local_cache_and_conflicting_ids_fall_back(app,tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtGui import QPixmap, QColor
    from qt_prototype.assets import AssetService
    service=AssetService(tmp_path); service.cache.mkdir(parents=True)
    image=QPixmap(32,32); image.fill(QColor('red')); assert image.save(str(service.cache/'123.png'))
    service._finished('manifest',{'entries':[{'quality':'PUBLIC','category':'spell','objectID':10157,'fileDataID':123}]})
    loop=QEventLoop(); service.changed.connect(loop.quit); service.icon('spell',10157); QTimer.singleShot(3000,loop.quit); loop.exec()
    pixel=service.icon('spell',10157).pixmap(32,32).toImage().pixelColor(10,10)
    assert pixel.red()==255 and pixel.green()==0
    service._finished('manifest',{'entries':[{'quality':'PUBLIC','category':'spell','objectID':10157,'fileDataID':123},{'quality':'PUBLIC','category':'spell','objectID':10157,'fileDataID':124}]})
    pixel=service.icon('spell',10157).pixmap(32,32).toImage().pixelColor(10,10)
    assert not (pixel.red()==255 and pixel.green()==0) and service.close()

def test_asset_manifest_is_loaded_asynchronously(app,tmp_path):
    from PySide6.QtCore import QEventLoop, QTimer
    from qt_prototype.assets import AssetService
    source=tmp_path/'assets.lua'
    source.write_text('TEF_StateLabDB = {assetManifest={schemaVersion=1,partial=false,entries={{category="spell",objectID=133,fileDataID=135812,source="ActionCatalog",quality="PUBLIC"}}}}',encoding='utf8')
    service=AssetService(tmp_path); loop=QEventLoop(); result=[]
    service.manifest_loaded.connect(lambda path:(result.append(path),loop.quit()))
    service.failed.connect(lambda reason:(result.append(reason),loop.quit()))
    service.load_manifest(source); QTimer.singleShot(3000,loop.quit); loop.exec()
    assert result==[str(source)] and service.mapping[('spell',133)]==135812 and service.close()

def test_asset_cache_is_separated_by_casc_product_and_build(app,tmp_path):
    from qt_prototype.assets import AssetService
    first=tmp_path/'game-a'/'_forever_'; second=tmp_path/'game-b'/'_forever_'
    first.mkdir(parents=True); second.mkdir(parents=True)
    header='Branch!STRING:0|Version!STRING:0|Product!STRING:0'
    (first.parent/'.build.info').write_text(header+'\ncn|12.1.7.71319|wow\n',encoding='utf8')
    (second.parent/'.build.info').write_text(header+'\ncn|12.1.7.71320|wow\n',encoding='utf8')
    service=AssetService(tmp_path/'workspace')
    assert service.set_game_root(first) is True
    cache_a=service.cache
    assert cache_a.parts[-2:]==('wow','71319')
    assert service.set_game_root(second) is True
    cache_b=service.cache
    assert cache_b.parts[-2:]==('wow','71320') and cache_a!=cache_b
    errors=[]; service.failed.connect(errors.append)
    service._finished('manifest',{'client':{'product':'wow','build':71319},'entries':[{'quality':'PUBLIC','category':'spell','objectID':133,'fileDataID':135812}]})
    assert not service.mapping and errors and '不一致' in errors[-1]
    assert service.cache==cache_b and service.close()

def test_asset_game_root_selection_waits_for_ui_signal_subscribers(app,tmp_path,monkeypatch):
    from qt_prototype.assets import AssetService
    forever=tmp_path/'_forever_'; forever.mkdir()
    (forever/'.flavor.info').write_text('Product Flavor!STRING:0\nwowf\n',encoding='utf8')
    (forever/'Wow.exe').write_bytes(b'placeholder')
    monkeypatch.setattr(AssetService,'_read_executable_build',staticmethod(lambda _path:'71309'))
    service=AssetService(tmp_path/'workspace')
    assert service.set_game_root(forever) is True
    assert service.pool.activeThreadCount()==0
    assert service.close()

def test_forever_flavor_identity_does_not_inherit_retail_build(app,tmp_path,monkeypatch):
    from qt_prototype.assets import AssetService
    forever=tmp_path/'_forever_'; forever.mkdir()
    (forever/'.flavor.info').write_text('Product Flavor!STRING:0\nwowf\n',encoding='utf8')
    (forever/'Wow.exe').write_bytes(b'placeholder')
    (tmp_path/'.build.info').write_text('Branch!STRING:0|Version!STRING:0|Product!STRING:0\ncn|12.1.7.71319|wow\n',encoding='utf8')
    monkeypatch.setattr(AssetService,'_read_executable_build',staticmethod(lambda _path:'71309'))
    assert AssetService._read_client_identity(forever)==('wowf','71309')
    service=AssetService(tmp_path/'workspace')
    assert service.set_game_root(forever) is True
    assert service.cache.parts[-2:]==('wowf','71309')
    assert service.close()

def test_spellbook_library_filters_profession_and_shows_public_learned_status(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.browse='MAGE'; w.current_class='MAGE'
    w.spellbook_catalogs=[
        {'modified':20,'snapshot':{'class':'MAGE','status':'PUBLIC','capturedAt':1796534400,
            'character':{'name':'法师甲','realm':'永恒'},'rows':[
                {'spellID':10157,'name':'奥术智慧','skillLine':'法师','learned':True,'passive':False,'lowRank':False,'quality':'PUBLIC'},
                {'spellID':10161,'name':'冰锥术','skillLine':'法师','learned':False,'passive':False,'lowRank':False,'quality':'PUBLIC'}]}},
        {'modified':30,'snapshot':{'class':'PALADIN','status':'PUBLIC','capturedAt':1796534400,
            'character':{'name':'圣骑士乙','realm':'永恒'},'rows':[{'spellID':20271,'name':'审判','skillLine':'圣骑士','learned':True,'passive':False,'lowRank':False,'quality':'PUBLIC'}]}}
    ]
    w.library_source.setCurrentIndex(w.library_source.findData('spellbook'))
    assert w.spellbook_rows[0]['spellID']==10157
    assert w.library_model.rowCount()==2
    assert '法术书' in w.library_model.item(0).text() and '已学' in w.library_model.item(0).text()
    assert '未学' in w.library_model.item(1).text()
    assert '角色身份未提供' in w.library_status.text()
    w.browse='PALADIN'; w.refresh_library()
    assert [row['spellID'] for row in w.spellbook_rows]==[20271]
    assert w.library_model.rowCount()==1 and '审判' in w.library_model.item(0).text()
    w.close()

def test_hud_scale_and_mode_persist_separately(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.hud_mini.setChecked(True); w.hud.set_scale(1.5)
    assert (w.hud.width(),w.hud.height())==(246,102)
    with pytest.raises(ValueError): w.hud.set_scale(3)
    w.close(); restored=Workbench(tmp_path,observe=False)
    assert restored.hud.mini is True and restored.hud.scale==1.5
    restored.close()

def test_row_refresh_preserves_selection_scroll_and_group_collapse(app,tmp_path):
    import copy
    rows={1:{'spellID':1,'group':{'name':'组','rounds':1,'steps':{1:{'spellID':11},2:{'spellID':12}}}}}
    rows.update({i:{'spellID':i} for i in range(2,18)})
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':rows}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0))
    w.rows.setExpanded(w._row_index_for_path((1,)),False)
    selected=w._row_index_for_path((14,)); w.rows.setCurrentIndex(selected)
    w.rows.verticalScrollBar().setValue(w.rows.verticalScrollBar().maximum())
    old_scroll=w.rows.verticalScrollBar().value()
    w.update_field('enabled',False)
    assert tuple(w.rows.currentIndex().data(Qt.ItemDataRole.UserRole))==(14,)
    assert w.rows.verticalScrollBar().value()==old_scroll
    assert not w.rows.isExpanded(w._row_index_for_path((1,)))
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_reordering_keeps_focus_on_the_moved_skill(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':101},2:{'spellID':102},3:{'spellID':103}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    assert w.reorder_path((1,),(3,),True)
    assert tuple(w.rows.currentIndex().data(Qt.ItemDataRole.UserRole))==(3,)
    assert w.selected_row()[1]['spellID']==101
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_maintenance_plan_can_add_skill_with_default_buff_condition(app,tmp_path):
    import copy
    data={'maintenance':{'MAGE':{'enabled':False,'rows':{}}}}
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data); w.refresh_plans()
    index=next(i for i,plan in enumerate(w.plans) if plan[0]=='增益与紧急')
    w.plan_tree.setCurrentIndex(w.plan_model.index(index,0))
    w.add_skill(10157,'奥术智慧')
    row=w.workspace.data['maintenance']['MAGE']['rows'][1]
    assert row=={'spellID':10157,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','value':False,'spellID':10157}}}}}
    assert tuple(w.rows.currentIndex().data(Qt.ItemDataRole.UserRole))==(1,)
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_condition_editor_disables_unmapped_numeric_conditions_and_40_yard_option(app):
    dialog=ConditionDialog(None,mode='priority',class_token='MAGE')
    for kind in ('arcaneBlastStacks','cdmStacks'):
        assert dialog.kind.findData(kind)<0
    # 连击点已接入潜行者公开观察；法师菜单中显示但禁用，不能新建。
    combo=dialog.kind.findData('comboPoints')
    assert combo>=0 and not dialog.kind.model().item(combo).isEnabled()
    assert 40 not in [dialog.radius.itemData(i) for i in range(dialog.radius.count())]
    maintenance=ConditionDialog(None,mode='maintenance',class_token='MAGE')
    assert not maintenance.kind.model().item(maintenance.kind.findData('auraPresence')).isEnabled()

def test_existing_unsupported_condition_and_40_yard_radius_are_visibly_preserved(app):
    condition={'kind':'nearbyEnemies','radius':40,'min':2}
    dialog=ConditionDialog(None,condition,mode='priority',class_token='MAGE')
    index=dialog.radius.findData(40)
    assert index>=0 and '旧配置保留' in dialog.radius.itemText(index)
    assert not dialog.radius.model().item(index).isEnabled()
    legacy=ConditionDialog(None,{'kind':'arcaneBlastStacks','min':1,'max':2},mode='priority',class_token='MAGE')
    assert legacy.description.text().find('没有接入公开 AP 字段')>=0

def test_maintenance_scope_covers_all_classes(app,tmp_path,monkeypatch):
    import copy
    from types import SimpleNamespace
    import qt_prototype.workbench as module
    from maintenance_dispatch import SingleAttempt
    config={'enabled':True,'rows':{1:{'spellID':25780,'enabled':True}}}
    run=SingleAttempt(); assert run.arm(config,'ROGUE') and run.class_token=='ROGUE'
    assert not run.arm(config,'UNKNOWN') and '职业身份未知' in run.reason
    data={'maintenance':{'ROGUE':copy.deepcopy(config)}}
    w=Workbench(tmp_path,observe=False); w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data)
    w.current_class='ROGUE'; w.browse='ROGUE'; w.refresh_plans(); w.workspace.saved=copy.deepcopy(w.workspace.data)
    index=next(i for i,plan in enumerate(w.plans) if plan[0]=='增益与紧急')
    assert '仅法师' not in w.plan_model.item(index).text()
    w.plan_tree.setCurrentIndex(w.plan_model.index(index,0))
    ready,reason=w._dispatch_start_readiness()
    assert ready and '可启动' in reason, reason
    class FakeProtection:
        def __init__(self): self.started=False
        def start(self): self.started=True; return True
        def stop(self): self.started=False; return True,'stopped'
        def preflight(self,binding): return None,'fake'
    class FakeLease:
        def acquire(self): return True
        def close(self): pass
    monkeypatch.setattr(module,'InputProtection',FakeProtection)
    monkeypatch.setattr(module,'MaintenanceLease',FakeLease)
    w.arm_maintenance()
    assert w.maintenance_active and w.maintenance_run.phase=='ARMED'
    assert w.maintenance_run.class_token=='ROGUE'
    w.stop_maintenance('测试结束')
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_advanced_apl_and_group_settings_edit_existing_fields(app,tmp_path):
    import copy
    data={'apl':{'custom':{'MAGE':{'single':{1:{'spellID':10157,'behavior':{'preempt':True,'preemptChannel':True,'scope':'spell'}}}}}}}
    w=Workbench(tmp_path,observe=False); w.browse='全部'; w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data); w.refresh_plans()
    index=next(i for i,plan in enumerate(w.plans) if plan[0]=='优先级推荐')
    w.plan_tree.setCurrentIndex(w.plan_model.index(index,0)); w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    assert w.preempt.isEnabled() and w.preempt.isChecked() and w.preempt_channel.isChecked() and w.scope.currentData()=='spell'
    # 2026-12-11 抢占已接入；advanced_notice 展示的是能力提示而不再标记这些为未接入。
    assert '抢占' in w.advanced_notice.text()
    w.update_field('targetMode','enemy')
    assert 'targetMode' not in w.workspace.data['apl']['custom']['MAGE']['single'][1]
    w.update_field('preemptChannel',False); w.update_field('preempt',False)
    assert w.workspace.data['apl']['custom']['MAGE']['single'][1]['behavior']['preempt'] is False
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

    group={'name':'组','rounds':2,'steps':{1:{'spellID':10157}},'exit':'stop','maintain':True,'adoptCurrentCast':True}
    data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,'group':group}}}}}
    w=Workbench(tmp_path,observe=False); w.browse='全部'; w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    assert w.group_exit.currentData()=='stop' and w.group_maintain.isChecked() and w.adopt_cast.isChecked()
    w.update_group('exit','next'); w.update_group('maintain',False); w.update_group('adoptCurrentCast',False)
    saved=w.workspace.data['classProfiles']['MAGE:base']['single'][1]['group']
    assert saved['exit']=='next' and saved['maintain'] is False and saved['adoptCurrentCast'] is False
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_qt_maintenance_library_adds_items_and_macros_for_rogue(app,tmp_path):
    data={'maintenance':{'ROGUE':{'enabled':False,'rows':{}}}}
    w=Workbench(tmp_path,observe=False); w.current_class='ROGUE'; w.browse='ROGUE'
    w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data); w.refresh_plans()
    w.actions=[{'kind':'item','id':50001,'name':'治疗药水','key':7,'button':1,
                'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}},
               {'kind':'macro','id':133,'name':'火球宏','key':6,'button':2,'learned':True,
                'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]
    index=next(i for i,plan in enumerate(w.plans) if plan[0]=='增益与紧急')
    w.plan_tree.setCurrentIndex(w.plan_model.index(index,0))
    w.library_source.setCurrentIndex(w.library_source.findData('全部'))
    w.refresh_library()
    def library_index(kind, action_id):
        for row in range(w.library_model.rowCount()):
            action=w.library_model.item(row).data(Qt.ItemDataRole.UserRole)
            if isinstance(action,dict) and action.get('kind')==kind and action.get('id')==action_id:
                return w.library_model.index(row,0)
        raise AssertionError((kind,action_id))
    w.add_library_skill(library_index('item',50001))
    item_row=w.workspace.data['maintenance']['ROGUE']['rows'][1]
    assert item_row=={'kind':'item','spellID':50001,'name':'治疗药水','enabled':True,
                      'strategies':{1:{'mode':'use','conditions':{1:{'kind':'usable','value':True}}}}}
    w.add_library_skill(library_index('macro',133))
    macro_row=w.workspace.data['maintenance']['ROGUE']['rows'][2]
    assert macro_row['spellID']==133 and macro_row.get('kind','spell')=='spell'
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()


def test_qt_maintenance_item_dispatches_out_of_combat_and_defers_receipt(app,tmp_path,monkeypatch):
    import queue, threading, time
    from types import SimpleNamespace
    import qt_prototype.workbench as module
    config={'enabled':True,'rows':{1:{'kind':'item','spellID':50001,'enabled':True,'strategies':{
        1:{'mode':'use','conditions':{1:{'kind':'usable','value':True}}}}}}}
    fields={'采集帧身份':{'session':3,'tick':41,'observed_at':time.monotonic(),'bounds':(0,0,100,100)},
            '观察帧时间':time.monotonic(),'环境观察原始页':{0:0,10:0},
            '职业':4,'玩家存活':1,'战斗':0,'施法':0,'目标存在':0,
            '施法事件观察':{'序号':7,'事件':[],'身份版本':2},
            '游戏派发控制':{'quality':'VALID','permission':True,'signal':True,
                           'mode':'manual','intent':False,'gate':2,'revision':1},
            '动作目录':[{'kind':'item','id':50001,'key':7,'button':1,
                         'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]}
    fields['技能属性目录']={}
    class Protection:
        def __init__(self):
            self.started=False; self.sent=[]
            self.guard=SimpleNamespace(epoch=lambda:0)
            self.dispatcher=SimpleNamespace(recovery_pending=lambda:False,dispatch=self.dispatch)
        def dispatch(self,plan): self.sent.append(plan); return SimpleNamespace(sent=True,reason='fake_sent')
        def start(self): self.started=True; return True
        def stop(self): self.started=False; return True,'fake_stopped'
        def observe_frame(self,*args,**kwargs): return True
        def preflight(self,binding): return object(),'fake_preflight'
        def recheck(self,permit): return True,'fake_recheck'
    class Lease:
        def acquire(self): return True
        def close(self): pass
    class Journal:
        def __init__(self): self.active=None; self.deferred=[]
        def unconfirmed_spell_ids(self): return {d['request_id'] for d in self.deferred}
        def exists(self): return self.active is not None
        def seal(self,decision,request_id=None): self.active=request_id or 'maintenance'; return True
        def mark_input_calling(self,request_id): return self.active==request_id
        def mark_input_outcome(self,request_id,outcome,reason): return self.active==request_id
        def resolve(self,request_id,status,receipt):
            if self.active!=request_id: return False
            self.active=None; return True
        def defer_unconfirmed(self,request_id,reason,evidence):
            self.deferred.append({'request_id':request_id,'reason':reason,'action_kind':'item'})
            if self.active==request_id: self.active=None
            return True
        def clear(self): return True
    protection=Protection()
    monkeypatch.setattr(module,'InputProtection',lambda:protection)
    monkeypatch.setattr(module,'MaintenanceLease',Lease)
    monkeypatch.setattr(module,'PendingJournal',Journal)
    w=Workbench(tmp_path,observe=False); w.dispatch_mode='manual'
    w.workspace.data={'maintenance':{'ROGUE':copy.deepcopy(config)}}
    w.workspace.saved=copy.deepcopy(w.workspace.data)
    w.current_class='ROGUE'; w.browse='ROGUE'; w.refresh_plans()
    w.workspace.saved=copy.deepcopy(w.workspace.data)
    index=next(i for i,plan in enumerate(w.plans) if plan[0]=='增益与紧急')
    w.plan_tree.setCurrentIndex(w.plan_model.index(index,0))
    w.maintenance_start.click()
    assert w.maintenance_run.phase=='ARMED' and w.maintenance_active
    class Observer:
        def __init__(self): self.events=queue.Queue(); self.stop_event=threading.Event(); self.latest=('OBSERVING','正常',fields); self.thread=None
        def stop(self): self.stop_event.set()
    stamp=time.monotonic()
    fields['采集帧身份']['observed_at']=stamp; fields['观察帧时间']=stamp
    w.observer=Observer(); w.observer.events.put(w.observer.latest); w.poll()
    assert w.maintenance_run.phase=='LOCKED' and w.maintenance_input_sent and len(protection.sent)==1
    assert w.maintenance_run.attempted_action_kind=='item'
    first_request=w.maintenance_request_id
    item_stamp=time.monotonic(); item_fields=copy.deepcopy(fields)
    item_fields['采集帧身份'].update(tick=42,observed_at=item_stamp); item_fields['观察帧时间']=item_stamp
    w.observer.latest=('OBSERVING','正常',item_fields); w.observer.events.put(w.observer.latest); w.poll()
    assert w.maintenance_journal.deferred and w.maintenance_journal.deferred[0]['request_id']==first_request
    assert w.maintenance_request_id!=first_request
    assert w.maintenance_active and w.maintenance_run.phase=='ARMED' and not w.maintenance_input_sent
    assert w.maintenance_retry_at is not None and w.maintenance_retry_at>=item_stamp
    assert '物品输入已发送' in w.maintenance_status.text() and '750 毫秒' in w.maintenance_status.text()
    assert len(protection.sent)==1
    w.stop_maintenance('测试完成')
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()


def test_qt_maintenance_remains_armed_until_exact_cast_receipt(app,tmp_path,monkeypatch):
    import copy, queue, threading, time
    from types import SimpleNamespace
    import qt_prototype.workbench as module
    stamp=time.monotonic()
    config={'enabled':True,'rows':{1:{'spellID':10157,'enabled':True,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','value':False,'spellID':10157}}}}}}}
    fields={'采集帧身份':{'session':3,'tick':41,'observed_at':stamp,'bounds':(0,0,100,100)},'观察帧时间':stamp,'环境观察原始页':{0:0,10:0},
            '职业':8,'玩家存活':1,'战斗':0,'施法':0,'目标存在':0,
            '施法事件观察':{'序号':7,'事件':[],'身份版本':2},
            '光环观察':[{'spellID':10157,'condition':'presence','value':False,'source':'NATIVE_VISUAL',
                         'quality':'OBSERVATION_ONLY','observed_at':stamp}],
            '配置观察':[{'index':1,'revision':2,'kind':'cdm','flags':2,'cooldownID':199349,'spellID':10157,'enabled':True,'value':False,'quality':'PUBLIC','observed_at':stamp}],
            '配置观察质量':'VALID','配置观察诊断':{'total':1,'revision':2},
            '当前精确技能资格':{10157:True},
                '游戏派发控制':{'quality':'VALID','permission':True,'signal':True,
                               'mode':'manual','intent':True,'gate':1,'revision':1},
            '动作目录':[{'kind':'spell','id':10157,'key':6,'learned':True,
                         'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]}
    _set_known_active_skills(fields,fields['动作目录'])
    class Protection:
        def __init__(self):
            self.started=False; self.sent=[]
            self.guard=SimpleNamespace(epoch=lambda:0)
            self.dispatcher=SimpleNamespace(recovery_pending=lambda:False,dispatch=self.dispatch)
        def dispatch(self,plan): self.sent.append(plan); return SimpleNamespace(sent=True,reason='fake_sent')
        def start(self): self.started=True; return True
        def stop(self): self.started=False; return True,'fake_stopped'
        def observe_frame(self,*args,**kwargs): return True
        def preflight(self,binding): return object(),'fake_preflight'
        def recheck(self,permit): return True,'fake_recheck'
    class Lease:
        def acquire(self): return True
        def close(self): pass
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.active=None
        def exists(self): return self.active is not None
        def seal(self,decision,request_id=None): self.active=request_id or 'maintenance'; return True
        def mark_input_calling(self,request_id): return self.active==request_id
        def mark_input_outcome(self,request_id,outcome,reason): return self.active==request_id
        def resolve(self,request_id,status,receipt):
            if self.active!=request_id: return False
            self.active=None; return True
        def clear(self): return True
    protection=Protection()
    monkeypatch.setattr(module,'InputProtection',lambda:protection)
    monkeypatch.setattr(module,'MaintenanceLease',Lease)
    monkeypatch.setattr(module,'PendingJournal',Journal)
    w=Workbench(tmp_path,observe=False); w.dispatch_mode='manual'; w.workspace.data={'maintenance':{'MAGE':config}}; w.workspace.saved=copy.deepcopy(w.workspace.data); w.current_class='MAGE'; w.browse='MAGE'; w.refresh_plans(); w.workspace.saved=copy.deepcopy(w.workspace.data)
    maintenance_index=next(i for i,plan in enumerate(w.plans) if plan[0]=='增益与紧急')
    w.plan_tree.setCurrentIndex(w.plan_model.index(maintenance_index,0))
    w.maintenance_start.click()
    assert w.maintenance_run.phase=='ARMED' and w.maintenance_active and protection.started
    class Observer:
        def __init__(self): self.events=queue.Queue(); self.stop_event=threading.Event(); self.latest=('OBSERVING','正常',fields); self.thread=None
        def stop(self): self.stop_event.set()
    # 首次派发前刷新观察帧时间：隔离构建环境下，本测试从 stamp 构造到首次 poll 可能超过
    # 0.5 秒新鲜度窗口，固定 stamp 会被判过期导致派发被阻断（后续两处派发已有同类刷新）。
    fresh_stamp=time.monotonic()
    fields['采集帧身份']['observed_at']=fresh_stamp
    fields['观察帧时间']=fresh_stamp
    fields['光环观察'][0]['observed_at']=fresh_stamp
    fields['配置观察'][0]['observed_at']=fresh_stamp
    w.observer=Observer(); w.observer.events.put(w.observer.latest); w.poll()
    assert w.maintenance_run.phase=='LOCKED' and w.maintenance_input_sent and len(protection.sent)==1
    assert '已发送' in w.maintenance_status.text() or '发送' in w.maintenance_status.text()
    receipt_stamp=time.monotonic(); receipt_fields=copy.deepcopy(fields)
    receipt_fields['采集帧身份'].update(tick=42,observed_at=receipt_stamp); receipt_fields['观察帧时间']=receipt_stamp
    receipt_fields['施法事件观察']={'序号':9,'身份版本':2,'事件':[
        {'序号':8,'类型':3,'技能ID':10157,'施法身份':91},
        {'序号':9,'类型':8,'技能ID':10157,'施法身份':91}]}
    w.observer.latest=('OBSERVING','正常',receipt_fields); w.observer.events.put(w.observer.latest); w.poll()
    assert w.maintenance_active and w.maintenance_run.phase=='ARMED' and not w.maintenance_input_sent
    assert len(protection.sent)==1 and '等待 750 毫秒' in w.maintenance_status.text()
    refreshed_stamp=time.monotonic(); refreshed_fields=copy.deepcopy(receipt_fields)
    refreshed_fields['采集帧身份'].update(tick=43,observed_at=refreshed_stamp); refreshed_fields['观察帧时间']=refreshed_stamp
    refreshed_fields['配置观察'][0].update(value=True,observed_at=refreshed_stamp)
    w.maintenance_retry_at=refreshed_stamp-0.01
    w.observer.latest=('OBSERVING','正常',refreshed_fields); w.observer.events.put(w.observer.latest); w.poll()
    assert len(protection.sent)==1 and w.maintenance_run.phase=='ARMED'
    w.stop_maintenance('测试完成')
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_qt_maintenance_intent_is_not_cleared_by_workbench_focus(app,tmp_path):
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False); w.maintenance_active=True; w.maintenance_run.phase='ARMED'
    w._focus_disarms(None,SimpleNamespace(window=lambda:w))
    assert w.maintenance_active and w.maintenance_run.phase=='ARMED'
    w.maintenance_active=False; w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_qt_priority_apl_remains_armed_when_workbench_gets_focus(app,tmp_path):
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False); w.priority_active=True; w.priority_run.phase='ARMED'; w.dispatch_kind='priority'
    w._focus_disarms(None,SimpleNamespace(window=lambda:w))
    assert w.priority_active and w.priority_run.phase=='ARMED'
    w.stop_priority('测试完成'); w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_qt_priority_inspector_shows_list_candidate_and_row_reasons(app,tmp_path):
    import time
    from qt_prototype.workbench import Workbench
    w=Workbench(tmp_path,observe=False)
    rows={1:{'spellID':101,'enabled':False},2:{'spellID':102,'enabled':True}}
    w.selected=('优先级推荐','MAGE:base','single',rows)
    w.latest_fields={'观察帧时间':time.monotonic(),'战斗':1,'移动':0,'环境观察原始页':{0:2,2:12*64+12,3:0,10:0},
                     '动作目录':[{'kind':'spell','id':102,'key':6,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}],
                     'CDM观察':[]}
    _set_known_active_skills(w.latest_fields,w.latest_fields['动作目录'])
    w.update_strategy_preview(rows[2])
    text=w.strategy_preview.text()
    assert '第 2 项' in text and 'ID 102' in text and '预览不代表目标选择' in text
    w.close()


@pytest.mark.parametrize('terminal_kind,receipt_epoch,should_resume',[(8,1,True),(9,1,True),(8,2,False)])
@pytest.mark.parametrize('trigger',['edge','combat'])
def test_qt_priority_continues_only_after_exact_cast_terminal(app,tmp_path,monkeypatch,terminal_kind,receipt_epoch,should_resume,trigger):
    import copy,time
    import qt_prototype.workbench as module
    from types import SimpleNamespace
    class Dispatcher:
        def __init__(self): self.sent=[]
        def recovery_pending(self): return False
        def dispatch(self,plan): self.sent.append(plan); return SimpleNamespace(sent=True,reason='fake_sent')
    class Protection:
        def __init__(self): self.started=False; self.dispatcher=Dispatcher(); self.permit=SimpleNamespace(foreground=SimpleNamespace(hwnd=7)); self.guard=SimpleNamespace(epoch=lambda:1)
        def start(self): self.started=True; return True
        def stop(self): self.started=False; return True,'fake_stopped'
        def configure_semi_auto(self,key): pass
        def observe_frame(self,*args,**kwargs): return True
        def preflight(self,binding): return self.permit,'fake_preflight'
        def recheck(self,permit): return True,'fake_recheck'
    class Lease:
        def acquire(self): return True
        def close(self): pass
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.active=None; self.resolved=[]
        def exists(self): return self.active is not None
        def seal(self,decision,request_id=None): self.active=request_id or 'maintenance'; return True
        def mark_input_calling(self,request_id): return self.active==request_id
        def mark_input_outcome(self,request_id,outcome,reason): return self.active==request_id
        def resolve(self,request_id,status,receipt):
            if self.active!=request_id: return False
            self.resolved.append(status); self.active=None; return True
        def clear(self): return True
    protection=Protection(); current_epoch=[1]; protection.guard.epoch=lambda:current_epoch[0]; monkeypatch.setattr(module,'InputProtection',lambda:protection)
    monkeypatch.setattr(module,'MaintenanceLease',Lease); monkeypatch.setattr(module,'PendingJournal',Journal)
    w=Workbench(tmp_path,observe=False); w.app_settings['diagnostic_manual_receipt_guard']=True
    w.app_settings['continue_dispatch_on_problem']=False
    w.current_class='PALADIN'
    stamp=time.monotonic(); rows={1:{'spellID':20271,'enabled':True,'behavior':{'trigger':trigger}}}
    if trigger=='edge': rows[1]['strategies']={1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}
    w.workspace.data={'apl':{'custom':{'PALADIN':{'single':rows}}},'enabledPlans':{'apl':{'single':True}},'selectedPlans':{'apl':'single'}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.selected=('优先级推荐','PALADIN:base','single',rows)
    fields={'采集帧身份':{'session':3,'tick':41,'observed_at':stamp,'bounds':(0,0,100,100)},'观察帧时间':stamp,
            '环境观察原始页':{0:0,10:0},'职业':2,'玩家存活':1,'战斗':0 if trigger=='edge' else 1,'施法':0,'目标存在':0,
            '游戏派发控制':{'quality':'VALID','permission':True,'signal':True,'mode':'manual','intent':True,'gate':1,'revision':1},
            '施法事件观察':{'序号':4,'事件':[],'身份版本':2},
            '当前精确技能资格':{20271:True},'动作目录':[{'kind':'spell','id':20271,'key':6,'learned':True,
                'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}],'CDM观察':[]}
    _set_known_active_skills(fields,fields['动作目录'])
    w.observer=SimpleNamespace(thread=None,start=lambda:None,stop=lambda:None,latest=('OBSERVING','ok',fields))
    w.arm_priority_once(); assert w.priority_run.phase=='ARMED' and protection.started
    w.tick_priority(fields,fields['动作目录'])
    assert w.priority_run.phase=='LOCKED' and len(protection.dispatcher.sent)==1
    assert '未关联' in w.priority_status.text()
    started={'序号':5,'类型':3,'技能ID':20271,'施法身份':71}
    fields['施法事件观察']={'序号':5,'事件':[started],'身份版本':2}
    w.tick_priority(fields,fields['动作目录'])
    assert w.priority_receipt.state=='PENDING'
    current_epoch[0]=receipt_epoch
    terminal={'序号':6,'类型':terminal_kind,'技能ID':20271,'施法身份':71}
    fields['施法事件观察']={'序号':6,'事件':[started,terminal],'身份版本':2}
    w.tick_priority(fields,fields['动作目录'])
    if should_resume:
        assert w.priority_active and w.priority_run.phase=='ARMED'
        assert w.maintenance_journal.active is None and w.priority_retry_at is not None
        assert w.maintenance_journal.resolved==(['SUCCEEDED'] if terminal_kind==8 else ['FAILED'])
        assert w.priority_usage_counts=={}
        if trigger=='edge':
            assert (('priority','PALADIN','single','apl',1) in w.priority_trigger_policy.consumed) is (terminal_kind==8)
        else:
            assert w.priority_trigger_policy.combat_consumed.get(('priority','PALADIN','single','apl',1))==(1 if terminal_kind==8 else None)
    else:
        assert not w.priority_active and w.priority_run.phase=='LOCKED'
        assert not w.priority_input_sent and w.priority_receipt.state=='AMBIGUOUS'
        assert w.priority_receipt.failure_code=='MANUAL_INPUT_CHANGED'
        assert w.maintenance_journal.exists() and not w.maintenance_journal.resolved
        assert ('priority',1) not in w.priority_trigger_policy.consumed
        assert ('priority',1) not in w.priority_trigger_policy.combat_consumed
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()


def test_qt_priority_unknown_input_result_stops_without_resend(app,tmp_path):
    from types import SimpleNamespace
    from maintenance_dispatch import SingleAttempt
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def exists(self): return True
    class Audit:
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.maintenance_journal=Journal(); w.priority_active=True
    w.priority_audit=Audit()
    w.priority_run=SingleAttempt(); w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.attempted_spell_id=10157; w.priority_run.attempted_row_index=1
    w.priority_run.external_call_started=True
    w.priority_input_sent=True
    w.priority_retry_at=0.0
    result=w.retry_unconfirmed_dispatch('超时无回执')
    assert result is False and not w.priority_active
    assert w.priority_run.phase=='LOCKED' and w.priority_run.external_call_started
    assert w.priority_retry_at is None
    assert not w.priority_input_sent
    assert '不重发' in w.priority_status.text()
    event_count=len(w.priority_audit.events)
    w.tick_priority({},[])
    assert len(w.priority_audit.events)==event_count
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_qt_priority_executes_skill_group_steps_under_exact_receipts(app,tmp_path,monkeypatch):
    import copy,queue,threading,time
    import qt_prototype.workbench as module
    from types import SimpleNamespace
    class Dispatcher:
        def __init__(self): self.sent=[]
        def recovery_pending(self): return False
        def dispatch(self,plan): self.sent.append(plan); return SimpleNamespace(sent=True,reason='fake_sent')
    class Protection:
        def __init__(self): self.started=False; self.dispatcher=Dispatcher(); self.permit=SimpleNamespace(foreground=SimpleNamespace(hwnd=7)); self.guard=SimpleNamespace(epoch=lambda:1)
        def start(self): self.started=True; return True
        def stop(self): self.started=False; return True,'fake_stopped'
        def configure_semi_auto(self,key): pass
        def observe_frame(self,*args,**kwargs): return True
        def preflight(self,binding): return self.permit,'fake_preflight'
        def recheck(self,permit): return True,'fake_recheck'
    class Lease:
        def acquire(self): return True
        def close(self): pass
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.active=None
        def exists(self): return self.active is not None
        def seal(self,decision,request_id=None): self.active=request_id or 'maintenance'; return True
        def mark_input_calling(self,request_id): return self.active==request_id
        def mark_input_outcome(self,request_id,outcome,reason): return self.active==request_id
        def resolve(self,request_id,status,receipt):
            if self.active!=request_id: return False
            self.active=None; return True
        def clear(self): return True
    protection=Protection(); monkeypatch.setattr(module,'InputProtection',lambda:protection)
    monkeypatch.setattr(module,'MaintenanceLease',Lease); monkeypatch.setattr(module,'PendingJournal',Journal)
    w=Workbench(tmp_path,observe=False)
    w.current_class='MAGE'
    stamp=time.monotonic()
    group={'name':'两步组','rounds':1,'steps':{1:{'spellID':101},2:{'spellID':202}},
           'maintain':False,'adoptCurrentCast':False,'exit':'next'}
    rows={1:{'spellID':101,'group':group,'repeatCount':1,'behavior':{'trigger':'edge'},
             'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}}
    w.workspace.data={'apl':{'custom':{'MAGE':{'single':rows}}},'enabledPlans':{'apl':{'single':True}},'selectedPlans':{'apl':'single'}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.selected=('优先级推荐','MAGE:base','single',rows)
    actions=[{'kind':'spell','id':101,'key':6,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}},
             {'kind':'spell','id':202,'key':7,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]
    fields={'采集帧身份':{'session':3,'tick':41,'observed_at':stamp,'bounds':(0,0,100,100)},'观察帧时间':stamp,
            '环境观察原始页':{0:0,10:0},'职业':8,'玩家存活':1,'战斗':0,'施法':0,'目标存在':0,
            '游戏派发控制':{'quality':'VALID','permission':True,'signal':True,'mode':'manual','intent':True,'gate':1,'revision':1},
            '目标代次':9,'施法事件观察':{'序号':4,'事件':[],'身份版本':2},
            '当前精确技能资格':{101:True,202:True},'动作目录':actions,'CDM观察':[]}
    _set_known_active_skills(fields,actions)
    w.observer=SimpleNamespace(thread=None,start=lambda:None,stop=lambda:None,latest=('OBSERVING','ok',fields))
    w.arm_priority_once(); w.tick_priority(fields,actions)
    assert len(protection.dispatcher.sent)==1, w.priority_status.text()
    assert w.priority_group_run is not None and w.priority_group_step_index==1
    started={'序号':5,'类型':3,'技能ID':101,'施法身份':71}
    fields['施法事件观察']={'序号':5,'事件':[started],'身份版本':2}
    w.tick_priority(fields,actions)
    terminal={'序号':6,'类型':8,'技能ID':101,'施法身份':71}
    fields['施法事件观察']={'序号':6,'事件':[started,terminal],'身份版本':2}
    w.tick_priority(fields,actions)
    assert w.priority_active and w.priority_group_run is not None
    assert w.priority_group_run.group_run['step_index']==2
    assert ('priority',1) not in w.priority_trigger_policy.consumed
    assert w.priority_usage_counts=={}
    paused_runner=w.priority_group_run; paused_policy=w.priority_trigger_policy
    w.stop_priority('从工作台开关停止',preserve_group=True)
    assert not w.priority_active and w.priority_group_run is paused_runner
    assert w.priority_group_run.group_run['step_index']==2
    assert w.priority_trigger_policy is paused_policy
    w.latest_fields=fields
    w.update_strategy_preview()
    assert 'ID 202' in w.strategy_preview.text()
    w.arm_priority_once()
    assert w.priority_active and w.priority_group_run is paused_runner
    assert w.priority_group_run.group_run['step_index']==2
    assert w.priority_trigger_policy is paused_policy
    w.priority_retry_at=None
    w.tick_priority(fields,actions)
    assert len(protection.dispatcher.sent)==2, w.priority_status.text()
    assert w.priority_group_step_index==2
    started_second={'序号':7,'类型':3,'技能ID':202,'施法身份':72}
    fields['施法事件观察']={'序号':7,'事件':[started,terminal,started_second],'身份版本':2}
    w.tick_priority(fields,actions)
    terminal_second={'序号':8,'类型':8,'技能ID':202,'施法身份':72}
    fields['施法事件观察']={'序号':8,'事件':[started,terminal,started_second,terminal_second],'身份版本':2}
    w.tick_priority(fields,actions)
    assert w.priority_group_run is None
    assert ('priority','MAGE','single','apl',1) in w.priority_trigger_policy.consumed
    assert w.priority_usage_counts=={}
    w.stop_priority('测试完成'); w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_qt_priority_group_adopts_matching_cast_and_consumes_parent_trigger(app,tmp_path,monkeypatch):
    import copy,time
    import qt_prototype.workbench as module
    from types import SimpleNamespace
    class Dispatcher:
        def __init__(self): self.sent=[]
        def recovery_pending(self): return False
        def dispatch(self,plan): self.sent.append(plan); return SimpleNamespace(sent=True,reason='fake_sent')
    class Protection:
        def __init__(self): self.started=False; self.dispatcher=Dispatcher(); self.permit=SimpleNamespace(foreground=SimpleNamespace(hwnd=7)); self.guard=SimpleNamespace(epoch=lambda:1)
        def start(self): self.started=True; return True
        def stop(self): self.started=False; return True,'fake_stopped'
        def configure_semi_auto(self,key): pass
        def observe_frame(self,*args,**kwargs): return True
        def preflight(self,binding): return self.permit,'fake_preflight'
        def recheck(self,permit): return True,'fake_recheck'
    class Lease:
        def acquire(self): return True
        def close(self): pass
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def __init__(self): self.active=None
        def exists(self): return self.active is not None
        def seal(self,decision,request_id=None): self.active=request_id or 'maintenance'; return True
        def mark_input_calling(self,request_id): return self.active==request_id
        def mark_input_outcome(self,request_id,outcome,reason): return self.active==request_id
        def resolve(self,request_id,status,receipt):
            if self.active!=request_id: return False
            self.active=None; return True
        def clear(self): return True
    protection=Protection(); monkeypatch.setattr(module,'InputProtection',lambda:protection)
    monkeypatch.setattr(module,'MaintenanceLease',Lease); monkeypatch.setattr(module,'PendingJournal',Journal)
    w=Workbench(tmp_path,observe=False); stamp=time.monotonic()
    w.current_class='MAGE'
    group={'name':'沿用首步','rounds':1,'steps':{1:{'spellID':101},2:{'spellID':202}},
           'maintain':False,'adoptCurrentCast':True,'exit':'next'}
    rows={1:{'spellID':101,'group':group,'repeatCount':1,'behavior':{'trigger':'edge'},
             'strategies':{1:{'mode':'use','conditions':{1:{'kind':'combat','value':False}}}}}}
    w.workspace.data={'apl':{'custom':{'MAGE':{'single':rows}}},'enabledPlans':{'apl':{'single':True}},'selectedPlans':{'apl':'single'}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.selected=('优先级推荐','MAGE:base','single',rows)
    actions=[{'kind':'spell','id':101,'key':6,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}},
             {'kind':'spell','id':202,'key':7,'learned':True,'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}]
    started={'序号':5,'类型':4,'技能ID':101,'施法身份':71}
    fields={'采集帧身份':{'session':3,'tick':41,'observed_at':stamp,'bounds':(0,0,100,100)},'观察帧时间':stamp,
            '环境观察原始页':{0:0,10:0},'职业':8,'玩家存活':1,'战斗':0,'施法':0,'目标存在':0,
            '游戏派发控制':{'quality':'VALID','permission':True,'signal':True,'mode':'manual','intent':True,'gate':1,'revision':1},
            '目标代次':9,'施法事件观察':{'序号':5,'事件':[started],'身份版本':2},
            '当前精确技能资格':{101:True,202:True},'动作目录':actions,'CDM观察':[]}
    _set_known_active_skills(fields,actions)
    w.cast_history.observe(fields,stamp)
    w.observer=SimpleNamespace(thread=None,start=lambda:None,stop=lambda:None,latest=('OBSERVING','ok',fields))
    w.arm_priority_once(); w.tick_priority(fields,actions)
    assert protection.dispatcher.sent==[]
    assert w.priority_group_run is not None and w.priority_group_run.group_run['adopted_cast']['cast_token']==71, w.priority_status.text()
    assert ('priority','MAGE','single','apl',1) not in w.priority_trigger_policy.consumed

    terminal={'序号':6,'类型':8,'技能ID':101,'施法身份':71}
    stamp2=time.monotonic()
    fields['采集帧身份']={'session':3,'tick':42,'observed_at':stamp2,'bounds':(0,0,100,100)}
    fields['观察帧时间']=stamp2; fields['施法事件观察']={'序号':6,'事件':[started,terminal],'身份版本':2}
    w.cast_history.observe(fields,stamp2); w.observer.latest=('OBSERVING','ok',fields)
    w.tick_priority(fields,actions)
    assert protection.dispatcher.sent==[]
    assert w.priority_group_step_index==2
    assert ('priority','MAGE','single','apl',1) not in w.priority_trigger_policy.consumed
    w.priority_retry_at=None
    w.tick_priority(fields,actions)
    assert len(protection.dispatcher.sent)==1, w.priority_status.text()
    started_second={'序号':7,'类型':3,'技能ID':202,'施法身份':72}
    stamp3=time.monotonic()
    fields['采集帧身份']={'session':3,'tick':43,'observed_at':stamp3,'bounds':(0,0,100,100)}
    fields['观察帧时间']=stamp3
    fields['施法事件观察']={'序号':7,'事件':[started,terminal,started_second],'身份版本':2}
    w.cast_history.observe(fields,stamp3); w.observer.latest=('OBSERVING','ok',fields)
    w.tick_priority(fields,actions)
    terminal_second={'序号':8,'类型':8,'技能ID':202,'施法身份':72}
    stamp4=time.monotonic()
    fields['采集帧身份']={'session':3,'tick':44,'observed_at':stamp4,'bounds':(0,0,100,100)}
    fields['观察帧时间']=stamp4
    fields['施法事件观察']={'序号':8,'事件':[started,terminal,started_second,terminal_second],'身份版本':2}
    w.cast_history.observe(fields,stamp4); w.observer.latest=('OBSERVING','ok',fields)
    w.tick_priority(fields,actions)
    assert w.priority_group_run is None
    assert ('priority','MAGE','single','apl',1) in w.priority_trigger_policy.consumed
    assert w.priority_pending_trigger is None
    w.stop_priority('测试完成'); w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()

def test_priority_combat_transition_resets_only_combat_scoped_counts(app,tmp_path):
    w=Workbench(tmp_path,observe=False)
    w.priority_config=('MAGE','single',{
        1:{'spellID':101,'usagePolicy':'combat'},
        2:{'spellID':102,'usagePolicy':'always'},
    })
    w.priority_usage_counts={1:2,2:3}
    w.priority_combat_session=7; w.priority_combat_state=False
    w.update_priority_combat_lifecycle({'战斗':1,'采集帧身份':{'session':7,'tick':9}})
    assert w.priority_usage_counts=={2:3}
    assert w.priority_combat_state is True and w.priority_combat_session==7
    w.close()

def test_game_config_auto_discovery_and_shortcuts_are_scoped_to_skill_tree(app,tmp_path,monkeypatch):
    import qt_prototype.project_transfer as module
    path=tmp_path/'WTF'/'Account'/'account'/'SavedVariables'/'Tactic Echo Forever.lua'
    path.parent.mkdir(parents=True); path.write_text('TEF_DB = {}',encoding='utf8')
    monkeypatch.setattr(module,'game_roots',lambda configured=None:[tmp_path])
    monkeypatch.setattr(module,'discover_configs',lambda roots:[path])
    qt_root=tmp_path/'qt'; w=Workbench(qt_root,observe=False); w.guard=lambda:True
    imported=[]; w._import_tef_path=lambda value:imported.append(value)
    w.import_original(); assert imported==[str(path)]
    assert len(w.shortcuts)==2 and all(item.context()==Qt.ShortcutContext.WidgetShortcut for item in w.shortcuts)
    w.game_root=str(tmp_path); w.settings.setValue('game/root',w.game_root); w.close()
    restored=Workbench(qt_root,observe=False); assert restored.game_root==str(tmp_path); restored.close()

def test_observation_stop_discards_old_frames_and_disarms_pending_experiment(app,tmp_path):
    import queue, threading
    class Thread:
        def __init__(self): self.running=True
        def is_alive(self): return self.running
        def join(self,timeout=None): self.running=False
    class Observer:
        def __init__(self): self.events=queue.Queue(); self.stop_event=threading.Event(); self.thread=Thread(); self.started=0
        def stop(self): self.stop_event.set(); self.thread.running=False
        def start(self): self.stop_event.clear(); self.thread=Thread(); self.started+=1
    w=Workbench(tmp_path,observe=False); observer=Observer(); observer.events.put(('VALID','old',{})); w.observer=observer
    w.maintenance_run.phase='ARMED'; w.toggle_observation()
    assert observer.stop_event.is_set() and observer.events.empty() and w.maintenance_run.phase=='STOPPED'
    assert w.state.text().startswith('观察已停止') and '实时职业 未知' in w.state.toolTip()
    w.toggle_observation(); assert observer.started==1 and not observer.stop_event.is_set()
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_fresh_apl_workflow_saves_and_restores_two_classes(app,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    w=Workbench(tmp_path,observe=False)
    assert not (tmp_path/'workspace.json').exists() and w.workspace.data is not None
    w.class_box.setCurrentIndex(w.class_box.findData('MAGE'))
    assert w.selected[:3]==('优先级推荐','MAGE:base','single')
    apl=[p for p in w.plans if p[0]=='优先级推荐']
    assert [p[2] for p in apl]==['single','multi','third']
    assert all(not p[3] for p in apl) and w.workspace.data['enabledPlans']['apl']=={'single':True,'multi':False,'third':False}
    for sid in (116,133,5143): w.add_skill(sid,None)
    assert [r['spellID'] for r in w.selected[3].values()]==[116,133,5143]
    assert w.plan_model.item(w.plan_tree.currentIndex().row()).text().endswith('(3)')
    w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    def answer(self):
        self.result_condition={'kind':'combat','value':False}
        return self.DialogCode.Accepted
    monkeypatch.setattr(ConditionDialog,'exec',answer)
    w.add_condition('use'); w.add_condition('skip')
    w.strategy_tree.setCurrentIndex(w._condition_index_for_path((1,1)))
    def edit(self):
        self.result_condition={'kind':'combat','value':True}
        return self.DialogCode.Accepted
    monkeypatch.setattr(ConditionDialog,'exec',edit)
    w.edit_condition()
    assert w.selected[3][1]['strategies'][1]['conditions'][1]['value'] is True
    w.rows.setCurrentIndex(w._row_index_for_path((3,)))
    w.move_row(-1)
    assert w.reorder_path((1,),(3,),True)
    expected=__import__('copy').deepcopy(w.selected[3])
    monkeypatch.setattr(QInputDialog,'getText',lambda *a,**k:('法师方案',True))
    w.rename_plan(); w.save(); assert not w.workspace.dirty
    assert '已保存' in w.plan_title.text() and '草稿未保存' not in w.plan_title.text()
    w.close()
    restored=Workbench(tmp_path,observe=False)
    restored.class_box.setCurrentIndex(restored.class_box.findData('MAGE'))
    assert restored.workspace.data['planNames']['MAGE']['apl']['single']=='法师方案'
    assert restored.selected[3]==expected and not restored.workspace.dirty
    from maintenance_preview import evaluate_row
    conditioned=next(row for row in restored.selected[3].values() if row['spellID']==116)
    assert evaluate_row(conditioned,{'combat':True})[0] is True
    assert evaluate_row(conditioned,{'combat':False})[0] is False
    assert evaluate_row(conditioned,{'combat':None})[0] is None
    restored.class_box.setCurrentIndex(restored.class_box.findData('PALADIN'))
    assert [p[2] for p in restored.plans if p[0]=='优先级推荐']==['single','multi','third']
    assert restored.workspace.data['apl']['custom']['MAGE']['single']==expected
    restored.save(); restored.close()

def test_inspector_controls_remain_separate_when_advanced_open(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.resize(1180,800); w.show()
    w.class_box.setCurrentIndex(w.class_box.findData('MAGE'))
    w.add_skill(116,None); w.advanced_toggle.setChecked(True); app.processEvents()
    # 策略属性基础表单已并入「高级设置」折叠区：按钮在上，表单字段与高级字段依次在其下。
    controls=(w.advanced_toggle,w.target,w.trigger,w.cd,w.group_name,w.group_rounds,w.scope)
    positions=[control.mapToGlobal(control.rect().topLeft()).y() for control in controls]
    assert positions==sorted(positions)
    for previous,current in zip(controls,controls[1:]):
        assert previous.mapToGlobal(previous.rect().bottomLeft()).y()<current.mapToGlobal(current.rect().topLeft()).y()
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_strategy_properties_fold_into_advanced_settings(app,tmp_path):
    """策略属性表单默认收起在「高级设置」内；按钮改名与策略树标题仅为呈现层，不破坏字段语义。"""
    w=Workbench(tmp_path,observe=False); w.resize(1180,800); w.show()
    assert w.advanced_toggle.text()=='高级' and w.advanced_toggle.toolTip()=='高级设置'
    assert not w.advanced_area.isVisible() and not w.target.isVisible()
    w.advanced_toggle.setChecked(True); app.processEvents()
    assert w.advanced_area.isVisible() and w.target.isVisible() and w.group_name.isVisible()
    w.advanced_toggle.setChecked(False); app.processEvents()
    assert not w.advanced_area.isVisible() and not w.target.isVisible()
    # 策略区常驻标题 + 空态轻量提示（空策略树收起，改显示占位，避免大片空白）。
    from PySide6.QtWidgets import QLabel
    assert w.strategy_empty.isVisible() and not w.strategy_tree.isVisible()
    labels=[label.text() for label in w.findChildren(QLabel)]
    assert '策略条件列表' in labels and any('未添加策略条件' in text for text in labels)
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_new_apl_plan_copy_select_clear_and_undo(app,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QInputDialog,QMessageBox
    w=Workbench(tmp_path,observe=False)
    w.class_box.setCurrentIndex(w.class_box.findData('MAGE'))
    w.add_skill(116,None)
    monkeypatch.setattr(QInputDialog,'getItem',lambda *a,**k:('方案二',True))
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes)
    w.copy_plan()
    expected=__import__('copy').deepcopy(w.workspace.data['apl']['custom']['MAGE']['single'])
    assert w.workspace.data['apl']['custom']['MAGE']['multi']==expected
    index=next(i for i,p in enumerate(w.plans) if p[:3]==('优先级推荐','MAGE:base','multi'))
    w.plan_tree.setCurrentIndex(w.plan_model.index(index,0))
    w.toggle_plan(); w.select_active_plan()
    assert w.workspace.data['enabledPlans']['apl']['multi'] is True
    assert w.workspace.data['selectedPlans']['apl']=='multi'
    w.clear_plan(); assert w.selected[3]=={}
    w.undo(); assert w.selected[3]==expected
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_apl_library_name_is_display_only(app,tmp_path):
    from PySide6.QtGui import QStandardItem
    w=Workbench(tmp_path,observe=False)
    w.class_box.setCurrentIndex(w.class_box.findData('MAGE'))
    item=QStandardItem('寒冰箭 · 116 · 动作栏')
    item.setData({'kind':'spell','id':116,'name':'寒冰箭','source':'actionbar_spell'},Qt.ItemDataRole.UserRole)
    w.library_model.appendRow(item)
    w.add_skill(116,None)
    assert w.row_model.item(0,0).text()=='寒冰箭 / 116'
    assert w.selected[3][1]=={'spellID':116,'enabled':True}
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_strategy_action_buttons_stay_outside_the_scroll_area(app,tmp_path):
    from PySide6.QtWidgets import QPushButton, QScrollArea
    w=Workbench(tmp_path,observe=False)
    labels={button.text() for button in w.strategy_actions.findChildren(QPushButton)}
    # 折叠按钮已由 QToolButton 改为 QPushButton（与同行同宽度口径），一并纳入集合。
    assert labels=={'高级','探测','使用','跳过','添加','编辑','删除','撤销','保存'}
    # 完整语义保留在 tooltip。
    tips={button.text():button.toolTip() for button in w.strategy_actions.findChildren(QPushButton)}
    assert tips['高级']=='高级设置' and tips['探测']=='探测预览' and tips['保存']=='保存策略'
    # 撤销／保存与其它策略按钮同高（不再用偏小的 compact），视觉更整齐。
    heights={button.text():button.height() for button in w.strategy_actions.findChildren(QPushButton)}
    assert heights['撤销']==heights['保存']==heights['使用']
    for button in w.strategy_actions.findChildren(QPushButton):
        node=button.parentWidget()
        while node is not None and node is not w:
            assert not isinstance(node,QScrollArea)
            node=node.parentWidget()
    assert w.strategy_actions.parentWidget() is not None
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_hud_uses_running_saved_plan_during_receipt_wait(app,tmp_path):
    import copy
    w=Workbench(tmp_path,observe=False)
    w.current_class='MAGE'; w.priority_active=True; w.dispatch_kind='priority'
    rows={1:{'spellID':10157}}
    w.priority_config=('MAGE','single',copy.deepcopy(rows),'MAGE:base')
    w.selected=('优先级推荐','MAGE','third',{1:{'spellID':10220}})
    w.priority_retry_at=9999999999
    captures=[]
    class Recommendation:
        def refresh(self,fields,now,identity,selected_rows,*args):
            captures.append(copy.deepcopy(selected_rows))
            return {'status':'CANDIDATE','candidate':{'spellID':10157},'rows':[]}
    w.hud_recommendation=Recommendation()
    for tick in range(5):
        fields={'观察帧时间':10+tick*.1,'采集帧身份':{'session':1,'tick':tick}}
        assert w._hud_recommendation_report(fields,10+tick*.1)['candidate']['spellID']==10157
    assert captures==[rows]*5
    assert w.priority_config[2]==rows
    w.priority_active=False; w.close()


def test_pending_receipt_never_shows_review_banner(app,tmp_path):
    """全部豁免口径：回执 pending 不再弹“待人工核查”横幅、不显示手动解锁按钮，
    即使关闭 continue_dispatch_on_problem 也不要求用户介入——永不因回执暂停。"""
    from maintenance_journal import PendingJournal
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    w.maintenance_journal.path.write_text(json.dumps({'version':2,'history':[],'active':{
        'request_id':'waiting','status':'PENDING','stage':'INPUT_UNKNOWN','spellID':20271,
        'source':'priority','input_outcome':'INTERFACE_ACCEPTED_GAME_PENDING'}}),encoding='utf8')
    w.priority_active=True; w.sync_dispatch_toggle()
    assert w.pending_lock_banner.isHidden()
    assert w.pending_lock_action.isHidden()
    w.priority_active=False
    w.priority_receipt.failure_code='OTHER_CAST_START_SPELL'
    w.priority_receipt.reason='在途期间观察到其他施法起手'
    w.sync_dispatch_toggle()
    assert w.pending_lock_banner.isHidden()
    assert w.pending_lock_action.isHidden()
    # 账本留证仍在、可查证，只是不再要求人工介入。
    assert w.maintenance_journal.exists()
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_review_keeps_pending_listener_without_repeating_timeout(app,tmp_path):
    from receipt_matcher import Attempt
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=False
    class Journal:
        def unconfirmed_spell_ids(self):return set()
        def exists(self): return True
    class Audit:
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    w.maintenance_journal=Journal(); w.priority_audit=Audit(); w.priority_active=True
    w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.external_call_started=True; w.priority_input_sent=True
    assert w.priority_receipt.begin(Attempt('晚到',7,2019,20116,100))
    w.retry_unconfirmed_dispatch('其他技能介入，无本次终态',2021)
    assert not w.priority_active and w.priority_input_sent
    assert w.priority_run.phase=='LOCKED' and w.maintenance_journal.exists()
    count=len(w.priority_audit.events)
    w.wait_or_retry_unconfirmed_dispatch(2021,{})
    assert len(w.priority_audit.events)==count
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_legacy_base_conditions_editable_but_not_creatable_in_both_editors(app):
    from qt_prototype.inline_condition import InlineCondition
    for kind in ('usable','range','cooldown'):
        dialog=ConditionDialog(None)
        assert dialog.kind.findData(kind)<0
        old={'kind':kind,'value':False}
        dialog=ConditionDialog(None,old)
        assert dialog.kind.currentData()==kind
        dialog.accept_checked()
        assert dialog.result_condition==old
        editor=InlineCondition(old,lambda value:None)
        assert editor.kind.currentData()==kind
        assert editor.condition==old
        # 职业身份未知时连击点条件在新建菜单中禁用，不再作为完全未接入项隐藏。
        combo=editor.kind.findData('comboPoints')
        assert combo>=0 and not editor.kind.model().item(combo).isEnabled()


def test_new_learned_requires_other_id_but_legacy_self_condition_survives():
    from condition_capabilities import validate_editor_identity,legacy_qualification_notes
    for condition in ({'kind':'learned','value':True},{'kind':'learned','value':True,'spellID':10157}):
        with pytest.raises(ValueError): validate_editor_identity(condition,10157)
        validate_editor_identity(condition,10157,condition)
    validate_editor_identity({'kind':'learned','value':False,'spellID':10220},10157)
    row={'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'cooldown','value':True},2:{'kind':'range','value':True}}}}}
    before=__import__('copy').deepcopy(row)
    notes=legacy_qualification_notes(row)
    assert any('冲突' in note for note in notes)
    assert any('不等价' in note for note in notes)
    assert row==before


def test_both_editors_enforce_other_learned_spell(app,monkeypatch):
    from qt_prototype.inline_condition import InlineCondition
    from PySide6.QtWidgets import QMessageBox
    warnings=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:warnings.append(args[-1]))
    dialog=ConditionDialog(None,parent_spell_id=10157)
    dialog.kind.setCurrentIndex(dialog.kind.findData('learned'))
    dialog.identity.setText('10157'); dialog.accept_checked()
    assert dialog.result_condition is None and warnings
    dialog.identity.setText('10220'); dialog.accept_checked()
    assert dialog.result_condition['spellID']==10220
    changed=[]
    editor=InlineCondition({'kind':'moving','value':True},changed.append,parent_spell_id=10157)
    editor.kind.setCurrentIndex(editor.kind.findData('learned'))
    editor.value.setCurrentIndex(0); editor.identity.setText('10157'); editor.apply()
    assert not changed and '其他技能' in editor.message.text()
    editor.identity.setText('10220'); editor.apply()
    assert changed[-1]['kind']=='learned' and changed[-1]['spellID']==10220


def test_spellbook_reload_once_per_ap_session(app,tmp_path,monkeypatch):
    import queue,threading,time
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    w.game_root=str(tmp_path)
    reloaded=[]
    monkeypatch.setattr(w.assets,'load_probe_data',lambda:reloaded.append(True))
    w.observer=SimpleNamespace(events=queue.Queue(),stop_event=threading.Event())
    for session in (7,7,8):
        fields={'职业':2,'观察帧时间':time.monotonic(),
                '采集帧身份':{'session':session,'tick':1},'动作目录':[]}
        w.observer.events.put(('OBSERVING','测试',fields));w.poll()
    assert len(reloaded)==2
    assert '法术书属性诊断' in w.latest_fields
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data)
    w.observer=None;w.close()


def test_attack_state_confirmation_does_not_mark_spell_success(app,tmp_path,monkeypatch):
    from types import SimpleNamespace
    from attack_confirmation import AttackConfirmation
    from maintenance_journal import PendingJournal
    import qt_prototype.workbench as module
    w=Workbench(tmp_path,observe=False)
    w.dispatch_kind='priority';w.priority_request_id='attack';w.priority_receipt.state='PENDING'
    w.priority_run.attempted_spell_id=6603;w.priority_run.external_call_started=True
    w.priority_run.input_outcome='INTERFACE_ACCEPTED_GAME_PENDING';w.priority_input_sent=True
    before={'观察帧时间':100,'采集帧身份':{'session':7,'tick':10},'目标代次':4,
            '目标存在':1,'目标敌对':1,'目标存活':1,'自动攻击状态':False,'自动攻击状态来源':'PUBLIC'}
    w.attack_confirmation=AttackConfirmation();assert w.attack_confirmation.arm('attack',before,100)
    w.maintenance_journal=PendingJournal(tmp_path/'attack.json')
    w.maintenance_journal.path.write_text(json.dumps({'version':2,'history':[],'active':{
        'request_id':'attack','status':'PENDING','stage':'INPUT_UNKNOWN','spellID':6603,
        'source':'priority','session':7,'tick':10,'input_outcome':'INTERFACE_ACCEPTED_GAME_PENDING'}}),encoding='utf8')
    events=[];w.priority_audit=SimpleNamespace(write=lambda name,**data:events.append((name,data)) or True)
    monkeypatch.setattr(module.time,'monotonic',lambda:100.1)
    after=dict(before,观察帧时间=100.1,采集帧身份={'session':7,'tick':11},自动攻击状态=True)
    history=__import__('copy').deepcopy(w.cast_history.__dict__)
    assert w._confirm_auto_attack(after,True)
    assert not w.maintenance_journal.exists() and not w.priority_input_sent
    assert w.cast_history.__dict__==history
    assert events[0][0]=='priority_auto_attack_state_confirmed'
    assert w.priority_receipt.state=='IDLE'
    w.close()


def test_problem_button_and_archive_window_do_not_clear_journal(app,tmp_path):
    from qt_prototype.issue_window import IssueWindow
    w=Workbench(tmp_path,observe=False)
    w.issue_collector.ingest({'event':'priority_attempt_unconfirmed','spellID':6603,'reason':'待核查','request_id':'r'})
    w.update_issue_count();assert '1' in w.issue_button.text()
    before=w.maintenance_journal.snapshot()
    dialog=IssueWindow(w.issue_collector,lambda:None,w)
    assert dialog.table.rowCount()==1
    dialog.archive()
    assert w.issue_collector.counts()==(0,0) and w.maintenance_journal.snapshot()==before
    dialog.close();w.close()


def test_proven_rejection_clears_only_pending_journal_without_success_or_progress(app,tmp_path):
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    decision=SimpleNamespace(spell_id=10157,token=6,session=3,tick=12,observed_at=10.,control_revision=4,row_index=1,source='priority',event_baseline=81)
    assert w.maintenance_journal.seal(decision,'r') and w.maintenance_journal.mark_input_calling('r')
    assert w.maintenance_journal.mark_input_outcome('r','INTERFACE_REJECTED_BEFORE_NATIVE_CALL','unsupported_key:TEST')
    w.priority_active=True;w.priority_run.phase='LOCKED';w.priority_run.attempted=True
    w.priority_run.external_call_started=True;w.priority_run.attempted_spell_id=10157
    w.priority_run.input_outcome='INTERFACE_REJECTED_BEFORE_NATIVE_CALL';w.priority_run.input_reason='unsupported_key:TEST'
    w.priority_run.input_outcome_persisted=True
    w.priority_request_id='r';w.priority_audit=w._session_log(tmp_path/'priority-audit')
    history=__import__('copy').deepcopy(w.cast_history.__dict__)
    assert w.retry_unconfirmed_dispatch('接口拒绝')
    assert w.priority_active and w.priority_run.phase=='ARMED' and not w.maintenance_journal.exists()
    assert w.cast_history.__dict__==history
    assert w.issue_collector.snapshot()['issues'][0]['category']=='CONFIGURATION'
    w.priority_active=False;w.close()

def test_failed_native_rejection_settlement_preserves_pending_and_issue(app,tmp_path,monkeypatch):
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    decision=SimpleNamespace(spell_id=10157,token=6,session=3,tick=12,observed_at=10.,control_revision=4,row_index=1,source='priority',event_baseline=81)
    assert w.maintenance_journal.seal(decision,'r') and w.maintenance_journal.mark_input_calling('r')
    assert w.maintenance_journal.mark_input_outcome('r','INTERFACE_REJECTED_BEFORE_NATIVE_CALL','unsupported_key:TEST')
    w.priority_run.input_outcome='INTERFACE_REJECTED_BEFORE_NATIVE_CALL'
    w.priority_run.input_outcome_persisted=True;w.priority_run.input_reason='unsupported_key:TEST'
    w.priority_run.attempted_spell_id=10157
    log=w._session_log(tmp_path/'priority-audit')
    w.issue_collector.ingest({'event':'priority_attempt_unconfirmed','request_id':'r','reason':'待核查'})
    monkeypatch.setattr(w.maintenance_journal,'resolve_rejected_before_native',lambda *args:False)
    assert not w.settle_rejected_interface(w.priority_run,log,'r','priority')
    assert w.maintenance_journal.exists()
    assert all(not i['resolved'] for i in w.issue_collector.snapshot()['issues'])
    w.close()


def test_unknown_receipt_keeps_apl_active_without_progress_or_repeating_spell(app,tmp_path):
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    from receipt_matcher import Attempt
    import copy,time
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    rows={1:{'spellID':2495},2:{'spellID':20925}}
    w.priority_config=('PALADIN','single',rows);w.dispatch_kind='priority';w.priority_active=True
    w.priority_request_id='r';w.priority_input_sent=True
    w.priority_run.input_outcome='INTERFACE_ACCEPTED_GAME_PENDING';w.priority_run.input_outcome_persisted=True
    w.priority_run.external_call_started=True;w.priority_run.attempted=True;w.priority_run.attempted_spell_id=2495
    w.priority_audit=w._session_log(tmp_path/'priority-audit')
    decision=SimpleNamespace(spell_id=2495,token=1,session=7,tick=10,observed_at=time.monotonic(),control_revision=1,row_index=1,source='priority',event_baseline=974)
    assert w.maintenance_journal.seal(decision,'r') and w.maintenance_journal.mark_input_calling('r')
    assert w.maintenance_journal.mark_input_outcome('r','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert w.priority_receipt.begin(Attempt('r',7,974,2495,time.monotonic()))
    w.priority_receipt.observe(7,[{'sequence':975,'kind':9,'spellID':2495,'castToken':678}],True,True,2,975,
        unstarted_terminal_allowed=False,observed_at=w.priority_receipt.pending.issued_at+.183)
    assert w.priority_receipt.failure_code=='UNSTARTED_TERMINAL_UNATTRIBUTABLE'
    before=copy.deepcopy(w.cast_history.__dict__)
    assert w.retry_unconfirmed_dispatch('人工变化，失败没有起手身份',975,allow_review=True)
    assert w.priority_active and not w.priority_input_sent and w.priority_run.phase=='ARMED'
    assert not w.maintenance_journal.exists() and w.maintenance_journal.unconfirmed_spell_ids()=={2495}
    assert before==w.cast_history.__dict__
    assert not w.issue_collector.snapshot()['issues'][0]['resolved']
    w.priority_active=False;w.close()


def test_unknown_group_step_credited_by_dispatch_not_restarted(app,tmp_path):
    """方案1（免回执推进）：已发送且接口接受的未决步骤按派发次数计入，不整组回退。

    寒冰二连的核心：step1 寒冰箭 repeatCount=2，step2 冰枪术。
    这里验证一次未决只把当前 step 计入一次（不回退到第一步、不清额度）。
    """
    from maintenance_journal import PendingJournal
    from list_loop import ListLoopRun
    from types import SimpleNamespace
    import time
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    w=Workbench(tmp_path,observe=False)
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    group={'name':'寒冰二连','rounds':1,'steps':{1:{'spellID':101,'repeatCount':2,'usagePolicy':'combat'},
        2:{'spellID':202,'repeatCount':1,'usagePolicy':'combat'}},'maintain':False,'adoptCurrentCast':False,'exit':'next'}
    rows={1:{'spellID':101,'group':group,'repeatCount':1,'usagePolicy':'always'}}
    runner=ListLoopRun();assert runner.arm(rows,'none')
    runner.group_run={**group,'parent_index':1,'round':1,'step_index':1,'step_successes':0,
        'successful_steps':0,'target_generation':7,'event_sequence':974,'adopted_cast':None}
    runner.combat_used.add(('group',1,1))
    w.priority_active=True;w.dispatch_kind='priority';w.priority_request_id='r'
    w.priority_config=('MAGE','single',rows)
    w.priority_group_run=runner;w.priority_group_index=1;w.priority_group_step_index=1
    w.priority_run.input_outcome='INTERFACE_ACCEPTED_GAME_PENDING';w.priority_run.input_outcome_persisted=True
    w.priority_run.external_call_started=True;w.priority_run.attempted=True;w.priority_run.attempted_spell_id=101
    w.priority_audit=Audit()
    decision=SimpleNamespace(spell_id=101,token=1,session=7,tick=10,observed_at=time.monotonic(),control_revision=1,row_index=1,source='priority',event_baseline=974)
    assert w.maintenance_journal.seal(decision,'r') and w.maintenance_journal.mark_input_calling('r')
    assert w.maintenance_journal.mark_input_outcome('r','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert w.retry_unconfirmed_dispatch('回执未知',975,allow_review=True)
    # 仍在 step1（repeatCount=2 未满），但已计入 1 次成功——不是整组重来归零。
    assert w.priority_group_run is runner and runner.group_run['step_index']==1
    assert runner.group_run['step_successes']==1 and runner.group_run['successful_steps']==1
    assert ('group',1,1) in runner.combat_used and runner.phase=='ARMED'
    assert w.priority_group_index==1 and w.priority_group_step_index is None
    assert w.priority_active and runner.last_group_terminal is None
    assert any(name=='priority_group_step_credited_on_dispatch' for name,_ in w.priority_audit.events)
    w.priority_active=False;w.close()


def test_two_unconfirmed_dispatches_advance_frost_bolt_to_ice_lance(app,tmp_path):
    """方案1核心回归：寒冰箭两次未决按派发次数推进到 step2 冰枪术，不再卡在 step1。"""
    from list_loop import ListLoopRun
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    w=Workbench(tmp_path,observe=False)
    w.priority_group_consumed=set()
    group={'name':'寒冰二连','rounds':1,'steps':{1:{'spellID':10181,'repeatCount':2,'usagePolicy':'always'},
        2:{'spellID':1240047,'repeatCount':1,'usagePolicy':'always'}},'maintain':True,'adoptCurrentCast':False,'exit':'next'}
    rows={1:{'spellID':10181,'group':group,'repeatCount':1,'usagePolicy':'always'}}
    runner=ListLoopRun();assert runner.arm(rows,'none')
    runner.group_run={**group,'parent_index':1,'round':1,'step_index':1,'step_successes':0,
        'successful_steps':0,'target_generation':7,'event_sequence':974,'adopted_cast':None}
    w.priority_group_run=runner;w.priority_group_index=1;w.priority_group_step_index=1
    w.priority_audit=Audit()
    # 第一次派发（寒冰箭）——回执未知，按派发次数计入一次。
    assert w._credit_group_step_on_dispatch('750 毫秒未决') is True
    assert runner.group_run['step_index']==1 and runner.group_run['step_successes']==1
    # 第二次派发（寒冰箭第二发）——再计入一次，repeatCount=2 满足，推进到冰枪术。
    w.priority_group_step_index=1
    assert w._credit_group_step_on_dispatch('750 毫秒未决') is True
    assert runner.group_run['step_index']==2 and runner.group_run['step_successes']==0
    assert w.priority_group_step_index is None and w.priority_group_run is runner
    w.close()


def test_credit_group_step_completes_group_and_settles_policy(app,tmp_path):
    """方案1：推进到最后一步后按与精确成功相同的口径结算组完成与父策略额度。"""
    from list_loop import ListLoopRun
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    w=Workbench(tmp_path,observe=False)
    w.priority_group_consumed=set()
    group={'name':'G','rounds':1,'steps':{1:{'spellID':101,'repeatCount':1,'usagePolicy':'always'},
        2:{'spellID':202,'repeatCount':1,'usagePolicy':'always'}},'maintain':False,'adoptCurrentCast':False,'exit':'next'}
    rows={1:{'spellID':101,'group':group,'repeatCount':1,'usagePolicy':'always'}}
    runner=ListLoopRun();assert runner.arm(rows,'none')
    runner.group_run={**group,'parent_index':1,'round':1,'step_index':2,'step_successes':0,
        'successful_steps':1,'target_generation':7,'event_sequence':974,'adopted_cast':None}
    w.priority_group_run=runner;w.priority_group_index=1;w.priority_group_step_index=2
    w.priority_audit=Audit()
    assert w._credit_group_step_on_dispatch('结果未知') is True
    # 组完成：terminal 落定、父行额度结算、组运行对象清空。
    assert w.priority_group_run is None and w.priority_group_index is None
    assert 1 in w.priority_group_consumed and runner.completed_groups==1
    assert runner.last_group_terminal['finished'] is True
    assert any(name=='priority_group_completed' for name,_ in w.priority_audit.events)
    w.close()


@pytest.mark.parametrize('owner_available',[True,False])
def test_legacy_unknown_migration_needs_exclusive_owner_and_preserves_unknown(app,tmp_path,monkeypatch,owner_available):
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    import qt_prototype.workbench as module
    w=Workbench(tmp_path,observe=False);w.maintenance_journal=PendingJournal(tmp_path/'old.json')
    decision=SimpleNamespace(spell_id=2495,token=1,session=7,tick=10,observed_at=1.,control_revision=1,row_index=1,source='priority',event_baseline=974)
    assert w.maintenance_journal.seal(decision,'old') and w.maintenance_journal.mark_input_calling('old')
    assert w.maintenance_journal.mark_input_outcome('old','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    monkeypatch.setattr(module,'MaintenanceLease',lambda:SimpleNamespace(acquire=lambda:owner_available,close=lambda:None))
    w.collect_legacy_unknown()
    assert w.maintenance_journal.exists() is (not owner_available)
    assert bool(w.maintenance_journal.unconfirmed()) is owner_available
    assert not w.priority_active and not w.maintenance_active
    w.close()


def test_auto_defer_stale_pending_releases_global_lock_when_continue_on_problem(app,tmp_path):
    """全部自动继续：非运行态的未知输入自动留证解除，下次启动不再被待核查挡住。"""
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False);w.maintenance_journal=PendingJournal(tmp_path/'stale.json')
    d=SimpleNamespace(spell_id=6603,token=1,session=7,tick=10,observed_at=1.,control_revision=1,row_index=8,source='priority',event_baseline=974)
    assert w.maintenance_journal.seal(d,'stale') and w.maintenance_journal.mark_input_calling('stale')
    assert w.maintenance_journal.mark_input_outcome('stale','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert w.maintenance_journal.exists()

    w.app_settings['continue_dispatch_on_problem']=False
    assert w._auto_defer_stale_pending() is False
    assert w.maintenance_journal.exists()

    w.app_settings['continue_dispatch_on_problem']=True
    assert w._auto_defer_stale_pending() is True
    assert not w.maintenance_journal.exists()
    unconfirmed=w.maintenance_journal.unconfirmed()
    assert any(r.get('request_id')=='stale' for r in unconfirmed)
    assert not w.priority_active and not w.maintenance_active
    w.close()


def test_auto_defer_stale_pending_keeps_running_receipt_untouched(app,tmp_path):
    """运行中仍在等精确回执：不自动留证，避免破坏在途跟踪。"""
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False);w.maintenance_journal=PendingJournal(tmp_path/'running.json')
    d=SimpleNamespace(spell_id=2495,token=1,session=7,tick=10,observed_at=1.,control_revision=1,row_index=1,source='priority',event_baseline=974)
    assert w.maintenance_journal.seal(d,'running') and w.maintenance_journal.mark_input_calling('running')
    assert w.maintenance_journal.mark_input_outcome('running','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    w.app_settings['continue_dispatch_on_problem']=True
    w.priority_active=True
    assert w._auto_defer_stale_pending() is False
    assert w.maintenance_journal.exists()
    w.close()


def test_auto_defer_stale_pending_releases_inflight_after_auto_pause(app,tmp_path):
    """自动模式脱战暂停后，在途 LOCKED 尝试无人再匹配回执，必须自动留证释放门禁。

    旧实现假设“回执随后仍可能到达”而跳过在途记录，但暂停后
    wait_or_retry_unconfirmed_dispatch 以 priority_active 为前提根本不再运行，
    记录永久卡在 INPUT_UNKNOWN，导致“待核查输入已锁定”横幅和门禁死锁。
    """
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False);w.maintenance_journal=PendingJournal(tmp_path/'inflight.json')
    d=SimpleNamespace(spell_id=2495,token=1,session=7,tick=10,observed_at=1.,control_revision=1,row_index=1,source='priority',event_baseline=974)
    assert w.maintenance_journal.seal(d,'running') and w.maintenance_journal.mark_input_calling('running')
    assert w.maintenance_journal.mark_input_outcome('running','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    w.app_settings['continue_dispatch_on_problem']=True
    w.priority_request_id='running'; w.priority_run.phase='LOCKED'; w.priority_input_sent=True
    w.priority_active=False
    assert w._auto_defer_stale_pending() is True
    assert not w.maintenance_journal.exists()
    assert any(r.get('request_id')=='running' for r in w.maintenance_journal.unconfirmed())
    w.close()


def test_startup_reconciles_deferred_receipts_from_audit(app,tmp_path,monkeypatch):
    """启动时按日志里的公开终态自动结清误留证，不把已知事实丢给人工。"""
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    journal=PendingJournal()
    d=SimpleNamespace(spell_id=2495,token=1,session=7,tick=10,observed_at=1.,control_revision=1,row_index=1,source='priority',event_baseline=974)
    assert journal.seal(d,'r') and journal.mark_input_calling('r')
    assert journal.mark_input_outcome('r','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    assert journal.defer_unconfirmed('r','误留证',{'basis':'AUTO_DEFER_NONRUNNING'})
    folder=tmp_path/'priority-audit';folder.mkdir()
    event={'event':'priority_attempt_resolved','request_id':'r','outcome':'SUCCEEDED',
           'receipt':{'status':'OBSERVED_SUCCEEDED','sequence':80,'spellID':2495,'castToken':4,'kind':8,
                      'basis':'MATCHED_CASTGUID_TERMINAL'}}
    (folder/'session.jsonl').write_text(json.dumps(event)+'\n',encoding='utf-8')
    w=Workbench(tmp_path,observe=False)
    assert not w.maintenance_journal.has_deferred('r')
    assert not w.maintenance_journal.unconfirmed() and not w.maintenance_journal.exists()
    assert PendingJournal().has_deferred('r') is False
    w.close()


def test_legacy_review_write_exception_preserves_lock_and_does_not_crash(app,tmp_path,monkeypatch):
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    import qt_prototype.workbench as module
    w=Workbench(tmp_path,observe=False);w.maintenance_journal=PendingJournal(tmp_path/'old.json')
    d=SimpleNamespace(spell_id=2495,token=1,session=7,tick=10,observed_at=1.,control_revision=1,row_index=1,source='priority',event_baseline=974)
    assert w.maintenance_journal.seal(d,'old') and w.maintenance_journal.mark_input_calling('old')
    assert w.maintenance_journal.mark_input_outcome('old','INTERFACE_ACCEPTED_GAME_PENDING','input_sent')
    monkeypatch.setattr(module,'MaintenanceLease',lambda:SimpleNamespace(acquire=lambda:True,close=lambda:None))
    def fail(*args):raise OSError('模拟转存失败')
    monkeypatch.setattr(w.maintenance_journal,'defer_unconfirmed',fail)
    w.collect_legacy_unknown()
    assert w.maintenance_journal.exists() and not w.maintenance_journal.unconfirmed()
    w.close()


def test_advanced_switches_allow_legacy_true_and_lock_when_supported(app,tmp_path):
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    def select(behavior):
        data={'apl':{'custom':{'MAGE':{'single':{1:{'spellID':10157,'behavior':behavior}}}}},
              'selectedPlans':{'apl':'single'},'enabledPlans':{'apl':{'single':True}}}
        w.workspace.data=copy.deepcopy(data); w.workspace.saved=copy.deepcopy(data); w.refresh_plans()
        plan_index=next(i for i,plan in enumerate(w.plans) if plan[0]=='优先级推荐' and plan[2]=='single')
        w.plan_tree.setCurrentIndex(w.plan_model.index(plan_index,0))
        w.rows.setCurrentIndex(w._row_index_for_path((1,)))
    # 2026-12-11 取消限制后 true/false 都是已支持值，两个开关均可交互。
    select({'preempt':True,'emergency':True,'preemptChannel':True})
    assert w.preempt.isChecked() and w.preempt.isEnabled()
    assert w.emergency.isChecked() and w.emergency.isEnabled()
    select({'preempt':False,'emergency':False})
    assert not w.preempt.isChecked() and w.preempt.isEnabled()
    assert not w.emergency.isChecked() and w.emergency.isEnabled()
    w.close()


def test_arcane_stack_probe_reads_bits_and_logs_only_on_change(app,tmp_path):
    # 【临时探针·验证后删除】验证四格读取、逐级推断与去重日志。
    from qt_prototype.arcane_stack_probe import Probe, read_bits, inferred_stack, describe
    fields={'奥冲观察':{'CDM层数阈值':[True,True,False,None],'来源':'NATIVE_VISUAL','质量':'OBSERVATION_ONLY'},
            '观察帧时间':10.0,'采集帧身份':{'session':7,'tick':42}}
    sample=read_bits(fields)
    assert sample['bits']==(True,True,False,None) and sample['source']=='NATIVE_VISUAL'
    assert inferred_stack(sample['bits']) is None  # 含未知，不能推断
    fields['奥冲观察']['CDM层数阈值']=[True,True,False,False]
    assert inferred_stack(read_bits(fields)['bits'])==2
    assert '≥1:亮' in describe(read_bits(fields))

    class FakeLog:
        def __init__(self): self.rows=[]
        def write(self,event,**details): self.rows.append((event,details)); return True
    log=FakeLog(); probe=Probe(log)
    probe.observe(fields,10.0); probe.observe(fields,10.2)  # 重复不写
    fields['奥冲观察']['CDM层数阈值']=[True,True,True,False]
    probe.observe(fields,11.0)
    assert len(log.rows)==2 and log.rows[0][0]=='arcane_stack_probe'
    assert log.rows[0][1]['bits']==[True,True,False,False]
    assert log.rows[1][1]['bits_previous']==[True,True,False,False]
    assert log.rows[0][1]['frame_session']==7 and log.rows[0][1]['age_ms']==0


def test_qt_priority_prepares_cast_tail_then_dispatches_after_receipt(app,tmp_path):
    """读条尾窗提前发下一跳键，当前施法终态结清后由预派发尝试接管在途回执。"""
    import copy,time
    from types import SimpleNamespace
    from receipt_matcher import Attempt, ReceiptMatcher
    w=Workbench(tmp_path,observe=False)
    class Dispatcher:
        def __init__(self): self.sent=[]
        def recovery_pending(self): return False
        def dispatch(self,plan): self.sent.append(plan); return SimpleNamespace(sent=True,reason='fake_sent')
    class Protection:
        def __init__(self): self.started=True; self.dispatcher=Dispatcher(); self.guard=SimpleNamespace(epoch=lambda:1)
        def configure_semi_auto(self,key): return None
        def observe_frame(self,*args,**kwargs): return True
        def preflight(self,binding): return SimpleNamespace(foreground=SimpleNamespace(hwnd=7)),'ok'
        def recheck(self,permit): return True,'ok'
        def stop(self): self.started=False; return True,'fake_stopped'
    class Journal:
        def __init__(self): self.active=None; self.resolved=[]
        def unconfirmed_spell_ids(self): return set()
        def exists(self): return self.active is not None
        def seal(self,decision,request_id=None): self.active=request_id or 'sealed'; return True
        def mark_input_calling(self,request_id): return self.active==request_id
        def mark_input_outcome(self,request_id,outcome,reason): return self.active==request_id
        def resolve(self,request_id,status,receipt):
            if self.active!=request_id: return False
            self.active=None; self.resolved.append(status); return True
        def clear(self): return True
    protection=Protection(); w.protection=protection; w.maintenance_journal=Journal()
    w.observer=SimpleNamespace(thread=None,start=lambda:None,stop=lambda:None,
        latest=('OBSERVING','ok',None),stop_event=SimpleNamespace(is_set=lambda:False))
    w.priority_audit=w._session_log(tmp_path/'tail-audit')
    rows={1:{'spellID':143,'enabled':True}}
    saved={'apl':{'custom':{'MAGE':{'single':rows}}},'enabledPlans':{'apl':{'single':True}},'selectedPlans':{'apl':'single'}}
    w.workspace.data=copy.deepcopy(saved); w.workspace.saved=copy.deepcopy(saved)
    w.current_class='MAGE'; w.selected=('优先级推荐','MAGE:base','single',rows)
    w.priority_config=('MAGE','single',copy.deepcopy(rows),'MAGE:base')
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_request_id='tail-request'; w.priority_receipt=ReceiptMatcher()
    assert w.priority_receipt.begin(Attempt('tail-request',3,7,133,time.monotonic()))
    w.priority_receipt.cast_token=71; w.priority_receipt.state='PENDING'
    w.priority_receipt.last_sequence=7; w.priority_receipt_epoch=1
    w.priority_receipt_state=('PENDING','等待公开施法事件')
    w.priority_run.arm_priority(rows,'MAGE')
    run=w.priority_run
    run.phase='LOCKED'; run.attempted=True; run.attempted_spell_id=133; run.attempted_row_index=1
    run.external_call_started=True; run.input_outcome='INTERFACE_ACCEPTED_GAME_PENDING'
    w.priority_input_sent=True; w.maintenance_journal.active='tail-request'
    stamp=time.monotonic()
    fields={'采集帧身份':{'session':3,'tick':41,'observed_at':stamp,'bounds':(0,0,100,100)},
            '观察帧时间':stamp,'环境观察原始页':{0:0,10:0},'职业':8,'玩家存活':1,'战斗':1,
            '施法':1,'目标存在':1,'目标代次':9,
            '施法事件观察':{'序号':8,'身份版本':2,'事件':[
                {'序号':8,'类型':3,'技能ID':133,'施法身份':71}]},
            '游戏派发控制':{'quality':'VALID','permission':True,'signal':True,'mode':'manual',
                            'intent':True,'gate':1,'revision':1},
            '当前精确技能资格':{143:True},
            '动作目录':[{'kind':'spell','id':143,'key':6,'learned':True,
                        'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}],
            '生命周期观察':{'质量':'PUBLIC','停止宏':None,
                '当前施法':{'kind':'cast','spellID':133,'startMS':int((stamp-2)*1000),
                            'endMS':int((stamp+0.2)*1000),'quality':'PUBLIC'}}}
    _set_known_active_skills(fields,fields['动作目录'])
    w.cast_history.active_cast={'spellID':133,'castToken':71,'kind':3,'sequence':8}
    w.cast_history.active_cast_known=True
    w.priority_owned_cast={'spellID':133,'token':71,'session':3}
    w.observer.latest=('OBSERVING','ok',fields)
    w.tick_priority(fields,fields['动作目录'])
    assert w.cast_tail.serial==1 and w.priority_tail_intent is None
    assert w.predispatch is not None and len(protection.dispatcher.sent)==1
    assert '提前发出' in w.priority_status.text()
    issued_request=w.predispatch['request_id']
    ended=copy.deepcopy(fields); ended['施法']=0
    ended['生命周期观察']['当前施法']={'kind':'idle','spellID':None,'startMS':None,'endMS':None,'quality':'PUBLIC'}
    stamp2=time.monotonic(); ended['采集帧身份'].update(tick=42,observed_at=stamp2); ended['观察帧时间']=stamp2
    ended['施法事件观察']={'序号':9,'身份版本':2,'事件':[
        {'序号':8,'类型':3,'技能ID':133,'施法身份':71},
        {'序号':9,'类型':8,'技能ID':133,'施法身份':71}]}
    w.observer.latest=('OBSERVING','ok',ended)
    w.tick_priority(ended,ended['动作目录'])
    assert w.maintenance_journal.resolved==['SUCCEEDED']
    assert w.predispatch is None and w.priority_request_id==issued_request
    assert w.priority_run.phase=='LOCKED' and w.priority_input_sent
    w.priority_retry_at=0
    sent_after_promotion=len(protection.dispatcher.sent)
    w.tick_priority(ended,ended['动作目录'])
    assert len(protection.dispatcher.sent)==sent_after_promotion, w.priority_status.text()
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()


def test_qt_priority_sends_stop_macro_then_followup_candidate(app,tmp_path):
    """公开停止宏绑定与精确读条身份齐备时，抢占发键并复核原候选。"""
    import copy,time
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    class Dispatcher:
        def __init__(self): self.sent=[]
        def recovery_pending(self): return False
        def dispatch(self,plan): self.sent.append(plan); return SimpleNamespace(sent=True,reason='fake_sent')
    class Protection:
        def __init__(self): self.started=True; self.dispatcher=Dispatcher(); self.guard=SimpleNamespace(epoch=lambda:1)
        def configure_semi_auto(self,key): return None
        def observe_frame(self,*args,**kwargs): return True
        def preflight(self,binding): return SimpleNamespace(foreground=SimpleNamespace(hwnd=7)),'ok'
        def recheck(self,permit): return True,'ok'
        def stop(self): self.started=False; return True,'fake_stopped'
    class Journal:
        def __init__(self): self.active=None
        def unconfirmed_spell_ids(self): return set()
        def exists(self): return self.active is not None
        def seal(self,decision,request_id=None): self.active=request_id or 'sealed'; return True
        def mark_input_calling(self,request_id): return self.active==request_id
        def mark_input_outcome(self,request_id,outcome,reason): return self.active==request_id
        def clear(self): return True
    protection=Protection(); w.protection=protection; w.maintenance_journal=Journal()
    w.observer=SimpleNamespace(thread=None,start=lambda:None,stop=lambda:None,
        latest=('OBSERVING','ok',None),stop_event=SimpleNamespace(is_set=lambda:False))
    w.priority_audit=w._session_log(tmp_path/'priority-audit')
    rows={1:{'spellID':143,'enabled':True,'behavior':{'preempt':True}}}
    saved={'apl':{'custom':{'MAGE':{'single':rows}}},'enabledPlans':{'apl':{'single':True}},'selectedPlans':{'apl':'single'}}
    w.workspace.data=copy.deepcopy(saved); w.workspace.saved=copy.deepcopy(saved)
    w.current_class='MAGE'; w.selected=('优先级推荐','MAGE:base','single',rows)
    w.priority_config=('MAGE','single',copy.deepcopy(rows),'MAGE:base')
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_request_id='preempt-test'; w.priority_receipt=__import__('receipt_matcher').ReceiptMatcher()
    assert w.priority_run.arm_priority(rows,'MAGE')
    stamp=time.monotonic()
    fields={'采集帧身份':{'session':3,'tick':41,'observed_at':stamp,'bounds':(0,0,100,100)},
            '观察帧时间':stamp,'环境观察原始页':{0:0,10:0},'职业':8,'玩家存活':1,'战斗':1,
            '施法':1,'目标存在':1,'目标代次':9,'施法事件观察':{'序号':7,'事件':[],'身份版本':2},
            '游戏派发控制':{'quality':'VALID','permission':True,'signal':True,'mode':'manual',
                            'intent':True,'gate':1,'revision':1},
            '当前精确技能资格':{143:True},
            '动作目录':[{'kind':'spell','id':143,'key':6,'learned':True,
                        'public_state':{'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}}],
            '生命周期观察':{'质量':'PUBLIC',
                '停止宏':{'token':5,'slot':1,'macroID':7,'quality':'PUBLIC'},
                '当前施法':{'kind':'cast','spellID':133,'startMS':int((stamp-2)*1000),
                            'endMS':int((stamp+5)*1000),'quality':'PUBLIC'}}}
    _set_known_active_skills(fields,fields['动作目录'])
    w.cast_history.active_cast={'spellID':133,'castToken':71,'kind':3,'sequence':7}
    w.cast_history.active_cast_known=True
    w.priority_owned_cast={'spellID':133,'token':71,'session':3}
    # 候选窗已经连续观察满 0.5 秒，本帧应封存并发送停止宏。
    now=time.monotonic()
    fields['采集帧身份']['observed_at']=now; fields['观察帧时间']=now
    w.observer.latest=('OBSERVING','ok',fields)
    w.preemption.candidate={'identity':('71',143,1),'at':now-0.6,'spell':143,
        'origin_guid':'71','origin_spell':133,'channel':False,'generation':1,
        'slot':1,'token':5,'macro_id':7}
    w.tick_priority(fields,fields['动作目录'])
    assert w.preemption.serial==1 and len(protection.dispatcher.sent)==1
    assert '停止宏输入尝试已发送' in w.priority_status.text()
    assert w.priority_run.phase=='ARMED' and not w.priority_input_sent
    # 原施法结束后 0.75 秒内按原候选重新求值并派发。
    ended=copy.deepcopy(fields); ended['施法']=0
    ended['生命周期观察']['当前施法']={'kind':'idle','spellID':None,'startMS':None,'endMS':None,'quality':'PUBLIC'}
    stamp2=time.monotonic(); ended['采集帧身份'].update(tick=42,observed_at=stamp2); ended['观察帧时间']=stamp2
    w.observer.latest=('OBSERVING','ok',ended)
    w.tick_priority(ended,ended['动作目录'])
    assert len(protection.dispatcher.sent)==2, (w.priority_status.text(),w.priority_run.reason,
        getattr(w.preemption,'last_reason',None),w.priority_preempt_followup)
    assert w.priority_run.phase=='LOCKED' and w.priority_input_sent
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()


def test_qt_auto_attack_hud_always_uses_default_icon(app,tmp_path):
    """6603 固定显示实验默认图标；实时主手图标无论新旧都不参与 HUD。"""
    import time
    from PySide6.QtGui import QIcon
    class FakeAssets:
        def __init__(self): self.calls=[]
        def icon(self,category,object_id,*a,**k):
            self.calls.append(('icon',category,object_id)); return QIcon()
        def icon_file(self,file_id):
            self.calls.append(('icon_file',file_id)); return QIcon()
        def default_attack_icon(self):
            self.calls.append(('default_attack_icon',)); return QIcon()
        def class_icon(self,token): return QIcon()
        def close(self): return True
    w=Workbench(tmp_path,observe=False)
    w.assets=FakeAssets()
    w.observation_status='VALID'
    fields={'观察帧时间':time.monotonic(),'自动攻击图标':
        {'质量':'PUBLIC','图标ID':135999,'物品ID':17237,'来源':'PUBLIC'}}
    w.latest_fields=fields
    # 让推荐报告直接给出 6603 候选，隔离图标选择逻辑。
    w._hud_recommendation_report=lambda f,now:{'status':'CANDIDATE','candidate':{'spellID':6603},'rows':[]}
    w.sync_hud()
    assert ('default_attack_icon',) in w.assets.calls
    assert not any(c[0]=='icon_file' for c in w.assets.calls)
    assert not any(c[0]=='icon' and c[1]=='spell' and c[2]==6603 for c in w.assets.calls)

    # 未知图标、过期帧也不改变固定默认图标的行为。
    w.assets.calls.clear()
    fields['自动攻击图标']['质量']='UNKNOWN'
    w.sync_hud()
    assert ('default_attack_icon',) in w.assets.calls
    assert not any(c[0]=='icon_file' for c in w.assets.calls)
    w.assets.calls.clear()
    w.observation_status='INVALID'
    fields['自动攻击图标']['质量']='PUBLIC'
    w.sync_hud()
    # 过期帧不产生候选，走职业图标分支，仍不读取实时武器图标。
    assert not any(c[0]=='icon_file' for c in w.assets.calls)
    assert not any(c[0]=='default_attack_icon' for c in w.assets.calls)
    w.close()

def test_qt_auto_attack_no_longer_registers_live_icon(app,tmp_path):
    """6603 不再登记实时主手图标：固定默认图标无需同步武器图标。"""
    import time
    from PySide6.QtGui import QIcon
    class FakeAssets:
        def __init__(self): self.calls=[]; self.noted=[]
        def icon(self,category,object_id,*a,**k):
            self.calls.append(('icon',category,object_id)); return QIcon()
        def icon_file(self,file_id):
            self.calls.append(('icon_file',file_id)); return QIcon()
        def default_attack_icon(self):
            self.calls.append(('default_attack_icon',)); return QIcon()
        def class_icon(self,token): return QIcon()
        def note_live_icon(self,file_id): self.noted.append(file_id)
        def close(self): return True
    w=Workbench(tmp_path,observe=False)
    w.assets=FakeAssets()
    w.observation_status='VALID'
    w.latest_fields={'观察帧时间':time.monotonic(),'自动攻击图标':
        {'质量':'PUBLIC','图标ID':135999,'物品ID':17237}}
    w._hud_recommendation_report=lambda f,now:{'status':'CANDIDATE','candidate':{'spellID':6603},'rows':[]}
    w.sync_hud()
    assert w.assets.noted==[]
    assert ('default_attack_icon',) in w.assets.calls
    assert not any(c[0]=='icon_file' for c in w.assets.calls)
    w.close()

def test_qt_hud_no_recommendation_uses_last_known_class_icon_when_frame_is_stale(app,tmp_path):
    import time
    from PySide6.QtGui import QIcon
    class FakeAssets:
        def __init__(self): self.class_calls=[]
        def icon(self,category,object_id,*a,**k): return QIcon()
        def icon_file(self,file_id): return QIcon()
        def class_icon(self,token):
            self.class_calls.append(token); return QIcon()
        def close(self): return True
    w=Workbench(tmp_path,observe=False)
    w.assets=FakeAssets()
    w.observation_status='INVALID'
    w.latest_fields={'观察帧时间':time.monotonic()-5}
    w.current_class=None
    w.historical_class='MAGE'
    w.sync_hud()
    assert w.assets.class_calls[-1]=='MAGE'
    assert w.hud.recommendation_name=='职业图标'
    # 从未确认过职业时仍只显示占位，不猜测方案职业。
    w.historical_class=None
    w.sync_hud()
    assert w.assets.class_calls[-1] is None
    assert w.hud.recommendation_name=='推荐未知'
    w.close()

def test_plan_toolbar_is_compact_and_semantic(app,tmp_path):
    from PySide6.QtWidgets import QPushButton, QSizePolicy, QLabel
    w=Workbench(tmp_path,observe=False)
    buttons={button.text():button for button in w.findChildren(QPushButton)}
    select=buttons['选用']; clear=buttons['清空']; remove=buttons['删除']
    assert select.objectName()=='primary' and '选用' in select.toolTip() and '启用' in select.toolTip()
    assert clear.objectName()=='danger-outline' and remove.objectName()=='danger-outline'
    # 精简文案的完整语义保留在 tooltip。
    full={'重命名':'重命名方案','启用/停用':'启用 / 停用方案','复制方案':'复制到其他方案',
          '清空':'清空方案','添加 ID':'添加技能 ID','新建组':'以选中技能新建组',
          '复制':'复制技能','删除':'删除技能','校准等级':'按动作栏校准等级'}
    for display,original in full.items():
        assert original in buttons[display].toolTip(), (display,buttons[display].toolTip())
    for name in ('重命名','启用/停用','选用','复制方案','清空',
                 '添加 ID','新建组','复制','删除','上移','下移','校准等级'):
        policy=buttons[name].sizePolicy()
        # Expanding 水平策略：按钮按比例拉伸填满整行（两端对齐），垂直固定。
        assert policy.horizontalPolicy()==QSizePolicy.Policy.Expanding
        assert policy.verticalPolicy()==QSizePolicy.Policy.Fixed
        assert buttons[name].property('zone')=='middle'
    muted=[label.text() for label in w.findChildren(QLabel) if label.objectName()=='muted']
    assert '方案' in muted and '技能' in muted
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()

def test_select_active_plan_also_enables_disabled_plan(app,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QInputDialog,QMessageBox
    w=Workbench(tmp_path,observe=False)
    w.class_box.setCurrentIndex(w.class_box.findData('MAGE'))
    w.add_skill(116,None)
    monkeypatch.setattr(QInputDialog,'getItem',lambda *a,**k:('方案二',True))
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes)
    w.copy_plan()
    index=next(i for i,p in enumerate(w.plans) if p[:3]==('优先级推荐','MAGE:base','multi'))
    w.plan_tree.setCurrentIndex(w.plan_model.index(index,0))
    # 复制出的 multi 方案默认未启用，选用时应当同时启用。
    assert w.workspace.data.get('enabledPlans',{}).get('apl',{}).get('multi',False) is False
    w.select_active_plan()
    assert w.workspace.data['enabledPlans']['apl']['multi'] is True
    assert w.workspace.data['selectedPlans']['apl']=='multi'
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_startup_sync_calibrates_all_plans_and_saves_once(app,tmp_path,monkeypatch):
    import qt_prototype.workbench as module
    class Catalog:
        def observe_fields(self,fields): return False
        def name_of(self,sid): return None
        def save(self): return True
    monkeypatch.setattr(module,'get_spell_name_catalog',lambda:Catalog())
    w=Workbench(tmp_path,observe=False)
    w.workspace.data={'apl':{'schema':3,'template':'custom','custom':{'MAGE':{
        'single':{1:{'spellID':101,'name':'寒冰箭','enabled':True}}}}}}
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data)
    action={'kind':'spell','id':202,'key':6,'name':'寒冰箭','learned':True,'passive':False}
    w._startup_workspace_sync({'动作目录':[action]})
    assert w._startup_workspace_synced is True
    assert w.workspace.data['apl']['custom']['MAGE']['single'][1]['spellID']==202
    assert w.workspace.saved==w.workspace.data and not w.workspace.dirty
    assert w.workspace.path.exists()
    w._startup_workspace_sync({'动作目录':[action]})
    assert w.workspace.data['apl']['custom']['MAGE']['single'][1]['spellID']==202
    w.close()


def test_hud_single_shot_keeps_auto_mode_in_standby(app,tmp_path):
    w=Workbench(tmp_path,observe=False)
    w.dispatch_mode='auto'; w.selected=('优先级推荐','MAGE:single','single',{})
    w._dispatch_start_readiness=lambda journal_exists=None:(True,'')
    arms=[]
    w.arm_priority_once=lambda:arms.append('arm') or setattr(w,'priority_active',True)
    w.close_or_single_hud()
    assert w.hud_single_shot is True and w.hud_gate_standby is True and w.auto_paused is True
    w._drive_auto_mode({'战斗':1})
    assert arms==['arm']
    w.priority_active=False
    w.toggle_dispatch=lambda enabled:setattr(w,'priority_active',enabled)
    w.open_hud_gate_round()
    assert w.hud_gate_standby is True and w.hud_gate_round is not None
    w.close()


def test_close_minimizes_to_taskbar_instead_of_tray(app,tmp_path):
    w=Workbench(tmp_path,observe=False); calls=[]
    w.tray_controller=object(); w.showMinimized=lambda:calls.append('minimized')
    event=type('Event',(),{'ignore':lambda self:calls.append('ignored')})()
    w.closeEvent(event)
    assert calls==['minimized','ignored'] and '任务栏' in w.statusBar().currentMessage()
    w.tray_controller=None; w.close()


def test_condition_editor_expands_to_content_height(app,tmp_path):
    """编辑区按内容高度自适应：无固定最大高度上限，空时收起、有控件时按 sizeHint 展开。"""
    import copy
    from PySide6.QtWidgets import QSizePolicy
    w=Workbench(tmp_path,observe=False); w.browse='全部'
    assert w.inline_area.sizePolicy().verticalPolicy()==QSizePolicy.Policy.Preferred
    # 空编辑区必须收起，不占固定高度
    assert w.inline_area.height()==0
    # 有可编辑条件时，高度随内容 sizeHint 展开（不设死高度）
    w.workspace.data={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':10157,
        'strategies':{1:{'mode':'use','conditions':{1:{'kind':'distance','min':20,'max':30}}}}}}}}}
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.refresh_plans()
    w.plan_tree.setCurrentIndex(w.plan_model.index(0,0)); w.rows.setCurrentIndex(w.row_model.index(0,0))
    first=w._first_condition_index()
    assert first.isValid()
    w.strategy_tree.setCurrentIndex(first)
    widget=w.inline_area.widget(); assert widget is not None
    assert w.inline_area.height()>=widget.sizeHint().height()
    w.workspace.saved=copy.deepcopy(w.workspace.data); w.close()



def test_problem_stop_is_suppressed_but_user_stop_still_stops(app,tmp_path):
    """全部自动继续：问题类 stop 原因不停止派发；用户显式停止仍生效。"""
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=True
    w.dispatch_kind='priority'; w.priority_active=True
    w.priority_config=('MAGE','single',{1:{'spellID':101}},'MAGE:base')
    w.priority_group_run=SimpleNamespace(restart_group=lambda reason:None)
    # 程序问题类 stop 原因：不停止，继续派发
    assert w.stop_priority('审计日志不可用') is False
    assert w.priority_active
    # 用户显式停止：照常停止
    assert w.stop_priority('手动停止') is True
    assert not w.priority_active
    w.close()


def test_pending_banner_hidden_and_neutral_label_under_continue_on_problem(app,tmp_path):
    """全部自动继续：未知输入不弹“待人工核查”横幅，主按钮用中性文案。"""
    from maintenance_journal import PendingJournal
    from types import SimpleNamespace
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=True
    j=PendingJournal(tmp_path/'pending.json')
    j.path.write_text(json.dumps({'version':2,'history':[],'active':{
        'request_id':'r1','status':'PENDING','stage':'INPUT_UNKNOWN','spellID':6603,
        'source':'priority','input_outcome':'INTERFACE_ACCEPTED_GAME_PENDING'}}),encoding='utf8')
    w.maintenance_journal=j
    w.sync_dispatch_toggle()
    assert w.pending_lock_banner.isHidden()
    assert w.pending_lock_action.isHidden()
    assert '回执' not in w.dispatch_toggle.text()
    assert '不可启动' not in w.dispatch_toggle.text()
    assert '核查' not in w.dispatch_toggle.toolTip()
    assert '人工核查' not in w.dispatch_readiness.text()
    w.close()


def test_sequence_unknown_receipt_never_locks_cursor(app,tmp_path):
    """默认全部自动继续：序列回执未知只留证、不锁游标、下轮重评、不要求核查。"""
    from maintenance_journal import PendingJournal
    from list_loop import ListLoopRun
    class Audit:
        error=None; stopped=False
        def __init__(self): self.events=[]
        def write(self,name,**data): self.events.append((name,data)); return True
    w=Workbench(tmp_path,observe=False)
    w.app_settings['continue_dispatch_on_problem']=True
    w.dispatch_kind='sequence'
    w.maintenance_journal=PendingJournal(tmp_path/'pending.json')
    w.priority_audit=Audit()
    rows={1:{'spellID':10157,'repeatCount':1,'usagePolicy':'always'}}
    runner=ListLoopRun(); assert runner.arm(rows,'none')
    w.sequence_run=runner
    w.priority_active=True; w.priority_config=('MAGE','single',rows)
    w.priority_run.phase='LOCKED'; w.priority_run.attempted=True
    w.priority_run.external_call_started=True
    w.priority_run.attempted_spell_id=10157; w.priority_run.attempted_row_index=1
    w.priority_input_sent=True
    result=w.retry_unconfirmed_dispatch('回执无法归因')
    assert result is True
    assert w.priority_active
    assert runner.phase=='ARMED'
    assert w.priority_retry_at is not None
    assert '核查' not in w.sequence_status.text()
    assert any(name=='list_problem_continued' for name,_ in w.priority_audit.events)
    w.close()


def test_all_name_display_points_fall_back_to_spell_catalog(app,tmp_path,monkeypatch):
    """技能表/HUD/资源库名称显示统一接固化目录：行内与观察都缺名时反查历史目录。"""
    import qt_prototype.workbench as module
    class Catalog:
        names={25780:'正义之怒',20166:'智慧圣印',6603:'攻击'}
        def name_of(self,sid): return self.names.get(sid)
        def observe_fields(self,fields): return False
        def observe_spellbook(self,rows): return False
        def save(self): return True
    monkeypatch.setattr(module,'get_spell_name_catalog',lambda:Catalog())
    w=Workbench(tmp_path,observe=False)
    w.actions=[]  # 清空当前观察，迫使走目录兜底
    # 1) 技能表显示：无 name 的旧 ID 反查目录
    assert w._display_skill_name({'spellID':25780})=='正义之怒'
    assert w._display_skill_name({'spellID':99999})=='名称未知'
    # 行内显式名优先于目录
    assert w._display_skill_name({'spellID':25780,'name':'自定义名'})=='自定义名'
    # 2) HUD 名称：目录兜底
    assert w._hud_spell_name(25780)=='正义之怒'
    assert w._hud_spell_name(99999)=='法术 99999'
    # 3) 资源库条目：显式名缺失时按 id 反查目录
    w.library_model.clear()
    from PySide6.QtGui import QStandardItem
    catalog_wb=get_spell_name_catalog if False else None  # 显式名条目不受影响
    w.spellbook_rows=[]; w.selected_source='全部'; w.browse='全部'; w.assets.manifest_entries=[]
    w.library_source.setCurrentIndex(w.library_source.findData('全部'))
    w.refresh_library()
    # 构造一个动作栏条目走 refresh_library 的目录兜底
    w.actions=[{'kind':'spell','id':6603,'name':'','key':1,'source':'actionbar_spell'}]
    w.library_source.setCurrentIndex(w.library_source.findData('actionbar_spell'))
    w.refresh_library()
    labels=[w.library_model.item(i).text() for i in range(w.library_model.rowCount())]
    assert any(label.startswith('攻击 · 6603') for label in labels), labels
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()


def test_dispatch_paused_state_is_red_click_start(app,tmp_path):
    """未就绪的 paused 态为红色「点击启动」，保留禁用门禁与三态语义。"""
    from qt_prototype import theme
    w=Workbench(tmp_path,observe=False)
    w.selected=None; w.workspace.saved=None; w.sync_dispatch_toggle()
    assert w.dispatch_toggle.text()=='点击启动'
    assert w.dispatch_toggle.property('dispatchState')=='paused'
    assert not w.dispatch_toggle.isEnabled()
    for selector in ('QPushButton#dispatchToggle[dispatchState="paused"]',
                     'QPushButton#dispatchToggle[dispatchState="paused"]:disabled'):
        rule=next(line for line in theme.STYLE.splitlines() if line.startswith(selector))
        assert f'background: {theme.DANGER};' in rule and theme.WARNING not in rule
    w.workspace.saved=__import__('copy').deepcopy(w.workspace.data); w.close()
