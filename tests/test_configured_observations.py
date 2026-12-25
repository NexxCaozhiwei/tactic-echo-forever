import sys
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from test_runtime import runtime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from protocol import decode
from configured_observations import ConfiguredObservations, IndependentVisuals, attach_native

ROOT=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'

def test_independent_visual_requires_distinct_frames_and_identity():
    cache=IndependentVisuals()
    row={'kind':1,'enabled':True,'spellID':10157,'cooldownID':0,'flags':0,'threshold':0,'reason':9}
    blank={'kind':0,'enabled':False,'spellID':0,'cooldownID':0,'flags':0,'threshold':0,'reason':0}
    def frame(tick,first=row,color='MATCHED'):
        return SimpleNamespace(session=1,tick=tick,configured_observation=(7,),independent_quality='VALID',independent_slots=(first,)+(blank,)*31,independent_visual=(color,)+('UNKNOWN',)*31)
    assert cache.update(frame(1))=={}
    assert cache.update(frame(1))=={}
    assert cache.update(frame(2))=={}
    assert cache.update(frame(3))=={0:'MATCHED'}
    changed=dict(row,spellID=22783)
    assert cache.update(frame(4,changed))=={}
    assert cache.update(frame(5,changed,'UNKNOWN'))=={}

def test_independent_slots_are_decoded_from_actual_lua_frame():
    lua=runtime()
    for name in ('Observation/ObservationValidator.lua','Config/ProfileManager.lua','Observation/ObservationManager.lua','Config/CharacterProfile.lua','Observation/ActiveObservationPlan.lua','Observation/IndependentSlots.lua'):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(ROOT/name).read_text(encoding='utf-8-sig'))
    lua.execute('''
      local p=lab.Config.defaultProfile("MAGE")
      p.aura={{spellID=10157,unit="player",filter="HELPFUL",mode="presence",enabled=true,priority=50}}
      assert(lab.CharacterProfile.write("MAGE",p))
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return {spellId=id,isHelpful=true} end}
      frames[1].scripts.OnUpdate(frames[1],0.1)
    ''')
    image=Image.new('RGB',(32,54))
    for i in range(1728):
        value=lua.globals().colors[i+1]
        image.putpixel((i%32,i//32),(value,255-value,(value%16)*17))
    obs=decode(image,1)
    assert obs.independent_quality=='VALID'
    assert len(obs.arcane_qualification)==8
    assert obs.independent_slots[0]['spellID']==10157 and obs.independent_slots[0]['status']==1
    assert obs.independent_slots[16]['kind']==0
    image.putpixel((1184%32,1184//32),(0,0,0))
    assert decode(image,1).independent_quality=='INVALID'

def test_lua_pixels_decode_configured_identity_and_state():
    lua=runtime()
    for name in ('Observation/ObservationValidator.lua','Config/ProfileManager.lua','Observation/ObservationManager.lua','Config/CharacterProfile.lua','Observation/ActiveObservationPlan.lua'):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(ROOT/name).read_text(encoding='utf-8-sig'))
    lua.execute('''
      local p=lab.Config.defaultProfile("MAGE")
      p.aura={{spellID=10157,unit="player",filter="HELPFUL",mode="presence",enabled=true,priority=50}}
      assert(lab.CharacterProfile.write("MAGE",p))
      C_UnitAuras={GetPlayerAuraBySpellID=function(id) return {spellId=id,isHelpful=true} end}
      frames[1].scripts.OnUpdate(frames[1],0.1)
    ''')
    image=Image.new('RGB',(32,37))
    for i in range(1184):
        value=lua.globals().colors[i+1]
        image.putpixel((i%32,i//32),(value,255-value,(value%16)*17))
    obs=decode(image,1)
    assert obs.configured_quality=='VALID'
    assert obs.configured_observation[1:9]==(1,1,1,1,1,0,10157,0)
    image.putpixel((1159%32,1159//32),(0,0,0))
    assert decode(image,1).configured_quality=='INVALID'

def test_cache_generation_disconnect_and_staleness():
    cache=ConfiguredObservations()
    def frame(rev,tick,quality='VALID'):
        return SimpleNamespace(session=1,tick=tick,configured_quality=quality,configured_observation=(rev,1,1,1,1,1,0,10157,0,0,0))
    cache.accept(frame(1,1),10); assert cache.snapshot(10)[0]['value'] is True
    cache.accept(frame(1,1),10.4); assert cache.snapshot(10.51)[0]['value'] is None
    cache.accept(frame(2,2),10.6); assert cache.snapshot(10.6)[0]['revision']==2
    cache.accept(frame(2,3,'INVALID'),10.7); assert cache.snapshot(10.7)==[]

def test_native_must_match_exact_config_identity():
    cache=ConfiguredObservations()
    obs=SimpleNamespace(session=1,tick=1,configured_quality='VALID',configured_observation=(1,1,1,1,1,0,3,10157,0,0,0))
    cache.accept(obs,1)
    native={(10157,'presence',None):SimpleNamespace(value=False,quality='NATIVE_VISUAL')}
    row=attach_native(cache.snapshot(1),native)[0]
    assert row['value'] is False and row['quality']=='NATIVE_VISUAL'
    stale=attach_native(cache.snapshot(3),native)[0]
    assert stale['value'] is None and stale['quality']=='UNKNOWN'

def test_cdm_native_color_requires_three_consistent_observations():
    cache=ConfiguredObservations()
    def frame(tick,color):
        return SimpleNamespace(session=1,tick=tick,configured_quality='VALID',configured_visual=color,
            configured_observation=(1,1,1,2,1,0,8,10157,199349,2,0))
    cache.accept(frame(1,'MATCHED'),1); assert cache.snapshot(1)[0]['value'] is None
    cache.accept(frame(2,'MATCHED'),1.05); assert cache.snapshot(1.05)[0]['value'] is None
    cache.accept(frame(3,'MATCHED'),1.1); item=cache.snapshot(1.1)[0]
    assert item['value'] is True and item['quality']=='NATIVE_VISUAL'
    cache.accept(frame(4,'UNMATCHED'),1.15); assert cache.snapshot(1.15)[0]['value'] is None
    cache.accept(frame(5,'UNMATCHED'),1.2); assert cache.snapshot(1.2)[0]['value'] is None
    cache.accept(frame(6,'UNMATCHED'),1.25); assert cache.snapshot(1.25)[0]['value'] is False
    cache.accept(frame(7,'UNKNOWN'),1.3); assert cache.snapshot(1.3)[0]['value'] is None

def test_cdm_confirmation_requires_consecutive_page_observations():
    cache=ConfiguredObservations()
    def frame(tick,index):
        return SimpleNamespace(session=1,tick=tick,configured_quality='VALID',configured_visual='MATCHED',
            configured_observation=(1,index,2,2,1,0,8,10157,199349,2,0))
    cache.accept(frame(1,1),1); cache.accept(frame(2,1),1.05)
    cache.accept(frame(3,2),1.1); cache.accept(frame(4,1),1.15)
    assert cache.entries[1]['value'] is None

def test_cdm_native_color_is_decoded_only_with_bound_metadata():
    from test_protocol import packet, image_for
    from protocol import checksum
    values=packet(); values[6]=1; values[126:]=checksum(values[:126])
    image=Image.new('RGB',(32,37)); image.paste(image_for(values,1))
    record=[214,0,1,1,1,2,1,0,8,0,39,173,3,10,181,2,0]
    record+=list(checksum(record+[values[4],values[5]]))
    for offset,value in enumerate(record):
        index=1159+offset; image.putpixel((index%32,index//32),(value,255-value,(value%16)*17))
    image.putpixel((1178%32,1178//32),(40,255,40))
    obs=decode(image,1)
    assert obs.configured_quality=='VALID' and obs.configured_visual=='MATCHED'
    image.putpixel((1178%32,1178//32),(128,128,128))
    assert decode(image,1).configured_visual=='UNKNOWN'
    image.putpixel((1159%32,1159//32),(0,0,0))
    assert decode(image,1).configured_quality=='INVALID' and decode(image,1).configured_visual=='UNKNOWN'

def test_same_visual_does_not_clear_recent_value_or_refresh_its_time():
    cache=ConfiguredObservations()
    def frame(tick,index,visual='MATCHED'):
        return SimpleNamespace(session=1,tick=tick,configured_quality='VALID',configured_visual=visual,
            configured_observation=(1,index,2,2,1,0,8,10157,199349,2,0))
    for n in range(1,4): cache.accept(frame(n,1),1+n*.05)
    cache.accept(frame(4,2),1.2)
    cache.accept(frame(5,1),1.25)
    assert cache.entries[1]['value'] is True and cache.entries[1]['observed_at']==1.15
    cache.accept(frame(6,1,'UNMATCHED'),1.3)
    assert cache.entries[1]['value'] is None

def test_configured_aura_color_has_separate_identity_and_requires_confirmation():
    from test_protocol import packet, image_for
    from protocol import checksum
    values=packet(); values[6]=1; values[126:]=checksum(values[:126])
    image=Image.new('RGB',(32,37)); image.paste(image_for(values,1))
    record=[214,0,1,1,1,1,1,0,9,0,39,173,0,0,0,0,0]
    record+=list(checksum(record+[values[4],values[5]]))
    for offset,value in enumerate(record):
        index=1159+offset; image.putpixel((index%32,index//32),(value,255-value,(value%16)*17))
    image.putpixel((1179%32,1179//32),(40,255,40)); image.putpixel((1178%32,1178//32),(255,40,40))
    obs=decode(image,1); assert obs.configured_quality=='VALID' and obs.configured_visual=='MATCHED'
    cache=ConfiguredObservations()
    for tick in range(1,4):
        copy=SimpleNamespace(session=1,tick=tick,configured_quality='VALID',configured_visual='MATCHED',configured_observation=obs.configured_observation)
        cache.accept(copy,10+tick*.05)
    row=cache.snapshot(10.15)[0]
    assert row['kind']=='aura' and row['spellID']==10157 and row['value'] is True and row['quality']=='NATIVE_VISUAL'
