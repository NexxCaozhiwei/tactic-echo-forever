local _,lab=...
local M={}; lab.RuntimeControls=M
local modes={auto=1,manual=2,stop=3,semi=4}
local commands={intent="TEF10_TOGGLE_INTENT",open="TEF10_OPEN_GATE",close="TEF10_CLOSE_GATE"}
local keyFields={intent="intentKey",open="openKey",close="closeKey"}
local semiKeys={}
for i=1,26 do semiKeys[string.char(64+i)]=i end
for i=0,9 do semiKeys[tostring(i)]=27+i end
for i=1,12 do semiKeys["F"..i]=36+i end
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil end
 return value
end
local function normalizeKey(raw)
 local key=public(raw,"string")
 if not key or #key>32 then return nil end
 key=key:upper():gsub("%s","")
 if key=="" then return "" end
 local base=key:match("([^%-]+)$")
 if not base then return nil end
 local valid=base:match("^[A-Z0-9]$")~=nil or base:match("^F([1-9])$")~=nil or base=="F10" or base=="F11" or base=="F12"
 if not valid then return nil end
 local modifiers=key:sub(1,#key-#base)
 if modifiers~="" and modifiers:gsub("CTRL%-",""):gsub("ALT%-",""):gsub("SHIFT%-","")~="" then return nil end
 for _,prefix in ipairs({"CTRL-","ALT-","SHIFT-"}) do
  local _,count=modifiers:gsub(prefix,"#")
  if count>1 then return nil end
 end
 return key
end
local function normalizeSemiKey(raw)
 local key=normalizeKey(raw)
 if key==nil or key:find("-",1,true) then return nil end
 if key=="" or semiKeys[key] then return key end
 return nil
end
local function isOwnCommand(action)
 for _,command in pairs(commands) do if action==command then return true end end
 return false
end
local function checkUnbound(key)
 if key=="" then return true end
 if type(GetBindingAction)~="function" then return false,"无法检查现有按键绑定" end
 local ok,base=pcall(GetBindingAction,key,false)
 base=ok and public(base,"string") or nil
 if base==nil then return false,"现有基础绑定状态未知" end
 if base~="" then return false,"该按键已有基础绑定："..base end
 local good,current=pcall(GetBindingAction,key,true)
 current=good and public(current,"string") or nil
 if current==nil then return false,"现有临时绑定状态未知" end
 if current~="" and not isOwnCommand(current) then return false,"该按键已有临时绑定："..current end
 return true
end
local function applyKeys(keys)
 for key,field in pairs(keyFields) do
  local value=keys[field] or ""
  local normalized=normalizeKey(value)
  if normalized==nil or normalized~=value then
   if M.bindingOwner and type(ClearOverrideBindings)=="function" then pcall(ClearOverrideBindings,M.bindingOwner) end
   M.appliedKeys={}; M.pendingKeys=true; return false,"已保存的"..key.."快捷键无效"
  end
  if value~="" then
   local ok,reason=checkUnbound(value)
   if not ok then
    if M.bindingOwner and type(ClearOverrideBindings)=="function" then pcall(ClearOverrideBindings,M.bindingOwner) end
    M.appliedKeys={}; M.pendingKeys=true; M.keyStatus=reason; return false,reason
   end
  end
 end
 if type(InCombatLockdown)=="function" then
  local ok,combat=pcall(InCombatLockdown)
  if ok then combat=public(combat,"boolean") else combat=nil end
  if combat~=false then M.pendingKeys=true; return false,"战斗中无法应用，已保存并等待脱战" end
 end
 if not M.bindingOwner then
  if type(CreateFrame)~="function" then return false,"快捷键绑定所有者不可用" end
  local ok,owner=pcall(CreateFrame,"Frame",nil,UIParent)
  if not ok or not owner then return false,"快捷键绑定所有者创建失败" end
  M.bindingOwner=owner
 end
 if type(ClearOverrideBindings)~="function" or type(SetOverrideBinding)~="function" then return false,"临时快捷键 API 不可用" end
 local ok=pcall(ClearOverrideBindings,M.bindingOwner)
 if not ok then return false,"旧快捷键无法清理" end
 for name,field in pairs(keyFields) do
  local key=keys[field] or ""
  if key~="" then
   local installed,result=pcall(SetOverrideBinding,M.bindingOwner,true,key,commands[name])
   local success=installed and public(result,"boolean")
   local verify,actual=pcall(GetBindingAction,key,true)
   actual=verify and public(actual,"string") or nil
   if not installed or success==false or actual~=commands[name] then
    pcall(ClearOverrideBindings,M.bindingOwner); M.pendingKeys=true
    return false,"快捷键应用或验证失败"
   end
  end
 end
 M.appliedKeys={intent=keys.intentKey or "",open=keys.openKey or "",close=keys.closeKey or ""}
 M.pendingKeys=false; M.keyStatus=nil
 return true
end
local function defaults()
 return {version=1,permission=true,signal=true,mode="manual",autoStart=false,
  intent=false,gate=0,revision=1,intentKey="",openKey="",closeKey="",semiKey=""}
end
local function revision(value)
 value=(tonumber(value) or 0)%254+1
 return math.floor(value)
end
function M.clean(raw)
 raw=public(raw,"table")
 if not raw then return defaults() end
 local p=defaults()
 local v=public(raw.permission,"boolean"); if v~=nil then p.permission=v end
 v=public(raw.signal,"boolean"); if v~=nil then p.signal=v end
 local mode=public(raw.mode,"string"); if modes[mode] then p.mode=mode end
 v=public(raw.autoStart,"boolean"); if v~=nil then p.autoStart=v end
 v=public(raw.intent,"boolean"); if v~=nil then p.intent=v end
 local gate=public(raw.gate,"number"); if gate and gate%1==0 and gate>=0 and gate<=2 then p.gate=gate end
 local rev=public(raw.revision,"number"); if rev and rev%1==0 and rev>=1 and rev<=255 then p.revision=rev end
 for key,field in pairs(keyFields) do
  local value=public(raw[field],"string")
  if value~=nil then p[field]=normalizeKey(value) or "" end
 end
 local semi=public(raw.semiKey,"string")
 if semi~=nil then p.semiKey=normalizeSemiKey(semi) or "" end
 return p
end
function M.initialize(db)
 db=public(db,"table")
 if not db then return false,"实验保存配置不可用" end
 local raw=public(db.dispatchControl,"table")
 M.state=M.clean(raw)
 M.state.intent=false; M.state.gate=0
 db.dispatchControl=M.state
 M.db=db; M.lastCombat=nil; M.gateOpenedAt=nil
 M.pendingKeys=true
 M.validateSemiKey()
 return true
end
function M.worldChanged()
 if not M.state then return end
 M.lastCombat=nil; M.gateOpenedAt=nil
 M.set("intent",false)
end
function M.snapshot()
 if not M.state then return nil end
 return M.clean(M.state)
end
local function save()
 if not M.db or not M.state then return false end
 M.state.revision=revision(M.state.revision)
 M.db.dispatchControl=M.state
 return true
end
function M.set(key,value)
 local s=M.state
 if not s then return false,"游戏端控制尚未初始化" end
 if key=="permission" or key=="signal" or key=="autoStart" or key=="intent" then
  value=public(value,"boolean"); if value==nil then return false,"控制值无效" end
  if key=="intent" and value then
   if not s.permission then return false,"游戏端派发许可已关闭" end
   if not s.signal then return false,"游戏端 AP 信号已关闭" end
   if s.mode=="stop" then return false,"当前为停止模式" end
  end
  s[key]=value
  if key=="intent" then
   if not value then s.gate=0; M.gateOpenedAt=nil
   elseif s.mode=="manual" and s.gate==0 then s.gate=1 end
  elseif key=="permission" and not value then s.intent=false; s.gate=0; M.gateOpenedAt=nil
  elseif key=="signal" and not value then s.gate=0; M.gateOpenedAt=nil
  end
 elseif key=="mode" then
  value=public(value,"string"); if not modes[value] then return false,"运行模式无效" end
  s.mode=value
  if value=="stop" then s.intent=false; s.gate=0; M.gateOpenedAt=nil
  elseif value=="manual" and s.intent and s.gate==0 then s.gate=1 end
 elseif key=="gate" then
  value=public(value,"number"); if not value or value%1~=0 or value<0 or value>2 then return false,"开门状态无效" end
  s.gate=value
  if value==0 then M.gateOpenedAt=nil end
  if value==2 and type(GetTime)=="function" then
   local ok,now=pcall(GetTime); if ok and public(now,"number") then M.gateOpenedAt=now end
  end
 else return false,"未知控制项" end
 if not save() then return false,"控制状态无法保存" end
 if M.panel and M.refreshPanel then M.refreshPanel() end
 return true
end
function M.openGate()
 if not M.state then return false,"游戏端控制尚未初始化" end
 if not M.state.permission then return false,"游戏端派发许可已关闭" end
 if not M.state.signal then return false,"游戏端 AP 信号已关闭" end
 if M.state.mode=="stop" then return false,"停止模式不支持开门" end
 local ok,reason=M.set("intent",true); if not ok then return false,reason end
 return M.set("gate",2)
end
function M.closeGate()
 return M.set("gate",0)
end
function M.setKey(name,raw)
 local field=keyFields[name]
 if not field or not M.state then return false,"快捷键项目无效" end
 local key=normalizeKey(raw)
 if key==nil then return false,"快捷键格式无效；支持字母、数字、F1–F12 及 Ctrl／Alt／Shift 组合" end
 local candidate={intentKey=M.state.intentKey or "",openKey=M.state.openKey or "",closeKey=M.state.closeKey or ""}
 for other,otherField in pairs(keyFields) do
  if other~=name and key~="" and candidate[otherField]==key then return false,"同一快捷键不能分配给多个操作" end
 end
 if key~="" and M.state.semiKey==key then return false,"控制快捷键不能与半自动触发键重复" end
 if key~="" then local ok,reason=checkUnbound(key); if not ok then return false,reason end end
 local previous=candidate[field]; candidate[field]=key
 local ok,reason=applyKeys(candidate)
 if not ok and reason~="战斗中无法应用，已保存并等待脱战" then return false,reason end
 for _,keyField in pairs(keyFields) do M.state[keyField]=candidate[keyField] end
 save()
 if not ok then M.pendingKeys=true end
 if not ok then M.keyStatus=reason end
 if M.panel and M.refreshPanel then M.refreshPanel() end
 return true,reason or "快捷键已应用"
end
function M.setSemiKey(raw)
 if not M.state then return false,"游戏端控制尚未初始化" end
 local key=normalizeSemiKey(raw)
 if key==nil then return false,"半自动触发键仅支持无修饰键的字母、数字或 F1–F12" end
 if key~="" then
  for _,field in pairs(keyFields) do if M.state[field]==key then return false,"半自动触发键不能与控制快捷键重复" end end
  local available,reason=checkUnbound(key)
  if not available then return false,"半自动触发键"..reason end
 end
 M.state.semiKey=key
 M.semiKeyReady=key~=""; M.semiKeyReason=nil
 save()
 if M.panel and M.refreshPanel then M.refreshPanel() end
 return true,key=="" and "半自动触发键已清除" or "半自动触发键已保存"
end
function M.validateSemiKey()
 local previous=M.semiKeyReady
 local key=M.state and M.state.semiKey or ""
 if key=="" then M.semiKeyReady=false; M.semiKeyReason="未设置"; return true end
 for _,field in pairs(keyFields) do
  if M.state[field]==key then
   M.semiKeyReady=false; M.semiKeyReason="与控制快捷键重复"
   if previous==true then save() end
   return false,M.semiKeyReason
  end
 end
 local available,reason=checkUnbound(key)
 M.semiKeyReady=available==true
 M.semiKeyReason=available and nil or reason
 if previous~=nil and previous~=M.semiKeyReady then save() end
 if M.panel and M.refreshPanel then M.refreshPanel() end
 return M.semiKeyReady,reason
end
function M.retryKeys()
 if not M.pendingKeys or not M.state then return end
 local keys={intentKey=M.state.intentKey or "",openKey=M.state.openKey or "",closeKey=M.state.closeKey or ""}
 local ok,reason=applyKeys(keys)
 M.keyStatus=ok and "快捷键已应用" or reason
end
function M.hotkey(action,state)
 if not M.state then return end
 M.held=M.held or {}
 if state=="up" then M.held[action]=nil; if action=="intent" then M.set("intent",not M.state.intent) end; return end
 if state~="down" or M.held[action] then return end
 M.held[action]=true
 if action=="open" then M.openGate() elseif action=="close" then M.closeGate() end
end
local function label(parent,text,x,y,width)
 local value=parent:CreateFontString(nil,"ARTWORK","GameFontNormal")
 value:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y); value:SetWidth(width or 420)
 value:SetJustifyH("LEFT"); value:SetText(text); return value
end
function M.openPanel()
 if not M.state then print("TEF Format 10：游戏端控制尚未初始化。"); return end
 if not M.panel then
  local panel=CreateFrame("Frame","TEF10ControlPanel",UIParent,"BasicFrameTemplateWithInset")
  M.panel=panel; panel:SetSize(560,560); panel:SetPoint("CENTER"); panel:SetMovable(true); panel:EnableMouse(true)
  panel:RegisterForDrag("LeftButton"); panel:SetScript("OnDragStart",panel.StartMoving); panel:SetScript("OnDragStop",panel.StopMovingOrSizing)
  panel.TitleText:SetText("TEF Next · 派发控制")
  label(panel,"控制项按当前角色保存。快捷键只会临时使用确认未绑定的按键。",18,-42,520)
  M.panelStatus=label(panel,"",18,-68,520)
  local function button(text,x,y,w,fn)
   local b=CreateFrame("Button",nil,panel,"UIPanelButtonTemplate"); b:SetSize(w or 140,30); b:SetPoint("TOPLEFT",panel,"TOPLEFT",x,y); b:SetText(text); b:SetScript("OnClick",fn); return b
  end
  local function checkbox(text,key,x,y)
   local c=CreateFrame("CheckButton",nil,panel,"InterfaceOptionsCheckButtonTemplate")
   c:SetPoint("TOPLEFT",panel,"TOPLEFT",x,y); c.Text:SetText(text); c:SetScript("OnClick",function(self)
    local ok,reason=M.set(key,self:GetChecked()==true); M.refreshPanel(ok and "已保存" or reason)
   end)
   M.panelChecks=M.panelChecks or {}; M.panelChecks[key]=c
  end
  checkbox("允许 TEK 派发", "permission",18,-102)
  checkbox("输出 AP 信号", "signal",250,-102)
  checkbox("自动启动（自动模式）", "autoStart",18,-132)
  button("切换运行模式",250,-132,180,function()
   local order={"auto","manual","stop","semi"}; local i=1
   for n,v in ipairs(order) do if M.state.mode==v then i=n end end
   M.set("mode",order[i%#order+1]); M.refreshPanel("运行模式已更新")
  end)
  button("开始／停止意图",18,-174,180,function() local ok,reason=M.set("intent",not M.state.intent); M.refreshPanel(ok and "运行意图已更新" or reason) end)
  button("打开门禁",210,-174,130,function() local ok,reason=M.openGate(); M.refreshPanel(ok and "等待进入战斗，最多 15 秒" or reason) end)
  button("关闭门禁",350,-174,130,function() local ok,reason=M.closeGate(); M.refreshPanel(ok and "门禁已关闭，意图保留" or reason) end)
  label(panel,"按键捕获",18,-220,160)
  label(panel,"单击输入框后直接按目标键，可带 Ctrl、Alt 或 Shift；修改在战斗结束后应用。",18,-244,520)
  M.panelKeys={}
  local entries={{"启停","intent",18,-280},{"开门","open",270,-280},{"关门","close",18,-340}}
  for _,entry in ipairs(entries) do
   local title,name,x,y=unpack(entry); label(panel,title,x,y,90)
   local edit=CreateFrame("EditBox",nil,panel,"InputBoxTemplate"); edit:SetSize(120,28); edit:SetPoint("TOPLEFT",panel,"TOPLEFT",x+88,y+5)
   edit:SetAutoFocus(false); edit:SetText(M.state[keyFields[name]] or ""); edit:SetScript("OnKeyDown",function(self,key)
    if type(self.SetPropagateKeyboardInput)~="function" then M.refreshPanel("客户端不支持安全按键捕获"); return end
    self:SetPropagateKeyboardInput(false)
    if key=="ESCAPE" then self:ClearFocus(); return end
    if key=="CTRL" or key=="ALT" or key=="SHIFT" or key=="LCTRL" or key=="RCTRL" or key=="LALT" or key=="RALT" or key=="LSHIFT" or key=="RSHIFT" then return end
    local modifiers={}
    for _,item in ipairs({{"IsControlKeyDown","CTRL"},{"IsAltKeyDown","ALT"},{"IsShiftKeyDown","SHIFT"}}) do
     if type(_G[item[1]])=="function" then local ok,value=pcall(_G[item[1]]); if ok and public(value,"boolean")==true then modifiers[#modifiers+1]=item[2] end end
    end
    modifiers[#modifiers+1]=key; self:SetText(table.concat(modifiers,"-")); self:ClearFocus()
   end)
   local saveButton=CreateFrame("Button",nil,panel,"UIPanelButtonTemplate"); saveButton:SetSize(76,28); saveButton:SetPoint("LEFT",edit,"RIGHT",8,0); saveButton:SetText("保存"); saveButton:SetScript("OnClick",function()
    local ok,reason=M.setKey(name,edit:GetText()); M.refreshPanel(ok and reason or "未更改："..tostring(reason))
   end)
   M.panelKeys[name]=edit
  end
  label(panel,"半自动触发键（仅限游戏中未绑定的字母／数字／F1–F12）",18,-390,360)
  local semiEdit=CreateFrame("EditBox",nil,panel,"InputBoxTemplate"); semiEdit:SetSize(86,28); semiEdit:SetPoint("TOPLEFT",panel,"TOPLEFT",18,-415)
  semiEdit:SetAutoFocus(false); semiEdit:SetText(M.state.semiKey or "")
  semiEdit:SetScript("OnKeyDown",function(self,key)
   if type(self.SetPropagateKeyboardInput)~="function" then M.refreshPanel("客户端不支持安全按键捕获"); return end
   self:SetPropagateKeyboardInput(false)
   if key=="ESCAPE" then self:ClearFocus(); return end
   if key=="CTRL" or key=="ALT" or key=="SHIFT" or key=="LCTRL" or key=="RCTRL" or key=="LALT" or key=="RALT" or key=="LSHIFT" or key=="RSHIFT" then return end
   self:SetText(key); self:ClearFocus()
  end)
  local semiSave=CreateFrame("Button",nil,panel,"UIPanelButtonTemplate"); semiSave:SetSize(76,28); semiSave:SetPoint("LEFT",semiEdit,"RIGHT",8,0); semiSave:SetText("保存"); semiSave:SetScript("OnClick",function()
   local ok,reason=M.setSemiKey(semiEdit:GetText()); M.refreshPanel(ok and reason or "未更改："..tostring(reason))
  end)
  local semiClear=CreateFrame("Button",nil,panel,"UIPanelButtonTemplate"); semiClear:SetSize(68,28); semiClear:SetPoint("LEFT",semiSave,"RIGHT",8,0); semiClear:SetText("清除"); semiClear:SetScript("OnClick",function()
   local ok,reason=M.setSemiKey(""); M.refreshPanel(ok and reason or "未更改："..tostring(reason))
  end)
  M.panelSemiKey=semiEdit; M.panelSemiClear=semiClear
  label(panel,"按下即授权一次，抬起后保留 250 毫秒宽限；触发键不覆盖游戏绑定。",282,-415,250)
  label(panel,"状态颜色只表示运行意图与门禁，不表示已经发键。",18,-465,520)
  button("打开状态与观察管理",18,-500,220,function()
   if not lab.ObservationPanel then M.refreshPanel("观察配置界面不可用"); return end
   panel:Hide(); lab.ObservationPanel.open("overview",function() panel:Show(); M.refreshPanel() end)
  end)
  panel:SetScript("OnShow",function() M.refreshPanel() end)
 end
 M.refreshPanel(); M.panel:Show()
end
function M.refreshPanel(message)
 if not M.panel or not M.state then return end
 for key,check in pairs(M.panelChecks or {}) do check:SetChecked(M.state[key]==true) end
 for name,edit in pairs(M.panelKeys or {}) do edit:SetText(M.state[keyFields[name]] or "") end
 if M.panelSemiKey then M.panelSemiKey:SetText(M.state.semiKey or "") end
 local modeName=({auto="自动",manual="手动",stop="停止",semi="半自动"})[M.state.mode] or "未知"
 local gateName=({[0]="关闭",[1]="放行",[2]="等待进入战斗"})[M.state.gate] or "未知"
 local status=string.format("模式：%s · 意图：%s · 门禁：%s · 许可：%s · AP信号：%s\n快捷键：启停 %s / 开门 %s / 关门 %s · %s",
  modeName,M.state.intent and "开启" or "关闭",gateName,M.state.permission and "开启" or "关闭",M.state.signal and "开启" or "关闭",
  M.state.intentKey~="" and M.state.intentKey or "未设置",M.state.openKey~="" and M.state.openKey or "未设置",
  M.state.closeKey~="" and M.state.closeKey or "未设置",message or M.keyStatus or (M.pendingKeys and "快捷键待应用" or "快捷键已应用"))
 local semiStatus=M.state.semiKey=="" and "未设置" or M.semiKeyReady and "可用" or (M.semiKeyReason or "绑定状态未知")
 M.panelStatus:SetText(status.."\n半自动触发键："..(M.state.semiKey~="" and M.state.semiKey or "未设置").."（"..semiStatus.."）")
end
function M.update()
 local s=M.state
 if not s then return end
 local combat
 if type(UnitAffectingCombat)=="function" then
  local ok,value=pcall(UnitAffectingCombat,"player")
  if ok then combat=public(value,"boolean") end
 end
 local now
 if type(GetTime)=="function" then local ok,value=pcall(GetTime); if ok then now=public(value,"number") end end
 if combat==nil or now==nil then return end
 if M.pendingKeys and (not M.lastKeyAttempt or now-M.lastKeyAttempt>=1) then M.lastKeyAttempt=now; M.retryKeys() end
 if s.gate==2 then
  if combat then M.set("gate",1)
  elseif M.gateOpenedAt and now>=M.gateOpenedAt and now-M.gateOpenedAt>=15 then
   M.set("gate",0); M.set("intent",false)
  end
 end
 if s.mode=="stop" then
  if s.intent or s.gate~=0 then M.set("intent",false) end
 elseif s.mode=="auto" and s.autoStart and combat and not s.intent then
  M.set("intent",true); M.set("gate",1)
 elseif s.mode=="auto" and M.lastCombat==true and not combat then
  M.set("intent",false)
 end
 M.lastCombat=combat
end
function M.write(payload)
 if type(payload)~="table" then return false end
 local s=M.state
 payload[65]=235
 if not s then
  for i=66,73 do payload[i]=255 end
  payload[74]=255
  return true
 end
 payload[66]=2 -- 控制区版本
 payload[67]=s.permission and 1 or 0
 payload[68]=s.signal and 1 or 0
 payload[69]=modes[s.mode] or 255
 payload[70]=s.autoStart and 1 or 0
 payload[71]=s.intent and 1 or 0
 payload[72]=s.gate
 payload[73]=s.revision
 payload[74]=M.semiKeyReady and (semiKeys[s.semiKey or ""] or 0) or 0
 return true
end
function M.describe()
 local s=M.snapshot()
 if not s then return "游戏端派发控制：未知" end
 return string.format("游戏端派发控制：许可%s，信号%s，模式%s，自动启动%s，意图%s，开门阶段%s；快捷键 启停=%s／开门=%s／关门=%s；半自动=%s（%s）",
  s.permission and "开" or "关",s.signal and "开" or "关",s.mode,
  s.autoStart and "开" or "关",s.intent and "开" or "关",tostring(s.gate),
  s.intentKey~="" and s.intentKey or "未设",s.openKey~="" and s.openKey or "未设",
  s.closeKey~="" and s.closeKey or "未设",s.semiKey~="" and s.semiKey or "未设",
  M.keyStatus or (M.pendingKeys and "等待验证／应用" or "已应用"))
end
function M.command(args)
 local action,key,value=tostring(args or ""):match("^(%S+)%s*(%S*)%s*(.-)%s*$")
 if action=="status" or action=="" then print("TEF Format 10："..M.describe()); return end
 if action=="intent" and key=="toggle" then
  local ok,reason=M.set("intent",not M.state.intent); print("TEF Format 10："..(ok and "运行意图已更新。" or reason)); return
 end
 if action=="permission" or action=="signal" or action=="autostart" or action=="intent" then
  if key=="on" then value=true elseif key=="off" then value=false else print("TEF Format 10：值应为 on 或 off。"); return end
  if action=="autostart" then key="autoStart" else key=action end
  local ok,reason=M.set(key,value); print("TEF Format 10："..(ok and "控制已保存。" or reason)); return
 end
 if action=="mode" then
  local ok,reason=M.set("mode",key); print("TEF Format 10："..(ok and "运行模式已保存。" or reason)); return
 end
 if action=="bind" and keyFields[key] then
  local ok,reason=M.setKey(key,value); print("TEF Format 10："..(ok and reason or "快捷键未更改："..reason)); return
 end
 if action=="unbind" and keyFields[key] then
  local ok,reason=M.setKey(key,""); print("TEF Format 10："..(ok and reason or "快捷键未更改："..reason)); return
 end
 if action=="semi" then
  local ok,reason=M.setSemiKey(key); print("TEF Format 10："..(ok and reason or "半自动键未更改："..reason)); return
 end
 if action=="gate" and key=="open" then
  local ok,reason=M.openGate(); print("TEF Format 10："..(ok and "开门意图已开启，等待最多15秒进入战斗。" or reason)); return
 end
 if action=="gate" and key=="close" then
  local ok,reason=M.closeGate(); print("TEF Format 10："..(ok and "派发门禁已关闭，运行意图保留。" or reason)); return
 end
 print("TEF Format 10：control status|permission on/off|signal on/off|mode auto/manual/stop/semi|autostart on/off|intent on/off/toggle|gate open/close|bind intent/open/close 按键|unbind intent/open/close|semi 按键")
end
for _,pair in ipairs({{"TEF10_TOGGLE_INTENT","intent"},{"TEF10_OPEN_GATE","open"},{"TEF10_CLOSE_GATE","close"}}) do
 _G["BINDING_NAME_"..pair[1]]=pair[2]=="intent" and "TEF Next：切换派发意图" or pair[2]=="open" and "TEF Next：打开派发门禁" or "TEF Next：关闭派发门禁"
end
_G.BINDING_HEADER_TEF_NEXT="TEF Next"
_G.TEF10_RuntimeControlHotkey=function(action,state) M.hotkey(action,state) end
return M
