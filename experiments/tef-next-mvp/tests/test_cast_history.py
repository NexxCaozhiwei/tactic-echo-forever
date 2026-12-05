import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_next'))
from cast_history import CastHistory

def fields(sequence,events,session=7,version=2):
    return {'采集帧身份':{'session':session},'施法事件观察':{'身份版本':version,'序号':sequence,'事件':events}}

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
    assert state['succeeded']=={10157:True,22783:True}
    assert history.state_for_rows(rows,19.0)['internal_cooldown_ready']=={(10157,8):True,(22783,4):True}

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
    assert history.ready(10157,5,10.0) is False
    history=CastHistory(); history.observe(fields(1,[event(1,10157,0)]),10.0)
    assert history.ready(10157,5,11.0) is False
    assert history.state_for_rows({1:{'spellID':10157}},11.0)['succeeded']=={}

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
