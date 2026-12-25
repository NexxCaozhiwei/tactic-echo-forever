import sys
from pathlib import Path
import pytest

def test_condition_summary_uses_readable_semantics():
    from editors import condition_text
    assert condition_text({'kind':'distance','min':20,'max':30})=='目标距离：20 ～ 30'
    assert condition_text({'kind':'cdmBuff','spellID':123,'value':False})=='CDM增益：不存在 · ID 123'
    assert '保留原值' in condition_text({'kind':'distance','op':'lt','threshold':20})

def test_condition_form_only_shows_relevant_fields(tk_root):
    from editors import RowEditor
    editor=RowEditor(tk_root,{'spellID':133},False,lambda _:None)
    try:
        editor.kind.set('distance')
        assert editor.minimum.line.winfo_manager()=='pack'
        assert not editor.spell.line.winfo_manager()
        editor.kind.set('cdmBuff')
        assert not editor.minimum.line.winfo_manager()
        assert editor.spell.line.winfo_manager()=='pack'
        assert editor.value.labels['false']=='不存在'
    finally: editor.window.destroy()
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from plan_model import set_fields,set_behavior,set_internal_cd,replace_group,replace_strategies
from plan_exchange import dumps,loads,bundle_from_db,apply_bundle
import tef_share

@pytest.fixture(scope='module')
def tk_root(tk_session):
    return tk_session

def test_internal_cd_is_separate_and_preserves_unknown_fields():
    row={'spellID':133,'future':{'x':1},'strategies':{1:{'mode':'skip','extra':5,'conditions':{1:{'kind':'usable','value':False,'future':7}}}}}
    edited=set_internal_cd(row,4.5)
    assert edited['strategies'][1]['conditions'][2]=={'kind':'internalCooldown','threshold':4.5}
    assert edited['strategies'][1]['extra']==5 and row['strategies'][1]['conditions'].get(2) is None
    cleared=set_internal_cd(edited,0)
    assert cleared['strategies'][1]['conditions'][1]['future']==7
    with pytest.raises(ValueError): set_internal_cd(row,float('nan'))

def test_group_and_behavior_validate_without_losing_opaque_data():
    row={'spellID':133,'group':{'name':'循环','rounds':1,'steps':{1:{'spellID':133,'opaque':42}},'future':7},'opaque':9}
    changed=replace_group(row,{'rounds':3},row['group']['steps'])
    assert changed['group']['future']==7 and changed['group']['steps'][1]['opaque']==42
    with pytest.raises(ValueError): set_behavior(row,{'trigger':'edge','scope':'spell'})
    with pytest.raises(ValueError): replace_group(row,{}, {1:{'group':{}}})
    with pytest.raises(ValueError): replace_group(row,{'maintain':'false'},row['group']['steps'])
    with pytest.raises(ValueError): replace_group(row,{'adoptCurrentCast':1},row['group']['steps'])
    assert set_fields(row,{'enabled':False})['opaque']==9

def test_old_removed_condition_can_be_retained_but_not_added():
    old={'kind':'cdmStacks','min':3}; row={'strategies':{1:{'mode':'use','conditions':{1:old}}}}
    assert replace_strategies(row,row['strategies'])==row
    with pytest.raises(ValueError): replace_strategies({},row['strategies'])

def test_safe_full_plan_roundtrip_and_reject_duplicates():
    source={'classProfiles':{'MAGE:base':{'single':{1:{'spellID':133,'future':{3:'保留'}}}}},'future':{11:False}}
    kind,meta,restored=loads(dumps('all',source,{'source':'实验'}))
    assert kind=='all' and meta['source']=='实验' and restored==source
    with pytest.raises(ValueError): loads('{"format":"TEKNEXT_PLAN","format":"bad"}')
    with pytest.raises(ValueError): loads('{"format":"TEKNEXT_PLAN","version":1,"kind":"all","metadata":{},"data":{"__table__":[[1,1],[1,2]]}}')

def test_bundle_keeps_nonplan_configuration_out_and_preserves_destination():
    source={'classProfiles':{'MAGE:base':{'single':{}}},'apl':{'custom':{'MAGE':{}},'other':'保留'},'maintenance':{},'dispatch':{'secret':'本机'}}
    bundle=bundle_from_db(source)
    assert 'dispatch' not in bundle and 'apl' not in bundle
    dest={'dispatch':{'mode':'原值'},'apl':{'other':'目标值'}}
    merged=apply_bundle(dest,bundle)
    assert merged['dispatch']=={'mode':'原值'} and merged['apl']['other']=='目标值'
    assert merged['apl']['custom']=={'MAGE':{}}

def test_group_first_enabled_identity_tracks_edit_and_opaque_fields():
    row={'name':'旧组','spellID':1,'matchIDs':{1:1},'group':{'name':'旧组','steps':{1:{'spellID':1,'enabled':False,'matchIDs':{1:1}},2:{'spellID':2,'matchIDs':{1:2},'future':8}}}}
    result=replace_group(row,{'name':'新组'},row['group']['steps'])
    assert result['spellID']==2 and result['matchIDs']=={1:2} and result['name']=='新组'
    assert result['group']['steps'][2]['future']==8

def test_row_editor_commits_manual_cd_without_touching_original(tmp_path,tk_root):
    from editors import RowEditor
    root=tk_root; saved=[]
    try:
        row={'name':'火球术','spellID':133,'matchIDs':{1:133},'future':{'keep':7}}
        editor=RowEditor(root,row,True,saved.append)
        editor.repeat.set('2'); editor.cd.set('4.5'); editor.save()
        assert saved[0]['repeatCount']==2 and saved[0]['future']=={'keep':7}
        assert saved[0]['strategies'][1]['conditions'][1]=={'kind':'internalCooldown','threshold':4.5}
        assert 'repeatCount' not in row
    finally: pass

def test_strategy_editor_updates_multiple_conditions_without_losing_fields(monkeypatch,tk_root):
    import editors
    root=tk_root; saved=[]; errors=[]
    monkeypatch.setattr(editors.messagebox,'showerror',lambda *a,**k:errors.append(a))
    try:
        row={'spellID':133,'future':'保留','strategies':{1:{'mode':'use','conditions':{1:{'kind':'usable','value':True}}}}}
        editor=editors.RowEditor(root,row,False,saved.append)
        editor.strategy_list.selection_set(0); editor.show_conditions()
        editor.kind.set('distance'); editor.minimum.set('20'); editor.maximum.set('30'); editor.save_condition(False)
        editor.save()
        assert not errors and saved[0]['future']=='保留'
        assert saved[0]['strategies'][1]['conditions'][2]=={'kind':'distance','min':20.0,'max':30.0}
        assert row['strategies'][1]['conditions']=={1:{'kind':'usable','value':True}}
    finally: pass

def test_editor_save_conflict_keeps_window_and_draft(monkeypatch,tk_root):
    import editors
    root=tk_root; errors=[]
    monkeypatch.setattr(editors.messagebox,'showerror',lambda *a,**k:errors.append(a))
    def conflict(_): raise ValueError('条目已变化')
    try:
        row={'name':'火球','spellID':133,'matchIDs':{1:133}}
        editor=editors.RowEditor(root,row,True,conflict); editor.save()
        assert errors and editor.window.winfo_exists() and 'strategies' not in row
    finally: editor.window.destroy()

def test_replacing_manual_skill_requires_explicit_matching_id(monkeypatch,tk_root):
    import editors
    saved=[]; errors=[]
    monkeypatch.setattr(editors.messagebox,'showerror',lambda *a,**k:errors.append(a))
    row={'name':'火球','spellID':133,'matchIDs':{1:133}}
    editor=editors.RowEditor(tk_root,row,True,saved.append)
    editor.spell_id.set('116'); editor.save()
    assert not saved and errors and row['spellID']==133
    editor.match_ids.set('116'); editor.spell_name.set('寒冰箭'); editor.save()
    assert saved[0]['spellID']==116 and saved[0]['matchIDs']=={1:116}

def test_group_uses_step_target_and_manual_does_not_add_preempt(tk_root):
    from editors import RowEditor
    saved=[]
    row={'name':'组','spellID':133,'matchIDs':{1:133},'group':{'name':'组','rounds':1,'steps':{1:{'name':'火球','spellID':133,'matchIDs':{1:133},'targetMode':'enemy'}}}}
    editor=RowEditor(tk_root,row,True,saved.append)
    assert editor.target is None and editor.preempt is None
    editor.save()
    assert 'targetMode' not in saved[0] and saved[0]['group']['steps'][1]['targetMode']=='enemy'

def test_editor_rejects_malformed_switches_without_silent_normalization(tk_root):
    from editors import RowEditor
    row={'name':'火球','spellID':133,'matchIDs':{1:133},'enabled':'unknown'}
    with pytest.raises(ValueError,match='格式未知'): RowEditor(tk_root,row,True,lambda _:None)
    assert row['enabled']=='unknown'

def test_tef_share_codec_matches_original_lua_serializer():
    from lupa.lua51 import LuaRuntime
    source=(Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'/'PlanShare.lua').read_text(encoding='utf8')
    lua=LuaRuntime(unpack_returned_tuples=True)
    original=lua.execute('local T={Safety={},Profiles={},APL={Custom={}}}; assert(loadstring(...))("TEF",T); return T.PlanShare:Serialize({schema=1,class="MAGE",source="manual",name="测试",rows={{name="火球",spellID=133,matchIDs={133},repeatCount=1,usagePolicy="always",enabled=true}}})',source)
    plan={'schema':1,'class':'MAGE','source':'manual','name':'测试','rows':{1:{'name':'火球','spellID':133,'matchIDs':{1:133},'repeatCount':1,'usagePolicy':'always','enabled':True}}}
    assert tef_share.serialize(plan)==original.encode('utf8')
    kind,decoded=tef_share.loads(tef_share.dumps('TEFPLAN',tef_share.validate_plan(plan)))
    assert kind=='TEFPLAN' and decoded==plan
    code=tef_share.dumps('TEFPLAN',plan)
    with pytest.raises(ValueError): tef_share.loads(code[:-3]+'AAA')
    plan['rows'][1]['future']='保留'
    with pytest.raises(ValueError,match='无损'): tef_share.validate_plan(plan)

def test_tef_export_rejects_known_fields_that_original_discards():
    plan={'schema':1,'class':'MAGE','source':'apl','name':'测试','rows':{1:{'spellID':133,'manaOp':'le','manaValue':20}}}
    with pytest.raises(ValueError,match='丢弃'): tef_share.validate_plan(plan)
    plan['rows'][1]={'spellID':133,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'usable','value':True,'threshold':5}}}}}
    with pytest.raises(ValueError,match='清理'): tef_share.validate_plan(plan)
    step={'name':'火球','spellID':133,'matchIDs':{1:133},'targetMode':'enemy'}
    plan['rows'][1]={'spellID':133,'targetMode':'enemy','group':{'name':'组','steps':{1:step}}}
    assert tef_share.validate_plan(plan)==plan
    plan['rows'][1]['targetMode']='self'
    with pytest.raises(ValueError,match='重算'): tef_share.validate_plan(plan)

def test_exported_tefplan_is_accepted_by_original_lua():
    from lupa.lua51 import LuaRuntime
    root=Path(__file__).resolve().parents[1]/'archive'/'tef-2.5.0'/'Tactic Echo Forever'
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('T={}; function issecretvalue() return false end')
    paths=['Config.lua','Safety.lua','ActionSources.lua','APL/Packs/Mage/Abilities.lua','APL/Packs/Mage/Talents.lua','APL/TalentState.lua','APL/Registry.lua','APL/PublicConditions.lua','APL/Custom.lua','APL/RankResolver.lua','APL/Packs/Mage/BuildSelector.lua','APL/State.lua','APL/Conditions.lua','APL/Trace.lua','APL/Packs/Mage/Mage60.lua','APL/Packs/Mage/Rules.lua','APL/Engine.lua','SkillGroups.lua','Sequence.lua','SequenceUsage.lua','HudStyles.lua','Profiles.lua','Recommendation.lua','Maintenance.lua','Research.lua','PlanShare.lua']
    for name in paths: lua.execute('assert(loadstring(...))("TEF",T)',(root/name).read_text(encoding='utf8'))
    plan={'schema':1,'class':'MAGE','source':'manual','name':'测试','rows':{1:{'name':'火球术','spellID':133,'matchIDs':{1:133},'repeatCount':2,'usagePolicy':'target','enabled':True}}}
    code=tef_share.dumps('TEFPLAN',tef_share.validate_plan(plan))
    result,reason=lua.eval('function(code) return T.PlanShare:Import(code,"MAGE","manual") end')(code)
    assert result is not None,reason
    assert result.rows[1].spellID==133 and result.rows[1].repeatCount==2
    original,reason=lua.eval('function() return T.PlanShare:Export("MAGE","manual","原版",{{name="火球术",spellID=133,matchIDs={133},repeatCount=2,usagePolicy="target",enabled=true}}) end')()
    assert original is not None,reason
    kind,decoded=tef_share.loads(original)
    assert kind=='TEFPLAN' and tef_share.dumps(kind,tef_share.validate_plan(decoded))==original
    step=plan['rows'][1]
    step['strategies']={1:{'mode':'use','conditions':{1:{'kind':'cdmBuff','spellID':400588,'value':True}}}}
    group={'name':'技能组','rounds':3,'steps':{i:dict(step) for i in range(1,37)}}
    plan['rows']={1:{'spellID':133,'group':group,'enabled':True}}
    result,reason=lua.eval('function(code) return T.PlanShare:Import(code,"MAGE","manual") end')(tef_share.dumps('TEFPLAN',tef_share.validate_plan(plan)))
    assert result is not None,reason
    assert result.rows[1].group.steps[36].strategies[1].conditions[1].spellID==400588
    step['targetMode']='enemy'
    apl_plan={'schema':1,'class':'MAGE','source':'apl','name':'测试','rows':{1:{'spellID':133,'targetMode':'enemy','group':{'name':'技能组','rounds':1,'steps':{1:step}}}}}
    result,reason=lua.eval('function(code) return T.PlanShare:Import(code,"MAGE","apl") end')(tef_share.dumps('TEFPLAN',tef_share.validate_plan(apl_plan)))
    assert result is not None and result.rows[1].targetMode=='enemy',reason
    policy={'schema':1,'class':'MAGE','strategies':step['strategies']}
    result,reason=lua.eval('function(code) return T.PlanShare:ImportPolicy(code,"MAGE") end')(tef_share.dumps('TEFPOLICY',tef_share.validate_policy(policy)))
    assert result is not None,reason
    plans={source:{slot:{'schema':1,'class':'MAGE','source':source,'name':'方案','rows':{}} for slot in ('single','multi','third')} for source in ('manual','apl')}
    bundle={'schema':2,'class':'MAGE','plans':plans,'maintenance':{'rows':{}}}
    result,reason=lua.eval('function(code) return T.PlanShare:ImportBundle(code,"MAGE") end')(tef_share.dumps('TEFBUNDLE',tef_share.validate_bundle(bundle)))
    assert result is not None,reason
