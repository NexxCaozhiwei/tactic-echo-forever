local _,lab=...
local M={}; lab.Format10Arcane=M
local host,bases,buttons,bars,containers,cell=nil,{},{},{},{},0
local ready,attempted=false,false
local elapsed=1
local function position(item,index)
 item:ClearAllPoints(); item:SetPoint("TOPLEFT",host,"TOPLEFT",(index%160)*cell,-math.floor(index/160)*cell); item:SetSize(cell,cell)
end
local function paint(t,value)
 local c=value==true and {72,182,85} or value==false and {188,204,76} or {121,147,119}
 t:SetColorTexture(c[1]/255,c[2]/255,c[3]/255,1)
end
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,s=pcall(issecretvalue,v); if not ok or s~=false or type(v)~=kind then return nil end
 return v
end
function M.layout(parent,size,live)
 if not host then
  host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false)
  for i=1,14 do bases[i]=host:CreateTexture(nil,"BACKGROUND"); paint(bases[i],nil) end
 end
 cell=size; for i,t in ipairs(bases) do position(t,1776+i) end
 for i,b in pairs(buttons) do position(b,1776+i) end
 for i,b in pairs(bars) do position(b,1786+i) end
 if live then host:Show() else host:Hide() end
end
local function prepare()
 if ready or attempted or type(InCombatLockdown)~="function" then return end
 local ok,combat=pcall(InCombatLockdown); if not ok or public(combat,"boolean")~=false then return end
 attempted=true
 local success=pcall(function()
  local load=C_AddOns and C_AddOns.LoadAddOn or LoadAddOn; if type(load)~="function" then error("NO_LOADER") end
  local loaded,why=load("Blizzard_AuraContainer"); if not loaded and why~="ALREADY_LOADED" then error("NO_CONTAINER") end
  for i=1,10 do
   local index=i; local threshold=(i-1)%5; local filter=i<=5 and "HELPFUL" or "HARMFUL"
   local c=CreateFrame("AuraContainer",nil,host,"CustomAuraContainerTemplate"); containers[#containers+1]=c
   c:SetAllPoints(host); c:SetUnit("player")
   c:AddAuraSlot("tef10_arcane_"..i,filter,{candidateFilters={includeSpellIDs={[400573]=true}},
    sortMethod=AuraContainerSortMethod.ExpirationOnly,sortDirection=AuraContainerSortDirection.Reverse,
    initializeFrame=function(button)
     buttons[index]=button; button:EnableMouse(false); position(button,1776+index)
     local icon=button:GetIcon(); if icon then icon:Hide() end
     local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button)
     if threshold==0 then t:SetColorTexture(72/255,182/255,85/255,1)
     else
      t:SetColorTexture(188/255,204/255,76/255,1)
      local bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button); bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
      bar:SetStatusBarColor(72/255,182/255,85/255,1); bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
      button:SetApplicationBar(bar,{minApplications=threshold,maxApplications=threshold})
     end
    end})
   c:SetEnabled(true); if type(c.UpdateAllAuras)~="function" then error("NO_REFRESH") end; c:UpdateAllAuras()
  end
  for i=1,4 do
   local b=CreateFrame("StatusBar",nil,host); position(b,1786+i); b:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
   b:SetStatusBarColor(72/255,182/255,85/255,1); b:SetMinMaxValues(i-1,i); b:Hide(); bars[i]=b
  end
 end)
 if success then ready=true; for i=1,10 do paint(bases[i],false) end
 else for _,c in ipairs(containers) do pcall(c.SetEnabled,c,false); pcall(c.Hide,c) end; for i=1,14 do paint(bases[i],nil) end end
end
function M.update(dt)
 if not host then return end; prepare()
 elapsed=elapsed+(dt or 0); if elapsed<0.2 then return end; elapsed=0
 for i=1,4 do paint(bases[10+i],nil); if bars[i] then bars[i]:Hide() end end
 if not ready or #bars~=4 then return end
 local viewer=_G.BuffIconCooldownViewer
 local getInfo=C_CooldownViewer and C_CooldownViewer.GetCooldownViewerCooldownInfo
 if not viewer or type(viewer.GetChildren)~="function" or type(getInfo)~="function" then return end
 local ok,children=pcall(function() return {viewer:GetChildren()} end); if not ok then return end
 local match
 for i=1,math.min(#children,200) do
  local child=children[i]; local got,id=pcall(function() return child.cooldownID end); id=got and public(id,"number")
  if id then
   local good,raw=pcall(getInfo,id); local info=good and public(raw,"table")
   if info then local success,spell=pcall(function() return info.spellID end); if success and public(spell,"number")==400574 then if match then return end; match=child end end
  end
 end
 if not match then return end
 for i,b in ipairs(bars) do
  local success=pcall(function()
   local value=match.auraDataCached.applications; local secret=issecretvalue(value)
   if type(secret)~="boolean" or (not secret and type(value)~="number") then error("UNKNOWN") end
   b:SetValue(value)
  end)
  if success then paint(bases[10+i],false); b:Show() end
 end
end
