import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from cast_history import CastHistory, MAX_TRACKED_SPELLS

def fields(sequence,events,session=7,version=2):
    return {'采集帧身份':{'session':session},'职业':8,
            '施法事件观察':{'身份版本':version,'序号':sequence,'事件':events}}

def event(serial,spell,token,kind=8):
    return {'序号':serial,'类型':kind,'技能ID':spell,'施法身份':token}

def test_observed_manual_or_automatic_success_starts_internal_cooldown_once():
    history=CastHistory(); assert history.observe(fields(1,[event(1,10157,31)]),100.0)
    assert history.ready(10157,5,100.0) is False
    assert history.observe(fields(1,[event(1,10157,31)]),103.0)
    assert history.ready(10157,5,103.0) is False
    assert history.ready(10157,5,105.0) is True

def test_each_spell_uses_its_own_success_time_and_strategy_snapshot():
    history=CastHistory(); history.observe(fields(2,[event(1,10157,31),event(2,22783,32)]),10.0)
    rows={1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{1:{'kind':'internalCooldown','threshold':8}}}}},
          2:{'spellID':22783,'strategies':{1:{'mode':'skip','conditions':{1:{'kind':'internalCooldown','threshold':4}}}}}}
    state=history.state_for_rows(rows,11.0)
    assert state['internal_cooldown_ready']=={(10157,8):False,(22783,4):False}
    assert state['succeeded']=={10157:None,22783:None}
    assert history.state_for_rows(rows,19.0)['internal_cooldown_ready']=={(10157,8):True,(22783,4):True}


def test_only_exact_accepted_run_success_sets_succeeded_condition():
    history=CastHistory(); assert history.observe(fields(1,[event(1,10157,31)]),100.0)
    row={1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'internalCooldown','threshold':5},
        2:{'kind':'succeeded','spellID':10157,'value':True}}}}}}
    # AP 公开成功（可为人工施法）只启动内置 CD；它本身不能冒充原版 StrategySucceeded。
    state=history.state_for_rows(row,101.0,'MAGE')
    assert state['internal_cooldown_ready'][(10157,5)] is False
    assert state['succeeded'][10157] is None

    assert history.begin_runtime('MAGE')
    state=history.state_for_rows(row,101.0,'MAGE')
    assert state['internal_cooldown_ready'][(10157,5)] is False
    assert state['succeeded'][10157] is False
    # 新启动保留独立人工内置 CD 历史；相同 AP 帧不得重复推进成功时间。
    assert history.observe(fields(1,[event(1,10157,31)]),102.0)
    assert history.ready(10157,5,102.0) is False
    assert history.state_for_rows(row,102.0,'MAGE')['succeeded'][10157] is False

    assert history.mark_strategy_success('MAGE',10157)
    assert history.state_for_rows(row,102.0,'MAGE')['succeeded'][10157] is True


def test_exact_success_history_saturation_keeps_known_success_and_marks_other_ids_unknown():
    history=CastHistory(); assert history.observe(fields(1,[]),10.0)
    assert history.begin_runtime('MAGE')
    spell_ids=range(20000,20000+MAX_TRACKED_SPELLS)
    for spell_id in spell_ids: assert history.mark_strategy_success('MAGE',spell_id)
    assert not history.mark_strategy_success('MAGE',30000)
    rows={1:{'spellID':20000},2:{'spellID':30000}}
    state=history.state_for_rows(rows,11.0,'MAGE')['succeeded']
    assert state[20000] is True and state[30000] is None


def test_class_change_cannot_reuse_spell_success_history():
    history=CastHistory(); assert history.observe(fields(1,[event(1,10157,31)]),100.0)
    mage_row={1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'internalCooldown','threshold':5}}}}}}
    assert history.state_for_rows(mage_row,101.0,'MAGE')['internal_cooldown_ready'][(10157,5)] is False

    paladin=fields(1,[event(1,10157,31)]); paladin['职业']=2
    assert history.observe(paladin,102.0)
    assert history.class_token=='PALADIN'
    assert history.state_for_rows(mage_row,103.0,'MAGE')['internal_cooldown_ready'][(10157,5)] is None
    # 不同职业可复用事件令牌数值；切换职业时必须清除旧职业去重令牌。
    paladin_next=fields(2,[event(2,10157,31)]); paladin_next['职业']=2
    assert history.observe(paladin_next,103.0)
    paladin_row={1:{'spellID':10157,'strategies':{1:{'mode':'use','conditions':{
        1:{'kind':'internalCooldown','threshold':5}}}}}}
    assert history.state_for_rows(paladin_row,103.0,'PALADIN')['internal_cooldown_ready'][(10157,5)] is False
    assert history.state_for_rows(paladin_row,107.9,'PALADIN')['internal_cooldown_ready'][(10157,5)] is False
    assert history.state_for_rows(paladin_row,103.0,'PALADIN')['succeeded'][10157] is None


def test_same_class_recovery_after_unknown_profession_does_not_reuse_old_run_history():
    history=CastHistory(); assert history.observe(fields(1,[]),10.0)
    assert history.begin_runtime('MAGE') and history.mark_strategy_success('MAGE',10157)
    unknown=fields(2,[]); unknown['职业']=None
    assert history.observe(unknown,11.0)
    recovered=fields(3,[])
    assert history.observe(recovered,12.0)
    assert history.runtime_class is None and history.strategy_successes==set()
    row={1:{'spellID':10157}}
    assert history.state_for_rows(row,12.0,'MAGE')['succeeded'][10157] is None


def test_only_spells_configured_with_internal_cd_are_recorded_like_original_uses_check():
    history=CastHistory(); assert history.observe(fields(1,[]),10.0,tracked_spell_ids={22783})
    assert history.observe(fields(2,[event(2,10157,31)]),15.0,tracked_spell_ids={22783})
    assert history.ready(10157,5,16.0) is True
    assert history.observe(fields(3,[event(3,22783,32)]),17.0,tracked_spell_ids={22783})
    assert history.ready(22783,5,18.0) is False

def test_cast_deduplication_cache_tracks_only_the_recent_ap_event_ring():
    history=CastHistory()
    for serial in range(1,5001):
        history.observe(fields(serial,[event(serial,10157,serial)]),100.0+serial/100.0)
    assert history.saturated is False
    assert len(history.tokens)<=8
    assert history.last_success[10157]==150.0

def test_session_restart_and_event_gap_wait_one_configured_window():
    history=CastHistory(); history.observe(fields(4,[]),20.0)
    assert history.ready(10157,3,22.9) is False
    assert history.ready(10157,3,23.0) is True
    history.observe(fields(10,[event(10,10157,41)]),30.0)
    assert history.ready(10157,4,31.0) is False
    # 序号11、12丢失；不把遗漏期间的可能释放误判为就绪。
    history.observe(fields(13,[event(13,22783,42)]),32.0)
    assert history.ready(10157,4,35.9) is False
    assert history.ready(10157,4,36.0) is True

def test_unknown_or_legacy_identity_never_creates_a_false_success():
    history=CastHistory()
    assert not history.observe(fields(1,[event(1,10157,31)],version=1),10.0)
    assert history.ready(10157,5,10.0) is None
    history=CastHistory(); history.observe(fields(1,[event(1,10157,0)]),10.0)
    assert history.ready(10157,5,11.0) is False
    assert history.state_for_rows({1:{'spellID':10157}},11.0)['succeeded']=={10157:None}

def test_current_cast_identity_uses_only_public_start_and_terminal_events():
    history=CastHistory()
    start=event(1,10157,31,kind=4)
    assert history.observe(fields(1,[start]),10.0)
    assert history.current_cast_state()=={'known':True,'active':{
        'spellID':10157,'castToken':31,'kind':4,'sequence':1}}
    success=event(2,10157,31,kind=8)
    assert history.observe(fields(2,[start,success]),11.0)
    assert history.current_cast_state()=={'known':True,'active':None}

def test_current_cast_becomes_unknown_after_an_event_gap_until_reconstructed():
    history=CastHistory()
    start=event(1,10157,31,kind=4)
    history.observe(fields(1,[start]),10.0)
    gap=[event(serial,200+serial,50+serial,kind=3) for serial in range(3,11)]
    history.observe(fields(10,gap),11.0)
    assert history.current_cast_state()=={'known':False,'active':None}
