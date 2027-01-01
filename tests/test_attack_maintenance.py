from test_priority_preview import fields,spell
from priority_preview import preview_priority

def test_attack_is_opened_before_normal_priority_then_not_toggled_again():
    """6603 严格按 APL 行序参与：不因选中敌对目标提前，已确认开启则不重复切换。"""
    rows={1:{'spellID':101},2:{'spellID':6603}}
    live=fields([spell(101,1),spell(6603,21)])
    live.update({'自动攻击状态':False,'目标存在':1,'目标敌对':1,'目标存活':1})
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==101
    live['自动攻击状态']=True
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==101
    live['自动攻击状态']=False; live['目标存活']=0
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==101
    # 用户把 6603 排在首位时仍按行序起手；公开确认开启后落到下一行。
    attack_first={1:{'spellID':6603},2:{'spellID':101}}
    assert preview_priority(attack_first,live,5.1)['candidate']['spellID']==6603
    live['自动攻击状态']=True; live['目标存活']=1
    report=preview_priority(attack_first,live,5.1)
    assert report['candidate']['spellID']==101
    assert '已公开确认启动；避免重复切换' in report['rows'][0]['reason']

def test_disabled_fallback_does_not_enable_attack_maintenance():
    rows={1:{'spellID':101},2:{'spellID':6603,'enabled':False}}
    live=fields([spell(101,1),spell(6603,21)])
    live.update({'自动攻击状态':False,'目标存在':1,'目标敌对':1,'目标存活':1})
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==101


def test_shoot_and_auto_shot_not_toggled_when_publicly_confirmed_active():
    """5019 射击 / 75 自动射击：公开确认已开启后不再重复派发，避免来回切换开关。"""
    rows={1:{'spellID':101},2:{'spellID':5019},3:{'spellID':75}}
    live=fields([spell(101,1),spell(5019,21),spell(75,22)])
    live.update({'自动攻击状态':True,'射击状态':True,'自动射击状态':True,
                 '目标存在':1,'目标敌对':1,'目标存活':1})
    report=preview_priority(rows,live,5.1)
    assert report['candidate']['spellID']==101  # 三个开关键都已开启，落到普通技能
    reasons={row['spellID']:row.get('reason','') for row in report['rows']}
    assert '避免重复切换' in reasons[5019]
    assert '避免重复切换' in reasons[75]


def test_shoot_unknown_does_not_block_first_dispatch():
    """UNKNOWN 不等于 FALSE：射击状态未知且无成功记录时仍可首次派发。"""
    rows={1:{'spellID':5019},2:{'spellID':101}}
    live=fields([spell(101,1),spell(5019,21)])
    live.update({'自动攻击状态':True,'射击状态':None,'目标存在':1,'目标敌对':1,'目标存活':1})
    assert preview_priority(rows,live,5.1)['candidate']['spellID']==5019


def test_shoot_unknown_after_success_does_not_redispatch():
    """状态未知但本会话已成功派发过，也不重复切换（沿用 6603 的起手确认语义）。"""
    rows={1:{'spellID':5019},2:{'spellID':101}}
    live=fields([spell(101,1),spell(5019,21)])
    live.update({'自动攻击状态':True,'射击状态':None,'目标存在':1,'目标敌对':1,'目标存活':1})
    runtime={'succeeded':{5019:True}}
    assert preview_priority(rows,live,5.1,runtime_state=runtime)['candidate']['spellID']==101
