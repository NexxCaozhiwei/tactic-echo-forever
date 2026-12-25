local _, lab = ...
-- 三格分别为生命、当前资源及法力；颜色通道直接交给原生绘制。
local R = {status={0,0,0}, powerType=255}; lab.Resources=R
local textures, cell = {}, 3
local colors={{230,40,40},{255,145,20},{255,240,30},{30,210,255},{40,255,40}}
local targetColors={{240,40,40},{240,120,40},{240,200,40},{160,240,40},{40,240,40},{40,240,160},{40,200,240},{40,80,240},{160,40,240},{240,40,200}}
for i=1,3 do
    local t=lab.SignalFrame:CreateTexture(nil,"OVERLAY")
    t:SetTexture("Interface/Buttons/WHITE8X8")
    textures[i]=t
end
local targetTexture=lab.SignalFrame:CreateTexture(nil,"OVERLAY")
targetTexture:SetTexture("Interface/Buttons/WHITE8X8")
function R.layout(units)
    cell=lab.PixelGeometry.Layout.matrixCell*units
    for i,t in ipairs(textures) do
        t:ClearAllPoints(); t:SetPoint("TOPLEFT",lab.SignalFrame,"TOPLEFT",(10+i)*cell,-4*cell); t:SetSize(cell,cell)
    end
    targetTexture:ClearAllPoints(); targetTexture:SetPoint("TOPLEFT",lab.SignalFrame,"TOPLEFT",(894%32)*cell,-math.floor(894/32)*cell); targetTexture:SetSize(cell,cell)
end
local function public(v,kind)
    if type(issecretvalue)~="function" then return nil end
    local ok,secret=pcall(issecretvalue,v)
    if not ok or type(secret)~="boolean" or secret then return nil end
    if type(v)~=kind then return nil end
    return v
end
local curve
local function makeCurve()
    if curve then return true end
    local ok,result=pcall(function()
        local c=C_CurveUtil.CreateColorCurve()
        c:SetType(Enum.LuaCurveType.Step)
        for i,color in ipairs(colors) do
            c:AddPoint((i-1)/5,CreateColor(color[1]/255,color[2]/255,color[3]/255,1))
        end
        return c
    end)
    if ok then curve=result end
    return curve~=nil
end
local function gray(t) t:SetVertexColor(128/255,128/255,128/255,1) end
local targetCurve
function R.clearTarget() gray(targetTexture) end
local function updateTarget(mode)
    R.clearTarget()
    if mode~=1 or type(UnitExists)~="function" or type(UnitHealthPercent)~="function" then return end
    local ok,exists=pcall(UnitExists,"target")
    if not ok or public(exists,"boolean")~=true then return end
    if not targetCurve then
        local created,curve=pcall(function()
            local c=C_CurveUtil.CreateColorCurve(); c:SetType(Enum.LuaCurveType.Step)
            for i,color in ipairs(targetColors) do c:AddPoint((i-1)/10,CreateColor(color[1]/255,color[2]/255,color[3]/255,1)) end
            return c
        end)
        if not created then return end
        targetCurve=curve
    end
    local success,raw=pcall(UnitHealthPercent,"target",false,targetCurve)
    local color=success and public(raw,"table") or nil
    if color then
        local painted=pcall(function() targetTexture:SetVertexColor(color:GetRGBA()) end)
        if not painted then R.clearTarget() end
    end
end
function R.update(mode)
    updateTarget(mode)
    R.powerType=255
    for i,t in ipairs(textures) do gray(t); R.status[i]=0 end
    if mode==0 then
        for i,t in ipairs(textures) do
            local c=colors[i+1]; t:SetVertexColor(c[1]/255,c[2]/255,c[3]/255,1); R.status[i]=1
        end
        R.powerType=0; return
    end
    if not makeCurve() then return end
    if type(UnitPowerType)=="function" then
        local ok,raw=pcall(UnitPowerType,"player")
        local value=ok and public(raw,"number") or nil
        if value and value>=0 and value<=254 and value%1==0 then R.powerType=value end
    end
    for i,t in ipairs(textures) do
        local fn=i==1 and UnitHealthPercent or UnitPowerPercent
        if type(fn)=="function" and (i~=2 or R.powerType~=255) then
            local ok,raw
            if i==1 then ok,raw=pcall(fn,"player",false,curve)
            else ok,raw=pcall(fn,"player",i==2 and R.powerType or 0,false,curve) end
            local color=ok and public(raw,"table") or nil
            if color then
                -- 不比较、索引、格式化或保存颜色分量。
                local painted=pcall(function() t:SetVertexColor(color:GetRGBA()) end)
                if painted then R.status[i]=1 else gray(t); R.status[i]=3 end
            else R.status[i]=3 end
        end
    end
end
function R.visible(show)
    for _,t in ipairs(textures) do if show then t:Show() else t:Hide() end end
    if show then targetTexture:Show() else targetTexture:Hide() end
end
