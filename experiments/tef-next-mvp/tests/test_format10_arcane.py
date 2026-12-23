from pathlib import Path
import pytest
lupa=pytest.importorskip('lupa.lua51')

def test_public_aura_api_is_preferred_and_value_reaches_bars():
    """公开玩家光环 API 可用时优先取层数，不依赖 CDM 的 auraDataCached 缓存。"""
    lua=_runtime('{cooldownID=123}')
    lua.execute('C_UnitAuras={GetPlayerAuraBySpellID=function(id) if id==400573 then return {applications=2} end end}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
    assert lua.eval('lab.Format10Arcane.last_error') is None


def test_public_aura_secret_applications_passed_directly_to_setvalue():
    """Secret 层数不做比较或转换，原样交给原生 SetValue 渲染。"""
    lua=_runtime('{}')
    lua.execute('SECRET=3; function issecretvalue(v) return v==SECRET end; '
                'C_UnitAuras={GetPlayerAuraBySpellID=function(id) if id==400573 then return {applications=SECRET} end end}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
    assert lua.eval('lab.Format10Arcane.last_error') is None


def test_public_aura_api_failure_falls_back_to_cdm_and_reports_unknown():
    lua=_runtime('{cooldownID=123,auraDataCached={applications=2}}')
    lua.execute('C_UnitAuras={GetPlayerAuraBySpellID=function() return nil end}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
    assert lua.eval('lab.Format10Arcane.last_error') is None
    lua.execute('BuffIconCooldownViewer={GetChildren=function() return {cooldownID=123} end}')
    lua.execute('C_UnitAuras={GetPlayerAuraBySpellID=function() return nil end}; lab.Format10Arcane.update(0.25)')
    assert lua.eval('lab.Format10Arcane.last_error')=='NO_AURA_CACHE'
    lua.execute('C_UnitAuras={GetPlayerAuraBySpellID=function(id) if id==400573 then return {} end end}; lab.Format10Arcane.update(0.25)')
    assert lua.eval('lab.Format10Arcane.last_error')=='NO_AURA_CACHE'
    assert str(lua.eval('lab.Format10Arcane.last_detail')).startswith('PUB:')


def test_arcane_cdm_threshold_bars_use_linked_aura_applications():
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
     lab={}; bars={}; hits=0
     function issecretvalue() return false end; function InCombatLockdown() return false end
     C_AddOns={LoadAddOn=function() return true end}; AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
     Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
     C_CooldownViewer={GetCooldownViewerCooldownInfo=function() return {spellID=400574} end}
     BuffIconCooldownViewer={GetChildren=function() return {cooldownID=123,auraDataCached={applications=2}} end}
     function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
      function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
      function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end; function f:SetStatusBarTexture() end
      function f:SetStatusBarColor() end; function f:SetMinMaxValues() end; function f:SetFillStyle() end
      function f:SetValue(v) self.value=v; hits=hits+1 end; function f:SetApplicationBar() end
      function f:GetIcon() return nil end; function f:CreateTexture() return object() end
      function f:AddAuraSlot(n,filter,opts) opts.initializeFrame(object()) end; return f end
     function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Arcane.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4


def _runtime(children_lua, fail_loads=0):
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
     lab={}; bars={}; hits=0; combat=false; load_calls=0
     function issecretvalue() return false end
     function InCombatLockdown() return combat end
     C_AddOns={LoadAddOn=function()
      load_calls=load_calls+1
      if load_calls<=FAIL_LOADS then return false,'NO_CONTAINER' end
      return true,'ALREADY_LOADED'
     end}
     AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
     Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
     C_CooldownViewer={GetCooldownViewerCooldownInfo=function() return {spellID=400574} end}
     function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
      function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
      function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end; function f:SetStatusBarTexture() end
      function f:SetStatusBarColor() end; function f:SetMinMaxValues() end; function f:SetFillStyle() end
      function f:SetValue(v) self.value=v; hits=hits+1 end; function f:SetApplicationBar() end
      function f:GetIcon() return nil end; function f:CreateTexture() return object() end
      function f:AddAuraSlot(n,filter,opts) opts.initializeFrame(object()) end; return f end
     function CreateFrame() return object() end
    '''.replace('FAIL_LOADS',str(fail_loads)))
    lua.execute('BuffIconCooldownViewer={GetChildren=function() return '+children_lua+' end}')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Arcane.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    return lua


def test_prepare_failure_retries_out_of_combat_instead_of_locking_forever():
    lua=_runtime('{cooldownID=123,auraDataCached={applications=2}}',fail_loads=1)
    lua.execute('lab.Format10Arcane.layout(object(),3,true)')
    lua.execute('lab.Format10Arcane.update(0.05)')
    assert lua.globals().load_calls==1
    assert str(lua.eval('lab.Format10Arcane.last_error')).startswith('PREPARE:')
    assert lua.globals().hits==0
    # 战斗中不重试，且不再永久锁死
    lua.execute('combat=true; for i=1,40 do lab.Format10Arcane.update(0.05) end')
    assert lua.globals().load_calls==1
    # 脱战且退避结束后重试成功
    lua.execute('combat=false; for i=1,40 do lab.Format10Arcane.update(0.05) end')
    assert lua.globals().load_calls>=2
    assert lua.eval('lab.Format10Arcane.last_error') is None
    assert lua.globals().hits>=4


def test_multiple_400574_children_pick_readable_applications():
    lua=_runtime('{cooldownID=123}, {cooldownID=124,auraDataCached={applications=3}}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
    assert lua.eval('lab.Format10Arcane.last_error') is None


def test_unreadable_applications_reports_error_and_keeps_cells_unknown():
    lua=_runtime('{cooldownID=123,auraDataCached={}}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==0
    assert str(lua.eval('lab.Format10Arcane.last_error')).startswith('UNKNOWN_APPLICATIONS')
    lua.execute('local p={}; lab.Format10Arcane.write(p); diag=p[2232]')
    assert lua.globals().diag==9


def test_empty_aura_cache_does_not_shadow_readable_400574_child():
    lua=_runtime('{cooldownID=123,auraDataCached={}}, {cooldownID=124,auraDataCached={applications=3}}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
    assert lua.eval('lab.Format10Arcane.last_error') is None


def test_child_without_aura_cache_is_rejected_cleanly():
    lua=_runtime('{cooldownID=123}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05); local p={}; lab.Format10Arcane.write(p); diag=p[2232]')
    assert lua.globals().hits==0
    assert lua.eval('lab.Format10Arcane.last_error')=='NO_AURA_CACHE'
    assert lua.globals().diag==12


def test_missing_400574_reports_error():
    lua=_runtime('{}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==0
    assert lua.eval('lab.Format10Arcane.last_error')=='NO_400574'


def test_diagnostic_code_publishes_latest_channel_failure():
    lua=_runtime('{}',fail_loads=1)
    payload={}
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05); local p={}; lab.Format10Arcane.write(p); diag=p[2232]')
    assert lua.globals().diag==3  # PREPARE_NO_CONTAINER
    lua.execute('combat=false; for i=1,40 do lab.Format10Arcane.update(0.05) end; local p={}; lab.Format10Arcane.write(p); diag=p[2232]')
    assert lua.globals().diag==8  # NO_400574
    lua.execute('BuffIconCooldownViewer={GetChildren=function() return {cooldownID=123,auraDataCached={applications=2}} end}; lab.Format10Arcane.update(0.25); local p={}; lab.Format10Arcane.write(p); diag=p[2232]')
    assert lua.globals().diag==0  # OK


def test_helpful_aura_containers_filter_400574_buff():
    """12.x 原生只允许 HELPFUL 光环按 spellID 过滤，故 HELPFUL 容器绑 400574 增益。"""
    lua=lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
     lab={}; slots={}
     function issecretvalue() return false end; function InCombatLockdown() return false end
     C_AddOns={LoadAddOn=function() return true end}; AuraContainerSortMethod={ExpirationOnly=1}; AuraContainerSortDirection={Reverse=1}
     Enum={StatusBarFillStyle={StandardNoRangeFill=1}}
     function object() local f={}; function f:SetAllPoints() end; function f:EnableMouse() end; function f:Show() end; function f:Hide() end
      function f:ClearAllPoints() end; function f:SetPoint() end; function f:SetSize() end; function f:SetColorTexture() end
      function f:SetUnit() end; function f:SetEnabled() end; function f:UpdateAllAuras() end; function f:SetStatusBarTexture() end
      function f:SetStatusBarColor() end; function f:SetMinMaxValues() end; function f:SetFillStyle() end
      function f:SetValue() end; function f:SetApplicationBar() end
      function f:GetIcon() return nil end; function f:CreateTexture() return object() end
      function f:AddAuraSlot(n,filter,opts)
       slots[#slots+1]={filter=filter,spell=next(opts.candidateFilters.includeSpellIDs)}
       opts.initializeFrame(object())
      end
      return f end
     function CreateFrame() return object() end
    ''')
    source=Path(__file__).resolve().parents[1]/'format10_lab'/'Format10Arcane.lua'
    lua.execute('assert(loadstring(...))("TEF_Format10_Probe",lab)',source.read_text(encoding='utf-8'))
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert [lua.eval(f'slots[{i}].filter') for i in range(1,6)]==['HELPFUL']*5
    assert [lua.eval(f'slots[{i}].spell') for i in range(1,6)]==[400574]*5

def test_secret_containing_cache_is_read_without_accessibility_veto():
    """战斗中缓存表可能含 Secret 字段；不得用 issecrettable／canaccesstable 前置否决。"""
    lua=_runtime('{cooldownID=123,auraDataCached={applications=SECRET}}')
    lua.execute('SECRET=2; function issecretvalue(v) return v==SECRET end; '
                'function issecrettable() return true end; '
                'function canaccesstable() error("FORBIDDEN") end')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
    assert lua.eval('lab.Format10Arcane.last_error') is None


def test_cache_secret_table_without_field_reports_not_accessible():
    """缓存存在但字段无法读取时报告独立诊断码，不混同为无缓存。"""
    lua=_runtime('{cooldownID=123,auraDataCached=SECRET_TABLE}')
    lua.execute('SECRET_TABLE=setmetatable({},{__index=function() error("SECRET") end})')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==0
    assert lua.eval('lab.Format10Arcane.last_error')=='CACHE_NOT_ACCESSIBLE'
    lua.execute('local p={}; lab.Format10Arcane.write(p); diag=p[2232]')
    assert lua.globals().diag==14


def test_cdm_is_read_before_public_aura_api():
    """CDM 缓存可读时先取 CDM，不在其之前调用公开光环 API，避免战斗中干扰缓存读取。"""
    lua=_runtime('{cooldownID=123,auraDataCached={applications=2}}')
    lua.execute('PUB_CALLED=0; C_UnitAuras={GetPlayerAuraBySpellID=function() PUB_CALLED=PUB_CALLED+1; return {applications=3} end}')
    lua.execute('lab.Format10Arcane.layout(object(),3,true); lab.Format10Arcane.update(0.05)')
    assert lua.globals().hits==4
    assert lua.eval('lab.Format10Arcane.last_error') is None
    assert lua.eval('PUB_CALLED')==0
