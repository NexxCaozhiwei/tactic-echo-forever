local _, lab = ...
-- 同一AP矩阵第5行；不增加显示区域，不读取秘密光环值。
local ids={10157,10220,22783,460939,10937,14818,400670,400589,12536,400573,400625}
local N={status=0,count=#ids,revision=1}; lab.Native=N
local host=CreateFrame("Frame",nil,lab.SignalFrame)
host:SetAllPoints(lab.SignalFrame); host:EnableMouse(false)
local colors={matched={40,255,40},unmatched={255,40,40},unknown={128,128,128}}
local bases,buttons,containers={},{},{}
local cell=3
local ready,attempted,world=false,false,false
local stage="等待进入世界"
local function paint(t,c) t:SetColorTexture(c[1]/255,c[2]/255,c[3]/255,1) end
local function position(item,index)
    item:ClearAllPoints(); item:SetSize(cell,cell)
    item:SetPoint("TOPLEFT",host,"TOPLEFT",(index-1)*cell,-4*cell)
end
for i=1,#ids do
    local t=host:CreateTexture(nil,"BACKGROUND"); position(t,i); paint(t,colors.unknown); bases[i]=t
end
local function status(value)
    N.status=value
    for _,t in ipairs(bases) do paint(t,value==1 and colors.unmatched or colors.unknown) end
end
function N.layout(units)
    cell=lab.PixelGeometry.Layout.matrixCell*units
    for i,t in ipairs(bases) do position(t,i) end
    for i,b in pairs(buttons) do position(b,i) end
end
local function outsideCombat()
    if type(InCombatLockdown)~="function" or type(issecretvalue)~="function" then return false end
    local ok,v=pcall(InCombatLockdown); if not ok then return false end
    local checked,secret=pcall(issecretvalue,v)
    if not checked or type(secret)~="boolean" or secret then return false end
    local valid,result=pcall(function() return v==nil or v==false end)
    return valid and result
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
            c:AddAuraSlot("tef_state_"..i,"HELPFUL",{
                candidateFilters={includeSpellIDs={[id]=true}},
                sortMethod=AuraContainerSortMethod.ExpirationOnly,
                sortDirection=AuraContainerSortDirection.Reverse,
                initializeFrame=function(button)
                    buttons[index]=button; button:EnableMouse(false); position(button,index)
                    local icon=button:GetIcon(); if icon then icon:Hide() end
                    local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button)
                    if id==400625 then
                        paint(t,colors.unmatched)
                        local bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button)
                        bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
                        bar:SetStatusBarColor(colors.matched[1]/255,colors.matched[2]/255,colors.matched[3]/255,1)
                        bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
                        button:SetApplicationBar(bar,{minApplications=3,maxApplications=3})
                    else paint(t,colors.matched) end
                end,
            })
            c:SetEnabled(true)
            if type(c.UpdateAllAuras)=="function" then c:UpdateAllAuras() end
        end
    end)
    ready=ok
    if ok then stage="AP光环状态就绪"; status(1)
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
    if event=="PLAYER_LEAVING_WORLD" then world=false; host:Hide(); status(0)
    else
        if event=="PLAYER_ENTERING_WORLD" then world=true end
        if world then host:Show(); initialize() end
    end
end)
SLASH_TEFCOLORS1="/tefcolors"
SlashCmdList.TEFCOLORS=function(msg)
    if msg=="status" then print("AP光环状态：",stage)
    elseif msg=="on" then SlashCmdList.TEFSTATELAB("show")
    elseif msg=="off" then SlashCmdList.TEFSTATELAB("hide")
    else print("光环已合入同一AP矩阵，使用 /tefstatelab show 或 hide") end
end
