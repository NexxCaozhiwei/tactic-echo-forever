local T,F=...
local test,eq=F.test,F.eq
local function environment()
    MAX_ACCOUNT_MACROS=120; GetNumMacros=function() return 1,0 end
    GetMacroInfo=function(index) eq(index,1); return "焦点寒冰箭",123,"#showtooltip\n/stopcasting\n/cast [@focus,exists] spell:116" end
    GetMacroSpell=function(index) eq(index,1); return "spell116",123,116 end
    GetActionInfo=function() return "macro",1 end
    GetActionText=function() return "焦点寒冰箭" end
    T.ActionSources:Clear(); T.Dispatch:ClearBindingCache(); T.Presentation.bindings={}
end
local function fixture()
    F.deliveryFixture("manual"); environment()
    assert(T.Runtime:SetIntent(true)); T.Dispatch:TickContinuous()
end
test("macro_legacy_and_numeric_spell_api_resolve_exact_binding",function()
    fixture(); assert(T.Dispatch.pending)
    local b=T.Dispatch.pending.binding; eq(b.source,"macro"); eq(b.macroID,1); eq(b.spellID,116)
    assert(T.Dispatch:VerifyCurrent(b)); assert(T.Dispatch:Packet())
    GetMacroSpell=function() return 116 end; assert(T.Dispatch:VerifyCurrent(b))
    eq(T.engine.db.macroBody,nil)
end)
test("macro_tooltip_only_wrong_spell_secret_body_and_identity_rejected",function()
    F.deliveryFixture(); environment()
    for _,body in ipairs({"#showtooltip spell:116","/cast spell:143","/use 13","/click AnotherButton"}) do
        GetMacroInfo=function() return "焦点寒冰箭",123,body end
        eq(T.Dispatch:Resolve(116),nil)
    end
    GetMacroInfo=function() return "焦点寒冰箭",123,F.secret end; eq(T.Dispatch:Resolve(116),nil)
    GetMacroInfo=function() return F.secret,123,"/cast spell:116" end; eq(T.Dispatch:Resolve(116),nil)
    GetMacroInfo=function() return "焦点寒冰箭",123,"/cast spell:116" end
    GetMacroSpell=function() return F.secret end; eq(T.Dispatch:Resolve(116),nil)
    GetNumMacros=function() return F.secret,0 end; eq(T.Dispatch:Resolve(116),nil)
end)
test("macro_represented_spell_recovers_unique_name_rejects_duplicates",function()
    F.deliveryFixture(); environment()
    GetActionInfo=function() return "macro",116 end
    local b=T.Dispatch:Resolve(116); assert(b); eq(b.macroID,1)
    GetNumMacros=function() return 2,0 end
    GetMacroInfo=function() return "焦点寒冰箭",123,"/cast spell:116" end
    GetMacroSpell=function() return 116 end
    T.ActionSources:Clear(); eq(T.Dispatch:Resolve(116),nil)
end)
test("macro_representation_spell_label_and_character_index",function()
    F.deliveryFixture(); environment()
    GetActionInfo=function() return "macro",116 end; GetActionText=function() return "spell116" end
    assert(T.Dispatch:Resolve(116))
    GetNumMacros=function() return 0,1 end
    GetActionInfo=function() return "macro",121 end
    GetActionText=function() return "人物宏" end
    GetMacroInfo=function(index) eq(index,121); return "人物宏",123,"/cast spell:116" end
    GetMacroSpell=function(index) eq(index,121); return 116 end
    T.ActionSources:Clear(); local b=T.Dispatch:Resolve(116); assert(b); eq(b.macroID,121)
end)
test("macro_body_binding_and_dynamic_spell_changes_revoke_packet",function()
    fixture(); assert(T.Dispatch.pending)
    GetMacroInfo=function() return "焦点寒冰箭",123,"/cast [@mouseover] spell:116" end
    eq(T.Dispatch:Packet(),nil); eq(T.Dispatch.pending,nil)
    fixture(); GetBindingKey=function() return "2" end
    eq(T.Dispatch:Packet(),nil)
    fixture(); GetMacroSpell=function() return 143 end
    eq(T.Dispatch:Packet(),nil); eq(T.engine.index,1)
end)
test("macro_cursor_and_action_cursor_work_in_both_editors",function()
    F.editorFixture("205*3"); environment()
    local held=true; GetCursorInfo=function() if held then return "macro",1 end end
    ClearCursor=function() held=false end
    assert(T.UI:ReceiveSequenceSpell()); eq(T.UI:DraftRows()[2].spellID,116); eq(T.UI:DraftRows()[1].repeatCount,3)
    T.UI:ShowPage("customapl"); held=true
    GetCursorInfo=function() if held then return "action",7 end end
    assert(T.UI:ReceiveCustomSpell()); eq(T.UI.customDraft[#T.UI.customDraft].spellID,116); eq(held,false)
end)
test("macro_update_event_revalidates_and_cancels_changed_request",function()
    fixture(); assert(F.frames.TEF_EventFrame.events.UPDATE_MACROS); assert(T.Dispatch.pending)
    GetMacroInfo=function() return "焦点寒冰箭",123,"/cast spell:143" end
    GetMacroSpell=function() return 143 end
    local frame=F.frames.TEF_EventFrame; frame.scripts.OnEvent(frame,"UPDATE_MACROS")
    eq(T.Dispatch.pending,nil); eq(T.Dispatch.continuous,false)
    eq(T.engine.index,1); eq(T.Presentation.bindings[116],false)
end)
test("studio_stop_macro_auto_selects_preserves_and_reports_missing",function()
    F.deliveryFixture()
    local e=T.engine
    local body="/stopcasting"
    local visible={[1]=8,[2]=10}
    MAX_ACCOUNT_MACROS=120; GetNumMacros=function() return 1,0 end
    GetMacroInfo=function() return "Stop",123,body end
    C_ActionBar=nil; GetActionInfo=function(slot) if slot==8 or slot==10 then return "macro",1 end end
    GetActionText=function(slot) if slot==8 or slot==10 then return "Stop" end end
    GetBindingAction=function(key,overrides)
        eq(overrides,true)
        return key=="3" and "ACTIONBUTTON1" or key=="4" and "ACTIONBUTTON2" or ""
    end
    local old1,old2=ActionButton1,ActionButton2
    ActionButton1={GetAttribute=function() return visible[1] end}
    ActionButton2={GetAttribute=function() return visible[2] end}
    GetBindingKey=function(command)
        if command=="ACTIONBUTTON1" then return "3" end
        if command=="ACTIONBUTTON2" then return "4" end
    end
    e.db.dispatch.stopMacroSlot=10
    T.UI:ShowPage("tek")
    eq(e.db.dispatch.stopMacroSlot,10)
    assert(T.UI.stopMacroStatus.text:find("10",1,true))
    local frame=F.frames.TEF_EventFrame
    assert(frame.events.ACTIONBAR_PAGE_CHANGED)
    local intent=T.Runtime.intent
    visible[2]=nil
    frame.scripts.OnEvent(frame,"ACTIONBAR_PAGE_CHANGED")
    eq(e.db.dispatch.stopMacroSlot,8); eq(T.Runtime.intent,intent)
    body="/stopcasting\n/cast spell:116"
    frame.scripts.OnEvent(frame,"UPDATE_MACROS")
    eq(e.db.dispatch.stopMacroSlot,nil)
    assert(T.UI.stopMacroStatus.text:find("未找到",1,true))
    ActionButton1,ActionButton2=old1,old2
end)
test("stop_macro_rejects_wrong_label_and_effective_binding_and_rechecks_before_send",function()
    F.deliveryFixture()
    local e,d=T.engine,T.Dispatch
    local oldButton=ActionButton2
    C_ActionBar=nil; MAX_ACCOUNT_MACROS=120
    GetNumMacros=function() return 1,0 end
    GetMacroInfo=function() return "Stop",123,"/stopcasting" end
    GetActionInfo=function(slot) if slot==10 then return "macro",1 end end
    ActionButton2={GetAttribute=function() return 10 end}
    local label,first,second,actual="Stop","ALT-1",nil,"ACTIONBUTTON2"
    GetActionText=function(slot) eq(slot,10); return label end
    GetBindingKey=function(command) if command=="ACTIONBUTTON2" then return first,second end end
    GetBindingAction=function(key,overrides)
        eq(overrides,true)
        return key=="CTRL-Q" and "ACTIONBUTTON2" or actual
    end
    local rows=d:StopMacroBindings(10); eq(#rows,1); eq(rows[1].key,"ALT-1")
    assert(d:VerifyStopMacro(rows[1]))
    -- 其他动作返回的编号可能碰巧等于 Stop 的宏索引。
    label="其他宏"; eq(#d:StopMacroBindings(10),0); eq(d:VerifyStopMacro(rows[1]),nil)
    label="Stop"; actual="ACTIONBUTTON1"
    local rejected,why=d:StopMacroBindings(10)
    eq(#rejected,0); eq(why,"STOP_MACRO_EFFECTIVE_BINDING_MISMATCH")
    eq(d:VerifyStopMacro(rows[1]),nil)
    -- 第一键位被覆盖时，尝试实际绑定到停止宏的第二键位。
    second="CTRL-Q"; rows=d:StopMacroBindings(10)
    eq(#rows,1); eq(rows[1].key,"CTRL-Q"); assert(d:VerifyStopMacro(rows[1]))
    e.db.dispatch.stopMacroSlot=10
    local ok,message=d:DetectStopMacro(); assert(ok); assert(message:find("CTRL-Q",1,true))
    -- 发布前改绑、宏名变化、API受限或缺失时撤销授权。
    second=nil; eq(d:VerifyStopMacro(rows[1]),nil)
    actual=F.secret; eq(#d:StopMacroBindings(10),0)
    actual="ACTIONBUTTON2"; label=F.secret; eq(#d:StopMacroBindings(10),0)
    GetActionText=nil; eq(#d:StopMacroBindings(10),0)
    GetActionText=function() return "Stop" end
    GetBindingAction=function() error("UNAVAILABLE") end; eq(#d:StopMacroBindings(10),0)
    GetBindingAction=nil; eq(#d:StopMacroBindings(10),0)
    ActionButton2=oldButton
end)

test("macro_same_spell_repeats_use_exact_receipts_only",function()
    fixture(); T.Runtime:Stop()
    T.engine.steps=T.Engine.Validate({{name="A",spellID=116,matchIDs={116},repeatCount=2},{name="B",spellID=143,matchIDs={143}}})
    assert(T.Runtime:SetIntent(true))
    F.receipt("UNIT_SPELLCAST_SENT",116,"macro-A1"); F.receipt("UNIT_SPELLCAST_SUCCEEDED",116,"macro-A1")
    eq(T.engine.index,1); eq(T.engine.stepCasts,1)
    F.receipt("UNIT_SPELLCAST_SUCCEEDED",116,"macro-A1"); eq(T.engine.stepCasts,1)
    F.receipt("UNIT_SPELLCAST_SENT",116,"macro-A2"); F.receipt("UNIT_SPELLCAST_SUCCEEDED",116,"macro-A2")
    eq(T.engine.index,2)
end)
test("settings_raise_only_on_open_refresh_does_not_reclaim_front",function()
    F.deliveryFixture(); T.UI:OpenSettings()
    local f=T.UI.settings; eq(f.toplevel,true); eq(f.strata,"MEDIUM"); eq(f.raises,1)
    eq(T.UI.studioInspector.strata,f.strata); assert(T.UI.studioInspector:GetFrameLevel()>f:GetFrameLevel())
    eq(T.UI.studioLibrary.strata,f.strata); assert(T.UI.studioLibrary:GetFrameLevel()>T.UI.studioInspector:GetFrameLevel())
    for i=1,5 do T.UI:Refresh(); T.Runtime:Reconcile() end
    eq(f.raises,1)
    T.UI:CloseSettings(); T.UI:OpenSettings(); eq(f.raises,2)
end)
