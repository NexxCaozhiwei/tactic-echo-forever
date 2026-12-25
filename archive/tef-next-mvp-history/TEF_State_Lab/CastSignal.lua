local _, lab = ...
-- 独立只读观察单元，范围从零基895开始。
local C={}; lab.Casts=C
local colors={unknown={128,128,128},yes={40,255,40},no={255,40,40},channel={40,100,255}}
local cells,bars={},{}
local steps=30
local cell=3
local eventState,eventInterrupt,eventTime=nil,nil,nil
local targetKind,targetSince=nil,nil
local function paint(t,c) t:SetColorTexture(c[1]/255,c[2]/255,c[3]/255,1) end
local function position(item,i)
    local index=894+i
    item:ClearAllPoints(); item:SetPoint("TOPLEFT",lab.SignalFrame,"TOPLEFT",(index%32)*cell,-math.floor(index/32)*cell); item:SetSize(cell,cell)
end
for i=1,6+steps*4 do
    local t=lab.SignalFrame:CreateTexture(nil,"OVERLAY"); position(t,i); paint(t,colors.unknown); cells[i]=t
end
local function initializeBars()
    for group=0,1 do
      local first=group*steps*2+1
      local last=first+steps*2-1
      local ok=pcall(function()
        for i=first,last do
            local b=CreateFrame("StatusBar",nil,lab.SignalFrame); position(b,i+(i<=steps*2 and 3 or 4))
            bars[i]=b
            local threshold=((i-1)%steps+1)*0.2
            b:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
            b:SetStatusBarColor(40/255,1,40/255,1)
            b:SetMinMaxValues(threshold-0.1,threshold+0.1); b:Hide()
        end
      end)
      if not ok then for i=first,last do if bars[i] then bars[i]:Hide(); bars[i]=nil end end end
    end
end
initializeBars()
function C.layout(units)
    cell=lab.PixelGeometry.Layout.matrixCell*units
    for i,t in ipairs(cells) do position(t,i) end
    for i,b in pairs(bars) do position(b,i+(i<=steps*2 and 3 or 4)) end
end
local function safe(v,kind)
    if type(issecretvalue)~="function" then return nil,false end
    local ok,s=pcall(issecretvalue,v)
    if not ok or s~=false then return nil,false end
    if v==nil then return nil,true end
    if type(v)~=kind then return nil,false end
    return v,true
end
local function observe(unit)
    if type(UnitCastingInfo)~="function" or type(UnitChannelInfo)~="function" then return nil end
    local a={pcall(UnitCastingInfo,unit)}; local b={pcall(UnitChannelInfo,unit)}
    if not a[1] or not b[1] then return nil end
    local cast,ck=safe(a[2],"string"); local channel,hk=safe(b[2],"string")
    if ck and cast then return 1,a[9] end
    if hk and channel then return 2,b[8] end
    if ck and hk and not cast and not channel then return 0 end
    return nil
end
function C.clear()
    for _,t in ipairs(cells) do paint(t,colors.unknown) end
    for _,b in pairs(bars) do b:Hide() end
end
function C.resetTarget() eventState,eventInterrupt,eventTime,targetKind,targetSince=nil,nil,nil,nil,nil; C.clear() end
local eventFrame=CreateFrame("Frame")
for _,event in ipairs({"UNIT_SPELLCAST_START","UNIT_SPELLCAST_STOP","UNIT_SPELLCAST_FAILED","UNIT_SPELLCAST_INTERRUPTED","UNIT_SPELLCAST_CHANNEL_START","UNIT_SPELLCAST_CHANNEL_STOP","UNIT_SPELLCAST_INTERRUPTIBLE","UNIT_SPELLCAST_NOT_INTERRUPTIBLE","PLAYER_TARGET_CHANGED","PLAYER_LEAVING_WORLD"}) do pcall(eventFrame.RegisterEvent,eventFrame,event) end
eventFrame:SetScript("OnEvent",function(_,event,unit)
    if event=="PLAYER_TARGET_CHANGED" or event=="PLAYER_LEAVING_WORLD" then C.resetTarget(); return end
    local who,known=safe(unit,"string")
    if not known or who~="target" then return end
    if event=="UNIT_SPELLCAST_START" or event=="UNIT_SPELLCAST_CHANNEL_START" then
        eventState=event=="UNIT_SPELLCAST_START" and 1 or 2; eventInterrupt=nil
        local ok,t=pcall(GetTime); eventTime=ok and safe(t,"number") or nil
        targetKind,targetSince=nil,nil
    elseif event=="UNIT_SPELLCAST_INTERRUPTIBLE" and eventState then eventInterrupt=true
    elseif event=="UNIT_SPELLCAST_NOT_INTERRUPTIBLE" and eventState then eventInterrupt=false
    else eventState,eventInterrupt,eventTime,targetKind,targetSince=nil,nil,nil,nil,nil end
end)
local function durationBars(unit,kind,first)
    if (kind~=1 and kind~=2) or not bars[first] or not bars[first+steps*2-1] then return end
    local fn=kind==1 and UnitCastingDuration or UnitChannelDuration
    if type(fn)~="function" then return end
    local ok,duration=pcall(fn,unit)
    if not ok then return end
    local obj,objectOK=safe(duration,"table")
    if not objectOK then obj,objectOK=safe(duration,"userdata") end
    if not objectOK or not obj then return end
    for n=1,steps*2 do
        local i=first+n-1; local b=bars[i]
        local success=pcall(function()
            local value=n<=steps and obj:GetTotalDuration() or obj:GetRemainingDuration()
            local secret=issecretvalue(value)
            if type(secret)~="boolean" or (not secret and type(value)~="number") then error("TIME_UNKNOWN") end
            b:SetValue(value)
        end)
        if success then paint(cells[i+(i<=steps*2 and 3 or 4)],colors.no); b:Show() end
    end
end
local function targetInterrupt(kind)
    local fn=kind==1 and UnitCastingInfo or UnitChannelInfo
    if type(fn)~="function" then return end
    local a={pcall(fn,"target")}
    if not a[1] then return end
    local value=a[kind==1 and 9 or 8]
    local ok,secret=pcall(issecretvalue,value)
    if not ok or type(secret)~="boolean" or (not secret and type(value)~="boolean") then return end
    if type(C_CurveUtil)~="table" or type(C_CurveUtil.EvaluateColorFromBoolean)~="function" then return end
    pcall(function()
        local color=C_CurveUtil.EvaluateColorFromBoolean(value,CreateColor(1,40/255,40/255,1),CreateColor(40/255,1,40/255,1))
        cells[3]:SetColorTexture(color:GetRGBA())
    end)
end
function C.update(mode)
    C.clear()
    if mode~=1 then return end
    paint(cells[64],C.calibration~=nil and colors.yes or colors.no)
    if C.calibration~=nil then
        paint(cells[1],colors.yes)
        for i=1,steps*2 do
            local b=bars[i]
            if not b then break end
            local success=pcall(b.SetValue,b,C.calibration)
            if success then paint(cells[i+3],colors.no); b:Show() end
        end
        return
    end
    local player=observe("player")
    if player~=nil then paint(cells[1],player==0 and colors.no or (player==1 and colors.yes or colors.channel)) end
    local exists,known
    if type(UnitExists)=="function" then local ok,v=pcall(UnitExists,"target"); if ok then exists,known=safe(v,"boolean") end end
    if known and exists then
        local target=observe("target")
        if target~=nil then
            paint(cells[2],target==0 and colors.no or (target==1 and colors.yes or colors.channel))
        end
        if eventState then
            local ok,raw=pcall(GetTime); local now=ok and safe(raw,"number")
            if not eventTime or not now or now<eventTime or now-eventTime>30 then eventState,eventInterrupt,eventTime=nil,nil,nil end
        end
        local effective=target or eventState
        if effective==1 or effective==2 then
            targetInterrupt(effective)
            local ok,raw=pcall(GetTime); local now=ok and safe(raw,"number")
            if targetKind~=effective then targetKind,targetSince=effective,now end
            if now and targetSince and now>=targetSince and now-targetSince>=0.4 then durationBars("target",effective,steps*2+1) end
        else targetKind,targetSince=nil,nil end
        if eventState then paint(cells[125],eventState==1 and colors.yes or colors.channel) end
        if eventInterrupt~=nil then paint(cells[126],eventInterrupt and colors.yes or colors.no) end
    else targetKind,targetSince=nil,nil end
    durationBars("player",player,1)
end
