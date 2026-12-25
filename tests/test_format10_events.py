from pathlib import Path
import pytest
from format10_lua_env import ensure_codec
lupa=pytest.importorskip('lupa.lua51')

def test_player_event_queue_preserves_order_and_ignores_other_units():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={}; function issecretvalue() return false end')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Events.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('''lab.Format10Events.event("UNIT_SPELLCAST_START","target","x",10157)
      lab.Format10Events.event("UNIT_SPELLCAST_START","player","x",10157)
      lab.Format10Events.event("UNIT_SPELLCAST_SENT","player","target","cast",10157)
      lab.Format10Events.event("UNIT_SPELLCAST_SUCCEEDED","player","cast",10157)
      lab.Format10Events.event("UNIT_SPELLCAST_INTERRUPTED","player","x",10157)
      payload={}; lab.Format10Events.write(payload)''')
    p=lua.globals().payload
    assert [p[i] for i in range(1921,1959)]==[
        214,0,0,0,4,4,
        4,0,39,173,0,0,0,1,
        3,0,39,173,0,0,0,2,
        8,0,39,173,0,0,0,2,
        10,0,39,173,0,0,0,1,
    ]
    lua.execute('lab.Format10Events.event("PLAYER_LEAVING_WORLD"); lab.Format10Events.write(payload)')
    assert p[1926]==0 and p[1927]==0

def test_secret_cast_guid_is_never_encoded_as_a_cast_identity():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('secret={}; lab={}; function issecretvalue(v) return v==secret end')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Events.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Events.event("UNIT_SPELLCAST_SENT","player","target",secret,10157); payload={}; lab.Format10Events.write(payload)')
    p=lua.globals().payload
    assert p[1921]==214 and p[1927]==3 and p[1928]==0 and p[1929]==39 and p[1930]==173
    assert [p[i] for i in range(1931,1935)]==[0,0,0,0]

def test_cast_identity_cache_remains_available_after_many_casts():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={}; function issecretvalue() return false end')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Events.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('''for i=1,5000 do
        local guid="cast-"..i
        lab.Format10Events.event("UNIT_SPELLCAST_START","player",guid,10157)
        lab.Format10Events.event("UNIT_SPELLCAST_SUCCEEDED","player",guid,10157)
        lab.Format10Events.event("UNIT_SPELLCAST_STOP","player",guid,10157)
      end
      payload={}; lab.Format10Events.write(payload)''')
    p=lua.globals().payload
    assert p[1921]==214
    assert p[1926]==8
    assert all(int.from_bytes(bytes(p[i] for i in range(at+4,at+8)),'big')>0
               for at in range(1926,1926+8*8,8))

def test_target_generation_is_written_in_reserved_event_cells():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={}; function issecretvalue() return false end')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Events.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('''lab.Format10Events.event("PLAYER_TARGET_CHANGED")
      lab.Format10Events.event("PLAYER_TARGET_CHANGED")
      lab.Format10Events.event("PLAYER_TARGET_CHANGED")
      payload={}; lab.Format10Events.write(payload)''')
    p=lua.globals().payload
    assert [p[i] for i in range(1991,1996)]==[236,0,0,0,3]
