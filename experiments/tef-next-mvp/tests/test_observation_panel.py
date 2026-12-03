from test_observation_manager import setup, ROOT


def panel():
    lua = setup()
    lua.execute('''
      C_Spell={GetSpellInfo=function(id) return {spellID=id,name="测试法术"} end}
      UIParent={}; widgets={}
      function CreateFrame(kind,name,parent,template)
        local f={scripts={},shown=false,value="",kind=kind}; widgets[#widgets+1]=f
        function f:SetSize() end; function f:SetPoint() end; function f:SetFrameStrata() end
        function f:SetMovable() end; function f:EnableMouse() end; function f:RegisterForDrag() end
        function f:SetClampedToScreen() end; function f:SetBackdrop() end; function f:SetBackdropColor() end
        function f:SetWidth() end; function f:SetJustifyH() end; function f:SetJustifyV() end
        function f:SetAllPoints() end; function f:SetTextColor() end; function f:SetFontString() end; function f:SetWordWrap() end
        function f:SetBackdropBorderColor() end; function f:SetTextInsets() end; function f:SetAutoFocus() end
        function f:SetMaxLetters() end; function f:ClearFocus() end
        function f:SetScript(k,v) self.scripts[k]=v end
        function f:SetText(v) self.value=v end; function f:GetText() return self.value end
        function f:Show() self.shown=true end; function f:Hide() self.shown=false end
        function f:IsShown() return self.shown end
        function f:CreateFontString() return CreateFrame("FontString") end
        return f
      end
      function click(text)
        for _,w in ipairs(widgets) do if w.kind=="Button" and w.value==text and w.scripts.OnClick then w.scripts.OnClick(w); return end end
        error("missing button "..text)
      end
      function edit(index,value)
        local n=0
        for _,w in ipairs(widgets) do if w.kind=="EditBox" then n=n+1; if n==index then w.value=value; w.scripts.OnTextChanged(w,true); return end end end
        error("missing edit")
      end
    ''')
    for name in ('UI/Theme.lua','Observation/ObservationPanel.lua'):
        lua.execute('assert(loadstring(...))("TEF_State_Lab",lab)', (ROOT/name).read_text(encoding='utf-8'))
    lua.execute('lab.ObservationPanel.toggle(db)')
    return lua


def test_panel_preserves_input_and_saves_only_explicitly():
    lua=panel()
    lua.execute('''
      click("下个职业"); click("下个职业")
      edit(1,"12345"); lab.ObservationPanel.toggle(db); lab.ObservationPanel.toggle(db)
      click("下个职业")
      click("暂存条目")
      assert(#lab.ObservationManager.read(db,"DRUID").aura==0)
      click("保存职业清单")
      assert(lab.ObservationManager.read(db,"DRUID").aura[1].spellID==12345)
      assert(lab.Config.frozenSlots()[1].id==10157)
    ''')


def test_panel_conflict_and_invalid_input_never_overwrite():
    lua=panel()
    lua.execute('''
      edit(1,"bad"); click("暂存条目"); click("保存职业清单")
      assert(db.observationProfiles==nil)
      click("放弃输入"); click("CDM"); edit(1,"500"); click("暂存条目")
      assert(lab.ObservationManager.add(db,"MAGE","cdm",{category=0,cooldownID=600,enabled=true,priority=50}))
      click("保存职业清单")
      local p=lab.ObservationManager.read(db,"MAGE"); assert(#p.cdm==1 and p.cdm[1].cooldownID==600)
    ''')


def test_panel_reuses_frames_and_can_undo_delete():
    lua=panel()
    lua.execute('''
      local count=#widgets
      for i=1,25 do lab.ObservationPanel.toggle(db); lab.ObservationPanel.toggle(db) end
      assert(#widgets==count)
      local target
      for _,w in ipairs(widgets) do
        if w.kind=="Button" and w.index==1 then target=w; break end
      end
      assert(target); target.scripts.OnClick(target)
      click("删除所选"); click("撤销删除"); click("保存职业清单")
      local p=lab.ObservationManager.read(db,"MAGE")
      assert(#p.aura==11 and p.aura[1].spellID==10157)
    ''')


def test_panel_lists_public_names_alongside_ids():
    lua=panel()
    assert lua.eval('''(function()
      for _,w in ipairs(widgets) do if w.kind=="Button" and w.value:find("测试法术",1,true) and w.value:find("10157",1,true) then return true end end
      return false
    end)()''')


def test_return_callback_and_context_switch_protects_unstaged_input():
    lua=panel()
    lua.execute('''
      lab.ObservationPanel.close()
      returned=false
      assert(lab.ObservationPanel.open(db,"PALADIN","cdm",function() returned=true end))
      edit(1,"777")
      local ok=lab.ObservationPanel.open(db,"MAGE","aura")
      assert(not ok and lab.ObservationPanel.isShown())
      click("返回")
      assert(returned and not lab.ObservationPanel.isShown())
      assert(lab.ObservationPanel.open(db,"PALADIN","cdm"))
      click("暂存条目"); click("保存职业清单")
      assert(lab.ObservationManager.read(db,"PALADIN").cdm[1].cooldownID==777)
    ''')
