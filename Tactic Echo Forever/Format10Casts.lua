local _,lab=...
local M={}; lab.Format10Casts=M
local host,cells,bars,size=nil,{},{},0
local V=lab.Format10Codec.VISUAL
local palette={unknown=V.unknown,yes=V.matched,no=V.unmatched,channel=V.channel}
local thresholds={0.1,0.2,0.3,0.5,1,1.5,2,2.5,3,4,4.0001}
local eventState,eventInterrupt,eventTime,targetKind,targetSince=nil,nil,nil,nil,nil
local function pos(item,index)
 item:ClearAllPoints(); item:SetPoint("TOPLEFT",host,"TOPLEFT",(index%160)*size,-math.floor(index/160)*size); item:SetSize(size,size)
end
local function paint(index,name)
 local c=palette[name]; if cells[index] then cells[index]:SetColorTexture(c[1]/255,c[2]/255,c[3]/255,1) end
end
local function safe(v,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,s=pcall(issecretvalue,v); if not ok or s~=false then return nil,false end
 if v==nil then return nil,true end
 if type(v)~=kind then return nil,false end
 return v,true
end
local function observe(who)
 if type(UnitCastingInfo)~="function" or type(UnitChannelInfo)~="function" then return nil end
 local a={pcall(UnitCastingInfo,who)}; local b={pcall(UnitChannelInfo,who)}
 if not a[1] or not b[1] then return nil end
 local cast,ck=safe(a[2],"string"); local channel,hk=safe(b[2],"string")
 if ck and cast then return 1 elseif hk and channel then return 2 elseif ck and hk and not cast and not channel then return 0 end
end
function M.layout(parent,cell,live)
 if not host then
  host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false)
  for i=1600,1689 do cells[i]=host:CreateTexture(nil,"BACKGROUND") end
  for _,group in ipairs({{1603,30,false},{1633,11,true},{1645,30,false},{1675,11,true}}) do
   for n=1,group[2] do
    local index=group[1]+n-1
    local ok,b=pcall(function()
     local bar=CreateFrame("StatusBar",nil,host); bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8"); bar:SetStatusBarColor(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1)
     local t=group[3] and thresholds[n] or n*0.2
     bar:SetMinMaxValues(math.max(0,t-0.01),t+0.01); bar:Hide(); return bar
    end)
    if ok then bars[index]=b end
   end
  end
 end
 size=cell; for i,t in pairs(cells) do pos(t,i) end; for i,b in pairs(bars) do pos(b,i) end
 if live then host:Show() else host:Hide() end
end
function M.event(event,who)
 if event=="PLAYER_TARGET_CHANGED" or event=="PLAYER_LEAVING_WORLD" then
  eventState,eventInterrupt,eventTime,targetKind,targetSince=nil,nil,nil,nil,nil
  for i=1601,1602 do paint(i,"unknown") end
  for i=1645,1689 do paint(i,"unknown"); if bars[i] then bars[i]:Hide() end end
  return
 end
 local target,known=safe(who,"string"); if not known or target~="target" then return end
 if event=="UNIT_SPELLCAST_START" or event=="UNIT_SPELLCAST_CHANNEL_START" then
  eventState=event=="UNIT_SPELLCAST_START" and 1 or 2; eventInterrupt=nil
  local ok,t=pcall(GetTime); eventTime=ok and safe(t,"number") or nil
 elseif event=="UNIT_SPELLCAST_INTERRUPTIBLE" and eventState then eventInterrupt=true
 elseif event=="UNIT_SPELLCAST_NOT_INTERRUPTIBLE" and eventState then eventInterrupt=false
 elseif event:match("^UNIT_SPELLCAST_") then eventState,eventInterrupt,eventTime=nil,nil,nil end
end
local function duration(who,kind,start,count,remaining)
 if kind~=1 and kind~=2 then return end
 local fn=kind==1 and UnitCastingDuration or UnitChannelDuration; if type(fn)~="function" then return end
 local ok,raw=pcall(fn,who); if not ok then return end
 local obj,known=safe(raw,"table"); if not known then obj,known=safe(raw,"userdata") end
 if not known or not obj then return end
 for i=start,start+count-1 do if bars[i] then
  local success=pcall(function()
   local value=remaining and obj:GetRemainingDuration() or obj:GetTotalDuration()
   local secret=issecretvalue(value); if type(secret)~="boolean" or (not secret and type(value)~="number") then error("TIME_UNKNOWN") end
   bars[i]:SetValue(value)
  end)
  if success then paint(i,"no"); bars[i]:Show() end
 end end
end
function M.update()
 if not host then return end
 for i=1600,1689 do paint(i,"unknown"); if bars[i] then bars[i]:Hide() end end
 local player=observe("player")
 if player~=nil then paint(1600,player==0 and "no" or player==1 and "yes" or "channel") end
 duration("player",player,1603,30,false); duration("player",player,1633,11,true)
 if type(UnitExists)~="function" then return end
 local ok,raw=pcall(UnitExists,"target"); local exists,known=safe(raw,"boolean")
 if not ok or not known or not exists then targetKind,targetSince=nil,nil; return end
 local target=observe("target")
 if target~=nil then paint(1601,target==0 and "no" or target==1 and "yes" or "channel") end
 if eventState then local good,t=pcall(GetTime); local now=good and safe(t,"number"); if not eventTime or not now or now<eventTime or now-eventTime>30 then eventState,eventInterrupt,eventTime=nil,nil,nil end end
 local effective=target or eventState
 if effective==1 or effective==2 then
  local fn=effective==1 and UnitCastingInfo or UnitChannelInfo
  if type(fn)=="function" and type(C_CurveUtil)=="table" and type(C_CurveUtil.EvaluateColorFromBoolean)=="function" then
   local info={pcall(fn,"target")}; local value=info[effective==1 and 9 or 8]
   if info[1] then pcall(function()
    local secret=issecretvalue(value); if type(secret)~="boolean" or (not secret and type(value)~="boolean") then error("INTERRUPT_UNKNOWN") end
    local c=C_CurveUtil.EvaluateColorFromBoolean(value,CreateColor(V.unmatched[1]/255,V.unmatched[2]/255,V.unmatched[3]/255,1),CreateColor(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1)); cells[1602]:SetColorTexture(c:GetRGBA())
   end) end
  end
  local good,t=pcall(GetTime); local now=good and safe(t,"number")
  if targetKind~=effective then targetKind,targetSince=effective,now end
  if now and targetSince and now>=targetSince and now-targetSince>=0.4 then duration("target",effective,1645,30,false); duration("target",effective,1675,11,true) end
 else targetKind,targetSince=nil,nil end
 if eventState then paint(1687,eventState==1 and "yes" or "channel") end
 if eventInterrupt~=nil then paint(1688,eventInterrupt and "yes" or "no") end
end
