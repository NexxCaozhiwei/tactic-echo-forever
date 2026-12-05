local _,lab=...
-- 固定观察项复用已验证的原生容器；受限值只由客户端控件绘制。
local slots={
 {10157,"HELPFUL"},{10220,"HELPFUL"},{22783,"HELPFUL"},
 {460939,"HELPFUL"},{10937,"HELPFUL"},{14818,"HELPFUL"},
 {400670,"HELPFUL"},{400589,"HELPFUL"},{12536,"HELPFUL"},
 {400573,"HARMFUL"},{400625,"HELPFUL",3},
}
local M={}; lab.Format10Aura=M
local host,containers,buttons,bases,ready,attempted=nil,{},{},{},false,false
local unit=0
local planRevision=nil
local created=0
local function synchronize()
 if not lab.ActiveObservationPlan then return true end
 local ok,plan=pcall(lab.ActiveObservationPlan.current,TEF10DB)
 if not ok or not plan then
  ready=false; if host then host:Hide() end; return false
 end
 local revision=lab.ActiveObservationPlan.revision
 if planRevision~=revision then
  local rows={}
  for _,entry in ipairs(plan.entries) do if entry.kind=="aura" then
   if entry.index>16 then ready=false; if host then host:Hide() end; return false end
   local r=entry.row
   rows[entry.index]={r.spellID,r.filter,r.threshold,enabled=entry.enabled,unit=r.unit,mode=r.mode}
  end end
  slots=rows; planRevision=revision; ready=false; attempted=false
  if host then host:Hide() end
 end
 return true
end
local function position(item,index)
 local offset=960+16*(index-1)+15
 item:ClearAllPoints(); item:SetPoint("TOPLEFT",host,"TOPLEFT",(offset%160)*unit,-math.floor(offset/160)*unit); item:SetSize(unit,unit)
end
local function outsideCombat()
 if type(InCombatLockdown)~="function" or type(issecretvalue)~="function" then return false end
 local ok,value=pcall(InCombatLockdown); if not ok then return false end
 local checked,secret=pcall(issecretvalue,value)
 return checked and secret==false and value==false
end
function M.layout(parent,cell,live)
 if not host then host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false) end
 unit=cell
 for i,base in pairs(bases) do position(base,i) end
 for i,items in pairs(buttons) do for _,button in ipairs(items) do position(button,i) end end
 if live then host:Show() else host:Hide() end
end
function M.prepare()
 if not synchronize() then return end
 if ready or attempted or not host or not outsideCombat() then return end
 attempted=true
 for _,c in ipairs(containers) do pcall(c.SetEnabled,c,false); pcall(c.Hide,c) end
 for _,t in pairs(bases) do pcall(t.Hide,t) end
 containers,buttons,bases={},{},{}
 local ok=pcall(function()
  local load=C_AddOns and C_AddOns.LoadAddOn or LoadAddOn
  if type(load)~="function" then error("无原生光环容器加载器") end
  local loaded,reason=load("Blizzard_AuraContainer")
  if not loaded and reason~="ALREADY_LOADED" then error("原生光环容器不可用") end
  for i,row in ipairs(slots) do
   local index=i
   if row.enabled~=false and (row.unit==nil or row.unit=="player") and (row.mode==nil or row.mode=="presence" or row.mode=="threshold") then
   if created>=128 then error("原生容器数量达到上限") end
   created=created+1
   local container=CreateFrame("AuraContainer",nil,host,"CustomAuraContainerTemplate")
   containers[#containers+1]=container; container:SetAllPoints(host); container:SetUnit("player")
   container:AddAuraSlot("tef10_aura_"..i,row[2],{
    candidateFilters={includeSpellIDs={[row[1]]=true}},
    sortMethod=AuraContainerSortMethod.ExpirationOnly,sortDirection=AuraContainerSortDirection.Reverse,
    initializeFrame=function(button)
     buttons[index]=buttons[index] or {}; buttons[index][#buttons[index]+1]=button
     button:EnableMouse(false); position(button,index)
     local icon=button:GetIcon(); if icon then icon:Hide() end
     local t=button:CreateTexture(nil,"OVERLAY"); t:SetAllPoints(button)
     if row[3] then
      t:SetColorTexture(188/255,204/255,76/255,1)
      local bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button)
      bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8"); bar:SetStatusBarColor(72/255,182/255,85/255,1)
      bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
      button:SetApplicationBar(bar,{minApplications=row[3],maxApplications=row[3]})
     else t:SetColorTexture(72/255,182/255,85/255,1) end
    end})
   container:SetEnabled(true)
   if type(container.UpdateAllAuras)~="function" then error("光环刷新不可用") end
   container:UpdateAllAuras()
   end
  end
 end)
 if not ok then
  for _,c in ipairs(containers) do pcall(c.SetEnabled,c,false); pcall(c.Hide,c) end
  print("TEF Format 10：原生光环初始化失败，观察值保持未知，请脱战重载。")
 else
  for i,row in ipairs(slots) do
   if row.enabled~=false and (row.unit==nil or row.unit=="player") and (row.mode==nil or row.mode=="presence" or row.mode=="threshold") then
    local t=host:CreateTexture(nil,"BACKGROUND"); bases[i]=t; position(t,i)
    t:SetColorTexture(188/255,204/255,76/255,1)
   end
  end
  ready=true; host:Show()
 end
end
function M.write(payload)
 M.prepare()
 for i=0,15 do for j=1,15 do payload[960+16*i+j]=0 end end
 for i,row in ipairs(slots) do
  local base=960+16*(i-1)
  payload[base+1]=1; payload[base+2]=row.enabled==false and 0 or 1; payload[base+3]=0
  payload[base+4]=(row[2]=="HARMFUL" and 2 or 0)+(row[3] and 4 or 0)
  local supported=(row.unit==nil or row.unit=="player") and (row.mode==nil or row.mode=="presence" or row.mode=="threshold")
  payload[base+5]=row.enabled==false and 1 or not supported and 2 or ready and 9 or 4
  payload[base+6]=math.floor(row[1]/65536)%256; payload[base+7]=math.floor(row[1]/256)%256; payload[base+8]=row[1]%256
  payload[base+12]=row[3] or 0
 end
 payload[28+1]=ready and 1 or 0 -- 零基 28：原生观察区可用性
end
