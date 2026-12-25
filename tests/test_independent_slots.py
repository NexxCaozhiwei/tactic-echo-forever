import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tek_lab'))
from independent_slots import encode_slot, decode_slot, PUBLIC_INACTIVE, NATIVE_ACTIVE


@pytest.mark.parametrize('index,kind,cooldown,status', [(0,1,0,NATIVE_ACTIVE),(15,1,0,PUBLIC_INACTIVE),(16,2,199349,PUBLIC_INACTIVE),(31,2,199349,NATIVE_ACTIVE)])
def test_slot_roundtrip_and_bound_identity(index,kind,cooldown,status):
    row={'kind':kind,'enabled':True,'status':status,'flags':2,'reason':0,'spellID':10157,'cooldownID':cooldown,'threshold':0}
    data=encode_slot(row,22,71,3,index)
    assert decode_slot(data,22,71,3,index)==row
    for args in [(23,71,3,index),(22,72,3,index),(22,71,4,index),(22,71,3,(index+1)%32)]:
        with pytest.raises(ValueError): decode_slot(data,*args)


def test_disabled_and_wrong_kind_are_rejected():
    row={'kind':2,'enabled':True,'status':PUBLIC_INACTIVE,'spellID':10157,'cooldownID':199349}
    with pytest.raises(ValueError): encode_slot(row,1,1,1,0)
    row['enabled']=False
    with pytest.raises(ValueError): encode_slot(row,1,1,1,16)


def test_lua_and_python_encode_identical_bytes():
    import shutil
    import subprocess
    lua=shutil.which('lua')
    if not lua: pytest.skip('未安装 Lua')
    source=Path(__file__).resolve().parents[1] / 'archive/tef-next-mvp-history/TEF_State_Lab' / 'Observation' / 'IndependentSlots.lua'
    code='local m=dofile(arg[1]); local b=assert(m.encode({kind=2,enabled=true,status=2,flags=2,reason=0,spellID=10157,cooldownID=199349,threshold=0},22,71,3,16)); print(table.concat(b,","))'
    result=subprocess.run([lua,'-',str(source)],input=code,capture_output=True,text=True,check=True)
    expected=encode_slot({'kind':2,'enabled':True,'status':2,'flags':2,'reason':0,'spellID':10157,'cooldownID':199349,'threshold':0},22,71,3,16)
    assert result.stdout.strip()==','.join(str(v) for v in expected)
