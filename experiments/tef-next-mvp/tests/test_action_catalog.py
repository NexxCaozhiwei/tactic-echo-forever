from pathlib import Path
from lupa.lua51 import LuaRuntime

def test_action_catalog_exact_ids_deduplicate_and_secret_remains_unknown():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; lab={}; function issecretvalue(v) return v==secret end
      function GetActionInfo(slot)
        if slot==1 or slot==2 then return "spell",133 end
        if slot==3 then return "macro",12 end
        if slot==4 then return "spell",secret end
        if slot==5 then return secret end
        if slot==6 then return "spell",116 end
      end
      C_Spell={GetSpellInfo=function(id) return {spellID=id,name=id==133 and "火球术" or secret} end}
      function IsPlayerSpell(id) if id==133 then return true else return secret end end
    ''')
    source=Path(__file__).resolve().parents[1]/"TEF_State_Lab"/"ActionCatalog.lua"
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',source.read_text(encoding="utf-8"))
    lua.execute('lab.ActionCatalog.refresh()')
    catalog=lua.globals().lab.ActionCatalog
    assert len(catalog.rows)==2 and catalog.rows[1].id==133 and catalog.rows[1].name=="火球术"
    assert catalog.rows[2].id==116 and catalog.rows[2].name is None and catalog.rows[2].learned is None
    assert catalog.unknown==2 and catalog.macros==1 and not catalog.complete
