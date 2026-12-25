import sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from attack_confirmation import AttackConfirmation

def fields(value,tick=10,stamp=100):
    return {'观察帧时间':stamp,'采集帧身份':{'session':7,'tick':tick},'目标代次':4,
            '目标存在':1,'目标敌对':1,'目标存活':1,'自动攻击状态':value,'自动攻击状态来源':'PUBLIC'}
def test_public_attack_transition_is_action_confirmation_not_cast_success():
    c=AttackConfirmation();assert c.arm('req',fields(False),100)
    receipt=c.observe('req',fields(True,11,100.1),100.1,True)
    assert receipt['status']=='OBSERVED_ACTION_ACTIVE'
    assert receipt['basis']=='PUBLIC_AUTO_ATTACK_TRANSITION' and 'castToken' not in receipt

def test_unknown_unchanged_stale_manual_target_and_session_never_confirm():
    for baseline in (True,None):
        c=AttackConfirmation();assert not c.arm('req',fields(baseline),100)
    c=AttackConfirmation();assert c.arm('req',fields(False),100)
    for change,manual in [({},False),({'自动攻击状态':False},True),({'自动攻击状态':None},True),
                          ({'目标代次':5},True),({'观察帧时间':99},True),
                          ({'采集帧身份':{'session':8,'tick':11}},True),
                          ({'采集帧身份':{'session':7,'tick':10}},True),
                          ({'自动攻击状态来源':'NATIVE_VISUAL'},True),({'目标存活':0},True)]:
        after=fields(True,11,100.1);after.update(change)
        assert c.observe('req',after,100.1,manual) is None
    assert c.observe('req',fields(True,11,101),101,True) is None

def test_journal_separates_action_result_from_spell_success(tmp_path):
    import json
    from maintenance_journal import PendingJournal
    j=PendingJournal(tmp_path/'pending.json')
    j.path.write_text(json.dumps({'version':2,'history':[],'active':{'request_id':'req','status':'PENDING',
        'stage':'INPUT_UNKNOWN','spellID':6603,'source':'priority','session':7,'tick':10,
        'input_outcome':'INTERFACE_ACCEPTED_GAME_PENDING'}}),encoding='utf-8')
    c=AttackConfirmation();c.arm('req',fields(False),100)
    receipt=c.observe('req',fields(True,11,100.1),100.1,True)
    bad=dict(receipt,spellID=20116);assert not j.resolve_action_active('req',bad)
    assert j.exists()
    assert j.resolve_action_active('req',receipt)
    assert not j.exists() and j.snapshot()['state']=='CLEAR'
    assert json.loads(j.path.read_text(encoding='utf-8'))['active']['status']=='ACTION_ACTIVE'
