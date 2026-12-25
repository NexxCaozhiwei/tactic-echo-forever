"""推荐跨帧连续性与只读生命周期测试。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tactic_echo_console"))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tek_lab"))
import copy
from hud_recommendation import HudRecommendation

def test_distinct_frames_and_waits_keep_candidate(monkeypatch):
    import hud_recommendation as module
    frames=[]
    def evaluate(rows,fields,now,**kw):
        kw['runtime_state']['counts'].append(9)
        return {'status':'CANDIDATE','candidate':{'spellID':10157},'rows':[]}
    monkeypatch.setattr(module,'preview_priority',evaluate)
    service=HudRecommendation(); runtime={'counts':[]}
    for tick in range(20):
        now=10+tick*.1
        fields={'观察帧时间':now,'采集帧身份':{'session':1,'tick':tick}}
        frames.append(service.refresh(copy.deepcopy(fields),now,('MAGE','single',1),{},runtime,None,None)['candidate']['spellID'])
    assert frames==[10157]*20
    assert runtime=={'counts':[]}

def test_expiry_context_and_no_candidate(monkeypatch):
    import hud_recommendation as module
    monkeypatch.setattr(module,'preview_priority',lambda rows,fields,now,**kw:
        {'status':rows['status'],'candidate':{'spellID':1} if rows['status']=='CANDIDATE' else None,'rows':[]})
    service=HudRecommendation(); fields={'观察帧时间':10}
    assert service.refresh(fields,10,'target1',{'status':'CANDIDATE'},{},None,None)['status']=='CANDIDATE'
    assert service.refresh(fields,10,'target2',{'status':'NO_CANDIDATE'},{},None,None)['candidate'] is None
    assert service.refresh(fields,10,'target3',{'status':'UNKNOWN'},{},None,None)['status']=='UNKNOWN'
    assert service.refresh(fields,11,'target1',{'status':'CANDIDATE'},{},None,None)['candidate'] is None


def test_same_frame_reuses_report_and_new_frame_reevaluates(monkeypatch):
    """缓存键只依赖帧身份等小标量：同帧复用，换帧必算。"""
    import hud_recommendation as module
    calls=[]
    def evaluate(rows,fields,now,**kw):
        calls.append(fields.get('采集帧身份'))
        return {'status':'CANDIDATE','candidate':{'spellID':10157},'rows':[]}
    monkeypatch.setattr(module,'preview_priority',evaluate)
    service=HudRecommendation()
    actions=[{'id':10000+i,'key':6,'name':'技能%d'%i,'attributes':{'school':'fire'}} for i in range(200)]
    fields={'观察帧时间':10.0,'目标代次':7,'采集帧身份':{'session':3,'tick':1200},'动作目录':actions}
    runtime={'priority_usage_counts':{}}
    for delta in (0.0,0.01,0.02):
        service.refresh(fields,10.0+delta,('MAGE','single',1),{'1':{'spellID':1}},runtime,None,None)
    assert len(calls)==1,'同一帧不得重复求值'
    fields['采集帧身份']={'session':3,'tick':1201}
    service.refresh(fields,10.03,('MAGE','single',1),{'1':{'spellID':1}},runtime,None,None)
    assert len(calls)==2,'帧身份变化必须重新求值'


def test_usage_and_trigger_state_changes_invalidate_the_cache(monkeypatch):
    import hud_recommendation as module
    from trigger_policy import TriggerPolicyState
    calls=[]
    monkeypatch.setattr(module,'preview_priority',lambda rows,fields,now,**kw:
        (calls.append(1) or {'status':'NO_CANDIDATE','candidate':None,'rows':[]}))
    service=HudRecommendation(); fields={'观察帧时间':10.0,'目标代次':7,'采集帧身份':(3,1200)}
    runtime={'priority_usage_counts':{1:0}}; policy=TriggerPolicyState()
    service.refresh(fields,10.0,'t',{},runtime,policy,None); assert len(calls)==1
    runtime['priority_usage_counts']={1:1}
    service.refresh(fields,10.01,'t',{},runtime,policy,None); assert len(calls)==2,'额度变化必须重新求值'
    policy.consumed.add(('spell',1))
    service.refresh(fields,10.02,'t',{},runtime,policy,None); assert len(calls)==3,'触发状态变化必须重新求值'


def test_owned_runtime_is_passed_without_another_copy(monkeypatch):
    """调用方已为本帧单独构造 runtime 时不再复制；默认仍复制以保证只读隔离。"""
    import hud_recommendation as module
    seen=[]
    monkeypatch.setattr(module,'preview_priority',lambda rows,fields,now,**kw:
        (seen.append(kw['runtime_state']) or {'status':'NO_CANDIDATE','candidate':None,'rows':[]}))
    fields={'观察帧时间':10.0,'目标代次':7,'采集帧身份':(3,1200)}
    owned={'priority_usage_counts':{}}
    HudRecommendation().refresh(fields,10.0,'t',{},owned,None,None,runtime_owned=True)
    assert seen[0] is owned
    shared={'priority_usage_counts':{}}
    HudRecommendation().refresh(fields,10.0,'t',{},shared,None,None)
    assert seen[1] is not shared and seen[1]==shared
