from format10_lua_env import ensure_codec
from pathlib import Path
import xml.etree.ElementTree as ET
import pytest
lupa=pytest.importorskip('lupa.lua51')

def test_addon_hotkeys_use_the_clients_dedicated_bindings_file():
    root=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'
    toc=(root/'Tactic Echo Forever.toc').read_text(encoding='utf-8')
    bindings=ET.parse(root/'Bindings.xml').getroot()
    assert bindings.tag=='Bindings'
    assert [item.get('name') for item in bindings]==[
        'TEF10_TOGGLE_INTENT','TEF10_OPEN_GATE','TEF10_CLOSE_GATE']
    assert all(item.get('runOnUp')=='true' for item in bindings)
    assert 'ControlBindings.xml' not in toc and 'Bindings.xml' not in toc
    assert not (root/'ControlBindings.xml').exists()

def test_probe_is_hidden_by_default_and_refuses_simultaneous_source():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; shown=false; prints={}; registered={}; SlashCmdList={}; UIParent={}
      function issecretvalue(v) return false end
      C_AddOns={IsAddOnLoaded=function() return true end}
      function CreateFrame() return {SetFrameStrata=function() end,EnableMouse=function() end,
        Hide=function() shown=false end,Show=function() shown=true end,SetScript=function() end,RegisterEvent=function(self,event) registered[event]=true end} end
      function print(v) prints[#prints+1]=v end
    ''')
    root=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'
    for name in ('Format10Codec.lua','Probe.lua'):
        ensure_codec(lua)
        lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(root/name).read_text(encoding='utf-8'))
    assert lua.globals().shown is False
    assert lua.globals().registered['UNIT_SPELLCAST_SENT'] is True
    assert lua.globals().registered['UNIT_SPELLCAST_SUCCEEDED'] is True
    assert lua.globals().registered['UNIT_SPELLCAST_FAILED_QUIET'] is True
    lua.execute('SlashCmdList.TEFFORMAT10PROBE("start")')
    assert lua.globals().shown is False
    assert '旧版插件' in lua.globals().prints[1]

def test_regen_enabled_is_registered_and_retries_deferred_native_aura_configuration():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={RuntimeControls={retryKeys=function() keys=(keys or 0)+1 end},
           Format10Aura={retry=function() auras=(auras or 0)+1 end}}
      UIParent={}; SlashCmdList={}; registered={}; keys=0; auras=0; prints={}
      function print(value) prints[#prints+1]=value end
      function issecretvalue() return false end
      function CreateFrame()
        local f={scripts={}}
        function f:SetFrameStrata() end; function f:EnableMouse() end; function f:Hide() end
        function f:RegisterEvent(event) registered[event]=true end
        function f:SetScript(name,callback) self.scripts[name]=callback end
            probe=f; return f
      end
    ''')
    root=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(root/'Probe.lua').read_text(encoding='utf-8'))
    assert lua.globals().registered['PLAYER_REGEN_ENABLED'] is True
    assert lua.globals().registered['SPELLS_CHANGED'] is True
    lua.execute('probe.scripts.OnEvent(probe,"PLAYER_REGEN_ENABLED")')
    assert lua.eval('keys')==1
    assert lua.eval('auras')==1
    lua.execute('SlashCmdList.TEFFORMAT10PROBE("aura retry")')
    assert lua.eval('auras')==2
    assert '下个采集周期' in lua.globals().prints[1]

def test_spellbook_change_event_invalidates_and_refreshes_public_catalog():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={SpellbookCatalog={invalidate=function() invalidated=(invalidated or 0)+1 end,
        refresh=function() refreshed=(refreshed or 0)+1 end}}
      UIParent={}; SlashCmdList={}; registered={}; prints={}
      function print(value) prints[#prints+1]=value end
      function issecretvalue() return false end
      function CreateFrame()
        local f={scripts={}}
        function f:SetFrameStrata() end; function f:EnableMouse() end; function f:Hide() end
        function f:RegisterEvent(event) registered[event]=true end
        function f:SetScript(name,callback) self.scripts[name]=callback end
        probe=f; return f
      end
    ''')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Probe.lua').read_text(encoding='utf-8'))
    lua.execute('probe.scripts.OnEvent(probe,"SPELLS_CHANGED")')
    assert lua.eval('invalidated')==1 and lua.eval('refreshed')==1

def test_native_aura_containers_are_retargeted_and_reused_across_many_config_revisions():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; TEF10DB={}; inCombat=false; counts={}; activePlan={revision=1,entries={
        {kind="aura",index=1,row={spellID=10157,filter="HELPFUL",unit="player",mode="presence"},enabled=true}}}
      lab.ActiveObservationPlan={revision=1,current=function() return activePlan end}
      function InCombatLockdown() return inCombat end; function issecretvalue() return false end
      C_AddOns={LoadAddOn=function() return true end}
      AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
      Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
      local function newFrame(kind,parent)
        counts[kind]=(counts[kind] or 0)+1
        local f={kind=kind,parent=parent,shown=true}
        if parent and parent.children then table.insert(parent.children,f) end
        function f:SetAllPoints() end; function f:SetUnit(unit) self.unit=unit end
        function f:EnableMouse() end; function f:ClearAllPoints() end; function f:SetPoint() end
        function f:SetSize() end; function f:SetColorTexture() end; function f:SetStatusBarTexture() end
        function f:SetStatusBarColor() end; function f:SetFillStyle() end; function f:SetApplicationBar() end
        function f:SetEnabled(value) self.enabled=value end; function f:SetAuraSlotEnabled(_,key,value) self.slotEnabled=value end
        function f:SetAuraSlotFilterString(_,key,value) self.filter=value end
        function f:SetAuraSlotCandidateFilters(_,key,value) self.candidates=value end
        function f:UpdateAllAuras() self.updates=(self.updates or 0)+1 end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end
        function f:IsShown() return self.shown end; function f:GetIcon() return nil end
        function f:CreateTexture() return newFrame("Texture",self) end
        function f:AddAuraSlot(key,filter,options)
          self.key=key; self.filter=filter; self.options=options
          options.initializeFrame(newFrame("Button",self))
        end
        return f
      end
      function CreateFrame(kind,name,parent) return newFrame(kind,parent) end
      hostParent=newFrame("Parent",nil)
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'Format10Aura.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Aura.layout(hostParent,1,true); lab.Format10Aura.prepare()')
    assert lua.globals().counts['AuraContainer']==1
    first=lua.eval('lab.Format10Aura.snapshot()')
    assert first['ready'] is True, first['reason']
    lua.execute('''
      for revision=2,202 do
        activePlan={revision=revision,entries={
          {kind="aura",index=1,row={spellID=10000+revision,filter=(revision%2==0 and "HELPFUL" or "HARMFUL"),unit="player",mode="presence"},enabled=true},
          {kind="aura",index=2,row={spellID=30000+revision,filter="HELPFUL",threshold=3,unit="player",mode="threshold"},enabled=true}}}
        lab.ActiveObservationPlan.revision=revision
        lab.Format10Aura.prepare()
      end
    ''')
    snapshot=lua.eval('lab.Format10Aura.snapshot()')
    assert lua.globals().counts['AuraContainer']==2
    assert snapshot['created']==2 and snapshot['capacity']==16 and snapshot['ready'] is True

def test_format10_registers_the_restored_aura_and_cdm_configuration_panel():
    root=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'
    toc=(root/'Tactic Echo Forever.toc').read_text(encoding='utf-8')
    assert 'ObservationPanel.lua' in toc
    assert toc.index('CharacterProfile.lua')<toc.index('ObservationPanel.lua')<toc.index('RuntimeControls.lua')<toc.index('Probe.lua')
    panel=(root/'ObservationPanel.lua').read_text(encoding='utf-8')
    probe=(root/'Probe.lua').read_text(encoding='utf-8')
    controls=(root/'RuntimeControls.lua').read_text(encoding='utf-8')
    assert '光环／CDM 各最多 16 槽' in panel and 'lab.CharacterProfile.write' in panel
    assert 'message=="obsui" or message=="observations"' in probe
    assert 'function M.buildInline(parent)' in controls
    assert 'TEF10ControlPanel' not in controls
    assert 'lab.ObservationPanel.open("controls")' in controls
    assert 'AP 条 Ctrl+左键启停、Ctrl+右键运行设置' in probe
    assert 'hudCommand' not in controls and 'TEF10DispatchHUD' not in controls
    assert 'ObservationPanel.open("overview")' in probe
    assert 'ObservationPanel.open("cdm")' in probe
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={}')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',panel)
    assert lua.eval('type(lab.ObservationPanel.open)')=='function'

def test_observation_panel_stages_and_saves_aura_for_the_current_character():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      local saved={version=1,budgets={aura=16,cdm=16,total=32},aura={},cdm={}}
      local function copy(v) if type(v)~='table' then return v end local out={} for k,x in pairs(v) do out[k]=copy(x) end return out end
      lab={ObservationValidator={class=function(v) return v end,profile=function(v) return v end},CharacterProfile={},
           Format10PublicState={collect=function() return {8,60,1,0,1,0,255,255,0} end}}
      function lab.CharacterProfile.read(db,class) return copy(saved) end
      function lab.CharacterProfile.write(class,profile) saved=copy(profile); return true end
      function lab.saved() return saved end
      function issecretvalue(v) return false end
      function UnitClass() return '法师','MAGE' end
      function InCombatLockdown() return false end
      C_Spell={GetSpellName=function(id) return '奥术智慧' end}
      UIParent={children={}}
      local function frame(kind,name,parent)
        local f={kind=kind,name=name,parent=parent,children={},scripts={},shown=true,checked=false}
        if parent and parent.children then table.insert(parent.children,f) end
        function f:SetSize() end; function f:SetPoint() end; function f:SetFrameStrata() end
        function f:SetMovable() end; function f:EnableMouse() end; function f:RegisterForDrag() end
        function f:SetClampedToScreen() end; function f:StartMoving() end; function f:StopMovingOrSizing() end
        function f:SetScript(k,v) self.scripts[k]=v end; function f:SetMaxLetters() end; function f:SetAutoFocus() end
        function f:ClearFocus() end; function f:SetJustifyH() end; function f:SetWidth() end; function f:SetTextColor() end
        function f:SetText(v,user) self.text=v; if self.scripts.OnTextChanged then self.scripts.OnTextChanged(self,user==true) end end
        function f:GetText() return self.text or '' end; function f:SetChecked(v) self.checked=v end; function f:GetChecked() return self.checked end
        function f:SetEnabled(v) self.enabled=v end; function f:SetShown(v) self.shown=v end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end; function f:IsShown() return self.shown end
        function f:CreateFontString() return frame('FontString',nil,self) end
        if name=='TEF10ObservationPanel' then f.TitleText=frame('FontString',nil,f); _G[name]=f end
        if kind=='CheckButton' then f.Text=frame('FontString',nil,f) end
        return f
      end
      function CreateFrame(kind,name,parent,template) return frame(kind,name,parent) end
      function click(parent,text)
        for _,child in ipairs(parent.children) do
          if child.text==text and child.scripts.OnClick then child.scripts.OnClick(child); return true end
          if click(child,text) then return true end
        end
        return false
      end
      function clickIndex(parent,index)
        for _,child in ipairs(parent.children) do
          if child.index==index and child.scripts.OnClick then child.scripts.OnClick(child); return true end
          if clickIndex(child,index) then return true end
        end
        return false
      end
    ''')
    root=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'
    source=(root/'ObservationPanel.lua').read_text(encoding='utf-8')
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source)
    lua.execute('''
      assert(lab.ObservationPanel.open("overview"))
      local panel=TEF10ObservationPanel
      assert(panel.pageTitle.text=="状态总览")
      assert(click(panel,"基础"))
      assert(panel.pageTitle.text=="基础观察")
      assert(panel.pageBody.text:find("职业：法师",1,true))
      assert(panel.pageBody.text:find("目标敌对：未知",1,true))
      assert(click(panel,"光环"))
      assert(panel.auraForm.shown==true and panel.pagePanel.shown==false)
      assert(click(panel,"CDM"))
      assert(panel.cdmForm.shown==true and panel.auraForm.shown==false)
      assert(click(panel,"总览"))
      assert(lab.ObservationPanel.open("aura"))
      assert(panel.auraForm.shown==true)
      panel.auraForm.inputs.id:SetText('10157',true)
      panel.auraForm.inputs.priority:SetText('50',true)
      assert(click(panel,'暂存条目'))
      assert(click(panel,'保存当前角色'))
      local current=lab.saved(); current.aura[2]={spellID=12345,mode='unresolved',enabled=true,priority=50}
      assert(click(panel,'放弃草稿'))
      assert(clickIndex(panel,2))
      panel.auraForm.inputs.priority:SetText('60',true)
      assert(click(panel,'暂存条目'))
      assert(click(panel,'保存当前角色'))
    ''')
    saved=lua.eval('lab.saved()')
    assert saved['aura'][1]['spellID']==10157
    assert saved['aura'][1]['unit']=='player' and saved['aura'][1]['filter']=='HELPFUL'
    assert saved['aura'][2]['mode']=='unresolved' and saved['aura'][2]['unit'] is None and saved['aura'][2]['filter'] is None

def test_all_format10_lua_sources_parse_with_lua51():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    root=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'
    files=sorted(root.rglob('*.lua'))
    for source in files:
        lua.execute('assert(loadstring(...))',source.read_text(encoding='utf-8'))
    assert len(files)>=20

def test_probe_emits_only_simulated_frame_and_stops_when_legacy_appears():
    import sys
    from PIL import Image
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/'tek_lab'))
    from format10_wire import decode_frame
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; shown=false; legacy=false; colors={}; SlashCmdList={}
      UIParent={GetEffectiveScale=function() return 1 end}; PixelUtil={GetPixelToUIUnitFactor=function() return 1 end}
      function issecretvalue(v) return false end
      C_AddOns={IsAddOnLoaded=function() return legacy end}; function print(v) end
      function CreateFrame() local f={scripts={}}
        function f:SetFrameStrata() end; function f:EnableMouse() end; function f:Hide() shown=false end
        function f:Show() shown=true end; function f:SetScript(k,v) self.scripts[k]=v end; function f:RegisterEvent() end
        function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end
        function f:CreateTexture(layer,layerName)
          if layer=="BORDER" or layerName=="BORDER" then
            local t={}
            function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
            function t:SetColorTexture() end
            return t
          end
          local index=#colors+1; colors[index]={0,0,0}; local t={}
          function t:ClearAllPoints() end; function t:SetPoint() end; function t:SetSize() end
          function t:SetColorTexture(r,g,b) colors[index]={r,g,b} end
          return t end
        probe=f; return f end
    ''')
    for name in ('Format10Codec.lua','PublicState.lua','Probe.lua'):
        ensure_codec(lua)
        lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',(root/'Tactic Echo Forever'/name).read_text(encoding='utf-8'))
    lua.execute('SlashCmdList.TEFFORMAT10PROBE("start"); probe.scripts.OnUpdate(probe,0.06)')
    image=Image.new('RGB',(160,16)); colors=lua.globals().colors
    for i in range(2560): image.putpixel((i%160,i//160),tuple(round(colors[i+1][c]*255) for c in (1,2,3)))
    # 发送端声明格宽为1，按1×1使用测试颜色而不改变语义。
    frame=decode_frame(image,1)
    assert frame.mode==0 and frame.sequence==1
    lua.execute('''
      function UnitClass() return "法师","MAGE" end; function UnitLevel() return 60 end
      function UnitIsDeadOrGhost() return false end; function UnitAffectingCombat() return false end
      function GetUnitSpeed() return 0 end; function UnitExists() return false end
      function UnitCastingInfo() return nil end; function UnitChannelInfo() return nil end
      SlashCmdList.TEFFORMAT10PROBE("live"); probe.scripts.OnUpdate(probe,0.06)
    ''')
    # 中心采样使用同一绘制结果。
    small=Image.new('RGB',(160,16))
    for i in range(2560): small.putpixel((i%160,i//160),tuple(round(colors[i+1][c]*255) for c in (1,2,3)))
    frame=decode_frame(small,1)
    assert frame.mode==1 and list(frame.public[18:28])==[8,60,1,0,0,0,255,255,0,161]
    lua.execute('legacy=true; probe.scripts.OnUpdate(probe,0.06)')
    assert lua.globals().shown is False

def test_public_state_uses_only_explicitly_public_values():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; secret=false
      function issecretvalue(v) return secret end
      function UnitClass() return "法师","MAGE" end
      function UnitLevel() return 60 end
      function UnitIsDeadOrGhost(unit) return false end
      function UnitAffectingCombat(unit) return false end
      function GetUnitSpeed(unit) return 0 end
      function UnitExists(unit) return false end
      function UnitCastingInfo(unit) return nil end
      function UnitChannelInfo(unit) return nil end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'PublicState.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    values=lua.eval('lab.Format10PublicState.collect()')
    assert [values[i] for i in range(1,10)]==[8,60,1,0,0,0,255,255,0]
    lua.execute('secret=true')
    values=lua.eval('lab.Format10PublicState.collect()')
    assert [values[i] for i in range(1,10)]==[255]*9

def test_public_state_moving_uses_plain_boolean_in_combat():
    """战斗中 GetUnitSpeed 变为 secret，但 IsPlayerMoving 仍是公开布尔值。"""
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={}; secret=false; speed_secret=false; moving_value=false
      function issecretvalue(v)
        if type(v)=="number" and speed_secret then return true end
        return secret
      end
      function UnitClass() return "圣骑士","PALADIN" end
      function UnitLevel() return 60 end
      function UnitIsDeadOrGhost(unit) return false end
      function UnitAffectingCombat(unit) return true end
      function IsPlayerMoving() return moving_value end
      function GetUnitSpeed(unit) return 7 end
      function UnitExists(unit) return false end
      function UnitCastingInfo(unit) return nil end
      function UnitChannelInfo(unit) return nil end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'PublicState.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('speed_secret=true; moving_value=false')
    assert lua.eval('lab.Format10PublicState.collect()')[5]==0
    lua.execute('moving_value=true')
    assert lua.eval('lab.Format10PublicState.collect()')[5]==1
    lua.execute('secret=true')
    assert lua.eval('lab.Format10PublicState.collect()')[5]==255
    lua.execute('secret=false; IsPlayerMoving=nil; speed_secret=false; GetUnitSpeed=function() return 0 end')
    assert lua.eval('lab.Format10PublicState.collect()')[5]==0

def test_runtime_controls_are_character_scoped_and_encode_explicit_defaults():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end; function GetBindingAction() return "" end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; assert(lab.RuntimeControls.initialize(db))')
    payload=lua.table()
    lua.eval('lab.RuntimeControls.write')(payload)
    # 门禁默认开启：payload[71]=intent、payload[72]=gate 均为 1。
    assert [payload[i] for i in range(65,75)]==[235,2,1,1,2,0,1,1,1,0]
    lua.execute('assert(lab.RuntimeControls.setSemiKey("E"))')
    state=lua.eval('lab.RuntimeControls.snapshot()')
    assert state['semiKey']=='E'
    payload=lua.table(); lua.eval('lab.RuntimeControls.write')(payload)
    assert payload[74]==5
    assert lua.eval('lab.RuntimeControls.clean(db.dispatchControl).semiKey')=='E'
    lua.execute('assert(lab.RuntimeControls.set("intent",true))')
    state=lua.eval('lab.RuntimeControls.snapshot()')
    assert state['intent'] is True and state['gate']==1

def test_manual_gate_stays_open_out_of_combat_until_explicit_close():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); lab.RuntimeControls.openGate(); lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert '持续放行' in lua.eval('lab.RuntimeControls.openGateMessage()')
    lua.execute('now=20; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    lua.execute('combat=true; now=21; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    lua.execute('combat=false; now=23; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    lua.execute('lab.RuntimeControls.closeGate()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    lua.execute('lab.RuntimeControls.worldChanged()')
    # 世界切换（含进游戏/reload 的 PLAYER_ENTERING_WORLD）默认恢复放行。
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1

def test_auto_mode_auto_reopens_intent_on_next_combat_after_combat_exit_autoclose():
    """S3（2027-01-02 用户确认）：auto 模式脱战自动关闭 intent 后，下一场进战自动重开。"""
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); assert(lab.RuntimeControls.set("mode","auto")); assert(lab.RuntimeControls.set("autoStart",false))')
    lua.execute('combat=true; now=2; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    lua.execute('combat=false; now=3; lab.RuntimeControls.update()')
    # 脱战自动关闭并记忆；autoStart 关闭时这是唯一能让下一场自动重开的路径。
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    lua.execute('combat=true; now=4; lab.RuntimeControls.update()')
    # 下一场进战：自动重开意图与门禁。
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    # 自动重开后再次脱战，循环保持稳定。
    lua.execute('combat=false; now=5; lab.RuntimeControls.update()')
    lua.execute('combat=true; now=6; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1

def test_auto_mode_manual_intent_close_is_not_auto_reopened():
    """S3 语义边界：用户手动关闭的意图不自动重开，仅脱战自动关闭才重开。"""
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); assert(lab.RuntimeControls.set("mode","auto")); assert(lab.RuntimeControls.set("autoStart",false))')
    lua.execute('assert(lab.RuntimeControls.set("intent",false))')
    lua.execute('combat=true; now=2; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    lua.execute('combat=false; now=3; lab.RuntimeControls.update()')
    lua.execute('combat=true; now=4; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0

def test_auto_mode_intent_autoclose_memory_cleared_on_mode_change():
    """S3 语义边界：模式切换清除自动重开记忆，避免跨模式残留。"""
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); assert(lab.RuntimeControls.set("mode","auto")); assert(lab.RuntimeControls.set("autoStart",false))')
    lua.execute('combat=true; now=2; lab.RuntimeControls.update()')
    lua.execute('combat=false; now=3; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    lua.execute('assert(lab.RuntimeControls.set("mode","manual")); assert(lab.RuntimeControls.set("mode","auto"))')
    lua.execute('combat=true; now=4; lab.RuntimeControls.update()')
    # 记忆已被模式切换清除：autoStart 仍关闭，进战不自动重开。
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False

def test_gate_reports_combat_judgment_unavailable_then_recovers():
    """S2（2027-01-02）：连续约 1 秒拿不到公开战斗值时点亮故障灯；恢复后熄灭。

    门禁保持原状态，不因未知推断放行或关闭。
    """
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db)')
    gate_before=lua.eval('lab.RuntimeControls.snapshot().gate')
    lua.execute('UnitAffectingCombat=nil')
    for _ in range(20): lua.execute('lab.RuntimeControls.update()')
    assert '战斗判定不可用' in lua.eval('lab.RuntimeControls.describe()')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==gate_before
    lua.execute('function UnitAffectingCombat() return false end')
    lua.execute('lab.RuntimeControls.update()')
    assert '战斗判定不可用' not in lua.eval('lab.RuntimeControls.describe()')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==gate_before

def test_semi_auto_can_open_gate_and_requires_combat_confirmation():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); assert(lab.RuntimeControls.set("mode","semi")); assert(lab.RuntimeControls.openGate()); lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==2
    lua.execute('combat=true; now=2; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1

def test_nonmanual_wait_gate_keeps_its_bounded_combat_wait():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); lab.RuntimeControls.set("mode","semi"); lab.RuntimeControls.openGate(); now=17; lab.RuntimeControls.update()')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False

def test_runtime_control_commands_change_saved_character_state():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('lab={}; function issecretvalue(v) return false end; function print() end')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); lab.RuntimeControls.command("permission off")')
    assert lua.eval('lab.RuntimeControls.snapshot().permission') is False
    lua.execute('lab.RuntimeControls.command("mode stop"); lab.RuntimeControls.command("intent toggle")')
    assert lua.eval('lab.RuntimeControls.snapshot().mode')=='stop'
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.openGate()')==(False,'游戏端派发许可已关闭')

def test_semi_auto_key_is_plain_and_cannot_conflict_with_control_hotkeys():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end; function print() end
      base={}; overrides={}; function GetBindingAction(key,include) if include then return overrides[key] or base[key] or "" end return base[key] or "" end
      function InCombatLockdown() return false end; function CreateFrame() return {} end
      function ClearOverrideBindings() overrides={} end
      function SetOverrideBinding(owner,priority,key,command) overrides[key]=command; return true end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); assert(lab.RuntimeControls.setKey("intent","CTRL-E"))')
    assert lua.eval('lab.RuntimeControls.setSemiKey("CTRL-F")')[0] is False
    assert lua.eval('lab.RuntimeControls.setSemiKey("E")')[0] is True
    revision_before=lua.eval('lab.RuntimeControls.snapshot().revision')
    ok,reason=lua.eval('lab.RuntimeControls.setKey("open","E")')
    assert ok is False and '半自动触发键重复' in reason
    lua.execute('base.E="ACTIONBUTTON5"')
    ok,reason=lua.eval('lab.RuntimeControls.setSemiKey("E")')
    assert ok is False and '基础绑定' in reason
    assert lua.eval('lab.RuntimeControls.validateSemiKey()')[0] is False
    revision_blocked=lua.eval('lab.RuntimeControls.snapshot().revision')
    assert revision_blocked!=revision_before
    payload=lua.table(); lua.eval('lab.RuntimeControls.write')(payload); assert payload[74]==0
    lua.execute('base.E=""')
    assert lua.eval('lab.RuntimeControls.validateSemiKey()')[0] is True
    assert lua.eval('lab.RuntimeControls.snapshot().revision')!=revision_blocked
    payload=lua.table(); lua.eval('lab.RuntimeControls.write')(payload); assert payload[74]==5
    assert lua.eval('lab.RuntimeControls.setSemiKey("CTRL-E")')[0] is False

def test_runtime_hotkeys_only_temporarily_bind_verified_unbound_keys():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end; function print() end
      base={Q="ACTIONBUTTON1"}; overrides={}; in_combat=false; frames=0
      function GetBindingAction(key,include) if include then return overrides[key] or base[key] or "" end return base[key] or "" end
      function InCombatLockdown() return in_combat end
      function CreateFrame() frames=frames+1; return {id=frames} end
      function ClearOverrideBindings(owner) overrides={} end
      function SetOverrideBinding(owner,priority,key,command) overrides[key]=command; return true end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); assert(lab.RuntimeControls.setKey("intent","CTRL-Q"))')
    assert lua.eval('overrides["CTRL-Q"]')=='TEF10_TOGGLE_INTENT'
    assert lua.eval('base.Q')=='ACTIONBUTTON1'
    ok,reason=lua.eval('lab.RuntimeControls.setKey("open","Q")')
    assert ok is False and '基础绑定' in reason and lua.eval('overrides["CTRL-Q"]')=='TEF10_TOGGLE_INTENT'
    ok,reason=lua.eval('lab.RuntimeControls.setKey("open","CTRL-Q")')
    assert ok is False and '多个操作' in reason
    lua.execute('in_combat=true; assert(lab.RuntimeControls.setKey("intent","F2")); assert(lab.RuntimeControls.pendingKeys)')
    assert lua.eval('overrides["CTRL-Q"]')=='TEF10_TOGGLE_INTENT'
    lua.execute('in_combat=false; lab.RuntimeControls.retryKeys()')
    assert lua.eval('overrides["F2"]')=='TEF10_TOGGLE_INTENT'
    assert lua.eval('overrides["CTRL-Q"]') is None

def test_dispatch_controls_are_embedded_and_hud_start_stop_use_existing_gate():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
      lab={ObservationPanel={open=function(section) opened=section; return true end}}
      function issecretvalue(v) return false end; function print() end; UIParent={}
      overrides={}; base={}; in_combat=false
      function GetBindingAction(key,effective) if effective then return overrides[key] or base[key] or "" end return base[key] or "" end
      function ClearOverrideBindings() overrides={} end
      function SetOverrideBinding(_,_,key,action) overrides[key]=action; return true end
      function InCombatLockdown() return in_combat end
      function IsControlKeyDown() return true end; function IsAltKeyDown() return false end; function IsShiftKeyDown() return false end
      function fakeText()
        local t={}; function t:SetPoint() end; function t:SetWidth() end; function t:SetJustifyH() end; function t:SetText(v) self.text=v end
        function t:SetTextColor() end; function t:SetSize() end; function t:SetAllPoints() end; function t:SetColorTexture() end
        return t
      end
      function CreateFrame(kind,name,parent,template)
        local f={scripts={},TitleText=fakeText(),Text=fakeText(),checked=false,text="",shown=true}
        function f:SetSize(w,h) self.width=w; self.height=h end
        function f:GetSize() return self.width,self.height end
        function f:SetPoint(...) self.point={...} end; function f:ClearAllPoints() end
        function f:SetMovable() end; function f:SetFrameStrata() end; function f:SetClampedToScreen() end
        function f:EnableMouse() end; function f:RegisterForDrag() end
        function f:SetScript(k,v) self.scripts[k]=v end; function f:StartMoving() self.moving=true end; function f:StopMovingOrSizing() self.stopped=true end
        function f:CreateFontString() return fakeText() end; function f:CreateTexture() return fakeText() end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end; function f:SetShown(v) self.shown=v end
        function f:SetText(v) self.text=v end; function f:GetText() return self.text end; function f:SetChecked(v) self.checked=v end
        function f:GetChecked() return self.checked end; function f:SetAutoFocus() end; function f:ClearFocus() self.focus=false end
        function f:SetPropagateKeyboardInput(v) self.propagate=v end
        return f
      end
    ''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('db={}; lab.RuntimeControls.initialize(db); assert(lab.RuntimeControls.openPanel()); assert(opened=="controls"); lab.RuntimeControls.buildInline(UIParent)')
    assert lua.eval('db.dispatchHUD') is None
    assert lua.eval('lab.RuntimeControls.hud') is None
    assert lua.eval('lab.RuntimeControls.ensureHUD') is None
    assert lua.eval('lab.RuntimeControls.setHUDVisible') is None
    assert lua.eval('lab.RuntimeControls.panel==lab.RuntimeControls.inlineRoot') is True
    # 门禁默认开启：初始化后已是 intent=true / gate=1；启停入口先关门，再点开门。
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    lua.execute('lab.RuntimeControls.stopFromHUD()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    lua.execute('lab.RuntimeControls.startFromHUD()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    lua.execute('lab.RuntimeControls.panelKeys.intent.scripts.OnKeyDown(lab.RuntimeControls.panelKeys.intent,"Q")')
    assert lua.eval('lab.RuntimeControls.panelKeys.intent.text')=='CTRL-Q'
    assert lua.eval('lab.RuntimeControls.panelKeys.intent.propagate') is False
    lua.execute('lab.RuntimeControls.panelSemiKey.scripts.OnKeyDown(lab.RuntimeControls.panelSemiKey,"E")')
    assert lua.eval('lab.RuntimeControls.panelSemiKey.text')=='E'
    lua.execute('assert(lab.RuntimeControls.setSemiKey("E")); lab.RuntimeControls.panelSemiClear.scripts.OnClick(lab.RuntimeControls.panelSemiClear)')
    assert lua.eval('lab.RuntimeControls.snapshot().semiKey')==''


def test_gate_defaults_open_on_login_reload_and_world_change_but_honors_hard_gates():
    """进游戏、reload、世界切换后门禁默认放行；许可/信号/停止模式硬门禁仍生效。"""
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''lab={}; function issecretvalue(v) return false end; function GetBindingAction() return "" end
      combat=false; now=1; function UnitAffectingCombat() return combat end; function GetTime() return now end''')
    source=Path(__file__).resolve().parents[1]/'Tactic Echo Forever'/'RuntimeControls.lua'
    ensure_codec(lua)
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    # 首次登录：默认放行
    lua.execute('db={}; assert(lab.RuntimeControls.initialize(db))')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    # reload：即使上次关过门，重新初始化仍默认放行
    lua.execute('lab.RuntimeControls.closeGate(); assert(lab.RuntimeControls.set("intent",false))')
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    lua.execute('db2={dispatchControl=db.dispatchControl}; assert(lab.RuntimeControls.initialize(db2))')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    # PLAYER_ENTERING_WORLD（登录与 reload 均触发）：保持默认放行
    lua.execute('lab.RuntimeControls.worldChanged()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is True
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==1
    # 硬门禁：许可关闭、信号关闭、停止模式仍强制关闭
    lua.execute('assert(lab.RuntimeControls.set("permission",false)); lab.RuntimeControls.worldChanged()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    lua.execute('assert(lab.RuntimeControls.set("permission",true)); assert(lab.RuntimeControls.set("signal",false)); lab.RuntimeControls.worldChanged()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
    lua.execute('assert(lab.RuntimeControls.set("signal",true)); assert(lab.RuntimeControls.set("mode","stop")); lab.RuntimeControls.worldChanged()')
    assert lua.eval('lab.RuntimeControls.snapshot().intent') is False
    assert lua.eval('lab.RuntimeControls.snapshot().gate')==0
