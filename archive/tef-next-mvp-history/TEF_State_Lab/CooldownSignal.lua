local _, lab = ...
-- 冷却对象的秘密布尔直接映射为原生颜色，Lua 不读取真值。
local D={status={0,0,0}}; lab.Cooldowns=D
local textures,batchTextures,cell={}, {},3
for i=1,3 do
    local t=lab.SignalFrame:CreateTexture(nil,"OVERLAY")
    t:SetTexture("Interface/Buttons/WHITE8X8"); textures[i]=t
end
for i=1,384 do
    local t=lab.SignalFrame:CreateTexture(nil,"OVERLAY")
    t:SetTexture("Interface/Buttons/WHITE8X8"); batchTextures[i]=t
end
function D.layout(units)
    cell=lab.PixelGeometry.Layout.matrixCell*units
    for i,t in ipairs(textures) do
        t:ClearAllPoints(); t:SetPoint("TOPLEFT",lab.SignalFrame,"TOPLEFT",(13+i)*cell,-4*cell); t:SetSize(cell,cell)
    end
    for i,t in ipairs(batchTextures) do
        local index=math.floor((i-1)/4)*8+4+(i-1)%4
        index=index<720 and 160+index or 1024+index-720
        t:ClearAllPoints(); t:SetPoint("TOPLEFT",lab.SignalFrame,"TOPLEFT",(index%32)*cell,-math.floor(index/32)*cell); t:SetSize(cell,cell)
    end
end
local function gray(t) t:SetVertexColor(128/255,128/255,128/255,1) end
function D.invalidateTarget()
    for i=4,#batchTextures,4 do gray(batchTextures[i]) end
end
local function publicObject(v)
    if type(issecretvalue)~="function" then return false end
    local ok,secret=pcall(issecretvalue,v)
    if not ok or type(secret)~="boolean" or secret then return false end
    return type(v)=="table" or type(v)=="userdata"
end
local activeColor,inactiveColor
local function paintCooldown(t,id)
    local ok=pcall(function()
        if not activeColor then
            activeColor=CreateColor(255/255,40/255,40/255,1)
            inactiveColor=CreateColor(40/255,255/255,40/255,1)
        end
        local duration=C_Spell.GetSpellCooldownDuration(id,true)
        if not publicObject(duration) then error("DURATION_UNAVAILABLE") end
        local color=C_CurveUtil.EvaluateColorFromBoolean(duration:IsActive(),activeColor,inactiveColor)
        if not publicObject(color) then error("COLOR_UNAVAILABLE") end
        t:SetVertexColor(color:GetRGBA())
    end)
    if not ok then gray(t) end
    return ok
end
local function paintActionCooldown(t,slot)
    local ok=pcall(function()
        if not activeColor then
            activeColor=CreateColor(1,40/255,40/255,1)
            inactiveColor=CreateColor(40/255,1,40/255,1)
        end
        if type(C_ActionBar)~="table" or type(C_ActionBar.GetActionCooldownDuration)~="function" then error("ACTION_COOLDOWN_UNAVAILABLE") end
        local duration=C_ActionBar.GetActionCooldownDuration(slot,true)
        if not publicObject(duration) then error("ACTION_DURATION_UNAVAILABLE") end
        local color=C_CurveUtil.EvaluateColorFromBoolean(duration:IsActive(),activeColor,inactiveColor)
        if not publicObject(color) then error("ACTION_COLOR_UNAVAILABLE") end
        t:SetVertexColor(color:GetRGBA())
    end)
    if not ok then gray(t) end
end
function D.update(mode,ids)
    for i,t in ipairs(textures) do
        gray(t); D.status[i]=0
        if mode==0 then
            if i==1 then t:SetVertexColor(255/255,40/255,40/255,1)
            else t:SetVertexColor(40/255,255/255,40/255,1) end
            D.status[i]=1
        elseif ids[i] and ids[i]>0 then
            local ok=paintCooldown(t,ids[i])
            if ok then D.status[i]=1 else gray(t); D.status[i]=3 end
        end
    end
end
local lastRevision,group=nil,0
local function publicBoolean(v)
    if type(issecretvalue)~="function" then return nil end
    local ok,secret=pcall(issecretvalue,v)
    if not ok or type(secret)~="boolean" or secret or type(v)~="boolean" then return nil end
    return v
end
local function paintBoolean(t,value,negative)
    local v=publicBoolean(value)
    if v==nil then gray(t); return end
    local good=(v and not negative) or (not v and negative)
    if good then t:SetVertexColor(40/255,255/255,40/255,1)
    else t:SetVertexColor(255/255,40/255,40/255,1) end
end
function D.updateBatch(rows,revision)
    if lastRevision~=revision then
        for _,t in ipairs(batchTextures) do gray(t) end
        lastRevision=revision; group=0; D.buttonGroup=0
    end
    local groups=math.max(1,math.ceil(#rows/30))
    group=group%groups+1
    D.buttonGroup=((D.buttonGroup or 0)%4)+1
    local first=(D.buttonGroup-1)*24+1
    local buttons=lab.ActionCatalog and lab.ActionCatalog.buttons or {}
    for i=first,math.min(first+23,96) do
        local base=(i-1)*4
        local button=buttons[i]; local id=button and button.id
        for j=1,4 do gray(batchTextures[base+j]) end
        if id and button.item then
            local action=type(C_ActionBar)=="table" and C_ActionBar or {}
            paintActionCooldown(batchTextures[base+1],button.slot)
            local usable=action.IsUsableAction or IsUsableAction
            if type(usable)=="function" then
                local ok,value,shortage=pcall(usable,button.slot)
                if ok then paintBoolean(batchTextures[base+2],value,false); paintBoolean(batchTextures[base+3],shortage,true) end
            end
            local range=action.IsActionInRange or IsActionInRange
            if type(range)=="function" then
                local ok,value=pcall(range,button.slot,"target")
                if ok then paintBoolean(batchTextures[base+4],value,false) end
            end
        elseif id then
        paintCooldown(batchTextures[base+1],id)
        if type(C_Spell)=="table" and type(C_Spell.IsSpellUsable)=="function" then
            local ok,usable,shortage=pcall(C_Spell.IsSpellUsable,id)
            if ok then paintBoolean(batchTextures[base+2],usable,false); paintBoolean(batchTextures[base+3],shortage,true) end
        end
        if type(C_Spell)=="table" and type(C_Spell.IsSpellInRange)=="function" then
            local ok,range=pcall(C_Spell.IsSpellInRange,id,"target")
            if ok then paintBoolean(batchTextures[base+4],range,false) end
        end
        end
    end
    return group
end
function D.visible(show)
    for _,t in ipairs(textures) do if show then t:Show() else t:Hide() end end
    for _,t in ipairs(batchTextures) do if show then t:Show() else t:Hide() end end
end
