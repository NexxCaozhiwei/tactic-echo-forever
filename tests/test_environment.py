from pathlib import Path
from lupa.lua51 import LuaRuntime
from dataclasses import replace
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from environment_state import EnvironmentState
from test_protocol import image_for, packet
from protocol import decode, checksum


def runtime():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; function issecretvalue(x) return x==secret end
      lab={}; types={}; function UnitExists() return true end
      function UnitIsUnit() return false end
      function UnitCanAttack() return true end
      function UnitCanAssist() return false end
      C_LossOfControl={GetActiveLossOfControlDataCount=function() return #types end,
        GetActiveLossOfControlData=function(i) return types[i] end}
    ''')
    file=Path(__file__).resolve().parents[1]/'archive/tef-next-mvp-history/TEF_State_Lab'/'Environment.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',file.read_text(encoding='utf8'))
    return lua


def test_control_unknown_records_never_become_false():
    lua=runtime()
    assert lua.eval('lab.Environment.control()')==(False,False,False)
    lua.execute('types={{locType="STUN"},{locType=secret}}')
    assert lua.eval('lab.Environment.control()')==(True,None,None)
    lua.execute('types={{locType="FEAR"},{locType="CONFUSE"}}')
    assert lua.eval('lab.Environment.control()')==(False,True,True)


def test_target_classification_unknown_is_preserved():
    lua=runtime()
    assert lua.eval('lab.Environment.target()')=='enemy'
    lua.execute('function UnitCanAttack() return secret end')
    assert lua.eval('lab.Environment.target()') is None
    lua.execute('function UnitExists() return false end')
    assert lua.eval('lab.Environment.target()')=='none'


def test_nearby_bounds_never_ignore_unresolved_nameplates():
    lua=runtime()
    lua.execute('''
      local plate={namePlateUnitToken='nameplate1',IsVisible=function() return true end}
      C_NamePlate={GetNamePlates=function() return {plate,{}} end,
        GetNamePlateForUnit=function() return plate end}
      function UnitIsDeadOrGhost() return false end
      C_Item={IsItemInRange=function(id) if id==32321 then return true end return nil end}
    ''')
    assert lua.eval('lab.Environment.count(10)')==(1,2)
    assert lua.eval('lab.Environment.count()')==(1,2)
    lua.execute('C_Item.IsItemInRange=function() return nil end')
    assert lua.eval('lab.Environment.count(10)')==(0,2)

def test_extended_target_details_can_be_missing():
    lua=runtime()
    assert lua.eval('lab.Environment.page(1)') != 4095
    assert lua.eval('lab.Environment.page(11)') == 4095
    lua.execute('function UnitLevel() return 60 end; function UnitReaction() return 3 end')
    assert lua.eval('lab.Environment.page(11)') == 60
    assert lua.eval('lab.Environment.page(12)') == 3*64+2*16+2*4+2

def test_current_cast_requires_exact_public_spell_identity():
    lua=runtime()
    lua.execute('''
      lab.ActionCatalog={available=true,rows={{id=133},{id=116}}}
      function UnitCastingInfo() return '施法',nil,nil,nil,nil,nil,nil,false,116 end
      function UnitChannelInfo() return nil end
    ''')
    assert lua.eval('lab.Environment.page(14)')==2
    lua.execute('function UnitCastingInfo() return "施法",nil,nil,nil,nil,nil,nil,false,1459 end')
    assert lua.eval('lab.Environment.page(14)')==254
    lua.execute('function UnitCastingInfo() return secret,nil,nil,nil,nil,nil,nil,secret,secret end')
    assert lua.eval('lab.Environment.page(14)')==4095
    lua.execute('function UnitCastingInfo() return nil end')
    assert lua.eval('lab.Environment.page(14)')==0


def test_environment_pages_checksum_target_change_and_expiration():
    data=packet(); data[6]=1; data[126:]=checksum(data[:126]); image=image_for(data,3)
    page,value=2,5*64+10
    header=page*16+value//256; low=value%256; check=(header+low+data[5]+71)%256
    for index,v in zip(range(1021,1024),(header,low,check)):
        for x in range(3):
            for y in range(3): image.putpixel(((index%32)*3+x,(index//32)*3+y),(v,255-v,(v%16)*17))
    obs=decode(image)
    assert obs.environment_page==(2,value)
    cache=EnvironmentState();cache.accept(obs,1)
    assert '目标距离：(5,10]码' in cache.describe(1)
    cache.accept(obs,2)
    assert cache.values(7.1)[2] is None
    cache.accept(replace(obs,tick=(obs.tick+1)%256,target_revision=obs.target_revision+1,environment_page=()),7.2)
    assert 2 not in cache.pages
    image.putpixel(((1023%32)*3+1,(1023//32)*3+1),(0,0,0))
    assert decode(image).environment_page==()

def test_control_expires_before_slower_pages():
    cache=EnvironmentState(); cache.pages={10:(0,1.0),3:(0,1.0)}
    assert cache.values(2.51)[10] is None
    assert cache.values(2.51)[3]==0
