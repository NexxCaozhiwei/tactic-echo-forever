from pathlib import Path
import sys

import pytest
from lupa.lua51 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1] / 'archive' / 'tef-2.5.0'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tactic_echo_console'))

from offline_priority import check
from priority_preview import preview_priority
from list_loop import ListLoopRun
from skill_eligibility import (
    FALSE, NOT_APPLICABLE, TRUE, UNKNOWN, TARGET_PROFILE_SOURCE,
    derive_target_profile, effect_relation, metadata_target_profile, player_only_effect_status,
    unit_range_eligibility,
)
from strategy_preview import action_key_conflicts, action_public_state, select_direct_spell_action


@pytest.fixture
def original_custom():
    lua = LuaRuntime(unpack_returned_tuples=True)
    tef = lua.table_from({'APL': lua.table(), 'Safety': lua.table()})
    lua.globals().tef_test = tef
    lua.execute('function issecretvalue(value) return false end')
    load_module = lua.eval('function(src, tef) local f,e=loadstring(src); assert(f,e); f(nil,tef) end')
    for relative in (
        'Safety.lua', 'APL/State.lua', 'APL/Conditions.lua', 'Research.lua',
        'SkillGroups.lua', 'Profiles.lua', 'APL/PublicConditions.lua',
    ):
        load_module((ROOT / 'Tactic Echo Forever' / relative).read_text(encoding='utf-8'), tef)
    loader = lua.eval('function(src, tef) local f,e=loadstring(src); assert(f,e); f(nil,tef); return tef.APL.Custom end')
    custom = loader((ROOT / 'Tactic Echo Forever/APL/Custom.lua').read_text(encoding='utf-8'), tef)
    lua.execute('''
        fake_skill = {minRange=0,maxRange=0,harmful=false,helpful=true,selfBuff=false,
            hasRange=false,passive=false,usable=true,insufficientPower=false,inRange=true,
            cooldownStart=0,cooldownDuration=0,cooldownEnabled=true,targetExists=true,
            targetAssist=false,targetDead=false,autoSelfCast=true,lossByID={}}
        C_Spell = {
            GetSpellInfo=function(id) return {spellID=id,name="测试技能",minRange=fake_skill.minRange,maxRange=fake_skill.maxRange} end,
            IsSpellHarmful=function() return fake_skill.harmful end,
            IsSpellHelpful=function() return fake_skill.helpful end,
            IsSelfBuff=function() return fake_skill.selfBuff end,
            SpellHasRange=function() return fake_skill.hasRange end,
            IsSpellPassive=function() return fake_skill.passive end,
            IsSpellUsable=function() return fake_skill.usable,fake_skill.insufficientPower end,
            IsSpellInRange=function(id,unit) fake_skill.lastRangeUnit=unit; return fake_skill.inRange end,
            GetSpellLossOfControlCooldownInfo=function(id)
                return {isActive=fake_skill.lossByID[id] or false}
            end,
            GetSpellCooldown=function()
                return {startTime=fake_skill.cooldownStart,duration=fake_skill.cooldownDuration,
                        isEnabled=fake_skill.cooldownEnabled}
            end,
        }
        C_SpellBook={IsSpellKnown=function() return true end}
        C_CVar={GetCVarBool=function() return fake_skill.autoSelfCast end}
        UnitExists=function(unit) if unit=="target" then return fake_skill.targetExists end return true end
        UnitCanAssist=function() return fake_skill.targetAssist end
        UnitCanAttack=function() return not fake_skill.targetAssist end
        UnitIsDeadOrGhost=function(unit) if unit=="target" then return fake_skill.targetDead end return false end
        C_LossOfControl={
            GetActiveLossOfControlDataCount=function() return 0 end,
            GetActiveLossOfControlData=function() return nil end,
        }
    ''')
    tef.APL.Abilities = lua.table()
    tef.APL.AbilityNames = lua.table()
    tef.APL.RuleActions = lua.table()
    return lua, custom


def set_original(lua, **values):
    fake = lua.globals().fake_skill
    for key, value in values.items():
        fake[key] = value
    return fake


def read_original(lua, custom, spell_id=101):
    return custom.Read(custom, spell_id, False, None)


def metadata(spell_id=101, **values):
    row = {
        'spellID': spell_id, 'source': 'C_SpellBook', 'passive': False,
        'minRange': 0, 'maxRange': 0, 'harmful': False, 'helpful': True,
        'selfBuff': False, 'hasRange': False,
        'targetProfile': 'self', 'targetProfileQuality': 'PUBLIC',
        'targetProfileSource': TARGET_PROFILE_SOURCE,
    }
    row.update(values)
    return row


def test_original_custom_read_self_spell_does_not_require_target_range(original_custom):
    lua, custom = original_custom
    set_original(lua, minRange=0, maxRange=0, harmful=False, helpful=True,
                 selfBuff=True, hasRange=False, inRange=False, targetExists=False)
    action = read_original(lua, custom)
    assert action['target'] == 'self'
    assert action['in_range'] is True
    row = metadata(selfBuff=True)
    assert metadata_target_profile(row, 101) == 'self'
    assert player_only_effect_status(row, 101) == TRUE
    assert unit_range_eligibility(False, row, 101) == NOT_APPLICABLE


def test_self_buff_flag_is_effect_scope_not_cast_target(original_custom):
    lua, custom = original_custom
    set_original(lua, minRange=0, maxRange=40, harmful=True, helpful=False,
                 selfBuff=True, hasRange=True, inRange=False)
    action = read_original(lua, custom)
    assert action['target'] == 'enemy'
    ranged = metadata(minRange=0, maxRange=40, harmful=True, helpful=False,
                      selfBuff=True, hasRange=True, targetProfile='enemy',
                      targetProfileQuality='PUBLIC')
    assert metadata_target_profile(ranged, 101) == 'enemy'
    assert player_only_effect_status(ranged, 101) == TRUE
    assert unit_range_eligibility(False, ranged, 101) == UNKNOWN
    # 用户明确指定单位目标操作后，单位范围观察仍保留其原始语义。
    assert unit_range_eligibility(False, ranged, 101, target_mode='enemy', target_relation='enemy') == FALSE


def test_original_enemy_and_friendly_range_uses_current_unit(original_custom):
    lua, custom = original_custom
    set_original(lua, minRange=0, maxRange=30, harmful=True, helpful=False,
                 selfBuff=False, hasRange=True, inRange=False, targetExists=True,
                 targetAssist=False)
    enemy = read_original(lua, custom)
    assert enemy['target'] == 'enemy'
    assert enemy['in_range'] is False
    enemy_meta = metadata(minRange=0, maxRange=30, harmful=True, helpful=False,
                          targetProfile='enemy', targetProfileQuality='PUBLIC', hasRange=True)
    assert metadata_target_profile(enemy_meta,101)=='enemy'
    assert unit_range_eligibility(False, enemy_meta, 101, target_mode='enemy', target_relation='enemy') == FALSE
    assert unit_range_eligibility(False, enemy_meta, 101, target_mode='enemy', target_relation=None) == UNKNOWN

    set_original(lua, minRange=0, maxRange=40, harmful=False, helpful=True,
                 targetExists=True, targetAssist=True, targetDead=False, inRange=False)
    friendly = read_original(lua, custom)
    assert friendly['target'] == 'friendly'
    assert friendly['targetUnit'] == 'target'
    assert friendly['in_range'] is False
    assert unit_range_eligibility(False, metadata(minRange=0, maxRange=40,
        harmful=False, helpful=True, hasRange=True, targetProfile='friendly',
        targetProfileQuality='PUBLIC'), 101, target_mode='friendly',
        target_relation='friendly') == FALSE


def test_friendly_action_can_fall_back_to_client_self_cast_without_retargeting(original_custom):
    lua, custom = original_custom
    set_original(lua, minRange=0, maxRange=40, harmful=False, helpful=True,
                 targetExists=True, targetAssist=False, autoSelfCast=True, inRange=False)
    action = read_original(lua, custom)
    assert action['target'] == 'friendly'
    assert action['targetUnit'] == 'player'
    assert action['in_range'] is True


def test_original_harmful_fallback_and_explicit_ground_mode_are_distinct(original_custom):
    lua, custom = original_custom
    set_original(lua, minRange=0, maxRange=40, harmful=True, helpful=False,
                 selfBuff=False, hasRange=True, inRange=False)
    legacy = read_original(lua, custom)
    # 原版没有地面目标API分类，Custom.Read 会沿 harmful=true 路径推为敌方目标。
    assert legacy['target'] == 'enemy'
    fallback = metadata(minRange=0, maxRange=40, harmful=True, helpful=False,
                        selfBuff=False, hasRange=True, targetProfile='enemy',
                        targetProfileQuality='PUBLIC')
    # API 回退复刻原版 harmful=true => enemy；它本身不能证明 AOE 中心或地面施法。
    assert metadata_target_profile(fallback,101)=='enemy'
    assert unit_range_eligibility(False, fallback, 101, target_mode='auto') == UNKNOWN
    assert unit_range_eligibility(False, fallback, 101, target_mode='auto',target_relation='enemy') == FALSE
    assert unit_range_eligibility(False, fallback, 101, target_mode='ground') == NOT_APPLICABLE


def test_per_spell_loss_of_control_is_distinct_from_global_probe(original_custom):
    lua, custom = original_custom
    set_original(lua, lossByID=lua.table_from({101: True, 102: False}))
    one = read_original(lua, custom, 101)
    two = read_original(lua, custom, 102)
    state = lua.globals().tef_test.APL.State
    global_probe = state.ProbeControl()
    assert one['loss_control_clear'] is False
    assert two['loss_control_clear'] is True
    assert global_probe['complete'] is True
    assert lua.eval('next')(global_probe['types']) is None


@pytest.mark.parametrize(('usable', 'shortage', 'expected_usable', 'expected_power'), [
    (True, False, True, True), (False, True, False, False),
    (False, False, False, True), (None, None, None, None),
])
def test_usable_resource_and_cooldown_are_independent_original_fields(
        original_custom, usable, shortage, expected_usable, expected_power):
    lua, custom = original_custom
    set_original(lua, usable=usable, insufficientPower=shortage,
                 cooldownStart=0, cooldownDuration=0, cooldownEnabled=True)
    action = read_original(lua, custom)
    assert action['usable'] is expected_usable
    assert action['power_ok'] is expected_power
    # Default ReadAction does not infer cooldown readiness; it is read only when requested.
    assert action['ready'] is None
    ready = lua.globals().tef_test.APL.State.Ready(101)
    assert ready[1] == 'PUBLIC_ZERO_COOLDOWN'


def test_four_range_states_and_explicit_range_strategy_keep_raw_value():
    assert unit_range_eligibility(True, None, 101) == UNKNOWN
    assert unit_range_eligibility(False, None, 101) == UNKNOWN
    assert unit_range_eligibility(None, None, 101) == UNKNOWN
    assert unit_range_eligibility(False, None, 101, target_mode='self') == NOT_APPLICABLE
    assert unit_range_eligibility(True, None, 101, target_mode='enemy', target_relation='enemy') == TRUE
    assert unit_range_eligibility(False, None, 101, target_mode='enemy', target_relation='enemy') == FALSE
    assert unit_range_eligibility(False, None, 101, target_mode='enemy', target_relation=None) == UNKNOWN

    row = {'spellID': 101, 'strategies': {1: {'mode': 'use', 'conditions': {
        1: {'kind': 'range', 'value': True}
    }}}}
    action = {'known': True, 'usable': True, 'power_ok': True, 'in_range': False,
              'range_eligibility': UNKNOWN, 'loss_control_clear': True}
    assert check(row, action, {'in_range': {101: False}}) is False


def test_target_metadata_source_must_match_and_self_buff_cannot_label_target():
    valid = metadata(selfBuff=True)
    assert metadata_target_profile(valid, 101) == 'self'
    assert effect_relation(valid, 101) == 'helpful'
    assert effect_relation({**valid, 'spellID': 102}, 101) == 'unknown'
    assert effect_relation({**valid, 'source': 'unverified'}, 101) == 'unknown'
    assert metadata_target_profile({**valid, 'targetProfileSource': 'wrong'}, 101) == 'unknown'
    assert metadata_target_profile({**valid, 'spellID': 102}, 101) == 'unknown'
    ambiguous = metadata(minRange=0, maxRange=40, harmful=True, helpful=False,
                         hasRange=True, selfBuff=True, targetProfile='unknown',
                         targetProfileQuality='UNKNOWN')
    assert derive_target_profile(minimum=0, maximum=40, harmful=True, helpful=False,has_range=True) == 'enemy'
    assert metadata_target_profile(ambiguous, 101) == 'unknown'


def test_duplicate_spell_id_uses_first_bound_action_and_only_real_key_conflict_blocks():
    first = {'button': 1, 'kind': 'spell', 'id': 101, 'key': 5}
    duplicate = {'button': 2, 'kind': 'macro', 'id': 101, 'key': 5}
    selected, note = select_direct_spell_action([duplicate, first], 101)
    assert selected is first
    assert note == '重复技能身份；沿用动作栏中首个有绑定项'
    assert action_key_conflicts([first, duplicate], first) is False
    assert action_key_conflicts([first, {'button': 3, 'kind': 'spell', 'id': 102, 'key': 5}], first) is True
    assert select_direct_spell_action([{'kind': 'item', 'id': 101, 'key': 5}], 101)[0] is None


def test_preview_never_uses_global_control_as_per_spell_loc():
    fields = {
        '观察帧时间': 5.0, '战斗': 1, '移动': 0,
        # page 10: 0 表示全局失控类型均明确不存在。
        '环境观察原始页': {0: 2, 2: 12 * 64 + 12, 3: 0, 10: 0},
        '动作目录': [{
            'kind': 'spell', 'id': 101, 'key': 5, 'learned': True,
            'public_state': {'usable': True, 'power_ok': True, 'in_range': True,
                             'cooldown_ready': True},
        }],
        '技能属性目录':{101:{'spellID':101,'source':'C_SpellBook','passive':False}},
        'CDM观察': [],
    }
    report = preview_priority({1: {'spellID': 101}}, fields, 5.1)
    assert report['candidate']['spellID']==101
    assert action_public_state(fields['动作目录'])['loss_control_clear'][101] is None

    # 合成输入明确提供逐技能字段时，才按该精确状态求值。
    fields['动作目录'][0]['public_state']['loss_control_clear'] = True
    report = preview_priority({1: {'spellID': 101}}, fields, 5.1)
    assert report['candidate']['spellID'] == 101
    assert action_public_state(fields['动作目录'])['loss_control_clear'][101] is True
    fields['动作目录'][0]['public_state']['loss_control_clear']=False
    assert preview_priority({1:{'spellID':101}},fields,5.1)['candidate'] is None


def test_self_spell_without_target_and_false_raw_range_is_applicable_in_all_readonly_entries():
    action = {'kind':'spell','id':101,'key':5,'learned':True,
              'public_state':{'usable':True,'power_ok':True,'in_range':False,
                              'cooldown_ready':True,'loss_control_clear':True}}
    fields = {
        '观察帧时间':5.0, '战斗':1, '移动':0,
        '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},
        '动作目录':[action], 'CDM观察':[],
        # 独立、同职业与 Build 的公开法术书元数据。
        '技能属性目录':{101:metadata()},
    }
    ordinary = preview_priority({1:{'spellID':101}}, fields, 5.1)
    fixed = preview_priority({1:{'spellID':101}}, fields, 5.1, selection_mode='list')
    for result in (ordinary, fixed):
        assert result['candidate']['spellID'] == 101
        assert result['rows'][0]['range_eligibility'] == NOT_APPLICABLE
        assert result['rows'][0]['raw_in_range'] is False


def test_unmatched_local_skill_metadata_keeps_ap_frame_usable_but_target_unknown():
    action = {'kind':'spell','id':101,'key':5,'learned':True,
              'public_state':{'usable':True,'power_ok':True,'in_range':False,
                              'cooldown_ready':True,'loss_control_clear':True}}
    fields = {
        '观察帧时间':5.0, '战斗':1, '移动':0,
        '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},
        '动作目录':[action], 'CDM观察':[],
        '技能属性目录':{101:{**metadata(minRange=0,maxRange=40,harmful=True,
            helpful=False,hasRange=True,targetProfile='unknown',targetProfileQuality='UNKNOWN'),
            'targetProfileSource':'unverified'}},
    }
    result=preview_priority({1:{'spellID':101}},fields,5.1)
    assert result['status']=='CANDIDATE'
    assert result['rows'][0]['range_eligibility']==UNKNOWN
    assert result['rows'][0]['raw_in_range'] is False
    # AP 协议／整帧身份无效属于全局状态，必须拒绝该帧。
    invalid=dict(fields); invalid['观察帧时间']=4.0
    invalid_result=preview_priority({1:{'spellID':101}},invalid,5.1)
    assert invalid_result['candidate'] is None


def test_unknown_passive_is_non_veto_but_confirmed_passive_is_excluded():
    action={'kind':'spell','id':101,'key':5,'learned':True,
            'public_state':{'usable':True,'power_ok':True,'in_range':True,
                            'cooldown_ready':True,'loss_control_clear':True}}
    fields={'观察帧时间':5.0,'战斗':1,'移动':0,
        '环境观察原始页':{0:2,2:12*64+12,3:0,10:0},'动作目录':[action],
        '技能属性目录':{101:{'spellID':101,'source':'C_SpellBook'}},'CDM观察':[]}
    unknown=preview_priority({1:{'spellID':101}},fields,5.1)
    assert unknown['candidate'] is not None and unknown['rows'][0]['passive'] is None
    assert '被动属性 UNKNOWN' in unknown['rows'][0]['reason']

    fields['技能属性目录'][101]['passive']=True
    passive=preview_priority({1:{'spellID':101}},fields,5.1)
    assert passive['candidate'] is None and '被动技能' in passive['rows'][0]['reason']

    fields.update({'采集帧身份':{'session':3,'tick':1,'observed_at':5.0},
        '目标代次':7,'施法事件观察':{'身份版本':2,'序号':1,'事件':[]},
        '当前精确技能资格':{101:True}})
    run=ListLoopRun(); assert run.arm({1:{'spellID':101}},'none')
    fields['技能属性目录'][101]['passive']=None
    assert run.prepare(fields,fields['动作目录'],5.1)['status']=='CANDIDATE'
