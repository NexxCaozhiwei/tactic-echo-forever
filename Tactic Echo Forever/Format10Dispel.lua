local _,lab=...
local codec=lab.Format10Codec
local V=codec.VISUAL
-- 自身／目标可驱散二态原生视觉格：候选类型与染色下推给客户端 AuraContainer，
-- Lua 不读取 Secret 光环值；输出来源固定为 NATIVE_VISUAL／OBSERVATION_ONLY。
-- 自身格独立于目标：SetUnit("player") 不要求目标存在，目标格才需要目标代次。
local M={}; lab.Format10Dispel=M
-- 经典旧世（Interface 16001）友方可驱散技能与类型，已学状态由公开法术书校验。
local SPELLS={
 [4987]={"Magic","Poison","Disease"}, -- 圣骑：清洁术
 [213644]={"Poison","Disease"},       -- 圣骑：净化毒素
 [527]={"Magic"}, [988]={"Magic"},    -- 牧师：驱散魔法
 [1152]={"Poison","Disease"},         -- 牧师：纯净术
 [552]={"Disease"}, [528]={"Disease"},-- 牧师：消融疾病／祛病术
 [475]={"Curse"}, [2782]={"Curse"},   -- 解除次级诅咒／解除诅咒
 [412113]={"Curse","Magic"},          -- 法师：解除大诅咒
 [2893]={"Poison"}, [8946]={"Poison"},-- 德鲁伊：消融毒药／解毒术
 [2870]={"Disease"}, [526]={"Poison"},-- 萨满：祛病术／解毒术
}
local TYPE_MASK={Magic=1,Curse=4,Poison=8,Disease=16}
local SLOTS={
 {index=1,unit="player",base=1792,visual=1807,mark=217},
 {index=2,unit="target",base=2240,visual=2255,mark=218},
}
local REASONS={[0]="OK",[1]="UNCONFIGURED",[2]="CLASS_UNKNOWN",[3]="NO_DISPELL_SPELL",
 [4]="NO_CONTAINER",[5]="IN_COMBAT",[6]="CONFIG_FAILED",[7]="TARGET_INVALID"}
local host,cell=nil,0
local bases,buttons,containers={},{},{}
local slotReady,slotAttempted,slotReason,printedReason={false,false},{false,false},{1,1},{0,0}
local typeMask=0
local planRevision=nil
local function public(value,kind)
 return codec.public(value,kind)
end
local function outsideCombat()
 if type(InCombatLockdown)~="function" or type(issecretvalue)~="function" then return false end
 local ok,value=pcall(InCombatLockdown); if not ok then return false end
 local checked,secret=pcall(issecretvalue,value)
 return checked and secret==false and value==false
end
local function position(item,index)
 local visual=SLOTS[index].visual
 item:ClearAllPoints(); item:SetPoint("TOPLEFT",host,"TOPLEFT",(visual%160)*cell,-math.floor(visual/160)*cell)
 item:SetSize(cell,cell)
end
local function paintBase(index)
 local base=bases[index]; if not base then return end
 local c=slotReady[index] and V.unmatched or V.unknown
 base:SetColorTexture(c[1]/255,c[2]/255,c[3]/255,1)
end
local function paintOverlay(texture)
 texture:SetColorTexture(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1)
end
local function hideSlot(index)
 local container=containers[index]
 if container then
  pcall(container.SetAuraSlotEnabled,container,"tef10_dispel_"..index,false)
  pcall(container.SetEnabled,container,false); pcall(container.Hide,container)
 end
 if buttons[index] then pcall(buttons[index].Hide,buttons[index]) end
 if bases[index] then pcall(bases[index].Hide,bases[index]) end
end
local function spellKnown(id)
 local api=C_SpellBook
 if type(api)=="table" and type(api.IsSpellKnown)=="function" then
  local ok,raw=pcall(api.IsSpellKnown,id,"player")
  if ok and public(raw,"boolean")==true then return true end
 end
 if type(IsSpellKnown)=="function" then
  local ok,raw=pcall(IsSpellKnown,id)
  if ok and public(raw,"boolean")==true then return true end
 end
 return false
end
local function dispelTypes()
 local ok,_,english=pcall(UnitClass,"player")
 local class=ok and public(english,"string") or nil
 if not class or not lab.Config or not lab.Config.classes[class] then return nil,2 end
 local include,mask={},0
 for id,types in pairs(SPELLS) do
  if spellKnown(id) then
   for _,name in ipairs(types) do include[name]=true end
  end
 end
 for name in pairs(include) do mask=mask+(TYPE_MASK[name] or 0) end
 if mask==0 then return nil,3 end
 return include,0
end
local function configure(slot,include)
 local load=C_AddOns and C_AddOns.LoadAddOn or LoadAddOn
 if type(load)~="function" then error("NO_LOADER") end
 local loaded,loadWhy=load("Blizzard_AuraContainer")
 if not loaded and loadWhy~="ALREADY_LOADED" then error("NO_CONTAINER") end
 if slot.unit=="target" then
  local targetExists=public(UnitExists("target"),"boolean")
  if targetExists~=true then error("TARGET_INVALID") end
 end
 local i=slot.index
 local container=CreateFrame("AuraContainer",nil,host,"CustomAuraContainerTemplate")
 containers[i]=container
 container:SetAllPoints(host); container:SetUnit(slot.unit)
 local key="tef10_dispel_"..i
 container:AddAuraSlot(key,"HARMFUL",{
  candidateFilters={includeDispelTypes=include},
  sortMethod=AuraContainerSortMethod.ExpirationOnly,
  sortDirection=AuraContainerSortDirection.Reverse,
  initializeFrame=function(button)
   buttons[i]=button; button:EnableMouse(false); position(button,i)
   local icon=button:GetIcon(); if icon then icon:Hide() end
   local texture=button:CreateTexture(nil,"OVERLAY"); texture:SetAllPoints(button)
   paintOverlay(texture)
  end,
 })
 if not buttons[i] then error("NO_BUTTON") end
 if type(container.SetAuraSlotEnabled)~="function" or type(container.UpdateAllAuras)~="function" then error("NO_SLOT") end
 if not pcall(container.SetAuraSlotEnabled,container,key,true) then error("SLOT_FAILED") end
 container:SetEnabled(true); container:Show(); container:UpdateAllAuras()
end
local function prepare()
 if not host then return end
 if not outsideCombat() then
  for i=1,#SLOTS do if not slotReady[i] then slotReason[i]=5 end end
  return
 end
 local include,why=dispelTypes()
 if not include then
  for i=1,#SLOTS do if not slotReady[i] then slotReason[i]=why end end
  return
 end
 typeMask=0
 for name in pairs(include) do typeMask=typeMask+(TYPE_MASK[name] or 0) end
 for i,slot in ipairs(SLOTS) do
  if not slotReady[i] and not slotAttempted[i] then
   -- 无目标是正常状态：不建容器、不打印，出现目标后下一帧自动补配。
   if slot.unit=="target" and public(UnitExists("target"),"boolean")~=true then
    slotReason[i]=7; printedReason[i]=0
   else
    slotAttempted[i]=true
    local ok,err=pcall(configure,slot,include)
    if ok then
     slotReady[i]=true; slotReason[i]=0; printedReason[i]=0; paintBase(i); bases[i]:Show()
    else
     slotReady[i]=false
     local text=tostring(err)
     slotReason[i]=text:find("NO_LOADER",1,true) and 4
      or text:find("NO_CONTAINER",1,true) and 4
      or text:find("TARGET_INVALID",1,true) and 7 or 6
     if slotReason[i]==7 then slotAttempted[i]=false end
     hideSlot(i)
     if slotReason[i]~=7 and printedReason[i]~=slotReason[i] then
      printedReason[i]=slotReason[i]
      print("Tactic Echo Forever："..slot.unit.." 可驱散原生观察配置失败，状态保持未知；脱战条件满足后可重试。")
     end
    end
   end
  end
 end
 if slotReady[1] or slotReady[2] then host:Show() else host:Hide() end
end
local function synchronize()
 if not lab.ActiveObservationPlan then return end
 local revision=lab.ActiveObservationPlan.revision
 if planRevision==revision then return end
 planRevision=revision
 for i=1,#SLOTS do slotReady[i]=false; slotAttempted[i]=false; slotReason[i]=1; printedReason[i]=0; hideSlot(i) end
 typeMask=0
 if host then host:Hide() end
end
function M.layout(parent,size,live)
 if not host then
  host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false)
  for i=1,#SLOTS do bases[i]=host:CreateTexture(nil,"BACKGROUND"); paintBase(i) end
 end
 cell=size
 for i=1,#SLOTS do position(bases[i],i); if buttons[i] then position(buttons[i],i) end end
 if live and (slotReady[1] or slotReady[2]) then host:Show() else host:Hide() end
end
function M.retry()
 for i=1,#SLOTS do slotReady[i]=false; slotAttempted[i]=false; slotReason[i]=1; printedReason[i]=0; hideSlot(i) end
 typeMask=0
 if host then host:Hide() end
end
function M.snapshot()
 return {ready=slotReady[1],reason=REASONS[slotReason[1]] or "UNKNOWN",
         targetReady=slotReady[2],targetReason=REASONS[slotReason[2]] or "UNKNOWN",
         typeMask=typeMask,slots=#SLOTS,source="NATIVE_VISUAL",quality="OBSERVATION_ONLY"}
end
function M.write(payload)
 synchronize()
 if not slotReady[1] or not slotReady[2] then prepare() end
 local targetGeneration=0
 if payload[1991]==236 then
  targetGeneration=(payload[1992] or 0)*16777216+(payload[1993] or 0)*65536+(payload[1994] or 0)*256+(payload[1995] or 0)
 end
 for i,slot in ipairs(SLOTS) do
  local base=slot.base
  for j=1,15 do payload[base+j]=0 end
  payload[base+1]=slot.mark
  payload[base+2]=slotReady[i] and 1 or 0
  payload[base+3]=slotReady[i] and 1 or 0
  payload[base+4]=1+(slot.unit=="target" and 1 or 0)+4
  payload[base+5]=slotReason[i]
  payload[base+6]=math.floor(typeMask/65536)%256
  payload[base+7]=math.floor(typeMask/256)%256
  payload[base+8]=typeMask%256
  local gen=slot.unit=="target" and targetGeneration or 0
  payload[base+9]=math.floor(gen/16777216)%256
  payload[base+10]=math.floor(gen/65536)%256
  payload[base+11]=math.floor(gen/256)%256
  payload[base+12]=gen%256
 end
end
