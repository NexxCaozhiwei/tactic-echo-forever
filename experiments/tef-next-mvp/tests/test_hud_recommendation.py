"""推荐跨帧连续性与只读生命周期测试。"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tek_next"))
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
