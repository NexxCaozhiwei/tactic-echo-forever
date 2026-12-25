local _,lab=...
local V=lab.Format10Codec.VISUAL
local M={}; lab.Format10Arcane=M; _G.TEF10_ARCANE=M -- 游戏内排障句柄：/run print(TEF10_ARCANE.last_error)
M.last_error=nil
local ERRORS={OK=0,NO_HOST=1,PREPARE_NO_LOADER=2,PREPARE_NO_CONTAINER=3,PREPARE_NO_REFRESH=4,
 PREPARE_OTHER=5,NO_VIEWER=6,NO_CHILDREN=7,NO_400573=8,UNKNOWN_APPLICATIONS=9,WAIT_RETRY=10,
 SETVALUE_FAILED=11,NO_AURA_CACHE=12,FORBIDDEN_AURA_CACHE=13,CACHE_NOT_ACCESSIBLE=14,OTHER=15,
 PUB_NIL=16,PUB_ERR=17,PUB_APPLICATIONS_UNKNOWN=18,PUB_SETVALUE_FAILED=19}
M.error_code=ERRORS.NO_HOST
local host,bases,buttons,bars,containers,cell=nil,{},{},{},{},0
local ready=false; local clock=0; local next_attempt=0; local failures=0
local elapsed=1
local function position(item,index)
 item:ClearAllPoints(); item:SetPoint("TOPLEFT",host,"TOPLEFT",(index%160)*cell,-math.floor(index/160)*cell); item:SetSize(cell,cell)
end
local function paint(t,value)
 local c=value==true and V.matched or value==false and V.unmatched or V.unknown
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
local function clear_containers()
 for _,c in ipairs(containers) do
  for i=1,10 do pcall(c.SetAuraSlotEnabled,c,"tef10_arcane_"..i,false) end
  pcall(c.SetEnabled,c,false); pcall(c.Hide,c)
 end
 containers={}; buttons={}; bars={}
end
local function prepare()
 if ready or type(InCombatLockdown)~="function" then return end
 if clock<next_attempt then M.error_code=ERRORS.WAIT_RETRY; return end
 local ok,combat=pcall(InCombatLockdown)
 if not ok or public(combat,"boolean")~=false then M.error_code=ERRORS.WAIT_RETRY; return end
 next_attempt=clock+1 -- 退避：失败后不在同一帧反复 LoadAddOn／CreateFrame
 local success,err=pcall(function()
  local load=C_AddOns and C_AddOns.LoadAddOn or LoadAddOn; if type(load)~="function" then error("NO_LOADER") end
  local loaded,why=load("Blizzard_AuraContainer"); if not loaded and why~="ALREADY_LOADED" then error("NO_CONTAINER") end
  for i=1,10 do
   local index=i; local threshold=(i-1)%5; local key="tef10_arcane_"..i
   local filter=i<=5 and "HELPFUL" or "HARMFUL"
   local c=CreateFrame("AuraContainer",nil,host,"CustomAuraContainerTemplate"); containers[#containers+1]=c
   c:SetAllPoints(host); c:SetUnit("player")
   -- 400573 已由游戏内 /run 证实是玩家身上的 HARMFUL 奥术冲击光环（applications=4）。
   -- 历史 59874 帧中 HARMFUL 与 HELPFUL 过滤 400573 均未点亮；本轮在十格上同时
   -- 配置 HELPFUL 400573（1777-1781）与 HARMFUL 400573（1782-1786）作同轮对照，
   -- 用实机结果判定 12.x 原生容器是否只允许 HELPFUL 按 spellID 过滤。
   c:AddAuraSlot(key,filter,{candidateFilters={includeSpellIDs={[400573]=true}},
    sortMethod=AuraContainerSortMethod.ExpirationOnly,sortDirection=AuraContainerSortDirection.Reverse,
    initializeFrame=function(button)
     buttons[index]=button; button:EnableMouse(false); position(button,1776+index)
     local icon=button:GetIcon(); if icon then icon:Hide() end
     local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button)
     if threshold==0 then t:SetColorTexture(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1)
     else
      t:SetColorTexture(V.unmatched[1]/255,V.unmatched[2]/255,V.unmatched[3]/255,1)
      local bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button); bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
      bar:SetStatusBarColor(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1); bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
      button:SetApplicationBar(bar,{minApplications=threshold,maxApplications=threshold})
     end
    end})
   if type(c.SetAuraSlotEnabled)~="function" then error("NO_SLOT_ENABLE") end
   local ok_slot=pcall(c.SetAuraSlotEnabled,c,key,true)
   if not ok_slot then error("SLOT_ENABLE_FAILED") end
   if not buttons[index] then error("NO_BUTTON") end
   c:SetEnabled(true); c:Show()
   if type(c.UpdateAllAuras)~="function" then error("NO_REFRESH") end; c:UpdateAllAuras()
  end
  for i=1,4 do
   local b=CreateFrame("StatusBar",nil,host); position(b,1786+i); b:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
   b:SetStatusBarColor(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1); b:SetMinMaxValues(i-1,i); b:Hide(); bars[i]=b
  end
 end)
 if success then
  ready=true; failures=0; M.last_error=nil; M.error_code=ERRORS.OK
  for i=1,10 do paint(bases[i],false) end
 else
  clear_containers()
  failures=failures+1
  local reason=tostring(err)
  M.last_error='PREPARE:'..reason
  M.error_code=reason:find('NO_LOADER',1,true) and ERRORS.PREPARE_NO_LOADER
   or reason:find('NO_CONTAINER',1,true) and ERRORS.PREPARE_NO_CONTAINER
   or reason:find('NO_REFRESH',1,true) and ERRORS.PREPARE_NO_REFRESH or ERRORS.PREPARE_OTHER
  next_attempt=clock+math.min(1+failures,5)
  for i=1,14 do paint(bases[i],nil) end
 end
end
function M.update(dt)
 if not host then M.error_code=ERRORS.NO_HOST; return end
 clock=clock+(dt or 0); prepare()
 elapsed=elapsed+(dt or 0); if elapsed<0.2 then return end; elapsed=0
 for i=1,4 do paint(bases[10+i],nil); if bars[i] then bars[i]:Hide() end end
 if not ready or #bars~=4 then return end
 local value,reason,via
 local detail
 local pub_reason,pub_detail,pub_attempted
 -- 公开层数可能是 Secret：只校验类型并把原值原样交给 SetValue，不做比较或数值转换。
 local function applications(value)
  if type(issecretvalue)~="function" then return nil end
  local ok,secret=pcall(issecretvalue,value)
  if not ok or type(secret)~="boolean" then return nil end
  if secret or type(value)=="number" then return value end
  return nil
 end
 -- 1) 优先直接查询玩家光环：CDM 条目身份变化时，不再依赖 auraDataCached 缓存。
 local auraGet=C_UnitAuras and C_UnitAuras.GetPlayerAuraBySpellID
 if type(auraGet)=="function" then
  pub_attempted=true
  for _,spellID in ipairs({400573,400574}) do
   local ok,present,raw,err=pcall(function()
    local aura=auraGet(spellID)
    if aura==nil then return false,nil,nil end
    local got,apps=pcall(function() return aura.applications end)
    if not got then return true,nil,apps end
    return true,apps,nil
   end)
   if ok and present then
    local apps=raw~=nil and applications(raw) or nil
    if apps~=nil then value=apps; via='PUB'; break end
    pub_reason=pub_reason or 'PUB_APPLICATIONS_UNKNOWN'
    pub_detail=pub_detail or ('PUB:'..tostring(err or 'UNKNOWN_APPLICATIONS'))
   elseif not ok then
    pub_reason=pub_reason or 'PUB_ERR'
    pub_detail=pub_detail or ('PUB_ERR:'..tostring(present))
   else
    pub_reason=pub_reason or 'PUB_NIL'
    pub_detail=pub_detail or ('PUB_NIL:'..tostring(spellID))
   end
  end
 end
 -- 2) 公开光环 API 无可用值时回退 CDM 缓存路径。
 if value==nil then
  local viewer=_G.BuffIconCooldownViewer
  local getInfo=C_CooldownViewer and C_CooldownViewer.GetCooldownViewerCooldownInfo
  if not viewer or type(viewer.GetChildren)~="function" or type(getInfo)~="function" then
   reason='NO_VIEWER'
  else
   local ok,children=pcall(function() return {viewer:GetChildren()} end)
   if not ok then reason='NO_CHILDREN'
   else
    -- 2026-12-24 实机确认当前客户端 CDM 目录 spellID 为 400573（cdmID 199342），
    -- 历史客户端为 400574；两者均接受，匹配后只取 applications 可读的子项。
    for i=1,math.min(#children,200) do
     local child=children[i]; local got,id=pcall(function() return child.cooldownID end); id=got and public(id,"number")
     if id then
      local good,raw=pcall(getInfo,id); local info=good and public(raw,"table")
      if info then
       local success,spell=pcall(function() return info.spellID end)
       local sid=success and public(spell,"number") or nil
       if sid==400573 or sid==400574 then
        local got_cache,cache=pcall(function() return child.auraDataCached end)
        if not got_cache then
         if not reason then reason='CACHE_NOT_ACCESSIBLE'; detail='AURA_CACHE:'..tostring(cache) end
        elseif cache==nil then
         if not reason then reason='NO_AURA_CACHE' end
        else
         local got_value,raw_value=pcall(function() return cache.applications end)
         if not got_value then
          if not reason then reason='CACHE_NOT_ACCESSIBLE'; detail='APPLICATIONS:'..tostring(raw_value) end
         else
          local apps=applications(raw_value)
          if apps~=nil then value=apps; reason=nil; detail=nil; break end
          if not reason then reason='UNKNOWN_APPLICATIONS' end
         end
        end
       end
      end
     end
    end
   end
  end
 end
 if value==nil and pub_attempted then
  detail=(pub_detail or pub_reason)..(reason and ('|CDM:'..reason) or '')
  reason=pub_reason or reason
 end
 if value==nil then
  local key=reason or 'NO_400573'
  M.last_error=key
  M.last_detail=detail
  M.error_code=ERRORS[key] or ERRORS.OTHER
  return
 end
 M.error_code=ERRORS.OK; M.last_error=nil; M.last_detail=nil
 for i,b in ipairs(bars) do
  local success,err=pcall(function() b:SetValue(value) end)
  if success then paint(bases[10+i],false); b:Show()
  else
   M.last_error=(via=='PUB' and 'PUB_SETVALUE_FAILED:' or 'SETVALUE_FAILED:')..tostring(err)
   M.error_code=via=='PUB' and ERRORS.PUB_SETVALUE_FAILED or ERRORS.SETVALUE_FAILED
  end
 end
end
-- 零基 2231（Lua 一基 2232）：奥冲四格通道失败原因；零基 2232（Lua 一基 2233）：原生按钮数。
function M.write(payload)
 payload[2232]=M.error_code or 0
 payload[2233]=#buttons
end
