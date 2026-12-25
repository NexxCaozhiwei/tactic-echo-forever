"""自动攻击主手武器图标实时采集与公开编码测试；只读观察，不派发输入。"""
from pathlib import Path
import pytest
from lupa.lua51 import LuaRuntime
from format10_lua_env import ensure_codec

SRC = Path(__file__).resolve().parents[1] / 'Tactic Echo Forever' / 'Format10AutoAttack.lua'


def fixture(mainhand=17237, icon=135999, api=True, secret=False, empty=False):
    lua = LuaRuntime(unpack_returned_tuples=True)
    secret_value = object()
    lua.execute('''
      lab={}; SECRET_V=nil
      function issecretvalue(v) return v==SECRET_V end
      MAINHAND=nil; ICON=nil; API=true
      function GetInventoryItemID(unit,slot)
        if not API or unit~="player" or slot~=16 then return nil end
        return MAINHAND
      end
      C_Item={}
      function C_Item.GetItemIconByID(id) return ICON end
      C_Spell={}
      function C_Spell.GetSpellInfo(id)
        if id==6603 then return {name="Attack",spellID=6603,iconID=135642} end
      end
    ''')
    g = lua.globals()
    g.SECRET_V = secret_value
    g.MAINHAND = secret_value if secret else (None if empty else mainhand)
    g.ICON = icon
    g.API = api
    if not api:
        lua.execute('GetInventoryItemID=nil')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF",lab)', SRC.read_text(encoding='utf8'))
    return lua


def run(lua):
    lua.execute('p={}; for i=1,2560 do p[i]=0 end')
    ok = lua.execute('return lab.Format10AutoAttack.update()')
    lua.execute('lab.Format10AutoAttack.write(p)')
    return ok


def snapshot(lua):
    q, item, file_ = lua.execute(
        'local s=lab.Format10AutoAttack.snapshot(); return s.quality,s.itemID,s.fileDataID')
    return q, item, file_


def test_public_mainhand_icon_encoded():
    lua = fixture()
    assert run(lua) is True
    assert snapshot(lua) == ('PUBLIC', 17237, 135999)
    # Lua payload[1497]=240 → 零基 p[1496]；itemID u32 在 p[1498:1502]，图标 ID 在 p[1502:1506]。
    assert lua.execute('return p[1497]') == 240
    assert lua.execute('return p[1498]') == 1
    assert [lua.execute(f'return p[{1499+i}]') for i in range(4)] == [0, 0, 67, 85]
    assert [lua.execute(f'return p[{1503+i}]') for i in range(4)] == [0, 2, 19, 63]


def test_empty_hand_uses_default_attack_icon():
    lua = fixture(empty=True)
    assert run(lua) is True
    assert snapshot(lua) == ('PUBLIC', None, 135642)


def test_secret_item_is_unknown_and_not_guessed():
    lua = fixture(secret=True)
    assert run(lua) is False
    assert snapshot(lua) == ('UNKNOWN', None, None)
    assert lua.execute('return p[1498]') == 0
    assert [lua.execute(f'return p[{1503+i}]') for i in range(4)] == [0, 0, 0, 0]


def test_unavailable_api_is_unknown():
    lua = fixture(api=False)
    assert run(lua) is False
    assert snapshot(lua)[0] == 'UNKNOWN'


def test_revision_bumps_on_weapon_change():
    lua = fixture()
    assert run(lua) is True
    r1 = lua.execute('return lab.Format10AutoAttack.revision')
    g = lua.globals(); g.MAINHAND = 17238
    assert run(lua) is True
    r2 = lua.execute('return lab.Format10AutoAttack.revision')
    assert r2 == r1 + 1 % 255
