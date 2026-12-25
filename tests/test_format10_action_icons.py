"""动作实时图标页 241：游戏端分页写入与公开 FileDataID 收敛。"""
from pathlib import Path
from lupa import lua51 as lupa
from format10_lua_env import ensure_codec

ROOT = Path(__file__).resolve().parents[1] / 'Tactic Echo Forever'


def _lua():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={ActionCatalog={available=true,revision=7,buttons={
        [1]={slot=1,id=20356},[2]={slot=2,id=20772},
        [3]={slot=3,id=999,item=true},[4]={slot=4,id=111}}}}
      issecretvalue=function(v) return type(v)=="table" and v.secret==true end
      function GetFileIDFromPath(path)
        if path=="Interface/Icons/INV_Misc_QuestionMark" then return 456789 end
      end
      function GetActionTexture(slot)
        if slot==2 then return {secret=true} end
        if slot==3 then return "Interface/Icons/INV_Misc_QuestionMark" end
        if slot==4 then return -12345 end
      end
      C_Spell={GetSpellTexture=function(id) if id==20356 then return 222222 end end}
      C_Item={GetItemIconByID=function(id) if id==999 then return 333333 end end}
    ''')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',
                (ROOT / 'Format10ActionIcons.lua').read_text(encoding='utf-8'))
    return lua


def _u32(payload, zero_based):
    return int.from_bytes(bytes(payload[zero_based:zero_based + 4]), 'big')


def _lua_u32(table, zero_based):
    one_based = zero_based + 1
    return int.from_bytes(bytes(table[i] for i in range(one_based, one_based + 4)), 'big')


def test_toc_loads_action_icons_before_probe_and_probe_writes_it():
    toc = (ROOT / 'Tactic Echo Forever.toc').read_text(encoding='utf-8')
    lines = [line.strip() for line in toc.splitlines() if line.strip()]
    assert lines.index('Format10ActionIcons.lua') < lines.index('Probe.lua')
    probe = (ROOT / 'Probe.lua').read_text(encoding='utf-8')
    assert 'lab.Format10ActionIcons.write' in probe


def test_lua_pages_cover_96_slots_with_public_file_ids_only():
    lua = _lua()
    lua.execute('payload={}; for i=1,2560 do payload[i]=0 end')
    pages = []
    for _ in range(7):
        lua.execute('lab.Format10ActionIcons.write(payload)')
        table = dict(lua.globals().payload)
        pages.append([int(table[i]) for i in range(1, 2561)])
    assert lua.eval('lab.Format10ActionIcons.nextPage') == 0
    first = pages[0]
    assert first[2496] == 241 and first[2497] == 0 and first[2498] == 1 and first[2499] == 7
    assert _u32(first, 2500) == 222222      # 20356 经 C_Spell.GetSpellTexture
    assert _u32(first, 2504) == 0           # Secret 不得猜测
    assert _u32(first, 2508) == 456789      # 公开路径经 GetFileIDFromPath
    assert _u32(first, 2512) == 0           # 负数临时 FileDataID 丢弃
    assert all(page[2496] == 241 and page[2499] == 7 for page in pages)
    assert [page[2497] for page in pages] == list(range(7))
    assert all(page[2497] == 0 or _u32(page, 2500) == 0 for page in pages[1:])
    assert lua.eval('payload[2561]') is None  # 最后一槽仍严格落在 2496..2559 页内


def test_lua_revision_change_resets_page_and_unavailable_catalog_is_unknown():
    lua = _lua()
    lua.execute('payload={}; for i=1,2560 do payload[i]=0 end')
    for _ in range(3):
        lua.execute('lab.Format10ActionIcons.write(payload)')
    assert lua.eval('lab.Format10ActionIcons.nextPage') == 3
    lua.execute('lab.ActionCatalog.revision=8')
    lua.execute('lab.Format10ActionIcons.write(payload)')
    assert lua.eval('lab.Format10ActionIcons.nextPage') == 1
    assert lua.globals().payload[2498] == 0 and lua.globals().payload[2499] == 1 and lua.globals().payload[2500] == 8
    lua.execute('lab.ActionCatalog.available=false')
    lua.execute('lab.Format10ActionIcons.write(payload)')
    assert lua.globals().payload[2499] == 0
    assert _lua_u32(dict(lua.globals().payload), 2500) == 0
