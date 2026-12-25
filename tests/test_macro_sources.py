from pathlib import Path
from lupa.lua51 import LuaRuntime

BASE=Path(__file__).resolve().parents[1]/"archive/tef-next-mvp-history/TEF_State_Lab"

def fixture():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; secret={}; function issecretvalue(v) return v==secret end
      MAX_ACCOUNT_MACROS=120
      function GetNumMacros() return 2,0 end
      bodies={"#showtooltip\\n/cast Fireball", "#showtooltip\\n/cast Frostbolt"}
      names={"火球宏","冰箭宏"}; spells={133,116}
      function GetMacroInfo(i) return names[i],123,bodies[i] end
      function GetMacroSpell(i) return spells[i] end
      function GetActionText(i) return names[i] end
      function GetActionInfo(i) if i<=2 then return "macro",i end end
      ActionButton1={GetAttribute=function() return 1 end}
      ActionButton2={GetAttribute=function() return 2 end}
      function GetBindingKey(cmd) if cmd=="ACTIONBUTTON1" then return "1" elseif cmd=="ACTIONBUTTON2" then return "2" end end
      function GetBindingAction(key) return key=="1" and "ACTIONBUTTON1" or "ACTIONBUTTON2" end
      C_Spell={GetSpellInfo=function(i) return {spellID=i,name=i==133 and "Fireball" or "Frostbolt"} end}
      function IsPlayerSpell() return true end
    ''')
    for filename in ("MacroSources.lua","ActionCatalog.lua"):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(BASE/filename).read_text(encoding="utf8"))
    return lua

def test_macro_identity_binding_and_edit_fail_closed():
    lua=fixture(); lua.execute('lab.ActionCatalog.refresh()')
    cat=lua.globals().lab.ActionCatalog
    assert (cat.buttons[1].id,cat.buttons[1].token)==(133,5)
    assert cat.rows[1].id==133 and cat.macros==0
    revision=cat.revision
    lua.execute('bodies[1]="/cast Frostbolt"; lab.ActionCatalog.refresh()')
    assert cat.buttons[1].id is None and cat.buttons[1].token==5
    assert cat.macros==1 and cat.revision!=revision

def test_macro_spell_id_fallback_ambiguity_and_secret():
    lua=fixture()
    lua.execute('function GetActionInfo(i) if i==1 then return "macro",133 end end; function GetActionText() return "火球宏" end; lab.ActionCatalog.refresh()')
    cat=lua.globals().lab.ActionCatalog
    assert cat.buttons[1].id==133
    lua.execute('names[2]="火球宏"; bodies[2]="/cast Fireball"; spells[2]=133; lab.ActionCatalog.refresh()')
    assert cat.buttons[1].id is None
    lua.execute('names[2]="冰箭宏"; bodies[1]=secret; lab.ActionCatalog.refresh()')
    assert cat.buttons[1].id is None

def test_macro_conflicting_public_spell_ids_and_item_are_unknown():
    lua=fixture()
    lua.execute('function GetMacroSpell(i) return 133,nil,116 end; lab.ActionCatalog.refresh()')
    assert lua.globals().lab.ActionCatalog.buttons[1].id is None
    lua.execute('function GetMacroSpell(i) return 133 end; bodies[1]="/use 133"; lab.ActionCatalog.refresh()')
    assert lua.globals().lab.ActionCatalog.buttons[1].id is None
