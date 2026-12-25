from pathlib import Path
from lupa.lua51 import LuaRuntime

def test_attack_command_mouse_wheel_and_override():
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; function issecretvalue() return false end
      ActionButton1={GetAttribute=function() return 1 end}
      function GetActionInfo(slot) if slot==1 then return 'spell',6603 end end
      C_Spell={GetSpellInfo=function() return {spellID=6603,name='攻击'} end}
      function IsPlayerSpell() return true end
      function GetBindingKey(command) if command=='ATTACK' then return 'MOUSEWHEELUP' end end
      override=false
      function GetBindingAction(key) return override and 'CAMERAZOOMIN' or 'ATTACK' end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever/ActionCatalog.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf8'))
    lua.execute('lab.ActionCatalog.refresh()')
    assert lua.globals().lab.ActionCatalog.buttons[1].token==21
    lua.execute('override=true; lab.ActionCatalog.refresh()')
    assert lua.globals().lab.ActionCatalog.buttons[1].token==0
