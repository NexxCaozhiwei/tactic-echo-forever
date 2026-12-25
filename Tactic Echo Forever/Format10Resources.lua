local _,lab=...
local M={}; lab.Format10Resources=M
local V=lab.Format10Codec.VISUAL
local BANDS=lab.Format10Codec.RESOURCE_BANDS
local host,textures,cell=nil,{},0
local indices={1771,1772,1773,1791}
local five,ten=nil,nil
local function color(i,count)
 local c=BANDS[count][i+1]
 return c[1]/255,c[2]/255,c[3]/255
end
local function curve(count)
 local c=C_CurveUtil.CreateColorCurve(); c:SetType(Enum.LuaCurveType.Step)
 for i=0,count-1 do local r,g,b=color(i,count); c:AddPoint(i/count,CreateColor(r,g,b,1)) end
 return c
end
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or secret~=false or type(v)~=kind then return nil end
 return v
end
function M.layout(parent,size,live)
 if not host then
  host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false)
  for i=1,4 do local t=host:CreateTexture(nil,"OVERLAY"); t:SetTexture("Interface/Buttons/WHITE8X8"); textures[i]=t end
 end
 cell=size
 for i,t in ipairs(textures) do local n=indices[i]; t:ClearAllPoints(); t:SetPoint("TOPLEFT",host,"TOPLEFT",(n%160)*cell,-math.floor(n/160)*cell); t:SetSize(cell,cell) end
 if live then host:Show() else host:Hide() end
end
local elapsed=1
function M.resetTarget()
 if textures[4] then textures[4]:SetVertexColor(V.unknown[1]/255,V.unknown[2]/255,V.unknown[3]/255,1) end
 elapsed=1
end
function M.update(dt)
 elapsed=elapsed+dt; if elapsed<0.2 then return end; elapsed=0
 for _,t in ipairs(textures) do t:SetVertexColor(V.unknown[1]/255,V.unknown[2]/255,V.unknown[3]/255,1) end
 if not five then local ok,c=pcall(curve,5); if ok then five=c end end
 if not ten then local ok,c=pcall(curve,10); if ok then ten=c end end
 local power
 if type(UnitPowerType)=="function" then local ok,v=pcall(UnitPowerType,"player"); if ok then power=public(v,"number") end end
 for i,t in ipairs(textures) do
  local fn=(i==1 or i==4) and UnitHealthPercent or UnitPowerPercent
  local c=i==4 and ten or five
  local target=i==4 and "target" or "player"
  local exists=true
  if i==4 then local ok,v=pcall(UnitExists,"target"); exists=ok and public(v,"boolean")==true end
  if exists and c and type(fn)=="function" and (i~=2 or power~=nil) then
   local ok,raw
   if i==1 or i==4 then ok,raw=pcall(fn,target,false,c) else ok,raw=pcall(fn,target,i==2 and power or 0,false,c) end
   local result=ok and public(raw,"table")
   if result then pcall(function() t:SetVertexColor(result:GetRGBA()) end) end
  end
 end
end
