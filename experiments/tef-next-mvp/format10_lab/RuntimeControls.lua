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
 -- 门禁默认开启：进游戏、reload、世界切换后直接放行，无需每次手动点【启停】。
 return {version=1,permission=true,signal=true,mode="manual",autoStart=false,
  intent=true,gate=1,revision=1,intentKey="",openKey="",closeKey="",semiKey=""}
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
local function save()
 if not M.db or not M.state then return false end
 M.state.revision=revision(M.state.revision)
 M.db.dispatchControl=M.state
 return true
end
-- 门禁默认开启：进游戏、reload、世界切换后复用同一口径恢复放行。
-- 许可关闭、AP 信号关闭或停止模式仍强制关闭，不越过既有硬门禁。
local function applyDefaultGate()
 local s=M.state
 if not s then return end
 M.lastCombat=nil; M.gateOpenedAt=nil
 if not s.permission or not s.signal or s.mode=="stop" then
  s.intent=false; s.gate=0
 elseif s.mode=="manual" then
  s.intent=true; s.gate=1
 else
  s.intent=true; s.gate=2
 end
end
function M.initialize(db)
 db=public(db,"table")
 if not db then return false,"实验保存配置不可用" end
 local raw=public(db.dispatchControl,"table")
 M.state=M.clean(raw)
 M.db=db
 applyDefaultGate()
 db.dispatchControl=M.state
 M.hudPrefs=M.cleanHUDPrefs and M.cleanHUDPrefs(db.dispatchHUD) or nil
 if not M.hudPrefs then M.hudPrefs={version=2,visible=true,locked=false,point="BOTTOMRIGHT",relativePoint="BOTTOMRIGHT",x=-24,y=24} end
 db.dispatchHUD=M.hudPrefs
 M.pendingKeys=true
 M.validateSemiKey()
 if M.ensureHUD then M.ensureHUD() end
 if M.refreshPanel then M.refreshPanel() end
 return true
end
function M.worldChanged()
 if not M.state then return end
 applyDefaultGate()
 save()
 if M.refreshPanel then M.refreshPanel() end
end
function M.snapshot()
 if not M.state then return nil end
 return M.clean(M.state)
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
   elseif value=="manual" then
    -- 手动模式用于持续维护增益；切入手动模式时不保留“等待战斗”的临时门禁。
    s.gate=s.intent and 1 or 0; M.gateOpenedAt=nil
   end
 elseif key=="gate" then
  value=public(value,"number"); if not value or value%1~=0 or value<0 or value>2 then return false,"开门状态无效" end
  s.gate=value
  if value==0 then M.gateOpenedAt=nil end
  if value==2 and type(GetTime)=="function" then
   local ok,now=pcall(GetTime); if ok and public(now,"number") then M.gateOpenedAt=now end
  end
 else return false,"未知控制项" end
 if not save() then return false,"控制状态无法保存" end
 if M.refreshPanel then M.refreshPanel() end
 return true
end
function M.openGate()
 if not M.state then return false,"游戏端控制尚未初始化" end
 if not M.state.permission then return false,"游戏端派发许可已关闭" end
 if not M.state.signal then return false,"游戏端 AP 信号已关闭" end
 if M.state.mode=="stop" then return false,"停止模式不支持开门" end
 local ok,reason=M.set("intent",true); if not ok then return false,reason end
 if M.state.mode=="manual" then
  -- 手动维护门禁直接放行并保持，直到用户关门、撤销意图或切换世界。
  if M.state.gate~=1 then return M.set("gate",1) end
  M.gateOpenedAt=nil
  return true
 end
 return M.set("gate",2)
end
function M.openGateMessage()
 if M.state and M.state.mode=="manual" then
  return "手动门禁持续放行；手动关闭、撤销意图或切换世界时结束"
 end
 return "等待进入战斗，最多 15 秒"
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
 if M.refreshPanel then M.refreshPanel() end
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
 if M.refreshPanel then M.refreshPanel() end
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
 if M.refreshPanel then M.refreshPanel() end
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
-- 暴雪字体自带阴影偏移，深底上呈"重影"；SetFont 的 flags 管不到，必须显式关闭。
local function clearShadow(fs)
 if type(fs)~="table" and type(fs)~="userdata" then return end
 if type(fs.SetShadowColor)~="function" or type(fs.SetShadowOffset)~="function" then return end
 pcall(fs.SetShadowColor,fs,0,0,0,0); pcall(fs.SetShadowOffset,fs,0,0)
end
local function label(parent,text,x,y,width)
 local value=parent:CreateFontString(nil,"ARTWORK","GameFontNormal")
 value:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y); value:SetWidth(width or 420)
 value:SetJustifyH("LEFT"); value:SetText(text)
 -- 冷白蓝正文色覆盖 GameFontNormal 默认色；仅呈现，不改文案与回调。
 if type(value.SetTextColor)=="function" then pcall(value.SetTextColor,value,0.94,0.96,1.00,1) end
 if type(value.GetFont)=="function" and type(value.SetFont)=="function" then
  local ok,path,_,flags=pcall(value.GetFont,value); if ok and type(path)=="string" then pcall(value.SetFont,value,path,14,flags) end
 end
 -- 关键：SetFont 会把阴影重置为字体对象默认偏移；必须在其之后再关阴影，否则重影依旧。
 clearShadow(value)
 return value
end
local function setFontSize(value,size,clearFlags)
 if type(value)~="table" and type(value)~="userdata" then return end
 if type(value.GetFont)=="function" and type(value.SetFont)=="function" then
  local ok,path,_,flags=pcall(value.GetFont,value); if ok and type(path)=="string" then pcall(value.SetFont,value,path,size,clearFlags and "" or flags) end
 end
 -- 关键：SetFont 会把阴影重置为字体对象默认偏移；必须在其之后再关阴影，否则重影依旧。
 clearShadow(value)
end
-- 共享冷蓝绘制层（仅呈现层）：优先复用 ObservationPanel 导出的 lab.UITheme，独立加载时回退到
-- 同值 token。所有 API 调用带 type/pcall 守卫以兼容测试替身；只改控件外观，不改任何文案、
-- 回调、门禁或派发路径。根因：暴雪 UIPanelButtonTemplate/InputBoxTemplate 自带红金贴图，
-- 设文字色无法改背景，必须换 BackdropTemplate + WHITE8X8 纯色（对齐原版 Studio）。
local FALLBACK_UI={
 accent={0.25,0.90,0.80,1}, text={0.94,0.96,1.00,1},
 border={0.34,0.44,0.58,1}, input={0.035,0.05,0.08,1},
 button={0.07,0.10,0.15,1}, hover={0.12,0.20,0.28,1},
}
local function uiColors()
 local theme=lab.UITheme
 if theme and type(theme.UI)=="table" then return theme.UI end
 return FALLBACK_UI
end
local BTN_BACKDROP={bgFile="Interface\\Buttons\\WHITE8X8",edgeFile="Interface\\Buttons\\WHITE8X8",edgeSize=1}
local function uiButtonPaint(item,hover)
 local c=uiColors()
 if type(item.SetBackdrop)=="function" then pcall(item.SetBackdrop,item,BTN_BACKDROP) end
 if type(item.SetBackdropColor)=="function" then pcall(item.SetBackdropColor,item,unpack(hover and c.hover or c.button)) end
 if type(item.SetBackdropBorderColor)=="function" then pcall(item.SetBackdropBorderColor,item,unpack(hover and c.accent or c.border)) end
end
local function uiInputPaint(item,focus)
 local c=uiColors()
 if type(item.SetBackdrop)=="function" then pcall(item.SetBackdrop,item,BTN_BACKDROP) end
 if type(item.SetBackdropColor)=="function" then pcall(item.SetBackdropColor,item,unpack(c.input)) end
 if type(item.SetBackdropBorderColor)=="function" then pcall(item.SetBackdropBorderColor,item,unpack(focus and c.accent or c.border)) end
end
local function uiFontString(item)
 if type(item.GetFontString)=="function" then local ok,fs=pcall(item.GetFontString,item); if ok and fs then return fs end end
 return item.Text
end
local function uiTextPaint(item,color,size)
 local fs=uiFontString(item)
 if fs and type(fs.SetTextColor)=="function" then pcall(fs.SetTextColor,fs,unpack(color or uiColors().text)) end
 if fs and size then setFontSize(fs,size) end
end
-- 关键修复：BackdropTemplate 不自动创建 Text FontString，真实客户端按钮文字为空。
-- 显式创建居中 FontString 并接管 SetText/GetText，兼容测试 mock 预置 Text 的情况。
local function uiEnsureText(item,size)
 -- 单一文字层：先隐藏模板内建 Text，避免与自建 FontString 双重渲染成"重影"。
 local builtin=item.Text
 local fs
 if type(item.CreateFontString)=="function" then
  local ok,created=pcall(item.CreateFontString,item,nil,"OVERLAY","GameFontHighlight")
  if ok and created then
   if type(created.SetPoint)=="function" then pcall(created.SetPoint,created,"CENTER",item,"CENTER",0,0) end
   if type(created.SetJustifyH)=="function" then pcall(created.SetJustifyH,created,"CENTER") end
   if type(created.SetJustifyV)=="function" then pcall(created.SetJustifyV,created,"CENTER") end
   item.Text=created; fs=created
  end
 end
 if builtin and builtin~=fs and type(builtin.Hide)=="function" then pcall(builtin.Hide,builtin) end
 if not fs then fs=uiFontString(item) end
 if fs then
  setFontSize(fs,size or 14,true)
  if type(fs.SetTextColor)=="function" then pcall(fs.SetTextColor,fs,unpack(uiColors().text)) end
 end
 -- 仍调用 rawSetText 兼容既有 mock；内建 Text 已 Hide，不会双重渲染。
 local rawSetText=item.SetText
 item.GetFontString=function(self) return self.Text end
 item.SetText=function(self,value)
  if type(rawSetText)=="function" then pcall(rawSetText,self,value) end
  self.value=value
  local target=self.Text
  if target and type(target.SetText)=="function" then pcall(target.SetText,target,value or "") end
 end
 item.GetText=function(self) return self.value end
 return fs
end
local function uiButton(parent,text,x,y,w,fn,size,h)
 local item=CreateFrame("Button",nil,parent,"BackdropTemplate")
 item:SetSize(w,h or 28); item:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 uiButtonPaint(item,false)
 uiEnsureText(item,size or 14)
 item:SetText(text)
 uiTextPaint(item,nil,size or 14)
 item:SetScript("OnEnter",function(self) uiButtonPaint(self,true); uiTextPaint(self,uiColors().accent) end)
 item:SetScript("OnLeave",function(self) uiButtonPaint(self,false); uiTextPaint(self,nil) end)
 item:SetScript("OnClick",fn)
 return item
end
local function uiInput(parent,x,y,w,size)
 local item=CreateFrame("EditBox",nil,parent,"BackdropTemplate")
 item:SetSize(w,28); item:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 item:SetAutoFocus(false); uiInputPaint(item,false)
 if type(item.SetTextColor)=="function" then pcall(item.SetTextColor,item,unpack(uiColors().text)) end
 setFontSize(item,size or 14)
 item:SetScript("OnEditFocusGained",function(self) uiInputPaint(self,true) end)
 item:SetScript("OnEditFocusLost",function(self) uiInputPaint(self,false) end)
 return item
end
local function hudAnchors()
 return {TOP="TOP",TOPLEFT="TOPLEFT",TOPRIGHT="TOPRIGHT",LEFT="LEFT",CENTER="CENTER",RIGHT="RIGHT",BOTTOM="BOTTOM",BOTTOMLEFT="BOTTOMLEFT",BOTTOMRIGHT="BOTTOMRIGHT"}
end
function M.cleanHUDPrefs(raw)
 raw=public(raw,"table")
 local p={version=2,visible=true,locked=false,point="BOTTOMRIGHT",relativePoint="BOTTOMRIGHT",x=-24,y=24}
 if not raw then return p end
 local value=public(raw.visible,"boolean"); if value~=nil then p.visible=value end
 local version=public(raw.version,"number")
 if version and version>=2 then
  value=public(raw.locked,"boolean"); if value~=nil then p.locked=value end
 else
  -- 旧版 HUD 默认锁定过位置；迁移一次，避免升级后用户无法拖动。
  p.locked=false
 end
 local anchors=hudAnchors()
 value=public(raw.point,"string"); if anchors[value] then p.point=value end
 value=public(raw.relativePoint,"string"); if anchors[value] then p.relativePoint=value end
 value=public(raw.x,"number"); if value and value==value and value>-10000 and value<10000 then p.x=value end
 value=public(raw.y,"number"); if value and value==value and value>-10000 and value<10000 then p.y=value end
 return p
end
local function persistHUD()
 if not M.db or not M.hudPrefs then return false end
 M.db.dispatchHUD=M.hudPrefs
 return true
end
function M.setHUDVisible(visible)
 visible=public(visible,"boolean")
 if visible==nil then return false,"HUD显示设置无效" end
 if not M.hudPrefs then M.hudPrefs=M.cleanHUDPrefs(nil) end
 M.hudPrefs.visible=visible; persistHUD()
 if M.ensureHUD then M.ensureHUD() end
 if M.hud then if visible then M.hud:Show() else M.hud:Hide() end end
 if M.refreshPanel then M.refreshPanel(visible and "游戏内启停 HUD 已显示" or "游戏内启停 HUD 已隐藏") end
 return true
end
function M.setHUDLocked(locked)
 locked=public(locked,"boolean")
 if locked==nil then return false,"HUD锁定设置无效" end
 if not M.hudPrefs then M.hudPrefs=M.cleanHUDPrefs(nil) end
 M.hudPrefs.locked=locked; persistHUD()
 if M.refreshHUD then M.refreshHUD() end
 if M.refreshPanel then M.refreshPanel(locked and "HUD位置已锁定" or "HUD可拖动；拖至目标位置后重新锁定") end
 return true
end
function M.resetHUDPosition()
 if not M.hud or not M.hudPrefs then return false,"HUD尚未创建" end
 M.hudPrefs.point="BOTTOMRIGHT"; M.hudPrefs.relativePoint="BOTTOMRIGHT"; M.hudPrefs.x=-24; M.hudPrefs.y=24
 M.hud:ClearAllPoints(); M.hud:SetPoint("BOTTOMRIGHT",UIParent,"BOTTOMRIGHT",-24,24); persistHUD()
 if M.refreshHUD then M.refreshHUD() end
 return true
end
function M.startFromHUD()
 local ok,reason=M.openGate()
 if M.refreshPanel then M.refreshPanel(ok and M.openGateMessage() or reason) end
 return ok,reason
end
function M.stopFromHUD()
 if not M.state then return false,"游戏端控制尚未初始化" end
 local ok,reason=M.set("intent",false)
 if M.refreshPanel then M.refreshPanel(ok and "运行意图已撤销，门禁已关闭" or reason) end
 return ok,reason
end
function M.ensureHUD()
 if M.hud or type(CreateFrame)~="function" or not UIParent then return M.hud end
 if not M.hudPrefs then M.hudPrefs=M.cleanHUDPrefs(nil) end
 local hud=CreateFrame("Frame","TEF10DispatchHUD",UIParent)
 -- HUD 尺寸持续精简：360×152 → 300×150 → 240×104 → 176×72 → 116×58。
 -- 仅保留【启停】【设置】两按钮，按钮各 48px 宽紧贴文字；状态行精简为短码；位置、门禁、派发路径不变。
 local HUD_W,HUD_H=116,58
 M.hud=hud; hud:SetSize(HUD_W,HUD_H); hud:SetFrameStrata("HIGH"); hud:SetMovable(true); hud:EnableMouse(true); hud:SetClampedToScreen(true)
 hud:SetPoint(M.hudPrefs.point or "BOTTOMRIGHT",UIParent,M.hudPrefs.relativePoint or "BOTTOMRIGHT",M.hudPrefs.x or -24,M.hudPrefs.y or 24)
 local background=hud:CreateTexture(nil,"BACKGROUND")
 if background and type(background.SetAllPoints)=="function" and type(background.SetColorTexture)=="function" then
  background:SetAllPoints(hud); background:SetColorTexture(0.025,0.055,0.085,0.94)
 end
 if type(hud.CreateTexture)=="function" then
  for _,edge in ipairs({
   {"TOPLEFT","TOPLEFT",0,0,HUD_W,2},{"BOTTOMLEFT","BOTTOMLEFT",0,0,HUD_W,2},
   {"TOPLEFT","TOPLEFT",0,0,2,HUD_H},{"TOPRIGHT","TOPRIGHT",0,0,2,HUD_H},
  }) do
   local texture=hud:CreateTexture(nil,"BORDER")
   if texture and type(texture.SetSize)=="function" and type(texture.SetPoint)=="function" and type(texture.SetColorTexture)=="function" then
    texture:SetSize(edge[5],edge[6]); texture:SetPoint(edge[1],hud,edge[2],edge[3],edge[4]); texture:SetColorTexture(0.22,0.31,0.4,0.98)
   end
  end
 end
 local function hudLabel(text,x,y,width)
  local item=label(hud,text,x,y,width)
  if type(item.SetTextColor)=="function" then item:SetTextColor(0.94,0.96,0.99,1) end
  return item
 end
 -- 紧凑布局：标题 y=-4 / 状态 y=-18 / 按钮 y=-32；状态行用 3 字短码避免窄 HUD 溢出。
 -- 完整口径仍在设置页；"状态不代表已派发"的语义由短码（放行中/待战斗/闭门中/已停止等）保留。
 M.hudTitle=hudLabel("派发控制",6,-4,HUD_W-12); setFontSize(M.hudTitle,11)
 M.hudState=hudLabel("状态未知",6,-18,HUD_W-12); setFontSize(M.hudState,11)
 local function hudButton(text,x,width,callback)
  return uiButton(hud,text,x,-32,width,callback,11,20)
 end
 -- 启停：单一按钮按当前状态切换。运行中（有意图）→ 停止；否则 → 开门启动。
 -- 两按钮各 48px，间距 4px；右边缘 106，距 116 宽边框留 10px，不再有大片空隙。
 M.hudToggle=hudButton("启停",6,48,function()
  local snap=M.snapshot and M.snapshot()
  if snap and snap.intent then M.stopFromHUD() else M.startFromHUD() end
 end)
 M.hudSettings=hudButton("设置",58,48,function() M.openPanel() end)
 -- 兼容别名：既有测试与外部引用 hudStart/hudStop 指向同一启停按钮。
 M.hudStart=M.hudToggle; M.hudStop=M.hudToggle
 local dragHandle=CreateFrame("Frame",nil,hud)
 M.hudDragHandle=dragHandle
 dragHandle:SetSize(HUD_W,18); dragHandle:SetPoint("TOPLEFT",hud,"TOPLEFT",0,0); dragHandle:EnableMouse(true); dragHandle:RegisterForDrag("LeftButton")
 dragHandle:SetScript("OnDragStart",function()
  if M.hudPrefs and not M.hudPrefs.locked then hud:StartMoving() end
 end)
 dragHandle:SetScript("OnDragStop",function()
  hud:StopMovingOrSizing()
  if not M.hudPrefs then return end
  local point,_,relativePoint,x,y
  if type(hud.GetPoint)=="function" then point,_,relativePoint,x,y=hud:GetPoint(1) end
  local clean=M.cleanHUDPrefs({point=point,relativePoint=relativePoint,x=x,y=y})
  M.hudPrefs.point=clean.point; M.hudPrefs.relativePoint=clean.relativePoint; M.hudPrefs.x=clean.x; M.hudPrefs.y=clean.y
  persistHUD(); M.refreshHUD()
 end)
 if M.hudPrefs.visible then hud:Show() else hud:Hide() end
 M.refreshHUD()
 return hud
end
function M.refreshHUD(message)
 if not M.state or not M.hud then return end
 local s=M.state
 local stateText
 -- 3 字短码，不用「X：YYYY」长句式；完整口径仍在设置页。
 if not s.permission then stateText="无许可"
 elseif not s.signal then stateText="无信号"
 elseif s.mode=="stop" then stateText="模式停"
 elseif not s.intent then stateText="已停止"
 elseif s.gate==1 then stateText="放行中"
 elseif s.gate==2 then stateText="待战斗"
 else stateText="闭门中" end
 M.hudState:SetText(stateText)
 local lockText=M.hudPrefs and M.hudPrefs.locked and " · 已锁" or ""
 if M.hudTitle then M.hudTitle:SetText("派发控制"..lockText) end
end
function M.buildInline(parent)
 if not parent or not M.state then return nil end
 if M.inlineRoot then M.inlineRoot:Show(); M.refreshPanel(); return M.inlineRoot end
 local root=CreateFrame("Frame",nil,parent); root:SetSize(712,430); root:SetPoint("TOPLEFT",parent,"TOPLEFT",24,-224); M.inlineRoot=root; M.panel=root
 local function button(text,x,y,w,fn)
  return uiButton(root,text,x,y,w,fn,14,28)
 end
 local function checkbox(text,key,x,y)
  local item=CreateFrame("CheckButton",nil,root,"InterfaceOptionsCheckButtonTemplate")
  item:SetPoint("TOPLEFT",root,"TOPLEFT",x,y); item.Text:SetText(text)
  setFontSize(item.Text,14)
  if type(item.Text.SetTextColor)=="function" then pcall(item.Text.SetTextColor,item.Text,unpack(uiColors().text)) end
  item:SetScript("OnClick",function(self)
   local ok,reason=M.set(key,self:GetChecked()==true); M.refreshPanel(ok and "控制已保存" or reason)
  end)
  M.panelChecks=M.panelChecks or {}; M.panelChecks[key]=item; return item
 end
 M.panelStatus=label(root,"",0,-4,700)
 M.panelDetails=label(root,"",0,-54,700)
 checkbox("允许 TEK 派发","permission",0,-80)
 checkbox("输出 Format 10 AP 信号","signal",280,-80)
 checkbox("自动启动（自动模式）","autoStart",0,-108)
 button("切换运行模式",280,-108,132,function()
  local order={"auto","manual","stop","semi"}; local i=1
  for n,v in ipairs(order) do if M.state.mode==v then i=n end end
  local ok,reason=M.set("mode",order[i%#order+1]); M.refreshPanel(ok and "运行模式已更新" or reason)
 end)
 button("开始派发",0,-140,116,function() M.startFromHUD() end)
 button("停止派发",124,-140,116,function() M.stopFromHUD() end)
 button("打开门禁",248,-140,116,function() local ok,reason=M.openGate(); M.refreshPanel(ok and M.openGateMessage() or reason) end)
 button("关闭门禁",372,-140,116,function() local ok,reason=M.closeGate(); M.refreshPanel(ok and "门禁已关闭，运行意图保留" or reason) end)
 label(root,"派发快捷键（单击输入框后按键；可带 Ctrl、Alt 或 Shift）",0,-176,700)
 M.panelKeys={}
 local entries={{"启停","intent",0},{"开门","open",240},{"关门","close",480}}
 for _,entry in ipairs(entries) do
  local title,name,x=unpack(entry); label(root,title,x,-198,70)
  local edit=uiInput(root,x,-218,132,14)
  edit:SetScript("OnKeyDown",function(self,key)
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
  local saveButton=button("保存",x+140,-218,68,function()
   local ok,reason=M.setKey(name,edit:GetText()); M.refreshPanel(ok and reason or "未更改："..tostring(reason))
  end)
  M.panelKeys[name]=edit
 end
 label(root,"半自动触发键（仅限未绑定的字母、数字或 F1–F12）",0,-254,390)
 local semiEdit=uiInput(root,0,-276,104,14)
 semiEdit:SetScript("OnKeyDown",function(self,key)
  if type(self.SetPropagateKeyboardInput)~="function" then M.refreshPanel("客户端不支持安全按键捕获"); return end
  self:SetPropagateKeyboardInput(false)
  if key=="ESCAPE" then self:ClearFocus(); return end
  if key=="CTRL" or key=="ALT" or key=="SHIFT" or key=="LCTRL" or key=="RCTRL" or key=="LALT" or key=="RALT" or key=="LSHIFT" or key=="RSHIFT" then return end
  self:SetText(key); self:ClearFocus()
 end)
 M.panelSemiKey=semiEdit
 M.panelSemiSave=button("保存",112,-276,68,function() local ok,reason=M.setSemiKey(semiEdit:GetText()); M.refreshPanel(ok and reason or "未更改："..tostring(reason)) end)
 M.panelSemiClear=button("清除",188,-276,68,function() local ok,reason=M.setSemiKey(""); M.refreshPanel(ok and reason or "未更改："..tostring(reason)) end)
 label(root,"按下触发一次；抬起后250毫秒宽限，不覆盖游戏绑定。",272,-280,420)
 M.panelHUDCheck=checkbox("显示游戏内启停 HUD","hudVisible",0,-316)
 -- HUD显示设置不进入运行控制协议，也不改变派发意图或门禁。
 M.panelHUDCheck:SetScript("OnClick",function(self)
  local ok,reason=M.setHUDVisible(self:GetChecked()==true); M.refreshPanel(ok and "HUD显示设置已保存" or reason)
 end)
 M.panelHUDLock=button("锁定 HUD 位置",280,-316,128,function()
  local locked=not (M.hudPrefs and M.hudPrefs.locked)
  local ok,reason=M.setHUDLocked(locked); M.refreshPanel(ok and (locked and "HUD位置已锁定" or "HUD可拖动") or reason)
 end)
 button("恢复默认 HUD 位置",416,-316,176,function() local ok,reason=M.resetHUDPosition(); M.refreshPanel(ok and "HUD已移至右下角默认位置" or reason) end)
 M.panelMessage=label(root,"",0,-354,700)
 label(root,"状态只表明游戏端意图与门禁；实际派发仍需有效AP、新鲜数据、前台及输入保护复核。",0,-388,700)
 M.refreshPanel(); return root
end
function M.openPanel()
 if not M.state then print("TEF Format 10：游戏端控制尚未初始化。"); return false end
 if lab.ObservationPanel and lab.ObservationPanel.open then return lab.ObservationPanel.open("controls") end
 print("TEF Format 10：运行设置页不可用。"); return false
end
function M.refreshPanel(message)
 if M.state then
  for key,check in pairs(M.panelChecks or {}) do
   local value=key=="hudVisible" and M.hudPrefs and M.hudPrefs.visible or M.state[key]==true
   check:SetChecked(value==true)
  end
  for name,edit in pairs(M.panelKeys or {}) do
   if type(edit.HasFocus)~="function" or not edit:HasFocus() then edit:SetText(M.state[keyFields[name]] or "") end
  end
  if M.panelSemiKey and (type(M.panelSemiKey.HasFocus)~="function" or not M.panelSemiKey:HasFocus()) then M.panelSemiKey:SetText(M.state.semiKey or "") end
  local modeName=({auto="自动",manual="手动",stop="停止",semi="半自动"})[M.state.mode] or "未知"
  local gateName=({[0]="关闭",[1]="放行",[2]="等待战斗"})[M.state.gate] or "未知"
  local status=string.format("模式：%s · 意图：%s · 门禁：%s · 游戏端许可：%s · AP信号：%s",
   modeName,M.state.intent and "开启" or "关闭",gateName,M.state.permission and "开启" or "关闭",M.state.signal and "开启" or "关闭")
  local semiStatus=M.state.semiKey=="" and "未设置" or M.semiKeyReady and "可用" or (M.semiKeyReason or "绑定状态未知")
  if M.panelStatus then M.panelStatus:SetText(status) end
  if M.panelDetails then M.panelDetails:SetText("启停 "..(M.state.intentKey~="" and M.state.intentKey or "未设置")..
   " · 开门 "..(M.state.openKey~="" and M.state.openKey or "未设置").." · 关门 "..(M.state.closeKey~="" and M.state.closeKey or "未设置")..
   " · 半自动 "..(M.state.semiKey~="" and M.state.semiKey or "未设置").."（"..semiStatus.."） · "..
   (M.keyStatus or (M.pendingKeys and "快捷键待应用" or "快捷键已应用"))) end
  if M.panelMessage then M.panelMessage:SetText(message or "") end
  if M.panelHUDLock then M.panelHUDLock:SetText(M.hudPrefs and M.hudPrefs.locked and "解锁 HUD 位置" or "锁定 HUD 位置") end
 end
 if M.hud then M.refreshHUD(message) end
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
  if s.gate==2 and s.mode=="manual" then
   M.set("gate",s.intent and s.permission and s.signal and 1 or 0)
  elseif s.gate==2 then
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
  local ok,reason=M.openGate(); print("TEF Format 10："..(ok and M.openGateMessage() or reason)); return
 end
 if action=="gate" and key=="close" then
  local ok,reason=M.closeGate(); print("TEF Format 10："..(ok and "派发门禁已关闭，运行意图保留。" or reason)); return
 end
 print("TEF Format 10：control status|permission on/off|signal on/off|mode auto/manual/stop/semi|autostart on/off|intent on/off/toggle|gate open/close|bind intent/open/close 按键|unbind intent/open/close|semi 按键")
end
function M.hudCommand(args)
 local action=tostring(args or ""):match("^%s*(%S*)") or ""
 if action=="show" then local ok,reason=M.setHUDVisible(true); print("TEF Format 10："..(ok and "游戏内启停 HUD 已显示。" or reason)); return ok,reason end
 if action=="hide" then local ok,reason=M.setHUDVisible(false); print("TEF Format 10："..(ok and "游戏内启停 HUD 已隐藏。" or reason)); return ok,reason end
 if action=="toggle" then local visible=not (M.hudPrefs and M.hudPrefs.visible); local ok,reason=M.setHUDVisible(visible); print("TEF Format 10："..(ok and (visible and "游戏内启停 HUD 已显示。" or "游戏内启停 HUD 已隐藏。") or reason)); return ok,reason end
 if action=="lock" or action=="unlock" then
  local locked=action=="lock"; local ok,reason=M.setHUDLocked(locked)
  print("TEF Format 10："..(ok and (locked and "HUD位置已锁定。" or "HUD已解锁，可拖动顶部标题移动。") or reason)); return ok,reason
 end
 if action=="reset" then local ok,reason=M.resetHUDPosition(); print("TEF Format 10："..(ok and "HUD已恢复右下角默认位置。" or reason)); return ok,reason end
 local visible=M.hudPrefs and M.hudPrefs.visible
 local locked=M.hudPrefs and M.hudPrefs.locked
 print("TEF Format 10：启停 HUD "..(visible and "显示" or "隐藏").." · 位置"..(locked and "已锁定" or "可拖动").."。命令：runtime hud show|hide|toggle|lock|unlock|reset")
end
for _,pair in ipairs({{"TEF10_TOGGLE_INTENT","intent"},{"TEF10_OPEN_GATE","open"},{"TEF10_CLOSE_GATE","close"}}) do
 _G["BINDING_NAME_"..pair[1]]=pair[2]=="intent" and "TEF Next：切换派发意图" or pair[2]=="open" and "TEF Next：打开派发门禁" or "TEF Next：关闭派发门禁"
end
_G.BINDING_HEADER_TEF_NEXT="TEF Next"
_G.TEF10_RuntimeControlHotkey=function(action,state) M.hotkey(action,state) end
return M
