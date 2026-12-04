local _, lab = ...
-- 同一AP矩阵第5行；不增加显示区域，不读取秘密光环值。
local slots=lab.Config.frozenSlots()
local ids={}; for i,row in ipairs(slots) do ids[i]=row.id end
local N={status=0,count=#ids,revision=1}; lab.Native=N
local host=CreateFrame("Frame",nil,lab.SignalFrame)
host:SetAllPoints(lab.SignalFrame); host:EnableMouse(false)
local colors={matched={40,255,40},unmatched={255,40,40},unknown={128,128,128}}
local bases,buttons,containers={},{},{}
local cell=3
local ready,attempted,world=false,false,false
local stage="等待进入世界"
local probeCells,probeButtons,probeContainers={},{},{}
local cdmCells,cdmBars={},{}
local independentCells,independentButtons,independentGates={},{},{}
local independentKeys={}
local function independentPosition(item,slot)
    local offset=1664+slot
    item:ClearAllPoints(); item:SetSize(cell,cell)
    item:SetPoint("TOPLEFT",host,"TOPLEFT",(offset%32)*cell,-math.floor(offset/32)*cell)
end
for slot=0,31 do
    local t=host:CreateTexture(nil,"BACKGROUND"); independentPosition(t,slot)
    t:SetColorTexture(128/255,128/255,128/255,1); independentCells[slot]=t
end
function N.resetIndependent(slot)
    local t=independentCells[slot]
    if t then t:SetColorTexture(128/255,128/255,128/255,1) end
end
function N.paintIndependentBoolean(slot,value)
    local t=independentCells[slot]
    if not t or type(C_CurveUtil)~="table" or type(C_CurveUtil.EvaluateColorFromBoolean)~="function" or type(CreateColor)~="function" then return false end
    local ok=pcall(function() local c=C_CurveUtil.EvaluateColorFromBoolean(value,CreateColor(40/255,1,40/255,1),CreateColor(1,40/255,40/255,1)); t:SetColorTexture(c:GetRGBA()) end)
    if not ok then N.resetIndependent(slot) end
    return ok
end
-- 配置分页的独立颜色格，身份及绘制结果由字节扩展绑定心跳。
local configuredCell
local configuredAuraCell
local configuredAuraGates,configuredAuraButtons,configuredAuraContainers,configuredAuraBad={},{},{},{}
local configuredAuraCount,configuredAuraSelected=0,nil
local configuredAuraLimit=128
local function configuredAuraPosition(item)
    item:ClearAllPoints(); item:SetSize(cell,cell)
    item:SetPoint("TOPLEFT",host,"TOPLEFT",(1179%32)*cell,-math.floor(1179/32)*cell)
end
local function configuredPosition()
    configuredCell:ClearAllPoints(); configuredCell:SetSize(cell,cell)
    configuredCell:SetPoint("TOPLEFT",host,"TOPLEFT",(1178%32)*cell,-math.floor(1178/32)*cell)
end
function N.resetConfigured() configuredCell:SetColorTexture(128/255,128/255,128/255,1) end
function N.paintConfiguredBoolean(value)
    if type(C_CurveUtil)~="table" or type(C_CurveUtil.EvaluateColorFromBoolean)~="function" or type(CreateColor)~="function" then return false end
    local ok=pcall(function()
        local color=C_CurveUtil.EvaluateColorFromBoolean(value,CreateColor(40/255,1,40/255,1),CreateColor(1,40/255,40/255,1))
        configuredCell:SetColorTexture(color:GetRGBA())
    end)
    if not ok then N.resetConfigured() end
    return ok
end
local function paint(t,c) t:SetColorTexture(c[1]/255,c[2]/255,c[3]/255,1) end
local function position(item,index)
    item:ClearAllPoints(); item:SetSize(cell,cell)
    item:SetPoint("TOPLEFT",host,"TOPLEFT",(index-1)*cell,-4*cell)
end
local function probePosition(item,index)
    local offset=879+index
    item:ClearAllPoints(); item:SetSize(cell,cell)
    item:SetPoint("TOPLEFT",host,"TOPLEFT",(offset%32)*cell,-math.floor(offset/32)*cell)
end
for i=1,10 do
    local t=host:CreateTexture(nil,"BACKGROUND"); probePosition(t,i); paint(t,colors.unknown); probeCells[i]=t
end
for i=1,4 do
    local t=host:CreateTexture(nil,"BACKGROUND"); probePosition(t,10+i); paint(t,colors.unknown); cdmCells[i]=t
end
for i=1,#ids do
    local t=host:CreateTexture(nil,"BACKGROUND"); position(t,i); paint(t,colors.unknown); bases[i]=t
end
configuredCell=host:CreateTexture(nil,"OVERLAY"); configuredPosition(); N.resetConfigured()
configuredAuraCell=host:CreateTexture(nil,"OVERLAY"); configuredAuraPosition(configuredAuraCell); paint(configuredAuraCell,colors.unknown)
local function status(value)
    N.status=value
    for _,t in ipairs(bases) do paint(t,value==1 and colors.unmatched or colors.unknown) end
end
function N.layout(units)
    cell=lab.PixelGeometry.Layout.matrixCell*units
    for slot,t in pairs(independentCells) do independentPosition(t,slot) end
    for slot,buttons in pairs(independentButtons) do for _,button in ipairs(buttons) do independentPosition(button,slot) end end
    configuredPosition(); configuredAuraPosition(configuredAuraCell)
    for _,button in pairs(configuredAuraButtons) do configuredAuraPosition(button) end
    for i,t in ipairs(bases) do position(t,i) end
    for i,b in pairs(buttons) do position(b,i) end
    for i,t in ipairs(probeCells) do probePosition(t,i) end
    for i,b in pairs(probeButtons) do probePosition(b,i) end
    for i,t in ipairs(cdmCells) do probePosition(t,10+i) end
    for i,b in ipairs(cdmBars) do probePosition(b,10+i) end
end
local function publicNumber(v)
    if type(issecretvalue)~="function" then return nil end
    local ok,secret=pcall(issecretvalue,v)
    if not ok or secret~=false or type(v)~="number" then return nil end
    return v
end
local function publicTable(v)
    if type(issecretvalue)~="function" then return nil end
    local ok,secret=pcall(issecretvalue,v)
    if not ok or secret~=false or type(v)~="table" then return nil end
    return v
end
local function initializeCDMProbe()
    local ok=pcall(function()
        for i=1,4 do
            local b=CreateFrame("StatusBar",nil,host); probePosition(b,10+i)
            b:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
            b:SetStatusBarColor(colors.matched[1]/255,colors.matched[2]/255,colors.matched[3]/255,1)
            b:SetMinMaxValues(i-1,i); b:Hide(); cdmBars[i]=b
        end
    end)
    if not ok then for _,b in ipairs(cdmBars) do b:Hide() end; cdmBars={} end
end
function N.updateCDMProbe()
    for i,t in ipairs(cdmCells) do paint(t,colors.unknown); if cdmBars[i] then cdmBars[i]:Hide() end end
    if #cdmBars~=4 then return end
    local viewer=_G.BuffIconCooldownViewer
    local getInfo=C_CooldownViewer and C_CooldownViewer.GetCooldownViewerCooldownInfo
    if not viewer or type(viewer.GetChildren)~="function" or type(getInfo)~="function" then return end
    local ok,children=pcall(function() return {viewer:GetChildren()} end)
    if not ok then return end
    local match
    for i=1,math.min(#children,200) do
        local child=children[i]
        local got,id=pcall(function() return child.cooldownID end)
        id=got and publicNumber(id)
        if id then
            local good,rawInfo=pcall(getInfo,id)
            local info=good and publicTable(rawInfo)
            if info then
                local field,spell=pcall(function() return info.spellID end)
                spell=field and publicNumber(spell)
                if spell==400574 then if match then return end; match=child end
            end
        end
    end
    if not match then return end
    for i,b in ipairs(cdmBars) do
        local success=pcall(function()
            local value=match.auraDataCached.applications
            local secret=issecretvalue(value)
            if type(secret)~="boolean" or (not secret and type(value)~="number") then error("AURA_VALUE_UNKNOWN") end
            b:SetValue(value)
        end)
        if success then paint(cdmCells[i],colors.unmatched); b:Show() end
    end
end
local function initializeArcaneProbe()
    local ok=pcall(function()
        for index=1,10 do
            local idx=index
            local threshold=(idx-1)%5
            local filter=idx<=5 and "HELPFUL" or "HARMFUL"
            local c=CreateFrame("AuraContainer",nil,host,"CustomAuraContainerTemplate")
            probeContainers[#probeContainers+1]=c
            c:SetAllPoints(host); c:SetUnit("player")
            c:AddAuraSlot("tef_arcane_probe_"..idx,filter,{
                candidateFilters={includeSpellIDs={[400573]=true}},
                sortMethod=AuraContainerSortMethod.ExpirationOnly,
                sortDirection=AuraContainerSortDirection.Reverse,
                initializeFrame=function(button)
                    probeButtons[idx]=button; button:EnableMouse(false); probePosition(button,idx)
                    local icon=button:GetIcon(); if icon then icon:Hide() end
                    local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button)
                    if threshold==0 then paint(t,colors.matched)
                    else
                        paint(t,colors.unmatched)
                        local bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button)
                        bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
                        bar:SetStatusBarColor(colors.matched[1]/255,colors.matched[2]/255,colors.matched[3]/255,1)
                        bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
                        button:SetApplicationBar(bar,{minApplications=threshold,maxApplications=threshold})
                    end
                end,
            })
            c:SetEnabled(true)
            if type(c.UpdateAllAuras)=="function" then c:UpdateAllAuras() end
        end
    end)
    if not ok then
        for _,c in ipairs(probeContainers) do pcall(c.SetEnabled,c,false); c:Hide() end
    end
    for _,t in ipairs(probeCells) do paint(t,ok and colors.unmatched or colors.unknown) end
end
local function outsideCombat()
    if type(InCombatLockdown)~="function" or type(issecretvalue)~="function" then return false end
    local ok,v=pcall(InCombatLockdown); if not ok then return false end
    local checked,secret=pcall(issecretvalue,v)
    if not checked or type(secret)~="boolean" or secret then return false end
    local valid,result=pcall(function() return v==nil or v==false end)
    return valid and result
end
-- 每个已用身份最多创建一次容器，达到上限后拒绝新增；不在战斗中创建。
function N.selectIndependentAura(row,slot)
    if not ready or not world or type(row)~="table" or not independentCells[slot] or slot<0 or slot>15 then return false end
    if row.unit~="player" or row.mode~="presence" or (row.filter~="HELPFUL" and row.filter~="HARMFUL") then return false end
    local key=table.concat({row.spellID,row.unit,row.filter,row.mode},":")
    if independentKeys[slot]~=key then
        if independentGates[slot] then
            local ok=pcall(independentGates[slot].SetAlpha,independentGates[slot],0)
            if not ok then return false end
            independentGates[slot]=nil; independentButtons[slot]=nil; independentKeys[slot]=nil
        end
        if not outsideCombat() or configuredAuraCount>=configuredAuraLimit then return false end
        configuredAuraCount=configuredAuraCount+1
        local ok,gate=pcall(function()
            local wrapper=CreateFrame("Frame",nil,host); wrapper:SetAllPoints(host); wrapper:SetAlpha(0)
            local c=CreateFrame("AuraContainer",nil,wrapper,"CustomAuraContainerTemplate")
            c:SetAllPoints(wrapper); c:SetUnit("player")
            local buttons={}; independentButtons[slot]=buttons
            c:AddAuraSlot("tef_independent_"..configuredAuraCount,row.filter,{
                candidateFilters={includeSpellIDs={[row.spellID]=true}},
                sortMethod=AuraContainerSortMethod.ExpirationOnly,sortDirection=AuraContainerSortDirection.Reverse,
                initializeFrame=function(button)
                    buttons[#buttons+1]=button; button:EnableMouse(false); independentPosition(button,slot)
                    local icon=button:GetIcon(); if icon then icon:Hide() end
                    local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button); t:SetColorTexture(40/255,1,40/255,1)
                end})
            c:SetEnabled(true); if type(c.UpdateAllAuras)~="function" then error("AURA_REFRESH_UNAVAILABLE") end
            c:UpdateAllAuras(); return wrapper
        end)
        if not ok or not gate then return false end
        independentKeys[slot]=key; independentGates[slot]=gate
    end
    local ok=pcall(independentGates[slot].SetAlpha,independentGates[slot],1)
    if not ok then return false end
    independentCells[slot]:SetColorTexture(1,40/255,40/255,1)
    return true
end
function N.clearIndependentAura(slot)
    N.resetIndependent(slot)
    if independentGates[slot] then pcall(independentGates[slot].SetAlpha,independentGates[slot],0) end
end
function N.resetConfiguredAura()
    paint(configuredAuraCell,colors.unknown)
    if configuredAuraSelected then
        local gate=configuredAuraGates[configuredAuraSelected]
        local ok=gate and pcall(gate.SetAlpha,gate,0)
        if ok then configuredAuraSelected=nil end
        return ok==true
    end
    return true
end
function N.selectConfiguredAura(row)
    if not ready or not world or type(row)~="table" or (row.mode~="unresolved" and (row.unit~="player" or (row.filter~="HELPFUL" and row.filter~="HARMFUL") or (row.mode~="presence" and row.mode~="threshold"))) then
        N.resetConfiguredAura(); return false
    end
    local id=row.spellID
    local key=table.concat({id,row.unit or "player",row.filter or "BOTH",row.mode,row.threshold or 0},":")
    if configuredAuraSelected and configuredAuraSelected~=key and not N.resetConfiguredAura() then return false end
    local gate=configuredAuraGates[key]
    if configuredAuraBad[key] then N.resetConfiguredAura(); return false end
    if not gate then
        if not outsideCombat() or configuredAuraCount>=configuredAuraLimit then N.resetConfiguredAura(); return false end
        -- 失败的控件也计入上限，防止反复错误导致控件泄漏。
        configuredAuraCount=configuredAuraCount+1
        local ok,created,attached=pcall(function()
            local wrapper=CreateFrame("Frame",nil,host); wrapper:SetAllPoints(host); wrapper:SetAlpha(0)
            local filters=row.mode=="unresolved" and {"HELPFUL","HARMFUL"} or {row.filter}
            local attached={}
            for _,filter in ipairs(filters) do
                local slotKey=key..":"..filter
                local c=CreateFrame("AuraContainer",nil,wrapper,"CustomAuraContainerTemplate")
                c:SetAllPoints(wrapper); c:SetUnit("player")
                c:AddAuraSlot("tef_configured_"..configuredAuraCount.."_"..filter,filter,{
                    candidateFilters={includeSpellIDs={[id]=true}},
                    sortMethod=AuraContainerSortMethod.ExpirationOnly,
                    sortDirection=AuraContainerSortDirection.Reverse,
                    initializeFrame=function(button)
                        configuredAuraButtons[slotKey]=button; button:EnableMouse(false); configuredAuraPosition(button)
                        local icon=button:GetIcon(); if icon then icon:Hide() end
                        local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button)
                        if row.mode=="threshold" then
                            paint(t,colors.unmatched)
                            local bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button)
                            bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
                            bar:SetStatusBarColor(colors.matched[1]/255,colors.matched[2]/255,colors.matched[3]/255,1)
                            bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
                            button:SetApplicationBar(bar,{minApplications=row.threshold,maxApplications=row.threshold})
                        else paint(t,colors.matched) end
                    end,
                })
                c:SetEnabled(true)
                if type(c.UpdateAllAuras)~="function" then error("AURA_REFRESH_UNAVAILABLE") end
                c:UpdateAllAuras(); attached[#attached+1]=c
            end
            return wrapper,attached
        end)
        if not ok or not created then configuredAuraBad[key]=true; N.resetConfiguredAura(); return false end
        gate=created; configuredAuraGates[key]=gate; configuredAuraContainers[key]=attached
    end
    local ok=pcall(gate.SetAlpha,gate,1)
    if not ok then N.resetConfiguredAura(); return false end
    configuredAuraSelected=key; paint(configuredAuraCell,colors.unmatched)
    return true
end
local function initialize()
    if ready then status(1); return true end
    if attempted then return false end
    if not outsideCombat() then stage="等待脱战初始化"; status(0); return false end
    attempted=true
    local ok=pcall(function()
        stage="校准AP矩阵格宽"
        local units=lab.PixelGeometry.UIUnitsPerPixel()
        if not units then error("UI_SCALE_UNAVAILABLE") end
        N.layout(units)
        stage="加载原生容器"
        local load=C_AddOns and C_AddOns.LoadAddOn or LoadAddOn
        if type(load)~="function" then error("LOADER_MISSING") end
        local loaded,reason=load("Blizzard_AuraContainer")
        if not loaded and reason~="ALREADY_LOADED" then error("CONTAINER_UNAVAILABLE") end
        for i,spellID in ipairs(ids) do
            local index,id=i,spellID
            stage="配置光环槽"..i
            local c=CreateFrame("AuraContainer",nil,host,"CustomAuraContainerTemplate")
            containers[#containers+1]=c
            c:SetAllPoints(host); c:SetUnit("player")
            local filter = slots[i].filter
            c:AddAuraSlot("tef_state_"..i,filter,{
                candidateFilters={includeSpellIDs={[id]=true}},
                sortMethod=AuraContainerSortMethod.ExpirationOnly,
                sortDirection=AuraContainerSortDirection.Reverse,
                initializeFrame=function(button)
                    buttons[index]=button; button:EnableMouse(false); position(button,index)
                    local icon=button:GetIcon(); if icon then icon:Hide() end
                    local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button)
                    if slots[index].threshold then
                        paint(t,colors.unmatched)
                        local bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button)
                        bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
                        bar:SetStatusBarColor(colors.matched[1]/255,colors.matched[2]/255,colors.matched[3]/255,1)
                        bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
                        button:SetApplicationBar(bar,{minApplications=slots[index].threshold,maxApplications=slots[index].threshold})
                    else paint(t,colors.matched) end
                end,
            })
            c:SetEnabled(true)
            if type(c.UpdateAllAuras)=="function" then c:UpdateAllAuras() end
        end
    end)
    ready=ok
    if ok then stage="AP光环状态就绪"; status(1); initializeArcaneProbe(); initializeCDMProbe()
    else
        for _,c in ipairs(containers) do pcall(c.SetEnabled,c,false); c:Hide() end
        status(3); print("AP光环初始化失败："..stage.."；请脱战重载")
    end
    return ready
end
local events=CreateFrame("Frame")
events:RegisterEvent("PLAYER_ENTERING_WORLD"); events:RegisterEvent("PLAYER_LEAVING_WORLD")
events:RegisterEvent("PLAYER_REGEN_ENABLED")
events:SetScript("OnEvent",function(_,event)
    if event=="PLAYER_LEAVING_WORLD" then
        world=false; N.resetConfiguredAura(); host:Hide(); status(0)
        for key in pairs(configuredAuraGates) do configuredAuraBad[key]=true end
    else
        if event=="PLAYER_ENTERING_WORLD" then world=true end
        if world then
            host:Show(); initialize()
            for key in pairs(configuredAuraBad) do
                if not configuredAuraGates[key] then configuredAuraBad[key]=nil end
            end
            for key,items in pairs(configuredAuraContainers) do
                if configuredAuraBad[key] then
                    local ok=pcall(function() for _,c in ipairs(items) do c:UpdateAllAuras() end end)
                    if ok then configuredAuraBad[key]=nil end
                end
            end
        end
    end
end)
SLASH_TEFCOLORS1="/tefcolors"
SlashCmdList.TEFCOLORS=function(msg)
    if msg=="status" then print("AP光环状态：",stage)
    elseif msg=="on" then SlashCmdList.TEFSTATELAB("show")
    elseif msg=="off" then SlashCmdList.TEFSTATELAB("hide")
    else print("光环已合入同一AP矩阵，使用 /tefstatelab show 或 hide") end
end
