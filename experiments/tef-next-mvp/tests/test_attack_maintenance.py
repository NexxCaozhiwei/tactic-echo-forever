from test_priority_preview import fields,spell
from priority_preview import preview_priority

def test_attack_is_opened_before_normal_priority_then_not_toggled_again():
    rows={1:{'spellID':101},2:{'spellID':6603}}
    live=fields([spell(101,1),spell(6603,21)])
    live.update({'自动攻击状态':False,'目标存在':1,'目标敌对':1,'目标存活':1})
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==6603
    live['自动攻击状态']=True
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==101
    live['自动攻击状态']=False; live['目标存活']=0
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==101

def test_disabled_fallback_does_not_enable_attack_maintenance():
    rows={1:{'spellID':101},2:{'spellID':6603,'enabled':False}}
    live=fields([spell(101,1),spell(6603,21)])
    live.update({'自动攻击状态':False,'目标存在':1,'目标敌对':1,'目标存活':1})
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==101
