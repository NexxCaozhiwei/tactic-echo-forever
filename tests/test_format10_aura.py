from format10_lua_env import ensure_codec
from pathlib import Path
import sys
import pytest

lupa=pytest.importorskip('lupa.lua51')
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tactic_echo_console'),str(root/'tek_lab')]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from format10_observer import Format10Observer, visual_state
from format10_palette import GAMMAS, display_color, VISUAL
from format10_wire import CELLS
from format10_lua_e2e import lua_codec_image

def test_native_aura_initialization_and_public_metadata():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; count=0; ranges={}; prints={}; has_application_bar=true; aura_overlay_colors={}; aura_base_colors={}; aura_statusbar_colors={}
      function issecretvalue(v) return false end
      function InCombatLockdown() return false end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      function print(s) prints[#prints+1]=s end
      function object(slot_index)
       local f={slot_index=slot_index}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
       function f:SetColorTexture() end; function f:SetUnit() end; function f:SetEnabled() end
       function f:SetAuraSlotEnabled() end; function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end
       function f:UpdateAllAuras() end; function f:GetIcon() return nil end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor(r,g,b,a) if f.slot_index then aura_statusbar_colors[f.slot_index]={r,g,b,a} end end; function f:SetFillStyle() end
       if has_application_bar then function f:SetApplicationBar(bar,options) ranges[#ranges+1]=options.minApplications end end
       function f:CreateTexture()
        local t={}; function t:SetAllPoints() end; function t:ClearAllPoints() end
        function t:SetPoint() end; function t:SetSize() end; function t:Show() end; function t:Hide() end
        function t:SetColorTexture(r,g,b,a)
         self.color={r,g,b,a}
         if f.slot_index then aura_overlay_colors[f.slot_index]=self.color else aura_base_colors[#aura_base_colors+1]=self.color end
        end
        return t
       end
       function f:AddAuraSlot(name,filter,options) count=count+1; local index=tonumber(string.match(name,"(%d+)$")); options.initializeFrame(object(index)) end
       return f
      end
      function CreateFrame(_,_,parent) return object(parent and parent.slot_index) end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Aura.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    p=lua.globals().payload
    ranges=lua.globals().ranges
    assert lua.globals().count==11, lua.globals().lab.Format10Aura.snapshot().reason
    assert len(ranges)==2 and ranges[1]==3 and ranges[2]==3
    colors=lua.globals().aura_overlay_colors
    assert abs(colors[1][1]-VISUAL['matched'][0]/255)<1e-6 and abs(colors[1][2]-VISUAL['matched'][1]/255)<1e-6
    assert abs(colors[11][1]-VISUAL['unmatched'][0]/255)<1e-6 and abs(colors[11][2]-VISUAL['unmatched'][1]/255)<1e-6
    base_colors=lua.globals().aura_base_colors
    assert abs(base_colors[1][1]-VISUAL['unmatched'][0]/255)<1e-6 and abs(base_colors[1][2]-VISUAL['unmatched'][1]/255)<1e-6
    assert [p[i] for i in range(961,969)]==[1,1,0,0,9,0,39,173]
    assert p[29]==1 and p[960+16*10+12]==3

    # 将游戏端原生按钮的底色／覆盖色经 Gamma 和 AP 线帧送入实际 Format10Observer。
    data=bytearray(int(p[i+1] or 0) for i in range(CELLS))
    data[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    data[28]=1
    active=tuple(round(colors[1][i]*255) for i in range(1,4))
    inactive=tuple(round(base_colors[1][i]*255) for i in range(1,4))
    for expected,color in ((True,active),(False,inactive)):
        for gamma in GAMMAS:
            sampled=display_color(color,gamma)
            assert visual_state(sampled) is expected
            observer=Format10Observer()
            pixels={975:color}
            assert observer.read(lua_codec_image(lua,data,1,1,1,visual=pixels,gamma=gamma,size=1),1,1)[0]=='WAITING'
            for sequence in (2,3):
                state,_,fields=observer.read(lua_codec_image(lua,data,1,sequence,1,visual=pixels,gamma=gamma,size=1),1,1+sequence*0.1)
                assert state=='OBSERVING' and fields['光环观察'][0]['value'] is None
                assert fields['光环观察'][0]['quality']=='UNKNOWN'
            state,_,fields=observer.read(lua_codec_image(lua,data,1,4,1,visual=pixels,gamma=gamma,size=1),1,1.4)
            assert state=='OBSERVING'
            assert fields['光环观察'][0]['value'] is expected, fields['光环观察'][0]
            assert fields['光环观察'][0]['source']=='NATIVE_VISUAL'
            assert fields['光环观察'][0]['quality']=='OBSERVATION_ONLY'

    # 阈值光环使用相同绿／橙解码，但携带 threshold=3，语义是“是否达到三层”。
    statusbar_colors=lua.globals().aura_statusbar_colors
    threshold_green=tuple(round(statusbar_colors[11][i]*255) for i in range(1,4))
    threshold_yellow=tuple(round(base_colors[11][i]*255) for i in range(1,4))
    assert threshold_green==VISUAL['matched'] and threshold_yellow==VISUAL['unmatched'] and ranges[2]==3
    threshold_index=960+16*10+15
    for expected,color in ((True,threshold_green),(False,threshold_yellow)):
        for gamma in GAMMAS:
            observer=Format10Observer()
            pixels={threshold_index:color}
            observer.read(lua_codec_image(lua,data,1,1,1,visual=pixels,gamma=gamma,size=1),1,1)
            for sequence in (2,3):
                _,_,fields=observer.read(lua_codec_image(lua,data,1,sequence,1,visual=pixels,gamma=gamma,size=1),1,1+sequence*0.1)
                assert fields['光环观察'][-1]['value'] is None
            _,_,fields=observer.read(lua_codec_image(lua,data,1,4,1,visual=pixels,gamma=gamma,size=1),1,1.4)
            threshold_record=next(row for row in fields['光环观察'] if row['slot']==11)
            assert threshold_record['condition']=='threshold' and threshold_record['threshold']==3
            assert threshold_record['value'] is expected
            assert threshold_record['source']=='NATIVE_VISUAL' and threshold_record['quality']=='OBSERVATION_ONLY'

def test_missing_native_container_fails_closed():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue() return false end; function InCombatLockdown() return false end
      function print() end
      function CreateFrame() return {SetAllPoints=function() end,EnableMouse=function() end,Show=function() end,Hide=function() end} end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Aura.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout({},3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==0 and lua.globals().payload[965]==4

def test_character_plan_changes_replace_identity_only_outside_combat():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; locked=false; TEF10DB={}
      function issecretvalue() return false end; function InCombatLockdown() return locked end
      C_AddOns={LoadAddOn=function() return true end}; AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}; Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      lab.ActiveObservationPlan={revision=1,current=function() return {entries={{kind="aura",index=1,enabled=true,row={spellID=10157,unit="player",filter="HELPFUL",mode="presence"}}}} end}
      function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
       function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end
       function f:SetAuraSlotEnabled() end; function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end; function f:SetApplicationBar() end
       function f:GetIcon() return nil end; function f:CreateTexture() return object() end
       function f:AddAuraSlot(n,filter,opts) opts.initializeFrame(object()) end; return f end
      function CreateFrame() return object() end; function print() end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Aura.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==1 and lua.globals().payload[968]==173
    lua.execute('locked=true; lab.ActiveObservationPlan.revision=2; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==0 and lua.globals().payload[965]==4
    lua.execute('locked=false; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==1


def test_presence_aura_does_not_require_application_bar_but_threshold_does():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; has_application_bar=false
      function issecretvalue() return false end; function InCombatLockdown() return false end; function print() end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      function set_plan(revision,mode,threshold)
       lab.ActiveObservationPlan={revision=revision,current=function() return {entries={{kind="aura",index=1,enabled=true,
        row={spellID=10157,unit="player",filter="HELPFUL",mode=mode,threshold=threshold}}}} end}
      end
      function object()
       local f={}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
       function f:SetUnit() end; function f:SetEnabled() end; function f:SetAuraSlotEnabled() end
       function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end; function f:UpdateAllAuras() end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end
       function f:GetIcon() return nil end; function f:CreateTexture() return object() end
       function f:AddAuraSlot(name,filter,options) options.initializeFrame(object()) end
       if has_application_bar then function f:SetApplicationBar() end end
       return f
      end
      function CreateFrame() return object() end
      set_plan(1,"presence",nil)
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Aura.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==1
    lua.execute('set_plan(2,"threshold",3); lab.Format10Aura.write(payload)')
    assert lua.globals().payload[29]==0


def test_repeated_plan_revisions_reuse_aura_container_per_slot():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; locked=false; aura_container_creates=0; slot_adds=0
      function issecretvalue() return false end; function InCombatLockdown() return locked end; function print() end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      function set_plan(revision,spellID,enabled,mode,threshold)
       lab.ActiveObservationPlan={revision=revision,current=function()
        return {entries={{kind="aura",index=1,enabled=enabled,row={spellID=spellID,unit="player",filter="HELPFUL",mode=mode,threshold=threshold}}}}
       end}
      end
      function object()
       local f={}
       function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
       function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
       function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end
       function f:SetAuraSlotEnabled() end; function f:SetAuraSlotFilterString() end; function f:SetAuraSlotCandidateFilters() end
       function f:SetStatusBarTexture() end; function f:SetStatusBarColor() end; function f:SetFillStyle() end; function f:SetApplicationBar() end
       function f:GetIcon() return nil end; function f:CreateTexture() return object() end
       function f:AddAuraSlot(name,filter,options) slot_adds=slot_adds+1; options.initializeFrame(object()) end
       return f
      end
      function CreateFrame(kind)
       if kind=="AuraContainer" then aura_container_creates=aura_container_creates+1 end
       return object()
      end
      set_plan(1,10157,true,"presence",nil)
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Aura.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(object(),3,true); payload={}; lab.Format10Aura.write(payload)')
    assert lua.globals().lab.Format10Aura.snapshot().created==1
    for revision in range(2,202):
        spell_id=10157 if revision%2 else 10220
        enabled=revision%3!=0
        mode="threshold" if revision%2 else "presence"
        threshold=3 if mode=="threshold" else None
        lua.globals().set_plan(revision,spell_id,enabled,mode,threshold)
        lua.globals().lab.Format10Aura.write(lua.globals().payload)
    assert lua.globals().aura_container_creates==1
    assert lua.globals().slot_adds==1
    assert lua.globals().lab.Format10Aura.snapshot().created==1
    assert lua.globals().lab.Format10Aura.snapshot().ready is True
