"""自身／目标可驱散二态原生视觉格：游戏端编码→Format 10 帧→桌面观察与条件。"""
from pathlib import Path
import sys

import pytest

lupa = pytest.importorskip('lupa.lua51')
root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab'), str(Path(__file__).resolve().parent)]
from format10_lua_env import ensure_codec
from format10_lua_e2e import lua_codec_image
from format10_observer import Format10Observer, visual_state
from format10_palette import VISUAL, GAMMAS, display_color
from format10_wire import CELLS, VISUAL_INDICES
from condition_capabilities import observation_source_allowed
from maintenance_preview import condition, dispel_state
from strategy_preview import public_state


def test_visual_indices_reserve_self_and_target_dispel_cells():
    assert 1807 in VISUAL_INDICES and 2255 in VISUAL_INDICES
    for i in range(1792, 1807):
        assert i not in VISUAL_INDICES
    for i in range(2240, 2255):
        assert i not in VISUAL_INDICES


def test_native_dispel_slots_encode_and_observer_roundtrip():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={Config={classes={PALADIN=true}}}; units={}; filters={}; known={[4987]=true}
      base_colors={}; overlay_colors={}
      function issecretvalue(v) return false end
      function InCombatLockdown() return false end
      function UnitClass(unit) return "圣骑士", "PALADIN", 2 end
      function UnitExists(unit) return true end
      C_SpellBook={IsSpellKnown=function(id,unit) return known[id] or false end}
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      function object(slot_index)
       local f={slot_index=slot_index}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
       function f:SetColorTexture(r,g,b,a) end
       function f:SetUnit(u) units[#units+1]=u end
       function f:SetEnabled() end; function f:SetAuraSlotEnabled() end; function f:UpdateAllAuras() end
       function f:GetIcon() return nil end
       function f:CreateTexture()
        local t={}; function t:SetAllPoints() end; function t:ClearAllPoints() end
        function t:SetPoint() end; function t:SetSize() end; function t:Show() end; function t:Hide() end
        function t:SetColorTexture(r,g,b,a)
         self.color={r,g,b,a}
         if f.slot_index then overlay_colors[f.slot_index]=self.color else base_colors[#base_colors+1]=self.color end
        end
        return t
       end
       function f:AddAuraSlot(name,filter,options)
        local names={}; for k in pairs(options.candidateFilters.includeDispelTypes) do names[#names+1]=k end
        table.sort(names)
        filters[#filters+1]={name=name,filter=filter,include=table.concat(names,',')}
        local index=tonumber(string.match(name,"(%d+)$"))
        options.initializeFrame(object(index))
       end
       return f
      end
      function CreateFrame(_,_,parent) return object(parent and parent.slot_index) end
    ''')
    source = root / 'Tactic Echo Forever' / 'Format10Dispel.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)', source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Dispel.layout(object(),3,true); payload={}; payload[1991]=236; payload[1995]=7; lab.Format10Dispel.write(payload)')
    p = lua.globals().payload
    assert lua.eval("table.concat(units, ',')") == 'player,target'
    assert lua.eval("filters[1].filter") == 'HARMFUL' and lua.eval("filters[2].filter") == 'HARMFUL'
    assert lua.eval("filters[1].include") == 'Disease,Magic,Poison'
    assert [p[i] for i in range(1793, 1801)] == [217, 1, 1, 5, 0, 0, 0, 25]
    assert [p[i] for i in range(2241, 2249)] == [218, 1, 1, 6, 0, 0, 0, 25]
    assert [p[i] for i in range(2249, 2253)] == [0, 0, 0, 7]
    assert lua.globals().lab.Format10Dispel.snapshot()['reason'] == 'OK'
    assert len(lua.globals().base_colors) >= 2
    assert abs(lua.globals().base_colors[len(lua.globals().base_colors)][1] - VISUAL['unmatched'][0] / 255) < 1e-6

    data = bytearray(int(p[i + 1] or 0) for i in range(CELLS))
    data[18:28] = bytes((8, 60, 1, 0, 0, 0, 255, 255, 0, 161))
    data[28] = 1
    active = tuple(VISUAL['matched'])
    inactive = tuple(VISUAL['unmatched'])
    for gamma in GAMMAS:
        assert visual_state(display_color(active, gamma)) is True
        assert visual_state(display_color(inactive, gamma)) is False
        observer = Format10Observer()
        pixels = {1807: active, 2255: active}
        state, _, fields = observer.read(lua_codec_image(lua, data, 1, 1, 1, visual=pixels, gamma=gamma, size=1), 1, 1.1)
        assert state == 'WAITING' and fields is None
        for sequence in (2, 3):
            state, _, fields = observer.read(lua_codec_image(lua, data, 1, sequence, 1, visual=pixels, gamma=gamma, size=1), 1, 1 + sequence * 0.1)
            assert state == 'OBSERVING'
            assert all(r['value'] is None for r in fields['可驱散观察'])
        state, _, fields = observer.read(lua_codec_image(lua, data, 1, 4, 1, visual=pixels, gamma=gamma, size=1), 1, 1.4)
        assert state == 'OBSERVING'
        assert [(r['unit'], r['value'], r['source'], r['quality']) for r in fields['可驱散观察']] == [
            ('self', True, 'NATIVE_VISUAL', 'OBSERVATION_ONLY'),
            ('target', True, 'NATIVE_VISUAL', 'OBSERVATION_ONLY'),
        ]

        pixels = {1807: inactive, 2255: inactive}
        state, _, fields = observer.read(lua_codec_image(lua, data, 1, 5, 1, visual=pixels, gamma=gamma, size=1), 1, 1.5)
        assert all(r['value'] is None for r in fields['可驱散观察'])
        for sequence in (6, 7):
            observer.read(lua_codec_image(lua, data, 1, sequence, 1, visual=pixels, gamma=gamma, size=1), 1, 1 + sequence * 0.1)
        state, _, fields = observer.read(lua_codec_image(lua, data, 1, 8, 1, visual=pixels, gamma=gamma, size=1), 1, 1.8)
        assert [(r['unit'], r['value']) for r in fields['可驱散观察']] == [('self', False), ('target', False)]

        # 当前目标代次变化后，目标格立即失效，自身格不受影响。
        changed = bytearray(data)
        changed[1991:1995] = (8).to_bytes(4, 'big')
        state, _, fields = observer.read(lua_codec_image(lua, changed, 1, 9, 1, visual=pixels, gamma=gamma, size=1), 1, 1.9)
        assert state == 'OBSERVING'
        by_unit = {r['unit']: r for r in fields['可驱散观察']}
        assert by_unit['self']['value'] is False
        assert by_unit['target']['value'] is None and by_unit['target']['reason'] == '目标代次变化'


def test_dispel_condition_boundaries_in_priority_list_and_maintenance():
    assert observation_source_allowed('selfDispellable', 'NATIVE_VISUAL', 'maintenance')
    assert observation_source_allowed('selfDispellable', 'NATIVE_VISUAL', 'priority')
    assert observation_source_allowed('targetDispellable', 'NATIVE_VISUAL', 'list')
    assert not observation_source_allowed('targetDispellable', 'NATIVE_VISUAL', 'maintenance')
    assert not observation_source_allowed('selfDispellable', 'PUBLIC', 'maintenance')

    now = 100.0
    observations = [
        {'unit': 'self', 'value': True, 'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY',
         'reason': 'OK', 'observed_at': now},
        {'unit': 'target', 'value': False, 'source': 'NATIVE_VISUAL', 'quality': 'OBSERVATION_ONLY',
         'reason': 'OK', 'observed_at': now},
    ]
    assert dispel_state(observations, now + 0.5)['self']['value'] is True
    assert dispel_state(observations, now + 0.6)['self']['value'] is None
    fields = {'观察帧时间': now, '可驱散观察': observations}
    state = public_state(fields, now, mode='maintenance')
    assert condition({'kind': 'selfDispellable', 'value': True}, {'spellID': 4987}, state) == (True, '可驱散来源 NATIVE_VISUAL')
    assert condition({'kind': 'selfDispellable', 'value': False}, {'spellID': 4987}, state) == (False, '可驱散来源 NATIVE_VISUAL')
    assert condition({'kind': 'targetDispellable', 'value': False}, {'spellID': 4987}, state)[0] is None
    priority = public_state(fields, now, mode='priority')
    assert condition({'kind': 'targetDispellable', 'value': False}, {'spellID': 4987}, priority) == (True, '可驱散来源 NATIVE_VISUAL')
    assert condition({'kind': 'selfDispellable', 'value': None}, {'spellID': 4987}, state)[0] is None


def test_dispel_retries_when_target_appears_out_of_combat():
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={Config={classes={PALADIN=true}}}; units={}; prints={}; target_exists=false; combat=false
      function print(...) prints[#prints+1]=table.concat({...},' ') end
      function issecretvalue(v) return false end
      function InCombatLockdown() return combat end
      function UnitClass(unit) return "圣骑士", "PALADIN", 2 end
      function UnitExists(unit) return target_exists end
      C_SpellBook={IsSpellKnown=function(id,unit) return id==4987 end}
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      function object()
       local f={}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
       function f:SetColorTexture() end
       function f:SetUnit(u) units[#units+1]=u end
       function f:SetEnabled() end; function f:SetAuraSlotEnabled() end; function f:UpdateAllAuras() end
       function f:GetIcon() return nil end
       function f:CreateTexture()
        local t={}; function t:SetAllPoints() end; function t:ClearAllPoints() end
        function t:SetPoint() end; function t:SetSize() end; function t:Show() end; function t:Hide() end
        function t:SetColorTexture() end
        return t
       end
       function f:AddAuraSlot(name,filter,options) options.initializeFrame(object()) end
       return f
      end
      function CreateFrame() return object() end
    ''')
    source = root / 'Tactic Echo Forever' / 'Format10Dispel.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)', source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Dispel.layout(object(),3,true); payload={}; lab.Format10Dispel.write(payload)')
    p = lua.globals().payload
    snap = lua.globals().lab.Format10Dispel.snapshot()
    assert snap['ready'] is True and snap['reason'] == 'OK'
    assert snap['targetReason'] == 'TARGET_INVALID'
    assert [p[i] for i in range(1793, 1801)] == [217, 1, 1, 5, 0, 0, 0, 25]
    assert [p[i] for i in range(2241, 2249)] == [218, 0, 0, 6, 7, 0, 0, 25]
    assert lua.eval("table.concat(units, ',')") == 'player'
    lua.execute('for _=1,10 do payload={}; lab.Format10Dispel.write(payload) end')
    assert lua.eval('#prints') == 0
    data = bytearray(int(p[i + 1] or 0) for i in range(CELLS))
    data[18:28] = bytes((8, 60, 1, 0, 0, 0, 255, 255, 0, 161))
    data[28] = 1
    observer = Format10Observer()
    for sequence in (1, 2, 3, 4):
        _, _, fields = observer.read(
            lua_codec_image(lua, data, 1, sequence, 1, visual={1807: tuple(VISUAL['matched'])},
                            gamma=GAMMAS[0], size=1), 1, 1 + sequence * 0.1)
    assert [(r['unit'], r['value'], r['reason']) for r in fields['可驱散观察']] == [
        ('self', True, 'OK'), ('target', None, 'TARGET_INVALID'),
    ]
    lua.execute('target_exists=true; payload={}; lab.Format10Dispel.write(payload)')
    p = lua.globals().payload
    snap = lua.globals().lab.Format10Dispel.snapshot()
    assert snap['reason'] == 'OK' and snap['targetReason'] == 'OK'
    assert [p[i] for i in range(2241, 2249)] == [218, 1, 1, 6, 0, 0, 0, 25]
    assert lua.eval("table.concat(units, ',')") == 'player,target'
    lua.execute('combat=true; payload={}; lab.Format10Dispel.write(payload)')
    assert lua.globals().lab.Format10Dispel.snapshot()['targetReason'] == 'OK'
    assert lua.eval('#units') == 2
    assert lua.eval('#prints') == 0
