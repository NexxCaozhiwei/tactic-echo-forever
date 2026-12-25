import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
from public_skill_state import public_skill_state

def observation():
    return SimpleNamespace(spells=(10157,),values=(0,)*14+(1,),skill_details=((1,1,0,0,0,0,1,0),),skill_context=((0,0,1,0),))

def test_only_exact_public_fields_are_mapped():
    result=public_skill_state(observation())
    assert result=={'learned':{10157:True},'usable':{10157:True},'power_ok':{10157:True},'in_range':{10157:True}}
    o=observation(); o.skill_context=((255,3,1,0),)
    assert public_skill_state(o)['power_ok']=={}
    o=observation(); o.skill_details=((1,1,0,0,0,0,255,3),)
    assert all(not v for v in public_skill_state(o).values())

def test_duplicate_exact_ids_remain_unknown():
    o=observation(); o.spells=(10157,10157); o.values=(0,)*14+(1,1); o.skill_details=o.skill_details*2; o.skill_context=o.skill_context*2
    assert all(not v for v in public_skill_state(o).values())
