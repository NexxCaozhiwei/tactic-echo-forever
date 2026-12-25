local _,lab=...
local V=lab.Format10Codec.VISUAL
local M={}; lab.Format10Actions=M
local host,textures,cell=nil,{},0
local lastRevision,group=nil,0
local states,ages={},{}
for i=1,96 do states[i]={usable=0,power=0,range=0,cooldown=0}; ages[i]=math.huge end

local function paint(t,kind)
 local c=kind==true and V.matched or kind==false and V.unmatched or V.unknown
 t:SetVertexColor(c[1]/255,c[2]/255,c[3]/255,1)
end
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,s=pcall(issecretvalue,v); if not ok or s~=false or type(v)~=kind then return nil end
 return v
end
local function code(value)
 local valuePublic=public(value,"boolean")
 if valuePublic==true then return 1 elseif valuePublic==false then return 2 end
 return 0
end
local function inverted(value)
 local valueCode=code(value)
 if valueCode==1 then return 2 elseif valueCode==2 then return 1 end
 return 0
end
function M.layout(parent,size,live)
 if not host then
  host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false)
  for i=1,384 do local t=host:CreateTexture(nil,"OVERLAY"); t:SetTexture("Interface/Buttons/WHITE8X8"); textures[i]=t; paint(t,nil) end
 end
 cell=size
 for i,t in ipairs(textures) do
  local n=160+math.floor((i-1)/4)*8+4+(i-1)%4
  t:ClearAllPoints(); t:SetPoint("TOPLEFT",host,"TOPLEFT",(n%160)*cell,-math.floor(n/160)*cell); t:SetSize(cell,cell)
 end
 if live then host:Show() else host:Hide() end
end
local function cooldownReady(row)
 local ok,active=pcall(function()
  local duration
  if row.item then duration=C_ActionBar.GetActionCooldownDuration(row.slot,true)
  else duration=C_Spell.GetSpellCooldownDuration(row.id,true) end
  if not (public(duration,"table") or public(duration,"userdata")) then error("UNKNOWN_DURATION") end
  return duration:IsActive()
 end)
 if not ok then return 0,nil end
 return inverted(active),active
end
local function paintCode(t,value)
 if value==1 then paint(t,true) elseif value==2 then paint(t,false) else paint(t,nil) end
end
local function sample(row)
 local state={usable=0,power=0,range=0,cooldown=0}
 if not row or not row.id then return state end
 state.cooldown,state.nativeCooldownActive=cooldownReady(row)
 local usable,range,id
 if row.item then
  local api=type(C_ActionBar)=="table" and C_ActionBar or {}
  usable=api.IsUsableAction or IsUsableAction; range=api.IsActionInRange or IsActionInRange; id=row.slot
 else
  local api=type(C_Spell)=="table" and C_Spell or {}
  usable=api.IsSpellUsable; range=api.IsSpellInRange; id=row.id
 end
 if type(usable)=="function" then
  local ok,value,shortage=pcall(usable,id)
  if ok then state.usable=code(value); state.power=inverted(shortage) end
 end
 if type(range)=="function" then
  local ok,value=pcall(range,id,"target")
  if ok then state.range=code(value) end
 end
 return state
end
function M.resetTarget()
 for i=4,#textures,4 do paint(textures[i],nil) end
 for i=1,96 do states[i].range=0 end
end
function M.update(dt)
 dt=type(dt)=="number" and dt>=0 and dt<=1 and dt or 0.05
 for i=1,96 do ages[i]=ages[i]+dt end
 local cat=lab.ActionCatalog
 if not cat or not cat.available then
  for _,t in ipairs(textures) do paint(t,nil) end
  lastRevision=nil; group=0
  for i=1,96 do states[i]={usable=0,power=0,range=0,cooldown=0}; ages[i]=math.huge end
  return
 end
 if lastRevision~=cat.revision then
  for _,t in ipairs(textures) do paint(t,nil) end
  lastRevision=cat.revision; group=0
  for i=1,96 do states[i]={usable=0,power=0,range=0,cooldown=0}; ages[i]=math.huge end
 end
 group=group%4+1
 for i=(group-1)*24+1,group*24 do
  local base=(i-1)*4; local row=cat.buttons and cat.buttons[i]
  for j=1,4 do paint(textures[base+j],nil) end
  if row and row.id then
   states[i]=sample(row); ages[i]=0
   local state=states[i]
   paintCode(textures[base+1],state.cooldown)
   if state.cooldown==0 and type(state.nativeCooldownActive)=="boolean" and type(C_CurveUtil)=="table" and type(C_CurveUtil.EvaluateColorFromBoolean)=="function" and type(CreateColor)=="function" then
    -- 受限布尔只传入客户端原生颜色API，不在Lua中比较或序列化。
    pcall(function()
     local color=C_CurveUtil.EvaluateColorFromBoolean(state.nativeCooldownActive,
      CreateColor(V.unmatched[1]/255,V.unmatched[2]/255,V.unmatched[3]/255,1),
      CreateColor(V.matched[1]/255,V.matched[2]/255,V.matched[3]/255,1))
     textures[base+1]:SetVertexColor(color:GetRGBA())
    end)
   end
   state.nativeCooldownActive=nil
   paintCode(textures[base+2],state.usable)
   paintCode(textures[base+3],state.power)
   paintCode(textures[base+4],state.range)
  else
   states[i]={usable=0,power=0,range=0,cooldown=0}; ages[i]=math.huge
  end
 end
end
function M.write(payload)
 if type(payload)~="table" then return false end
 for i=1,96 do
  local state=states[i]; if ages[i]>0.5 then
   state={usable=0,power=0,range=0,cooldown=0}
   for j=1,4 do local t=textures[(i-1)*4+j]; if t then paint(t,nil) end end
  end
  payload[2126+i]=state.usable+state.power*4+state.range*16+state.cooldown*64
 end
 local cat=lab.ActionCatalog
 payload[2223]=217; payload[2224]=1; payload[2225]=cat and cat.available and 1 or 0
 -- 可选自动攻击/射击/魔杖状态扩展，使用格式10既有预留字节；旧读取器忽略。
 -- 6603 自动攻击用 IsCurrentSpell；5019 射击、75 自动射击用动作栏的
 -- IsCurrentAction / IsAutoRepeatAction 判断"当前是否正在自动重复"，使桌面端
 -- 能识别已开启状态、避免反复派发把开关来回切换。魔杖在两发之间仍可能处于
 -- 自动重复状态，因此 5019 同时看 current 与 repeating（对齐正式版 ShootActive）。
 local ok,active=pcall(function() return C_Spell.IsCurrentSpell(6603) end)
 if not ok and type(IsCurrentSpell)=="function" then ok,active=pcall(IsCurrentSpell,6603) end
 local function repeatState(spell)
  local binding=lab.ActionCatalog and lab.ActionCatalog.buttons
  local slot
  if type(binding)=="table" then
   for _,button in ipairs(binding) do if button and button.id==spell then slot=button.slot; break end end
  end
  if not slot then return 0 end
  local currentApi=C_ActionBar and C_ActionBar.IsCurrentAction or IsCurrentAction
  local repeatApi=C_ActionBar and C_ActionBar.IsAutoRepeatAction or IsAutoRepeatAction
  local current
  if type(currentApi)=="function" then local c,v=pcall(currentApi,slot); if c then current=v end end
  local repeating
  if type(repeatApi)=="function" then local r,v=pcall(repeatApi,slot); if r then repeating=v end end
  if current==true or repeating==true then return 1 end
  if current==false and repeating==false then return 2 end
  return 0
 end
 -- 版本2：2226 标记218；2227 版本；2228=6603；2229=5019；2230=75。
 payload[2226]=218; payload[2227]=2; payload[2228]=ok and code(active) or 0
 payload[2229]=repeatState(5019); payload[2230]=repeatState(75)
 return true
end
return M
