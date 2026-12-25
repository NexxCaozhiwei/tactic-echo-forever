local addonName, TEF = ...
local VERSION = "2.5.0"
local S = TEF.Safety
local engine, frame

local function printSafe(message)
    if type(print)=="function" then pcall(print,"|cff66ccffTEF|r " .. message) end
end
local function refresh() if engine then TEF.UI:Refresh() end end

local function initialize()
    engine=TEF.Engine.New(TEF.Config,TEF_DB)
    TEF_DB=engine.db
    -- Runtime namespace is the addon's private loader table, no TE dependency.
    TEF.engine=engine
    TEF.APL:Invalidate(true)
    TEF.Profiles:Select(engine,engine.scene)
    TEF.Transport:Initialize(engine)
    engine.clientValidated=false
    local ok, version, build, _, interface=pcall(function() return GetBuildInfo() end)
    if ok then
        local safeVersion=S.Public(version,"string")
        local safeBuild=S.Public(build,"string")
        local safeInterface=S.ID(interface)
        if safeVersion and safeBuild and safeInterface then
            engine.db.client={version=safeVersion,build=safeBuild,interface=safeInterface}
            engine.clientValidated=safeVersion=="1.60.1" and safeInterface==16001
            if safeVersion ~= "1.60.1" or safeInterface ~= 16001 then
                engine:Log("error","CLIENT_CONTEXT_CHANGED")
                printSafe("客户端版本或接口不受支持，请核对接口及事件；当前默认暂停。")
            end
        else engine:Log("unknown","CLIENT_UNKNOWN") end
    else engine:Log("unknown","CLIENT_CALL_FAILED") end
    TEF.UI:Create(engine)
    TEF.HUD:Create(engine)
    TEF.UI:Paint(TEF.UI.frame,"Hide")
    TEF.Runtime:Initialize(engine)
    TEF.Transport:SetEnabled(engine.db.dispatch.signal)
    TEF.Hotkeys:Apply()
    printSafe("v" .. VERSION .. " 已加载；统一派发启停，默认自动启停。/tefui")
end

local function onEvent(_,event,...)
    if event == "ADDON_LOADED" then
        local name=S.Public((...),"string")
        if name==addonName and not engine then initialize() end
        return
    end
    if not engine then return end
    if event=="SPELLS_CHANGED" or event=="CHARACTER_POINTS_CHANGED" or event=="PLAYER_TALENT_UPDATE"
        or event=="TRAIT_CONFIG_UPDATED" or event=="ACTIVE_TALENT_GROUP_CHANGED" or event=="PLAYER_ENTERING_WORLD" then
        TEF.APL:Invalidate(true,event)
    elseif event=="SPELL_UPDATE_COOLDOWN" or event=="SPELL_UPDATE_CHARGES" or event=="PLAYER_TARGET_CHANGED"
        or event=="PLAYER_REGEN_ENABLED" or event=="PLAYER_REGEN_DISABLED"
        or event=="COOLDOWN_VIEWER_DATA_LOADED" or event=="COOLDOWN_VIEWER_SPELL_OVERRIDE_UPDATED" then TEF.APL:Invalidate(false,event) end
    if event=="UNIT_POWER_UPDATE" or event=="UNIT_MAXPOWER" then
        if S.Public((...),"string")=="player" then TEF.APL:Invalidate(false,event) end
    end
    if event == "PLAYER_LOGOUT" then TEF.Runtime:Stop("RUNTIME_LOGOUT"); TEF.Transport:SetEnabled(false); return end
    if event == "PLAYER_LOGIN" then TEF.Hotkeys:Apply(); refresh(); return end
    if event == "PLAYER_ENTERING_WORLD" then TEF.Hotkeys:Apply(); TEF.Profiles:RefreshIdentity(engine); TEF.Runtime:World(); TEF.UI:RefreshStopMacro(); refresh(); return end
    if event == "PLAYER_SPECIALIZATION_CHANGED" or event=="CHARACTER_POINTS_CHANGED" then
        TEF.Profiles:RefreshIdentity(engine); refresh(); return
    end
    if event=="PLAYER_TALENT_UPDATE" or event=="TRAIT_CONFIG_UPDATED" or event=="ACTIVE_TALENT_GROUP_CHANGED" then refresh(); return end
    if event == "SPELLS_CHANGED" then TEF.Presentation.bindings={}; TEF.HUD.metadata={}; TEF.Dispatch:ClearBindingCache(); refresh(); return end
    if event == "UPDATE_MACROS" then
        TEF.ActionSources:Clear(); TEF.UI:RefreshStopMacro(); TEF.Dispatch:BindingsChanged()
        TEF.Presentation.bindings={}; TEF.Research:Invalidate(); TEF.APL:Invalidate(true); refresh(); return
    end
    if event=="COOLDOWN_VIEWER_DATA_LOADED" or event=="COOLDOWN_VIEWER_SPELL_OVERRIDE_UPDATED" then
        if TEF.Dispatch:PreemptOrigin() then TEF.Transport:PulsePreemptEvent(event) end
        return
    end
    if event == "SPELL_UPDATE_COOLDOWN" or event == "SPELL_UPDATE_CHARGES" then
        TEF.APL.State:RefreshDefaultCooldown()
        if TEF.Dispatch:PreemptOrigin() then TEF.Transport:PulsePreemptEvent(event) end
        TEF.HUD:Refresh(event=="SPELL_UPDATE_COOLDOWN"); return
    end
    if event == "PLAYER_REGEN_ENABLED" then
        if TEF.Runtime:UpdateGateCombat(false,event) and TEF.Transport.enabled then TEF.Transport:Paint() end
        if engine.db.loopMode=="combat" then TEF.Runtime:ResetCycle("LOOP_COMBAT_RESET") end
        TEF.Hotkeys:Apply(); TEF.Runtime:Tick(); TEF.UI:Layout(); refresh(); return
    end
    if event == "ACTIONBAR_SLOT_CHANGED" or event == "ACTIONBAR_PAGE_CHANGED" or event == "UPDATE_BINDINGS" then
        if event=="UPDATE_BINDINGS" then TEF.Hotkeys:Apply() end
        TEF.UI:RefreshStopMacro(); TEF.Dispatch:BindingsChanged(); TEF.Presentation.bindings={}; TEF.Research:Invalidate(); TEF.APL:Invalidate(true); refresh(); return
    end
    if event == "PLAYER_REGEN_DISABLED" then
        TEF.Runtime:UpdateGateCombat(true,event)
        -- Combat flags are sampled live by Packet; entering combat is not a
        -- generation or target change and must not kill a first-cast request.
        TEF.Research:Invalidate(); TEF.Runtime:Tick(); refresh(); return
    end
    if event == "PLAYER_TARGET_CHANGED" then
        engine:UsageTargetChanged()
        TEF.Runtime:TargetChanged()
        TEF.Presentation.bindings={}; TEF.Research:Invalidate(); refresh(); return
    end
    if event == "UI_SCALE_CHANGED" then
        TEF.Runtime:Suspend("RUNTIME_LAYOUT_REFRESH")
        if engine.db.dispatch.signal then TEF.Transport:SetEnabled(true) end
        TEF.UI:Layout(); refresh(); return
    end
    if event=="PLAYER_DEAD" then
        if TEF.Runtime.gateRound then TEF.Runtime:Stop("GATE_ROUND_PLAYER_DEAD") end
        engine.arcaneBlastWindow=nil; engine.arcaneBlastUnknown=nil; engine.arcaneBlastUnknownUntil=nil
        TEF.APL:Invalidate(); refresh(); return
    end
    if TEF.Events[event] then
        local unit,guid,id,ignoredTarget
        if event == "UNIT_SPELLCAST_SENT" then
            -- Deliberately ignore target (argument 2), including its Secret value.
            unit,ignoredTarget,guid,id=...
        else unit,guid,id=... end
        if event=="UNIT_SPELLCAST_SUCCEEDED" then
            engine:ObserveArcaneBlast(unit,guid,id)
            engine:ObserveInternalCooldownSuccess(unit,guid,id)
            TEF.APL.State:ObserveDefaultCooldown(unit,guid,id)
        end
        local consumed=TEF.Dispatch:Event(event,unit,id,guid)
        if not consumed then engine:Handle(engine.generation,event,unit,guid,id) end
        -- Events invalidate research evidence, never manufacture cast=false.
        local publicUnit=S.Public(unit,"string")
        if publicUnit=="player" then TEF.Research:Invalidate(); TEF.APL:Invalidate(false,event) end
        if publicUnit=="player" and (event=="UNIT_SPELLCAST_CHANNEL_STOP" or TEF.Dispatch.preemptFollowup) then TEF.Transport:Pulse(event) end
        refresh()
    end
end

local created
created,frame=pcall(CreateFrame,"Frame","TEF_EventFrame")
if created then
    local ok=TEF.UI:Call(frame,"SetScript","OnEvent",function(...)
        local handled=pcall(onEvent,...)
        if not handled and engine then TEF.Runtime:Fault("EVENT_CALL_FAILED") end
    end)
    if ok then
        local events={"ADDON_LOADED","PLAYER_DEAD","PLAYER_LOGIN","PLAYER_LOGOUT","PLAYER_ENTERING_WORLD","SPELLS_CHANGED","UPDATE_MACROS",
            "PLAYER_TARGET_CHANGED","PLAYER_REGEN_ENABLED","PLAYER_REGEN_DISABLED","UI_SCALE_CHANGED","ACTIONBAR_SLOT_CHANGED","ACTIONBAR_PAGE_CHANGED","UPDATE_BINDINGS","SPELL_UPDATE_COOLDOWN","SPELL_UPDATE_CHARGES","PLAYER_SPECIALIZATION_CHANGED","CHARACTER_POINTS_CHANGED","PLAYER_TALENT_UPDATE","TRAIT_CONFIG_UPDATED","ACTIVE_TALENT_GROUP_CHANGED"}
        for event in pairs(TEF.Events) do events[#events+1]=event end
        for _,event in ipairs({"UNIT_POWER_UPDATE","UNIT_MAXPOWER","COOLDOWN_VIEWER_DATA_LOADED","COOLDOWN_VIEWER_SPELL_OVERRIDE_UPDATED"}) do events[#events+1]=event end
        for _,event in ipairs(events) do
            local registered=TEF.UI:Call(frame,"RegisterEvent",event)
            if not registered then printSafe("事件注册失败：" .. event) end
        end
    end
end

SLASH_TEF1="/tef"
SLASH_TEFUI1="/tefui"
SlashCmdList.TEFUI=function() if engine then TEF.UI:OpenSettings() end end
BINDING_HEADER_TEF="Tactic Echo Forever"
BINDING_HEADER_TEF_LEGACY="TEF · 旧版兼容（迁移用途）"
BINDING_HEADER_TEF_TEST="TEF · 开发/测试工具"
BINDING_NAME_TEF_TOGGLE_PRACTICE="旧练习键：兼容统一派发启停"
BINDING_NAME_TEF_TOGGLE_CONTINUOUS="旧连续键：兼容统一派发启停"
BINDING_NAME_TEF_TOGGLE_DISPATCH="TEF：派发启/停"
BINDING_NAME_TEF_OPEN_DISPATCH_GATE_1="TEF：开门键"
BINDING_NAME_TEF_CLOSE_DISPATCH_GATE="TEF：关门键／单发"
BINDING_NAME_TEF_TOGGLE_PERMISSION="TEF：TEK请求许可启/停"
BINDING_NAME_TEF_REQUEST_CURRENT="TEF：派发当前技能"
BINDING_NAME_TEF_STOP_ALL="TEF：停止练习及TEK请求"
TEF_ToggleDispatchIntent=function()
    if not engine then return end
    TEF.Runtime:ToggleIntent("USER_TOGGLE_DISPATCH")
    refresh()
end
TEF_DispatchToggle=TEF_ToggleDispatchIntent
TEF_DispatchHotkey=function(rawState)
    local engine=TEF.engine
    if not engine then return end
    local state=S.Public(rawState,"string")
    local runtime=TEF.Runtime
    if runtime.gateRound and engine.db.dispatch.mode=="semi" then return end
    if engine.db.dispatch.mode~="semi" then
        if state=="down" then TEF_ToggleDispatchIntent() end
        return
    end
    if state=="up" then
        local now=runtime.semiAutoHeld and TEF.APL.State.Time()
        runtime.semiAutoHeld=false
        runtime.semiAutoReleasedAt=now or nil
        if TEF.Transport.enabled then TEF.Transport:Paint() end
    elseif state=="down" and not runtime.semiAutoHeld and not TEF.UI.settingsOpen
        and TEF.Dispatch:InputIdle() and TEF.Hotkeys.IsSemiAutoKey(engine.db.dispatch.hotkey) then
        runtime.semiAutoHeld=true
        runtime.semiAutoReleasedAt=nil
        if runtime:SetIntent(true,"SEMI_AUTO_KEY_DOWN") then TEF.Transport:Pulse() end
    end
    refresh()
end
TEF_OpenDispatchGate=function(index,state)
    if index==1 then TEF.Hotkeys:GateKey(1,state) end
end
TEF_CloseDispatchGate=function(state)
    TEF.Hotkeys:GateKey(2,state)
end
TEF_RunToggle=TEF_ToggleDispatchIntent
TEF_ContinuousToggle=TEF_ToggleDispatchIntent
TEF_PermissionToggle=function()
    if not engine then return end
    TEF.Runtime:SetPermission(not TEF.Dispatch.enabled); refresh()
end
TEF_RequestCurrent=function()
    if not engine then return end
    local ok,reason=TEF.Dispatch:Request()
    printSafe(reason .. (ok and "：已发布当前请求，桌面TEK使用UI联动；游戏事件到达即撤回。" or "：检查练习、许可和设置状态。")); refresh()
end
TEF_StopAll=function()
    if not engine then return end
    TEF.Runtime:Stop(); refresh()
end
SlashCmdList.TEF=function(raw)
    local input=S.Public(raw,"string")
    if not input or not engine then return end
    local command=input:lower():match("^%s*(%S*)")
    if command=="start" then TEF.Runtime:Start(true)
    elseif command=="toggle" then TEF_ToggleDispatchIntent()
    elseif command=="tekon" then TEF.Runtime:SetPermission(true)
    elseif command=="tekoff" then TEF.Runtime:SetPermission(false)
    elseif command=="continuous" then
        TEF_ContinuousToggle()
    elseif command=="continuousstatus" then printSafe(TEF.Dispatch.continuousReason or "CONTINUOUS_OFF")
    elseif command=="pause" or command=="stop" then TEF.Runtime:Stop()
    elseif command=="resume" then TEF.Runtime:Start(false)
    elseif command=="semiauto" then
        local key=input:match("^%s*%S+%s+(%S+)%s*$")
        key=key and key:upper()
        if key=="OFF" then
            TEF.Hotkeys:SetSemiAuto(false)
        elseif TEF.Hotkeys.IsSemiAutoKey(key) then
            TEF.Hotkeys:SetSemiAuto(true,key)
        else printSafe("用法：/tef semiauto F1 或 /tef semiauto off"); return end
        printSafe(TEF.Hotkeys:Status())
    elseif command=="reset" then TEF.Runtime:Reset()
    elseif command=="loop" then engine:SetLoop(not engine.db.loop)
    elseif command=="settings" then TEF.UI:OpenSettings()
    elseif command=="plan1" or command=="single" then TEF.Profiles:UsePlan(engine,TEF.Recommendation:Source(engine),"single")
    elseif command=="plan2" or command=="multi" then TEF.Profiles:UsePlan(engine,TEF.Recommendation:Source(engine),"multi")
    elseif command=="plan3" then TEF.Profiles:UsePlan(engine,TEF.Recommendation:Source(engine),"third")
    elseif command=="sample" then TEF.Research:Sample(engine); printSafe(TEF.Research:View())
    elseif command=="cdmstack" then
        local arg=input:match("^%s*%S+%s*(.-)%s*$")
        local id=arg:match("^%d+$") and S.ID(tonumber(arg))
        if arg~="" and not id then printSafe("用法：/tef cdmstack [CDM 增益 ID]"); return end
        local spellID=id or 400574
        local sample=TEF.APL.PublicConditions.ProbeBuffStacks({spellID})[spellID]
        local reason="CDM_STACK_PROBE_V2:C" .. sample.catalogMatches .. ":F" .. sample.frameMatches .. ":" .. sample.reason
        if sample.stacks~=nil then reason=reason .. ":" .. sample.stacks end
        if sample.auraID then reason=reason .. ":A" .. sample.auraID end
        engine:Log("probe",reason,spellID)
        local value=sample.stacks~=nil and ("公开层数 " .. sample.stacks) or ("层数未知（" .. sample.reason .. "）")
        printSafe("CDM ID " .. spellID .. "，目录匹配 " .. sample.catalogMatches .. "，帧匹配 " .. sample.frameMatches
            .. "，" .. value .. (sample.auraID and ("，光环 ID " .. sample.auraID) or ""))
        local catalog=sample.catalogSpellIDs
        if sample.catalogMatches==0 and catalog and #catalog>0 then
            printSafe("本次扫描的部分增益 ID：" .. table.concat(catalog,"、"))
        end
        return
    elseif command=="confirm" then
        local ok,reason=TEF.Profiles:ConfirmObserved(engine)
        printSafe(ok and "已确认公开成功ID，重置并暂停；请重新开始。" or ("未确认：" .. reason))
    elseif command=="protocol" then TEF.Runtime:SetSignal(not TEF.Transport.enabled)
    elseif command=="dispatch" or command=="tektest" then
        TEF_RequestCurrent()
    elseif command=="tekstop" then TEF.Runtime:Stop(); TEF.Transport:Paint()
    elseif command=="manual" or command=="auto" or command=="combatstop" then TEF.Runtime:SetMode(command=="combatstop" and "stop" or command)
    elseif command=="test" then TEF.UI:Paint(TEF.UI.frame,"Show")
    elseif command=="show" or command=="hud" or command=="" then TEF.UI:Paint(TEF.HUD.frame,"Show")
    elseif command=="hide" or command=="hidehud" then TEF.UI:Paint(TEF.UI.frame,"Hide"); TEF.UI:Paint(TEF.HUD.frame,"Hide")
    elseif command=="explain" then printSafe(TEF.APL.Custom:Explain(engine))
    elseif command=="check" then
        local rows=TEF.Recommendation:BaseSource(engine)=="manual" and engine.db.profiles[engine.scene] or TEF.APL.Custom:Rows(engine,engine.scene)
        local valid,errors,warnings=TEF.APL.Custom:Audit(rows,engine,TEF.Recommendation:BaseSource(engine)=="apl")
        printSafe((valid and "配置体检未发现可证明的矛盾。" or errors) .. "\n" .. warnings)
    elseif command=="timeline" then printSafe(TEF.APL.Custom:Timeline(engine))
    elseif command=="skip" or command=="endgroup" or command=="restartgroup" or command=="recheck" or command=="recover" then
        local _,message=TEF.Runtime:Intervene(command); printSafe(message)
    elseif command=="diag" then
        printSafe("session=" .. engine.session .. " generation=" .. engine.generation
            .. " step=" .. engine.index .. " logs=" .. #engine.db.diagnostics .. " evicted=" .. engine.db.evicted)
        for i=math.max(1,#engine.db.diagnostics-11),#engine.db.diagnostics do
            local r=engine.db.diagnostics[i]
            printSafe((r.event or "-") .. " " .. r.kind .. " " .. r.reason .. " " .. r.current .. "→" .. r.next .. " ID=" .. (r.spellID or 0))
        end
    else printSafe("toggle 派发启停；auto/manual/combatstop 三模式；tekon/tekoff 许可；tekstop 停止；start/pause/resume/reset/loop；plan1/plan2/plan3 选择已启用方案；settings 自定义快捷键；hud/show/hide。") end
    refresh()
end
