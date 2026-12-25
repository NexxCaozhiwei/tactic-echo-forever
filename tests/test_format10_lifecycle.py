"""停止宏与精确读条身份的公开编码测试；只验证观察数据，不派发输入。"""
from pathlib import Path
import pytest
from lupa.lua51 import LuaRuntime
from format10_lua_env import ensure_codec

SRC = Path(__file__).resolve().parents[1] / 'Tactic Echo Forever_placeholder'
LAB = Path(__file__).resolve().parents[1] / 'Tactic Echo Forever'
SRC = LAB / 'Format10Lifecycle.lua'


def fixture(stop=True, ambiguous=False, secret=False, cast=True, channel=False):
    lua = LuaRuntime(unpack_returned_tuples=True)
    secret_value = object()
    lua.execute('''
      lab={}
      SECRET_V=nil
      function issecretvalue(v) return v==SECRET_V end
      MAX_ACCOUNT_MACROS=120
      function GetNumMacros() return 3,0 end
      names={"Stop","Stop","Other"}
      bodies={"/stopcasting","  /stopcasting  ","#showtooltip\\n/cast Fireball"}
      base={1}
      function GetMacroInfo(i) return names[i],123,bodies[i] end
      function GetActionText(i) return names[base[i]] end
      function GetActionInfo(i)
        if i==1 then return "macro",1 end
        if STOP_AMBIG and i==2 then return "macro",2 end
        if i==3 then return "spell",133 end
      end
      C_ActionBar={}
      ActionButton1={GetAttribute=function() return 1 end}
      ActionButton2={GetAttribute=function() return AMBIG_SLOT or 2 end}
      function GetBindingKey(cmd)
        if cmd=="ACTIONBUTTON1" then return "1" end
        if cmd=="ACTIONBUTTON2" then return "2" end
      end
      function GetBindingAction(key)
        if key=="1" then return "ACTIONBUTTON1" end
        if key=="2" then return "ACTIONBUTTON2" end
      end
      STOP_AMBIG=false; AMBIG_SLOT=2
      function UnitCastingInfo(who)
        if CAST_ACTIVE and not CHANNEL_ACTIVE then return "Fireball",nil,nil,1000,3000,nil,nil,nil,133 end
      end
      function UnitChannelInfo(who)
        if CHANNEL_ACTIVE then return "Evocation",nil,nil,2000,5000,nil,nil,10201 end
      end
      CAST_ACTIVE=true; CHANNEL_ACTIVE=false
    ''')
    if secret:
        lua.globals().SECRET_V = secret_value
        lua.execute('bodies[1]=SECRET_V')
    if ambiguous:
        lua.globals().STOP_AMBIG = True
        lua.globals().AMBIG_SLOT = 1
    if not cast:
        lua.globals().CAST_ACTIVE = False
    if channel:
        lua.globals().CAST_ACTIVE = False
        lua.globals().CHANNEL_ACTIVE = True
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF",lab)', SRC.read_text(encoding='utf-8'))
    return lua


def payload():
    return [0] * 2560


def new_payload(lua):
    """在 Lua 内部创建表，避免 lupa 把 Python list 传成 userdata。"""
    lua.execute('p={}; for i=1,2560 do p[i]=0 end')


def _bytes(lua, start, count):
    return [lua.execute('return p[%d]' % i) for i in range(start, start + count)]


def test_unique_stop_macro_detected_with_public_binding():
    lua = fixture()
    binding, reason = lua.execute('local b,r=lab.Format10Lifecycle:Detect(); return b,r')
    assert binding is not None and reason is None
    assert (binding['slot'], binding['token'], binding['macroID']) == (1, 5, 1)
    assert lua.execute('local b=lab.Format10Lifecycle:Detect(); return lab.Format10Lifecycle:Verify(b)') is not None


def test_ambiguous_or_secret_stop_macro_fails_closed():
    lua = fixture(ambiguous=True)
    binding, reason = lua.execute('local b,r=lab.Format10Lifecycle:Detect(); return b,r')
    assert binding is None and reason == 'AMBIGUOUS'
    lua2 = fixture(secret=True)
    binding2, reason2 = lua2.execute('local b,r=lab.Format10Lifecycle:Detect(); return b,r')
    assert binding2 is None and reason2 == 'NOT_FOUND'


def test_stop_macro_identity_change_invalidates_verification():
    lua = fixture()
    lua.execute('bodies[1]="/stopcasting\\n/cast Fireball"')
    binding, _reason = lua.execute('local b,r=lab.Format10Lifecycle:Detect(); return b,r')
    assert binding is None  # 正文不再恰为 /stopcasting


def test_precise_cast_and_channel_identity_encoded():
    lua = fixture()
    new_payload(lua)
    lua.execute('lab.Format10Lifecycle.binding=lab.Format10Lifecycle:Detect(); lab.Format10Lifecycle.update(1.0); lab.Format10Lifecycle.write(p)')
    # Lua payload 为 1 基；payload[1473+i] 对应桌面零基 p[1472+i]。
    assert lua.execute('return p[1473]') == 239            # 生命周期页标记
    assert lua.execute('return p[1474]') == 1              # 停止宏有效
    assert lua.execute('return p[1475]') == 5              # token Q
    assert lua.execute('return p[1484]') == 1              # 普通读条
    assert _bytes(lua, 1485, 4) == [0, 0, 0, 133]          # spellID
    assert _bytes(lua, 1489, 4) == [0, 0, 3, 232]          # 1000ms
    assert _bytes(lua, 1493, 4) == [0, 0, 11, 184]         # 3000ms
    lua2 = fixture(channel=True)
    new_payload(lua2)
    lua2.execute('lab.Format10Lifecycle.update(1.0); lab.Format10Lifecycle.write(p)')
    assert lua2.execute('return p[1484]') == 2             # 引导
    assert _bytes(lua2, 1485, 4) == [0, 0, 39, 217]        # 10201


def test_idle_cast_writes_zero_and_no_binding():
    """双方公开且均为 nil 时是可确认的空闲（0）；接口不可用时才是 255。"""
    lua = fixture(cast=False)
    new_payload(lua)
    lua.execute('lab.Format10Lifecycle.update(1.0); lab.Format10Lifecycle.write(p)')
    assert lua.execute('return p[1473]') == 239
    assert lua.execute('return p[1484]') == 0
    # 停止宏发现与当前施法无关，仍保持有效绑定。
    assert lua.execute('return p[1474]') == 1
    assert lua.execute('return p[1475]') == 5

    # 施法接口缺失时保持未知。
    lua3 = fixture()
    new_payload(lua3)
    lua3.execute('UnitCastingInfo=nil; UnitChannelInfo=nil; lab.Format10Lifecycle.update(1.0); lab.Format10Lifecycle.write(p)')
    assert lua3.execute('return p[1484]') == 255
