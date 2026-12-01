local _, lab = ...
-- 显示实验独立于观察矩阵，不读取控件颜色、数值或布局作为状态。
local f = CreateFrame("Frame", nil, UIParent)
f:SetSize(300, 128)
f:SetPoint("CENTER", UIParent, "CENTER", 0, 100)
f:SetFrameStrata("DIALOG")
f:SetMovable(true)
f:SetClampedToScreen(true)
f:EnableMouse(true)
f:RegisterForDrag("LeftButton")
f:SetScript("OnDragStart", function(self) self:StartMoving() end)
f:SetScript("OnDragStop", function(self) self:StopMovingOrSizing() end)
local bg = f:CreateTexture(nil, "BACKGROUND")
bg:SetAllPoints(f); bg:SetColorTexture(0.04, 0.08, 0.12, 0.95)
local title = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
title:SetPoint("TOPLEFT", f, "TOPLEFT", 12, -8); title:SetText("原生显示实验（仅游戏内）")
local function label(y, text)
    local t = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
    t:SetPoint("TOPLEFT", f, "TOPLEFT", 12, y); t:SetText(text); return t
end
local hpLabel, mpLabel, auraLabel = label(-30, "生命"), label(-57, "法力"), label(-84, "热力迸发 400625：未知")
local function bar(y, r, g, b)
    local bframe = CreateFrame("StatusBar", nil, f)
    bframe:SetSize(190, 16); bframe:SetPoint("TOPLEFT", f, "TOPLEFT", 72, y)
    bframe:SetStatusBarTexture("Interface\\TargetingFrame\\UI-StatusBar")
    bframe:SetStatusBarColor(r, g, b, 1)
    local back = bframe:CreateTexture(nil, "BACKGROUND")
    back:SetAllPoints(bframe); back:SetColorTexture(0.12, 0.16, 0.20, 1)
    return bframe
end
local hpBar, mpBar = bar(-29, 0.85, 0.20, 0.22), bar(-56, 0.20, 0.48, 0.90)
local blocks = {}
for i = 1, 3 do
    local t = f:CreateTexture(nil, "ARTWORK")
    t:SetSize(20, 14); t:SetPoint("TOPLEFT", f, "TOPLEFT", 12+(i-1)*25, -104)
    blocks[i] = t
end
local enabled, hpEnabled, mpEnabled, auraEnabled = false, true, true, false
local world = false
local function public(value, expected)
    if type(issecretvalue) ~= "function" then return nil end
    local ok, secret = pcall(issecretvalue, value)
    if not ok or type(secret) ~= "boolean" or secret then return nil end
    local valid, v = pcall(function()
        if type(value) ~= expected then return nil end
        if expected == "number" and (value ~= value or value == math.huge or value == -math.huge) then return nil end
        return value
    end)
    if valid then return v end
end
local function drawAura()
    local count
    if auraEnabled and type(C_UnitAuras) == "table" and type(C_UnitAuras.GetPlayerAuraBySpellID) == "function" then
        local ok, raw = pcall(C_UnitAuras.GetPlayerAuraBySpellID, 400625)
        local record = ok and public(raw, "table") or nil
        if record then
            local fieldsOK, idRaw, stacksRaw = pcall(function() return record.spellId, record.applications end)
            if fieldsOK then
                local id, n = public(idRaw, "number"), public(stacksRaw, "number")
                if id == 400625 and n and n >= 1 and n <= 3 and n % 1 == 0 then count = n end
            end
        end
    end
    auraLabel:SetText(not auraEnabled and "热力迸发：已关闭" or count and "热力迸发：公开层数" or "热力迸发：未知")
    for i = 1, 3 do
        if count and i <= count then blocks[i]:SetColorTexture(1, 0.45, 0.08, 1)
        elseif count then blocks[i]:SetColorTexture(0.25, 0.20, 0.17, 1)
        else blocks[i]:SetColorTexture(0.32, 0.32, 0.32, 1) end
    end
end
local function update()
    if not enabled or not world then f:Hide(); return end
    f:Show()
    local hpOK = hpEnabled and type(UnitHealth) == "function" and type(UnitHealthMax) == "function" and pcall(function()
        hpBar:SetMinMaxValues(0, UnitHealthMax("player")); hpBar:SetValue(UnitHealth("player"))
    end)
    if hpOK then hpBar:Show() else hpBar:Hide() end
    hpLabel:SetText(hpEnabled and (hpOK and "生命" or "生命：未知") or "生命：关闭")
    local mpOK = mpEnabled and type(UnitPower) == "function" and type(UnitPowerMax) == "function" and pcall(function()
        mpBar:SetMinMaxValues(0, UnitPowerMax("player", 0)); mpBar:SetValue(UnitPower("player", 0))
    end)
    if mpOK then mpBar:Show() else mpBar:Hide() end
    mpLabel:SetText(mpEnabled and (mpOK and "法力" or "法力：未知") or "法力：关闭")
    drawAura()
end
local listener = CreateFrame("Frame")
for _, event in ipairs({"PLAYER_ENTERING_WORLD", "PLAYER_LEAVING_WORLD", "UNIT_HEALTH", "UNIT_MAXHEALTH", "UNIT_POWER_UPDATE", "UNIT_MAXPOWER", "UNIT_DISPLAYPOWER", "UNIT_AURA"}) do
    pcall(listener.RegisterEvent, listener, event)
end
listener:SetScript("OnEvent", function(_, event, unit)
    if event == "PLAYER_ENTERING_WORLD" then world = true
    elseif event == "PLAYER_LEAVING_WORLD" then world = false
    else
        local player = public(unit, "string")
        if player ~= "player" then return end
    end
    update()
end)
SLASH_TEFVISUAL1 = "/tefvisual"
SlashCmdList.TEFVISUAL = function(msg)
    if msg == "on" then enabled = true
    elseif msg == "off" then enabled = false
    elseif msg == "hp" then hpEnabled = not hpEnabled
    elseif msg == "mp" then mpEnabled = not mpEnabled
    elseif msg == "aura" then auraEnabled = not auraEnabled
    else print("原生显示实验：/tefvisual on / off / hp / mp / aura；关闭时不采集或显示") end
    update()
end
f:Hide()
