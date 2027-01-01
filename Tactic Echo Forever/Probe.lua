-- 独立公开状态信号：游戏端只输出观察帧，是否派发由桌面端运行模式决定；不得与旧实验信号源同时显示。
local _,lab=...
local frame=CreateFrame("Frame",nil,UIParent)
frame:SetFrameStrata("TOOLTIP"); frame:EnableMouse(false); frame:Hide()
local cells,previous,borderTextures={},{},{}
local BORDER_COLORS={open={0,1,0.25,1},waiting={1,0.65,0,1},closed={0.45,0.45,0.45,1}}
local borderState=nil
local function paintBorder()
 local rc=lab.RuntimeControls; local s=rc and rc.state
 local name=not s and "closed" or (s.intent and s.gate==1 and "open") or (s.intent and s.gate==2 and "waiting") or "closed"
 if name==borderState then return end
 borderState=name
 local c=BORDER_COLORS[name]
 for _,t in ipairs(borderTextures) do t:SetColorTexture(c[1],c[2],c[3],c[4]) end
end
local session=math.random(1,2147483647)
local sequence,elapsed,lifecycleTime=0,0,0
local function actions(payload)
 local catalog=lab.ActionCatalog
 if not catalog then return end
 if catalog.dirty then
  local ok=pcall(catalog.refresh)
  if not ok then catalog.available=false; catalog.dirty=false end
 end
 for i=0,11 do payload[929+i]=0; payload[941+i]=0 end
 for i=0,95 do
  local row=catalog.available and catalog.buttons and catalog.buttons[i+1]
  local id=row and row.id or 0
  local base=160+i*8
  payload[base+1]=id%256; payload[base+2]=math.floor(id/256)%256; payload[base+3]=math.floor(id/65536)%256
  payload[base+4]=row and row.token or 0
  if row and row.macro and id>0 then local k=929+math.floor(i/8); payload[k]=payload[k]+2^(i%8) end
  if row and row.item and id>0 then local k=941+math.floor(i/8); payload[k]=payload[k]+2^(i%8) end
 end
 payload[953]=184; payload[954]=catalog.revision or 0; payload[955]=catalog.available and 1 or 0
 for i=0,23 do payload[2101+i]=0 end
 local learned={}
 for _,row in ipairs(catalog.rows or {}) do if row.learned~=nil then learned[row.id]=row.learned end end
 for i=0,95 do
  local row=catalog.available and catalog.buttons and catalog.buttons[i+1]
  local value=row and not row.item and row.id and learned[row.id]
  local code=value==true and 1 or value==false and 2 or 0
  local index=2101+math.floor(i/4); payload[index]=payload[index]+code*4^(i%4)
 end
 payload[2125]=catalog.available and 1 or 0
end
local function positive(value)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~="number" or value~=value or value<=0 or value==math.huge then return nil end
 return value
end
-- 物理像素转 UI 单位：暴雪 PixelUtil 的 factor 为 768/物理高度且不含 UI 缩放，
-- 完整换算为 像素 * factor / 有效缩放；原生接口缺失时按公开物理高度兜底。
-- 未知或 Secret 一律阻断，不以默认值猜测几何。
local function uiUnitsForPixels(pixels)
 if type(issecretvalue)~="function" then return nil end
 local okScale,scale=pcall(UIParent.GetEffectiveScale,UIParent)
 scale=okScale and positive(scale) or nil
 if not scale then return nil end
 local factor
 if PixelUtil and type(PixelUtil.GetPixelToUIUnitFactor)=="function" then
  local ok,value=pcall(PixelUtil.GetPixelToUIUnitFactor)
  factor=ok and positive(value) or nil
 end
 if not factor then
  if type(GetPhysicalScreenSize)~="function" then return nil end
  local okSize,_,height=pcall(GetPhysicalScreenSize)
  height=okSize and positive(height) or nil
  factor=height and 768/height or nil
 end
 if not factor then return nil end
 return positive(pixels*factor/scale)
end
local function legacyLoaded()
 local fn=C_AddOns and C_AddOns.IsAddOnLoaded or IsAddOnLoaded
 if type(fn)~="function" then return nil end
 local ok,value=pcall(fn,"TEF_State_Lab")
 if not ok or type(issecretvalue)~="function" then return nil end
 local checked,secret=pcall(issecretvalue,value)
 if not checked or secret~=false or type(value)~="boolean" then return nil end
 return value
end
-- 仅当 Ctrl 状态为公开确定的 true 时才认定修饰键生效；未知、Secret 或接口缺失一律阻断点击，防止误触。
local function ctrlConfirmed()
 if type(IsControlKeyDown)~="function" or type(issecretvalue)~="function" then return false end
 local ok,value=pcall(IsControlKeyDown)
 if not ok then return false end
 local checked,secret=pcall(issecretvalue,value)
 return checked and secret==false and value==true
end
local function stop(message)
 frame:Hide(); frame:SetScript("OnUpdate",nil)
 if lab.Performance and lab.Performance.active then lab.Performance.stop() end
 if message then print("Tactic Echo Forever："..message) end
end
local function measured(name,fn,...)
 if lab.Performance then return lab.Performance.measure(name,fn,...) end
 return fn(...)
end
local function start(mode)
 if legacyLoaded()~=false then stop("旧版插件仍加载或状态未知；请先关闭旧版插件并重载。") return end
 local cell=uiUnitsForPixels(1)
 local originX=uiUnitsForPixels(20)
 local originY=uiUnitsForPixels(20)
 local border=uiUnitsForPixels(1)
 if not cell or not originX or not originY or not border then stop("无法确认像素缩放。") return end
 frame:ClearAllPoints(); frame:SetPoint("TOPLEFT",UIParent,"TOPLEFT",originX,-originY)
 frame:SetSize(160*cell,16*cell)
 frame:EnableMouse(true)
 local edges={
  {"BOTTOMLEFT","TOPLEFT",0,border,160*cell,border},
  {"TOPLEFT","BOTTOMLEFT",0,-border,160*cell,border},
  {"TOPRIGHT","TOPLEFT",-border,0,border,16*cell},
  {"TOPLEFT","TOPRIGHT",border,0,border,16*cell},
 }
 for i,e in ipairs(edges) do
  local t=borderTextures[i]
  if not t then t=frame:CreateTexture(nil,"BORDER"); borderTextures[i]=t end
  t:ClearAllPoints(); t:SetPoint(e[1],frame,e[2],e[3],e[4]); t:SetSize(e[5],e[6])
 end
 borderState=nil; paintBorder()
 frame:SetScript("OnMouseDown",function(_,button)
  if not ctrlConfirmed() then return end
  local rc=lab.RuntimeControls; if not rc then return end
  if button=="LeftButton" then
   local snap=rc.snapshot and rc.snapshot()
   if snap and snap.intent then rc.stopFromHUD() else rc.startFromHUD() end
  elseif button=="RightButton" then
   rc.openPanel()
  end
 end)
 for i=0,2559 do
  local t=cells[i+1] or frame:CreateTexture(nil,"ARTWORK"); cells[i+1]=t
  t:ClearAllPoints(); t:SetPoint("TOPLEFT",frame,"TOPLEFT",(i%160)*cell,-math.floor(i/160)*cell); t:SetSize(cell,cell)
 end
 if lab.Format10Aura then lab.Format10Aura.layout(frame,cell,mode==1) end
 if lab.Format10Dispel then lab.Format10Dispel.layout(frame,cell,mode==1) end
 if lab.Format10CDM then lab.Format10CDM.layout(frame,cell,mode==1) end
 if lab.Format10Resources then lab.Format10Resources.layout(frame,cell,mode==1) end
 if lab.Format10Casts then lab.Format10Casts.layout(frame,cell,mode==1) end
 if lab.Format10Actions then lab.Format10Actions.layout(frame,cell,mode==1) end
 if lab.Format10Arcane then lab.Format10Arcane.layout(frame,cell,mode==1) end
 if lab.Format10Environment then lab.Format10Environment.reset() end
 if lab.Performance then lab.Performance.setMode(mode==1 and "PUBLIC_READONLY" or "SIMULATED") end
 local payload={}; for i=1,2560 do payload[i]=mode==0 and (i-1)%256 or 0 end
 payload[2232]=255 -- 零基2231：奥冲诊断码缺省未知，由 Format10Arcane.write 覆盖
 payload[2233]=255 -- 零基2232：奥冲原生按钮数缺省未知，由 Format10Arcane.write 覆盖
 frame:SetScript("OnUpdate",function(_,dt)
  if legacyLoaded()~=false then stop("检测到旧版插件，已停止。") return end
  elapsed=elapsed+dt; lifecycleTime=lifecycleTime+dt; if elapsed<0.05 then return end; elapsed=0
  local performance=lab.Performance; local frameStarted=performance and performance.frameStart()
  sequence=sequence+1
  if sequence>4294967295 then stop("序号耗尽，请重新开始。") return end
  if mode==1 then
   if lab.RuntimeControls then lab.RuntimeControls.update() end
   local values=measured("公开基础状态采集",lab.Format10PublicState.collect)
   for i=1,9 do payload[18+i]=values[i] end
   payload[28]=161 -- 零基27：公开状态布局标记
   measured("动作栏目录序列化",actions,payload)
   if lab.Format10AutoAttack then measured("自动攻击图标采集",lab.Format10AutoAttack.update) end
   if lab.Format10Assets then measured("资源目录刷新",lab.Format10Assets.update) end
   if lab.Format10Aura then measured("光环观察帧",lab.Format10Aura.write,payload) end
   if lab.Format10CDM then measured("CDM观察帧",lab.Format10CDM.write,payload,0.05) end
   if lab.Format10Environment then measured("环境观察帧",lab.Format10Environment.write,payload) end
   if lab.Format10Resources then measured("资源状态观察帧",lab.Format10Resources.update,0.05) end
   if lab.Format10Casts then measured("施法事件观察帧",lab.Format10Casts.update) end
   if lab.Format10Actions then measured("动作状态观察帧",lab.Format10Actions.update,0.05); measured("动作状态序列化",lab.Format10Actions.write,payload) end
   if lab.Format10Arcane then measured("奥术状态观察帧",lab.Format10Arcane.update,0.05); measured("奥术诊断序列化",lab.Format10Arcane.write,payload) end
   if lab.Format10Names then measured("名称观察序列化",lab.Format10Names.write,payload) end
   if lab.Format10Events then measured("事件观察序列化",lab.Format10Events.write,payload) end
   if lab.Format10Dispel then measured("可驱散观察序列化",lab.Format10Dispel.write,payload) end
   if lab.Format10Lifecycle then
    measured("停止宏与读条身份采集",lab.Format10Lifecycle.update,lifecycleTime)
    measured("停止宏与读条序列化",lab.Format10Lifecycle.write,payload)
   end
   if lab.Format10AutoAttack then measured("自动攻击图标序列化",lab.Format10AutoAttack.write,payload) end
   if lab.Format10ComboPoints then
    measured("连击点公开状态采集",lab.Format10ComboPoints.update)
    measured("连击点公开状态序列化",lab.Format10ComboPoints.write,payload)
   end
   if lab.Format10ActionIcons then measured("动作图标序列化",lab.Format10ActionIcons.write,payload) end
   if lab.RuntimeControls then measured("运行控制序列化",lab.RuntimeControls.write,payload) end
  end
  local bytes=measured("Format 10 编码",lab.Format10Codec.encode,payload,session,sequence,1,mode,1)
  if not bytes then stop("模拟帧编码失败。") return end
  local changed=0
  for i=1,2560 do
   local value=bytes[i]
   if previous[i]~=value then
    local r,g,b
    if lab.Format10Codec.visual[i-1] then r,g,b=121,147,119 else r,g,b=lab.Format10Codec.color(value) end
    cells[i]:SetColorTexture(r/255,g/255,b/255,1); previous[i]=value
    changed=changed+1
   end
  end
  paintBorder()
  if performance then performance.frameEnd(frameStarted,changed) end
 end)
 frame:Show(); print(mode==0 and "Tactic Echo Forever：模拟帧已显示，不包含真实状态或输入。" or "Tactic Echo Forever：公开状态观察帧已启动（Ctrl+左键启停、Ctrl+右键运行设置）；派发由桌面端运行模式决定。")
end
SLASH_TEFFORMAT10PROBE1="/tef10probe"
SlashCmdList.TEFFORMAT10PROBE=function(message)
 if message=="start" then start(0) elseif message=="live" then start(1) elseif message=="stop" then stop("已关闭。")
 elseif message=="settings" and lab.ObservationPanel then lab.ObservationPanel.open("overview")
 elseif message=="runtime" and lab.RuntimeControls then lab.RuntimeControls.openPanel()
 elseif (message=="obsui" or message=="observations") and lab.ObservationPanel then lab.ObservationPanel.open("aura")
 elseif message=="cdmui" and lab.ObservationPanel then lab.ObservationPanel.open("cdm")
 elseif message:match("^cdm%s") and lab.Format10CDM then lab.Format10CDM.command(message:match("^cdm%s+(.+)$") or "")
 elseif message=="aura retry" and lab.Format10Aura then
  lab.Format10Aura.retry(); print("Tactic Echo Forever：原生光环配置已重置；下个采集周期会在脱战时重试。")
 elseif message=="spellbook status" and lab.SpellbookCatalog then
  local status=lab.SpellbookCatalog.snapshot()
  print("Tactic Echo Forever：法术书 "..tostring(status.status).." · 职业 "..tostring(status.class or "未知").." · 条目 "..tostring(status.count).." · "..tostring(status.reason))
 elseif message:match("^perf%s") and lab.Performance then
  lab.Performance.command(message:match("^perf%s+(.+)$") or "")
 elseif message:match("^aura%s") and lab.Format10CDM then lab.Format10CDM.auraCommand(message:match("^aura%s+(.+)$") or "")
 elseif message:match("^control%s") and lab.RuntimeControls then lab.RuntimeControls.command(message:match("^control%s+(.+)$") or "")
 else print("Tactic Echo Forever：AP 条 Ctrl+左键启停、Ctrl+右键运行设置。命令：/tef10probe start、live、stop、settings、obsui、cdmui、runtime（运行设置）、cdm list、aura list、aura retry、spellbook status、perf start|stop|status 或 control status。") end
end
frame:RegisterEvent("PLAYER_LOGIN")
for _,event in ipairs({"PLAYER_TARGET_CHANGED","PLAYER_LEAVING_WORLD","PLAYER_ENTERING_WORLD","PLAYER_REGEN_ENABLED","UNIT_SPELLCAST_SENT","UNIT_SPELLCAST_START","UNIT_SPELLCAST_STOP","UNIT_SPELLCAST_SUCCEEDED","UNIT_SPELLCAST_FAILED","UNIT_SPELLCAST_FAILED_QUIET","UNIT_SPELLCAST_INTERRUPTED","UNIT_SPELLCAST_CHANNEL_START","UNIT_SPELLCAST_CHANNEL_STOP","UNIT_SPELLCAST_INTERRUPTIBLE","UNIT_SPELLCAST_NOT_INTERRUPTIBLE","ACTIONBAR_SLOT_CHANGED","ACTIONBAR_PAGE_CHANGED","SPELLS_CHANGED","UPDATE_BINDINGS","UPDATE_OVERRIDE_ACTIONBAR","UPDATE_BONUS_ACTIONBAR","UPDATE_SHAPESHIFT_FORM","UPDATE_MACROS","PLAYER_EQUIPMENT_CHANGED","BAG_UPDATE_DELAYED","ITEM_DATA_LOAD_RESULT","GET_ITEM_INFO_RECEIVED"}) do pcall(frame.RegisterEvent,frame,event) end
frame:SetScript("OnEvent",function(_,event,...)
 if lab.Format10Casts then lab.Format10Casts.event(event,...) end
 if lab.Format10Events then lab.Format10Events.event(event,...) end
 if event=="PLAYER_LOGIN" then
  if TEF10DB==nil then TEF10DB={} end
  if TEF10ControlsCharacterDB==nil then TEF10ControlsCharacterDB={} end
  if TEF10SpellbookCharacterDB==nil then TEF10SpellbookCharacterDB={} end
  if lab.RuntimeControls then lab.RuntimeControls.initialize(TEF10ControlsCharacterDB) end
  if lab.SpellbookCatalog then lab.SpellbookCatalog.invalidate(); lab.SpellbookCatalog.refresh() end
  start(1)
 elseif event=="PLAYER_REGEN_ENABLED" then
  if lab.RuntimeControls then lab.RuntimeControls.retryKeys() end
  if lab.Format10Aura and lab.Format10Aura.retry then lab.Format10Aura.retry() end
 elseif event=="UPDATE_BINDINGS" then
  if lab.RuntimeControls then lab.RuntimeControls.pendingKeys=true; lab.RuntimeControls.retryKeys(); lab.RuntimeControls.validateSemiKey() end
  if lab.ActionCatalog then lab.ActionCatalog.dirty=true end
  if lab.CDMCatalog then lab.CDMCatalog.invalidate() end
 elseif event=="PLAYER_ENTERING_WORLD" then
  if lab.RuntimeControls then lab.RuntimeControls.worldChanged() end
  if lab.ActionCatalog then lab.ActionCatalog.dirty=true end
  if lab.SpellbookCatalog then lab.SpellbookCatalog.invalidate(); lab.SpellbookCatalog.refresh() end
  if lab.CDMCatalog then lab.CDMCatalog.invalidate() end
 elseif event=="SPELLS_CHANGED" then
  if lab.SpellbookCatalog then lab.SpellbookCatalog.invalidate(); lab.SpellbookCatalog.refresh() end
  if lab.ActionCatalog then lab.ActionCatalog.dirty=true end
  if lab.CDMCatalog then lab.CDMCatalog.invalidate() end
 elseif event=="PLAYER_TARGET_CHANGED" or event=="PLAYER_LEAVING_WORLD" then
  if lab.Format10Environment then lab.Format10Environment.resetTarget() end
  if lab.Format10Resources then lab.Format10Resources.resetTarget() end
  if lab.Format10Actions then lab.Format10Actions.resetTarget() end
  if lab.ActionCatalog then lab.ActionCatalog.dirty=true end
  if lab.CDMCatalog then lab.CDMCatalog.invalidate() end
 elseif lab.ActionCatalog then
  if event=="ITEM_DATA_LOAD_RESULT" or event=="GET_ITEM_INFO_RECEIVED" then lab.ActionCatalog.itemDataLoaded(...) end
  lab.ActionCatalog.dirty=true
  if lab.CDMCatalog then lab.CDMCatalog.invalidate() end
 end
end)
