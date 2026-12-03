from dataclasses import replace
from PIL import Image
from test_runtime import runtime
from protocol import decode
from spell_event import SpellEventTracker

def snapshot(lua):
    image=Image.new('RGB',(32,32))
    for i in range(1024):
        value=lua.globals().colors[i+1] or 0
        image.putpixel((i%32,i//32),(value,255-value,value%16*17))
    return decode(image,1)

def test_game_encoder_and_desktop_decoder_distinguish_successes_and_reject_secret():
    lua=runtime(); lua.execute('frames[1].scripts.OnUpdate(frames[1],1)')
    first=snapshot(lua); assert first.spell_event_quality=='VALID' and first.spell_event==(0,0,0)
    lua.execute('frames[1].scripts.OnEvent(frames[1],"UNIT_SPELLCAST_SUCCEEDED","player","cast1",10157); frames[1].scripts.OnUpdate(frames[1],1)')
    one=snapshot(lua); assert one.spell_event==(1,8,10157)
    lua.execute('frames[1].scripts.OnEvent(frames[1],"UNIT_SPELLCAST_SUCCEEDED","player","cast2",10157); frames[1].scripts.OnUpdate(frames[1],1)')
    two=snapshot(lua); assert two.spell_event==(2,8,10157)
    lua.execute('frames[1].scripts.OnEvent(frames[1],"UNIT_SPELLCAST_SUCCEEDED","player","cast3",secret); frames[1].scripts.OnUpdate(frames[1],1)')
    assert snapshot(lua).spell_event==(3,0,0)

def test_event_tracker_rejects_gaps_and_resets_at_session_change():
    tracker=SpellEventTracker()
    assert tracker.accept(2,(0,0,0),'VALID')['status']=='BASELINE'
    assert tracker.accept(2,(1,8,10157),'VALID')['status']=='EVENT'
    assert tracker.accept(2,(1,8,10157),'VALID')['status']=='UNCHANGED'
    assert tracker.accept(2,(3,8,10157),'VALID')['status']=='GAP'
    assert tracker.accept(3,(4,8,10157),'VALID')['status']=='BASELINE'
    assert tracker.accept(3,(), 'INVALID')['status']=='UNKNOWN'
    assert tracker.accept(3,(5,8,10157),'VALID')['status']=='BASELINE'

def test_corrupted_event_isolated_from_valid_base_frame():
    lua=runtime(); lua.execute('frames[1].scripts.OnEvent(frames[1],"UNIT_SPELLCAST_SUCCEEDED","player","cast1",10157); frames[1].scripts.OnUpdate(frames[1],1)')
    image=Image.new('RGB',(32,32))
    for i in range(1024):
        value=lua.globals().colors[i+1] or 0
        image.putpixel((i%32,i//32),(value,255-value,value%16*17))
    index=151; value=(image.getpixel((index%32,index//32))[0]+1)%256
    image.putpixel((index%32,index//32),(value,255-value,value%16*17))
    obs=decode(image,1)
    assert obs.spell_event_quality=='INVALID' and obs.spell_event==() and obs.mode==1

def test_queue_recovers_multiple_events_from_one_frame_and_detects_overflow():
    lua=runtime(); lua.execute('frames[1].scripts.OnUpdate(frames[1],1)')
    def frame():
        image=Image.new('RGB',(32,37))
        for i in range(1184):
            value=lua.globals().colors[i+1] or 0
            image.putpixel((i%32,i//32),(value,255-value,value%16*17))
        return decode(image,1)
    tracker=SpellEventTracker(); first=frame(); assert first.spell_queue_quality=='VALID'
    assert tracker.accept_queue(first.session,first.spell_event_queue,'VALID')[0]['status']=='BASELINE'
    lua.execute('for i=1,3 do frames[1].scripts.OnEvent(frames[1],"UNIT_SPELLCAST_SUCCEEDED","player","cast",10157) end; frames[1].scripts.OnUpdate(frames[1],1)')
    obs=frame(); result=tracker.accept_queue(obs.session,obs.spell_event_queue,obs.spell_queue_quality)
    assert [(r['sequence'],r['spellID']) for r in result]==[(1,10157),(2,10157),(3,10157)]
    lua.execute('for i=1,10 do frames[1].scripts.OnEvent(frames[1],"UNIT_SPELLCAST_SUCCEEDED","player","cast",10157) end; frames[1].scripts.OnUpdate(frames[1],1)')
    obs=frame(); result=tracker.accept_queue(obs.session,obs.spell_event_queue,obs.spell_queue_quality)
    assert result[0]['status']=='GAP' and result[0]['missing']==2
    assert [r['sequence'] for r in result[1:]]==list(range(6,14))

def test_queue_bad_checksum_invalidates_only_queue_and_old_frame_stays_readable():
    lua=runtime(); lua.execute('frames[1].scripts.OnEvent(frames[1],"UNIT_SPELLCAST_SUCCEEDED","player","cast",10157); frames[1].scripts.OnUpdate(frames[1],1)')
    image=Image.new('RGB',(32,37))
    for i in range(1184):
        value=lua.globals().colors[i+1] or 0
        image.putpixel((i%32,i//32),(value,255-value,value%16*17))
    assert decode(image.crop((0,0,32,35)),1).spell_queue_quality=='TRUNCATED'
    index=1127; value=(image.getpixel((index%32,index//32))[0]+1)%256
    image.putpixel((index%32,index//32),(value,255-value,value%16*17))
    obs=decode(image,1)
    assert obs.spell_queue_quality=='INVALID' and obs.spell_event==(1,8,10157)
