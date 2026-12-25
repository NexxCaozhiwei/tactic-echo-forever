local _,lab=...
local V=lab.Format10Codec.VISUAL
-- 原生光环容器只负责游戏端染色和观察帧；桌面策略须另行验证身份、来源、质量、新鲜度并显式授权。
local defaults={
 {10157,"HELPFUL"},{10220,"HELPFUL"},{22783,"HELPFUL"},
 {460939,"HELPFUL"},{10937,"HELPFUL"},{14818,"HELPFUL"},
 {400670,"HELPFUL"},{400589,"HELPFUL"},{12536,"HELPFUL"},
 {400573,"HARMFUL"},{400625,"HELPFUL",3},
}
local M={}; lab.Format10Aura=M
local host,containers,buttons,bases,bars,overlays=nil,{},{},{},{},{},{}
local slots,ready,attempted=defaults,false,false
local unit=0
local planRevision=nil
local failureReason=nil
local function copyRow(row)
 if not row then return nil end
 return {row[1],row[2],row[3],enabled=row.enabled,unit=row.unit,mode=row.mode}
end
local function supported(row)
 return row and row.enabled~=false and (row.unit==nil or row.unit=="player")
  and (row.mode==nil or row.mode=="presence" or row.mode=="threshold")
end
local function thresholdMode(row)
 return row and (row.mode=="threshold" or row[3]~=nil)
end
local function synchronize()
 if not lab.ActiveObservationPlan then return true end
 local ok,plan=pcall(lab.ActiveObservationPlan.current,TEF10DB)
 if not ok or not plan then
  ready=false; attempted=false
  if host then host:Hide() end
  return false
 end
 local revision=lab.ActiveObservationPlan.revision
 if planRevision~=revision then
  local rows={}
  for _,entry in ipairs(plan.entries) do if entry.kind=="aura" then
   if entry.index>16 then
    ready=false; attempted=true; failureReason="光环槽索引超出 16 槽范围"
    if host then host:Hide() end
    return false
   end
   local r=entry.row
   rows[entry.index]={r.spellID,r.filter,r.threshold,enabled=entry.enabled,unit=r.unit,mode=r.mode}
  end end
  slots=rows; planRevision=revision; ready=false; attempted=false; failureReason=nil
  -- 只隐藏宿主。容器 API 可能受战斗保护，实际重配统一延迟到脱战。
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
local function ensureBase(index)
 local base=bases[index]
 if not base then
  base=host:CreateTexture(nil,"BACKGROUND"); bases[index]=base
  base:SetColorTexture(V.unmatched[1]/255,V.unmatched[2]/255,V.unmatched[3]/255,1)
 end
 position(base,index); base:Show()
end
local function hideSlot(index)
 local container=containers[index]
 if container then
  pcall(container.SetAuraSlotEnabled,container,"tef10_aura_"..index,false)
  pcall(container.SetEnabled,container,false); pcall(container.Hide,container)
 end
 if buttons[index] then pcall(buttons[index].Hide,buttons[index]) end
 if bases[index] then pcall(bases[index].Hide,bases[index]) end
end
local function paintOverlay(index,row)
 local texture=overlays[index]
 if not texture then return end
 if thresholdMode(row) then
  -- 阈值未达到时使用未匹配底色，原生应用数条负责显示达到阈值的部分。
  texture:SetColorTexture(V.unmatched[1]/255,V.unmatched[2]/255,V.unmatched[3]/255,1)
 else
  texture:SetColorTexture(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1)
 end
end
local function configureApplicationBar(index,button,row)
 local threshold=thresholdMode(row)
 local bar=bars[index]
 if not bar and not threshold then return end
 if not bar then
  bar=CreateFrame("StatusBar",nil,button); bar:SetAllPoints(button)
  bar:SetStatusBarTexture("Interface/Buttons/WHITE8X8")
  bar:SetStatusBarColor(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1)
  bar:SetFillStyle(Enum.StatusBarFillStyle.StandardNoRangeFill)
  bars[index]=bar
 end
 if type(button.SetApplicationBar)~="function" then
  pcall(bar.Hide,bar)
  if threshold then error("阈值光环应用数显示不可用") end
  return
 end
 -- 已创建过阈值条的槽位改为普通存在性时，将其阈值归一为 1。
 local applications=threshold and (row[3] or 1) or 1
 button:SetApplicationBar(bar,{minApplications=applications,maxApplications=applications})
end
local function initializeButton(index,button)
 buttons[index]=button
 button:EnableMouse(false); position(button,index)
 local icon=button:GetIcon(); if icon then icon:Hide() end
 local texture=button:CreateTexture(nil,"OVERLAY"); texture:SetAllPoints(button)
 overlays[index]=texture; paintOverlay(index,slots[index])
 configureApplicationBar(index,button,slots[index])
end
local function addContainer(index,row)
 local container=CreateFrame("AuraContainer",nil,host,"CustomAuraContainerTemplate")
 containers[index]=container
 container:SetAllPoints(host); container:SetUnit("player")
 container:AddAuraSlot("tef10_aura_"..index,row[2],{
  candidateFilters={includeSpellIDs={[row[1]]=true}},
  sortMethod=AuraContainerSortMethod.ExpirationOnly,
  sortDirection=AuraContainerSortDirection.Reverse,
  initializeFrame=function(button) initializeButton(index,button) end,
 })
 if not buttons[index] then error("原生光环槽未创建显示控件") end
end
local function configureSlot(index,row)
 local container=containers[index]
 if not container then
  addContainer(index,row)
  container=containers[index]
 else
  local key="tef10_aura_"..index
  if type(container.SetAuraSlotCandidateFilters)~="function"
   or type(container.SetAuraSlotFilterString)~="function"
   or type(container.SetAuraSlotEnabled)~="function" then error("原生光环槽不支持安全重配") end
  local filterOK=pcall(container.SetAuraSlotFilterString,container,key,row[2])
  local candidateOK=pcall(container.SetAuraSlotCandidateFilters,container,key,{includeSpellIDs={[row[1]]=true}})
  if not filterOK or not candidateOK then error("原生光环槽身份更新失败") end
 end
 local button=buttons[index]
 if not button then error("原生光环槽显示控件缺失") end
 paintOverlay(index,row)
 configureApplicationBar(index,button,row)
 local ok=pcall(container.SetAuraSlotEnabled,container,"tef10_aura_"..index,true)
 if not ok then error("原生光环槽启用失败") end
 container:SetEnabled(true); container:Show()
 if type(container.UpdateAllAuras)~="function" then error("光环刷新不可用") end
 container:UpdateAllAuras()
 ensureBase(index)
end
function M.layout(parent,cell,live)
 if not host then host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false) end
 unit=cell
 for i,base in pairs(bases) do position(base,i) end
 for i,button in pairs(buttons) do position(button,i) end
 if live and ready then host:Show() else host:Hide() end
end
function M.prepare()
 if not synchronize() then return end
 if ready or attempted or not host or not outsideCombat() then return end
 attempted=true
 local ok,why=pcall(function()
  local load=C_AddOns and C_AddOns.LoadAddOn or LoadAddOn
  if type(load)~="function" then error("无原生光环容器加载器") end
  local loaded,reason=load("Blizzard_AuraContainer")
  if not loaded and reason~="ALREADY_LOADED" then error("原生光环容器不可用") end
  for i=1,16 do
   local row=slots[i]
   if supported(row) then configureSlot(i,row) else hideSlot(i) end
  end
 end)
 if not ok then
  ready=false; failureReason=tostring(why)
  for i=1,16 do hideSlot(i) end
  if host then host:Hide() end
  print("TEF Format 10：原生光环配置失败，状态保持未知；脱战后可重试。")
 else
  ready=true; failureReason=nil; if host then host:Show() end
 end
end
function M.retry()
 attempted=false; ready=false
 if host then host:Hide() end
end
function M.snapshot()
 local created,active=0,0
 for i=1,16 do
  if containers[i] then created=created+1 end
  if supported(slots[i]) then active=active+1 end
 end
 return {created=created,active=active,capacity=16,ready=ready,reason=failureReason,revision=planRevision}
end
function M.write(payload)
 M.prepare()
 for i=0,15 do for j=1,15 do payload[960+16*i+j]=0 end end
 for i=1,16 do
  local row=slots[i]
  if row then
   local base=960+16*(i-1)
   payload[base+1]=1; payload[base+2]=row.enabled==false and 0 or 1; payload[base+3]=0
   payload[base+4]=(row[2]=="HARMFUL" and 2 or 0)+(row[3] and 4 or 0)
   local isSupported=(row.unit==nil or row.unit=="player") and (row.mode==nil or row.mode=="presence" or row.mode=="threshold")
   payload[base+5]=row.enabled==false and 1 or not isSupported and 2 or ready and 9 or 4
   payload[base+6]=math.floor(row[1]/65536)%256; payload[base+7]=math.floor(row[1]/256)%256; payload[base+8]=row[1]%256
   payload[base+12]=row[3] or 0
  end
 end
 payload[28+1]=ready and 1 or 0 -- 零基 28：原生观察区可用性
end
