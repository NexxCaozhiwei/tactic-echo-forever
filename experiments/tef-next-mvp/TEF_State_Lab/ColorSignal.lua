local _, lab = ...
-- 固定颜色只供原生控件呈现，不读取光环对象或层数。
local ids = {10157,10220,22783,460939,10937,14818,400670,400589,12536,400573}
local host = CreateFrame("Frame", nil, UIParent)
host:SetSize(96, 8)
host:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 40, -100)
host:SetFrameStrata("TOOLTIP")
host:SetMovable(true)
host:SetClampedToScreen(true)
host:EnableMouse(true)
host:RegisterForDrag("LeftButton")
host:SetScript("OnDragStart", function(self) self:StartMoving() end)
host:SetScript("OnDragStop", function(self) self:StopMovingOrSizing() end)
host:Hide()
local function swatch(index, r, g, b)
    local texture = host:CreateTexture(nil, "BACKGROUND")
    texture:SetSize(8, 8)
    texture:SetPoint("TOPLEFT", host, "TOPLEFT", index * 8, 0)
    texture:SetColorTexture(r / 255, g / 255, b / 255, 1)
end
swatch(0, 255, 40, 40)
for i = 1, 10 do swatch(i, 32, 32, 32) end
swatch(11, 40, 100, 255)
local attempted, ready, enabled, world = false, false, false, false
local container
local function outsideCombat()
    if type(InCombatLockdown) ~= "function" or type(issecretvalue) ~= "function" then return false end
    local ok, value = pcall(InCombatLockdown)
    if not ok then return false end
    local known, secret = pcall(issecretvalue, value)
    if not known or type(secret) ~= "boolean" or secret then return false end
    local checked, allowed = pcall(function() return value == nil or value == false end)
    return checked and allowed
end
local function initialize()
    if attempted then return ready end
    if not outsideCombat() then print("颜色实验：请在脱战且状态可公开确认时开启") return false end
    attempted = true
    local ok = pcall(function()
        local load = C_AddOns and C_AddOns.LoadAddOn or LoadAddOn
        if type(load) ~= "function" then error("LOADER_MISSING") end
        local loaded, reason = load("Blizzard_AuraContainer")
        if not loaded and reason ~= "ALREADY_LOADED" then error("CONTAINER_UNAVAILABLE") end
        container = CreateFrame("AuraContainer", nil, host, "CustomAuraContainerTemplate")
        container:SetAllPoints(host)
        container:SetUnit("player")
        container:SetEnabled(true)
        for i, spellID in ipairs(ids) do
            local index = i
            local button = container:AddAuraSlot("tef_color_" .. i, "HELPFUL", {
                templateNames = {"TEFStateLabAuraColorTemplate"},
                candidateFilters = {includeSpellIDs = {[spellID] = true}},
                initializeFrame = function(item)
                    item:EnableMouse(false)
                    item:SetSize(8, 8)
                    item:ClearAllPoints()
                    item:SetPoint("TOPLEFT", host, "TOPLEFT", index * 8, 0)
                    item.colorBar.colorTexture:SetColorTexture(40 / 255, 1, 40 / 255, 1)
                    item:SetApplicationBar(item.colorBar, {minApplications = 0, maxApplications = 1})
                end,
                sortMethod = AuraContainerSortMethod.ExpirationOnly,
                sortDirection = AuraContainerSortDirection.Reverse,
            })
            if not button then error("SLOT_UNAVAILABLE") end
        end
        if type(container.UpdateAllAuras) == "function" then container:UpdateAllAuras() end
    end)
    ready = ok
    if not ok then host:Hide(); print("颜色实验：原生容器初始化失败，请检查客户端支持并重新加载") end
    return ready
end
local events = CreateFrame("Frame")
events:RegisterEvent("PLAYER_ENTERING_WORLD")
events:RegisterEvent("PLAYER_LEAVING_WORLD")
events:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_ENTERING_WORLD" then
        world = true
        if enabled and ready then host:Show() end
    else world = false; host:Hide() end
end)
SLASH_TEFCOLORS1 = "/tefcolors"
SlashCmdList.TEFCOLORS = function(msg)
    if msg == "on" then
        enabled = initialize()
        if enabled and world then host:Show() end
    elseif msg == "off" then enabled = false; host:Hide()
    elseif msg == "status" then print("颜色实验：", ready and "已初始化" or "未初始化", enabled and "已开启" or "已关闭")
    else print("颜色实验：/tefcolors on / off / status；左键拖动；灰色不代表光环不存在") end
end
