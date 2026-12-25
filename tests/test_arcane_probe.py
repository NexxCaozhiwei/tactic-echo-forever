from pathlib import Path
from lupa.lua51 import LuaRuntime


def test_probe_preserves_secret_and_absent_as_distinct_results():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      secret={}; function issecretvalue(v) return v==secret end
      function print(...) end
      function InCombatLockdown() return true end
      TEF_StateLabDB={}; lab={}
      C_UnitAuras={GetPlayerAuraBySpellID=function() return {auraInstanceID=123} end,
        GetAuraApplicationDisplayCount=function(unit,id,n)
          assert(unit=='player' and id==123)
          if n==1 then return '1' elseif n==2 then return secret end
          return nil
        end}
    ''')
    source = Path(__file__).resolve().parents[1] / 'archive/tef-next-mvp-history/TEF_State_Lab' / 'Aura.lua'
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)', (source.parent/'Config'/'Config.lua').read_text(encoding='utf8'))
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)', source.read_text(encoding='utf8'))
    lua.execute('lab.Auras.probeArcane()')
    row = lua.globals().TEF_StateLabDB.arcaneProbe[1]
    assert row.lookup == '公开记录' and row.instance == '公开' and row.combat == '是'
    assert [row.thresholds[i] for i in range(1, 5)] == ['公开文本', '受限', '无返回', '无返回']
    lua.execute('C_UnitAuras.GetPlayerAuraBySpellID=function() return nil end; lab.Auras.probeArcane()')
    assert lua.globals().TEF_StateLabDB.arcaneProbe[2].lookup == '无数据'
