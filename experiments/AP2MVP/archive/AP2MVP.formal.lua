if _G.TEF_AP2_MVP_LOADED then return end
_G.TEF_AP2_MVP_LOADED = true
local _, TEF = ...
local panel, cells = nil, {}
local MANA_LOW_PERCENT = 20
local function manaToken()
    local ok, value, maximum = pcall(function()
        return UnitPower("player", 0), UnitPowerMax("player", 0)
    end)
    if not ok or (issecretvalue and (issecretvalue(value) or issecretvalue(maximum))) then return nil end
    if type(value)~="number" or type(maximum)~="number" or maximum<=0 then return nil end
    return value/maximum*100<=MANA_LOW_PERCENT and 69 or 0
end
local function color(texture, token)
    texture:SetColorTexture(token/255, 1-token/255, 17/255, 1)
end
function TEF:PaintAP2MVP(freshness)
    if not panel or not panel:IsShown() then return end
    local token=manaToken()
    if token==nil then cells[1]:SetColorTexture(0.5,0.5,0.5,1) else color(cells[1],token) end
    color(cells[18],freshness)
    color(cells[19],self.Runtime:DispatchGateOpen() and 211 or 0)
end
print("TEF 第二排 AP 四格测试已加载，默认自动开启。/tefap2 off 可关闭。")
local function native(index, id, token, applications)
    local container = CreateFrame("AuraContainer", nil, panel, "CustomAuraContainerTemplate")
    container:SetAllPoints(panel)
    container:SetUnit("player")
    container:AddAuraSlot("slot"..index, "HELPFUL", {
        candidateFilters={includeSpellIDs={[id]=true}},
        sortMethod=AuraContainerSortMethod.ExpirationOnly,
        sortDirection=AuraContainerSortDirection.Reverse,
        initializeFrame=function(button)
            button:EnableMouse(false)
            button:ClearAllPoints()
            button:SetPoint("TOPLEFT",panel,"TOPLEFT",(index-1)*panel.cell,0)
            button:SetSize(panel.cell,panel.cell)
            local icon=button:GetIcon()
            if icon then icon:Hide() end
            local texture=button:CreateTexture(nil,"OVERLAY")
            texture:SetAllPoints(button)
            color(texture,0)
            if applications then
                local bar=CreateFrame("StatusBar",nil,button)
                bar:SetAllPoints(button)
                bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
                bar:SetStatusBarColor(token/255,1-token/255,17/255,1)
                bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
                button:SetApplicationBar(bar,{minApplications=applications,maxApplications=applications})
            end
        end,
    })
    container:SetEnabled(true)
end
local function initialize()
    local scale=UIParent:GetEffectiveScale()
    local cell=math.ceil(8/scale)
    local margin=math.ceil(8/scale)
    panel=CreateFrame("Frame",nil,UIParent)
    panel:Hide()
    panel.cell=cell
    panel:SetFrameStrata("TOOLTIP")
    panel:SetSize(cell*20,cell)
    panel:SetPoint("TOPLEFT",UIParent,"TOPLEFT",margin,-margin-cell)
    for i=1,20 do
        local t=panel:CreateTexture(nil,"BACKGROUND")
        t:SetSize(cell,cell)
        t:SetPoint("TOPLEFT",panel,"TOPLEFT",(i-1)*cell,0)
        color(t,0)
        cells[i]=t
    end
    color(cells[3],17)
    color(cells[4],18)
    color(cells[20],223)
    native(2,400625,6,3)
    native(3,10157)
    native(4,22783)
end
SLASH_TEFAPMVP1="/tefap2"
SlashCmdList.TEFAPMVP=function(arg)
    if InCombatLockdown() then print("请脱战后设置第二排测试。"); return end
    if arg=="off" then
        if panel then panel:Hide() end
        return
    end
    if not panel then
        local ok,err=pcall(initialize)
        if not ok then if panel then panel:Hide() end; panel=nil; print("AP2 初始化失败："..tostring(err)); return end
    end
    panel:Show()
    print("AP2 已开启：法力≤20% → Alt+1；热力迸发≥3层 → 2；无10157 → F2；无22783 → F3。")
end

-- 沿用世界/脱战事件初始化，不创建额外轮询计时器。
local startup=CreateFrame("Frame")
startup:RegisterEvent("PLAYER_ENTERING_WORLD")
startup:RegisterEvent("PLAYER_REGEN_ENABLED")
startup:SetScript("OnEvent",function(self)
    if InCombatLockdown() then return end
    SlashCmdList.TEFAPMVP("")
    if panel then
        self:UnregisterEvent("PLAYER_ENTERING_WORLD")
        self:UnregisterEvent("PLAYER_REGEN_ENABLED")
    end
end)
