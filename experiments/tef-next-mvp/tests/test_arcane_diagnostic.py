from test_maintenance_dispatch import data
from arcane_diagnostic import describe

def test_public_and_visual_evidence_remain_distinct():
    config, fields, actions = data()
    fields['技能公开状态']={'learned':{10157:True},'usable':{10157:True},'power_ok':{10157:False}}
    visual=[{'spellID':10157,'condition':'presence','quality':'NATIVE_VISUAL','value':True,'observed_at':10.0}]
    lines=describe(fields,actions,visual,config,True,10.2,'LOCKED','等待核查')
    assert '公开 CDM：非活动' in lines[1] and '199349' in lines[1]
    assert '原生视觉光环：存在' in lines[2] and '仅观察' in lines[2]
    assert '资源 不足' in lines[3] and '按键 2' in lines[4]
    assert '须人工核查' in lines[5]

def test_stale_or_visual_only_evidence_never_appears_public():
    config, fields, actions = data()
    fields['配置观察'][0]['quality']='NATIVE_VISUAL'
    visual=[{'spellID':10157,'condition':'presence','quality':'NATIVE_VISUAL','value':True,'observed_at':10.0}]
    lines=describe(fields,actions,visual,config,False,11.0,'STOPPED','未启用')
    assert '公开 CDM：未知' in lines[1]
    assert '原生视觉光环：未知' in lines[2]
