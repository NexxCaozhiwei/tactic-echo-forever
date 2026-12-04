from test_observation_manager import ROOT, setup


def runtime(actual_editor=False):
    lua=setup()
    lua.execute('''
      UIParent={GetWidth=function() return 800 end,GetHeight=function() return 500 end}; widgets={}
      function UnitClass() return "法师","MAGE" end
      TEF_StateLabDB=db
      function CreateFrame(kind,name,parent,template)
        local f={kind=kind,name=name,shown=true,value="",scripts={},scroll=0}; widgets[#widgets+1]=f
        function f:SetSize(w,h) self.width=w; self.height=h end; function f:SetPoint(...) self.point={...} end; function f:ClearAllPoints() end
        function f:SetScale(v) self.scale=v end; function f:SetFrameStrata() end
        function f:StopMovingOrSizing() end
        function f:GetPoint() return "CENTER",UIParent,"CENTER",10,-20 end
        function f:SetMovable() end; function f:EnableMouse() end; function f:RegisterForDrag() end
        function f:SetClampedToScreen() end; function f:SetBackdrop() end
        function f:SetBackdropColor(...) self.bg={...} end
        function f:SetWidth() end; function f:SetHeight() end; function f:SetJustifyH() end; function f:SetJustifyV() end
        function f:SetAllPoints() end; function f:SetTextColor() end; function f:SetFontString() end; function f:SetWordWrap() end
        function f:SetBackdropBorderColor() end; function f:SetTextInsets() end
        function f:SetAutoFocus() end; function f:SetMaxLetters() end; function f:ClearFocus() end
        function f:EnableMouseWheel() end; function f:SetScrollChild(child) self.child=child end
        function f:GetVerticalScrollRange() return 300 end; function f:GetVerticalScroll() return self.scroll end
        function f:SetVerticalScroll(v) self.scroll=v end
        function f:SetScript(k,v) self.scripts[k]=v end; function f:SetText(v) self.value=v end
        function f:HookScript(k,v)
          local old=self.scripts[k]; self.scripts[k]=function(...) if old then old(...) end; v(...) end
        end
        function f:GetText() return self.value end; function f:Show() self.shown=true end
        function f:Hide() self.shown=false end; function f:IsShown() return self.shown end
        function f:CreateFontString() return CreateFrame("FontString") end
        return f
      end
      function click(s)
        for _,w in ipairs(widgets) do if w.kind=="Button" and w.value==s and w.scripts.OnClick then w.scripts.OnClick(w); return end end
        error("button not found: "..s)
      end
      function edit(i,v)
        local n=0; for _,w in ipairs(widgets) do if w.kind=="EditBox" then n=n+1; if n==i then w.value=v; w.scripts.OnTextChanged(w,true); return end end end
      end
      function contains(t)
        for _,w in ipairs(widgets) do if type(w.value)=="string" and w.value:find(t,1,true) then return true end end
        return false
      end
      lab.ObservationPanel={shown=false}
      function lab.ObservationPanel.isShown() return lab.ObservationPanel.shown end
      function lab.ObservationPanel.open(db,class,kind,callback)
        lab.ObservationPanel.shown=true; lab.ObservationPanel.class=class
        lab.ObservationPanel.kind=kind; lab.ObservationPanel.callback=callback; return true
      end
      function lab.ObservationPanel.close()
        lab.ObservationPanel.shown=false
        local cb=lab.ObservationPanel.callback; lab.ObservationPanel.callback=nil; if cb then cb() end
      end
      lab.ActionCatalog={buttons={},nameRows={}}
      function lab.publicSnapshot()
        return {world=true,visible=true,mode=0,pattern=false,layoutReady=true,encodingError=false,samples=5,draws=5,errors=0,
          observations={["等级"]={quality="SIMULATED",value=60},["战斗"]={quality="STALE",value=1}},
          catalog={available=true,dirty=false,revision=3,rows=2,macros=1,unknown=0}}
      end
      SlashCmdList={TEFSTATELAB=function() end}
    ''')
    lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(ROOT/"UI/Theme.lua").read_text(encoding="utf-8"))
    if actual_editor:
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(ROOT/"Observation/ObservationPanel.lua").read_text(encoding="utf-8"))
    for name in ("UI/WorkspaceModel.lua","UI/Workspace.lua"):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)',(ROOT/name).read_text(encoding="utf-8"))
    lua.execute('lab.Workspace.toggle(db)')
    return lua


def test_workspace_seven_pages_reuse_and_no_fabricated_state():
    lua=runtime()
    lua.execute('''
      assert(contains("模拟：60") and contains("过期／不可用"))
      for _,w in ipairs(widgets) do if w.name=="TEFNextWorkspace" then
        assert(w.scale<1 and w.scale>=0.5); w.scripts.OnDragStop(w)
        assert(db.workspaceWindow.version==1 and db.workspaceWindow.x==10)
      elseif w.kind=="ScrollFrame" then
        w.scripts.OnMouseWheel(w,-1); assert(w.scroll==48)
      end end
      for _,name in ipairs({"动作目录","光环管理","CDM 管理","AP 设置","资源索引","诊断中心","状态总览"}) do click(name) end
      local count=#widgets
      for i=1,25 do lab.Workspace.toggle(db); lab.Workspace.toggle(db) end
      assert(#widgets==count)
    ''')


def test_budget_drafts_cancel_save_isolation_and_conflicts():
    lua=runtime()
    lua.execute('''
      local m=lab.WorkspaceModel.new(db)
      assert(m:setBudgets("MAGE",20,16,32)); assert(m:cancel("MAGE")); assert(db.observationProfiles==nil)
      assert(m:setBudgets("MAGE",20,16,32)); assert(m:save("MAGE"))
      assert(lab.ObservationManager.read(db,"MAGE").budgets.aura==20)
      assert(m:setBudgets("WARLOCK",12,16,32)); assert(m:save("WARLOCK"))
      assert(lab.ObservationManager.read(db,"WARLOCK").budgets.aura==12)
      assert(m:setBudgets("MAGE",21,16,32))
      assert(lab.ObservationManager.budgets(db,"MAGE",22,16,32))
      assert(not m:save("MAGE"))
      assert(lab.ObservationManager.read(db,"MAGE").budgets.aura==22)
    ''')


def test_invalid_budgets_rejected_without_partial_persistence():
    lua=runtime()
    lua.execute('''
      local m=lab.WorkspaceModel.new(db)
      assert(not m:setBudgets("MAGE",1,16,32))
      assert(db.observationProfiles==nil)
    ''')


def test_toc_load_order_and_entry_points_exist():
    toc=(ROOT/"TEF_State_Lab.toc").read_text(encoding="utf-8").splitlines()
    paths=[line.replace("\\","/") for line in toc if line and not line.startswith("#")]
    assert all((ROOT/path).is_file() for path in paths)
    assert paths.index("Observation/ObservationManager.lua") < paths.index("UI/WorkspaceModel.lua")
    assert paths.index("UI/WorkspaceModel.lua") < paths.index("UI/Workspace.lua") < paths.index("Core.lua")
    assert 'cmd == "ui"' in (ROOT/"Core.lua").read_text(encoding="utf-8")
    assert "Observation/ObservationPanel.lua" not in paths
    assert 'lab.Workspace.openObservation(TEF_StateLabDB)' in (ROOT/"Core.lua").read_text(encoding="utf-8")


def test_character_override_inherits_then_saves_independently():
    lua=runtime()
    lua.execute('''
      local m=lab.WorkspaceModel.new(db); m:setScope("character")
      assert(m:setBudgets("MAGE",19,16,32)); assert(m:save("MAGE"))
      assert(TEF_StateLabCharacterDB.profile.budgets.aura==19)
      assert(lab.ObservationManager.read(db,"MAGE").budgets.aura==16)
      m:setScope("class"); assert(m:setBudgets("MAGE",20,16,32)); assert(m:save("MAGE"))
      assert(lab.ObservationManager.read(db,"MAGE").budgets.aura==20)
      assert(TEF_StateLabCharacterDB.profile.budgets.aura==19)
    ''')


def test_action_filters_do_not_rescan_and_cdm_uses_exact_entries():
    lua=runtime()
    lua.execute('''
      lab.ActionCatalog.buttons={{id=133,slot=1,token=5},{id=133,slot=2,token=0,macro={}},
        {id=4,slot=3,token=6,item=true}}
      lab.ActionCatalog.nameRows={{id=133,name="火球术"},{id=4,item=true,name="药水"}}
      click("动作目录")
      assert(contains("火球术") and contains("药水") and contains("按键 1"))
      click("分类：全部"); assert(contains("筛选结果 1 条"))
      click("CDM 管理")
      lab.CDMCatalog.discover=function() return {partial=false,rows={{quality="PUBLIC",category=2,cooldownID=77,spellID=133,name="火球术"}}} end
      click("刷新 CDM 目录"); click("火球术 · 77 · 增益图标"); click("保存配置")
      assert(lab.ObservationManager.read(db,"MAGE").cdm[1].cooldownID==77)
    ''')


def test_inline_aura_add_order_delete_undo_save_and_cancel():
    lua=runtime()
    lua.execute('''
      click("光环管理"); click("下个职业")
      click("名称未知 · 10157")
      assert(#lab.ObservationManager.read(db,"WARLOCK").aura==0)
      click("1. 名称未知 · 10157"); click("删除"); click("撤销删除")
      click("名称未知 · 10220")
      click("2. 名称未知 · 10220"); click("上移"); click("保存配置")
      local p=lab.ObservationManager.read(db,"WARLOCK")
      assert(#p.aura==2 and p.aura[1].spellID==10220 and p.aura[2].spellID==10157)
      click("删除"); click("取消修改")
      assert(#lab.ObservationManager.read(db,"WARLOCK").aura==2)
    ''')


def test_inline_rejects_duplicate_and_keeps_unknown_definition_unresolved():
    lua=runtime()
    lua.execute('''
      local m=lab.WorkspaceModel.new(db)
      assert(not m:addAura("MAGE",10157))
      assert(m:addAura("MAGE",999999))
      assert(#lab.ObservationManager.read(db,"MAGE").aura==11)
      assert(m:save("MAGE"))
      local row=lab.ObservationManager.read(db,"MAGE").aura[12]
      assert(row.spellID==999999 and row.mode=="unresolved")
      assert(row.unit==nil and row.filter==nil and row.threshold==nil)
    ''')


def test_manual_aura_id_adds_unresolved_without_fabricating_parameters():
    lua=runtime()
    lua.execute('''
      click("光环管理"); edit(1,"999999"); click("添加光环 ID")
      assert(contains("按玩家有益／有害存在性观察"))
      click("保存配置")
      local row=lab.ObservationManager.read(db,"MAGE").aura[12]
      assert(row.mode=="unresolved" and row.unit==nil and row.filter==nil and row.threshold==nil)
    ''')


def test_inline_move_across_pages_preserves_identity_and_rolls_back():
    lua=runtime()
    lua.execute('''
      click("光环管理"); click("清单下一页")
      click("6. 名称未知 · 14818"); click("上移")
      assert(db.observationProfiles==nil)
      click("保存配置")
      local p=lab.ObservationManager.read(db,"MAGE")
      assert(p.aura[5].spellID==14818 and p.aura[6].spellID==10937)
      assert(p.aura[5].unit=="player" and p.aura[5].filter=="HELPFUL")
    ''')


def test_cdm_unknown_or_other_class_never_added():
    lua=runtime()
    lua.execute('''
      click("CDM 管理")
      lab.CDMCatalog.discover=function() return {partial=true,rows={{quality="UNKNOWN",category=2,cooldownID=77}}} end
      click("刷新 CDM 目录"); assert(contains("部分未知"))
      for _,w in ipairs(widgets) do assert(not (w.kind=="Button" and w.shown and w.value=="名称未知 · 77 · 增益图标")) end
      lab.CDMCatalog.discover=function() return {partial=false,rows={{quality="PUBLIC",category=2,cooldownID=77,spellID=133,name="火球术"}}} end
      click("刷新 CDM 目录"); click("下个职业")
      assert(contains("请选当前职业"))
      for _,w in ipairs(widgets) do assert(not (w.kind=="Button" and w.shown and w.value=="火球术 · 77 · 增益图标")) end
      assert(db.observationProfiles==nil)
    ''')


def test_cdm_auto_discovers_once_and_invalidates_stale_catalog():
    lua=runtime()
    lua.execute('''
      calls=0
      lab.CDMCatalog.discover=function()
        calls=calls+1
        return {partial=false,rows={{quality="PUBLIC",category=1,cooldownID=33,spellID=133,name="火球术"}}}
      end
      click("CDM 管理"); assert(calls==1)
      click("火球术 · 33 · 功能冷却"); assert(calls==1)
      lab.Workspace.invalidateCDMCatalog(); assert(calls==1 and contains("CDM 数据已变化"))
      for _,w in ipairs(widgets) do assert(not (w.kind=="Button" and w.shown and w.value=="火球术 · 33 · 功能冷却")) end
      click("刷新 CDM 目录"); assert(calls==2)
    ''')


def test_cdm_search_accepts_spell_id_without_rescanning():
    lua=runtime()
    lua.execute('''
      calls=0
      lab.CDMCatalog.discover=function()
        calls=calls+1
        return {partial=false,rows={{quality="PUBLIC",category=1,cooldownID=33,spellID=1326082,name="奥术愤怒"}}}
      end
      click("CDM 管理"); edit(1,"1326082")
      click("奥术愤怒 · 33 · 功能冷却")
      assert(calls==1)
      click("保存配置")
      assert(lab.ObservationManager.read(db,"MAGE").cdm[1].spellID==1326082)
    ''')


def test_cdm_id_button_adds_exact_and_unique_identity():
    lua=runtime()
    lua.execute('''
      lab.CDMCatalog.discover=function()
        return {partial=false,rows={
          {quality="PUBLIC",category=1,cooldownID=33,spellID=1326082,name="奥术愤怒"},
          {quality="PUBLIC",category=2,cooldownID=44,spellID=12345,name="示例增益"}}}
      end
      click("CDM 管理")
      assert(contains("搜索名称／法术 ID／冷却 ID"))
      edit(1,"33"); click("添加 CDM ID")
      edit(1,"12345"); click("添加 CDM ID")
      click("保存配置")
      local p=lab.ObservationManager.read(db,"MAGE")
      assert(#p.cdm==2 and p.cdm[1].cooldownID==33 and p.cdm[2].cooldownID==44)
    ''')


def test_cdm_id_button_rejects_ambiguous_missing_and_stale():
    lua=runtime()
    lua.execute('''
      lab.CDMCatalog.discover=function()
        return {partial=false,rows={
          {quality="PUBLIC",category=1,cooldownID=33,spellID=133,name="火球术"},
          {quality="PUBLIC",category=2,cooldownID=44,spellID=133,name="火球术"}}}
      end
      click("CDM 管理")
      edit(1,"133"); click("添加 CDM ID")
      assert(contains("无法唯一确认") and db.observationProfiles==nil)
      edit(1,"999"); click("添加 CDM ID")
      assert(contains("目录没有该 ID"))
      lab.Workspace.invalidateCDMCatalog()
      edit(1,"33"); click("添加 CDM ID")
      assert(contains("请先刷新目录") and db.observationProfiles==nil)
    ''')


def test_partial_cdm_catalog_requires_exact_cooldown_identity():
    lua=runtime()
    lua.execute('''
      lab.CDMCatalog.discover=function()
        return {partial=true,rows={{quality="PUBLIC",category=2,cooldownID=44,spellID=133,name="火球术"}}}
      end
      click("CDM 管理")
      edit(1,"133"); click("添加 CDM ID"); assert(contains("无法唯一确认"))
      edit(1,"44"); click("添加 CDM ID"); click("保存配置")
      assert(lab.ObservationManager.read(db,"MAGE").cdm[1].cooldownID==44)
    ''')


def test_cdm_id_does_not_hide_unknown_identity_collision():
    lua=runtime()
    lua.execute('''
      lab.CDMCatalog.discover=function()
        return {partial=true,rows={
          {quality="PUBLIC",category=1,cooldownID=44,spellID=133,name="火球术"},
          {quality="UNKNOWN",category=2,cooldownID=44}}}
      end
      click("CDM 管理"); edit(1,"44"); click("添加 CDM ID")
      assert(contains("无法唯一确认") and db.observationProfiles==nil)
    ''')


def test_same_spell_distinct_cdm_identity_remains_separate():
    lua=runtime()
    lua.execute('''
      local m=lab.WorkspaceModel.new(db)
      assert(m:addCDM("MAGE",{quality="PUBLIC",category=2,cooldownID=11,spellID=133}))
      assert(m:addCDM("MAGE",{quality="PUBLIC",category=2,cooldownID=12,spellID=133}))
      assert(not m:addCDM("MAGE",{quality="PUBLIC",category=2,cooldownID=11,spellID=133}))
      assert(m:save("MAGE"))
      local p=lab.ObservationManager.read(db,"MAGE")
      assert(#p.cdm==2 and p.cdm[1].cooldownID==11 and p.cdm[2].cooldownID==12)
    ''')


def test_legacy_entry_opens_inline_page():
    lua=runtime(actual_editor=True)
    lua.execute('''
      lab.Workspace.openObservation(db)
      assert(lab.Workspace.isShown() and not lab.ObservationPanel.isShown())
      assert(contains("可添加目录"))
    ''')


def test_observation_pages_have_no_separate_editor_or_technical_inputs():
    lua=runtime()
    lua.execute('''
      for _,pageName in ipairs({"光环管理","CDM 管理"}) do
        click(pageName)
        for _,w in ipairs(widgets) do
          if w.kind=="Button" and w.shown then assert(w.value~="打开观察编辑器") end
          if w.kind=="Button" and w.shown and (w.value=="上移" or w.value=="下移" or w.value=="删除" or w.value=="撤销删除") then
            assert(w.point[3]-w.height>=-366)
          end
          if w.kind=="FontString" and w.shown then
            assert(not w.value:find("预算草稿",1,true))
            assert(not w.value:find("层数阈值",1,true))
          end
        end
      end
    ''')


def test_inline_character_override_edits_only_current_character():
    lua=runtime()
    lua.execute('''
      click("光环管理"); click("切换角色覆盖")
      click("1. 名称未知 · 10157"); click("删除"); click("保存配置")
      assert(#TEF_StateLabCharacterDB.profile.aura==10)
      assert(#lab.ObservationManager.read(db,"MAGE").aura==11)
    ''')


def test_switching_categories_clears_catalog_search():
    lua=runtime()
    lua.execute('''
      click("光环管理"); edit(1,"999")
      click("CDM 管理")
      lab.CDMCatalog.discover=function() return {partial=false,rows={{quality="PUBLIC",category=2,cooldownID=77,spellID=133,name="火球术"}}} end
      click("刷新 CDM 目录"); click("火球术 · 77 · 增益图标")
      click("保存配置")
      assert(lab.ObservationManager.read(db,"MAGE").cdm[1].cooldownID==77)
    ''')


def test_theme_selected_navigation_survives_hover_and_pointer_exit():
    lua=runtime()
    lua.execute('''
      click("光环管理")
      local selected
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.value=="当前 · 光环管理" then selected=w; break end
      end
      assert(selected and selected._selected and selected.bg[1]==lab.UITheme.colors.selected[1])
      selected.scripts.OnEnter(selected); selected.scripts.OnLeave(selected)
      assert(selected.bg[1]==lab.UITheme.colors.selected[1])
    ''')
