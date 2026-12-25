from pathlib import Path
import pytest

lupa=pytest.importorskip('lupa.lua51')

def test_environment_pages_are_bounded_and_target_change_clears_old_state():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={Environment={page=function(i) return i==0 and 2 or i end}}''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Environment.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('payload={}; lab.Format10Environment.write(payload)')
    p=lua.globals().payload
    assert (p[33],p[34],p[63])==(0,2,226)
    assert (p[35],p[36])==(15,255)
    lua.execute('lab.Format10Environment.resetTarget(); lab.Format10Environment.write(payload)')
    assert (p[33],p[34])==(15,255) and (p[35],p[36])==(0,1)

def test_environment_api_errors_remain_unknown():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={Environment={page=function() error("failed") end}}')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Environment.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('payload={}; lab.Format10Environment.write(payload)')
    assert lua.globals().payload[33]==15 and lua.globals().payload[34]==255
