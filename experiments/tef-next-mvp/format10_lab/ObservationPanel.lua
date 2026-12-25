local _,lab=...
local P={}; lab.ObservationPanel=P
-- 呈现层语义 token：色系对齐原版 TEF Studio（UIComponents.lua theme 表）。
-- 仅供界面绘制；来源质量判定（publicStatus/textQuality）与 Secret 规范化不受影响。
local UI={
 accent={0.25,0.90,0.80,1}, text={0.94,0.96,1.00,1},
 border={0.34,0.44,0.58,1}, input={0.035,0.05,0.08,1},
 -- 按钮冷蓝三态（对齐原版 CreateActionButton：常规/悬停/焦点边框）。
 button={0.07,0.10,0.15,1}, hover={0.12,0.20,0.28,1}, panel={0.055,0.075,0.105,1},
 mark={PUBLIC="●", VISUAL="○", UNKNOWN="◆", STALE="✕", SIMULATED="▲", UNCONFIGURED="▬"},
 -- 语义色 token：形状与文字是主编码，颜色对齐原版状态色（就绪绿/未知琥珀/阻断红/禁用灰）。
 textSecondary={0.70,0.76,0.84,1},
 status={public={0.35,0.82,0.55,1}, visual={0.86,0.65,0.50,1},
   unknown={0.96,0.76,0.36,1}, stale={0.94,0.40,0.42,1},
   simulated={0.66,0.58,0.77,1}, unconfigured={0.70,0.76,0.84,1}},
 space={xs=4, sm=8, md=12, lg=16}, rowHeight=24,
}
P.UI=UI
-- 形状 + 文字双编码：形状仅作视觉辅助，原文案一字不改；UNKNOWN 一律菱形，不伪装真值。
local function qualityMark(text)
 if type(text)~="string" then return UI.mark.UNKNOWN end
 if text:find("过期",1,true) then return UI.mark.STALE end
 if text:find("仅原生",1,true) then return UI.mark.VISUAL end
 if text:find("模拟",1,true) then return UI.mark.SIMULATED end
 if text:find("未配置",1,true) then return UI.mark.UNCONFIGURED end
 if text:find("未知",1,true) then return UI.mark.UNKNOWN end
 if text:find("公开",1,true) then return UI.mark.PUBLIC end
 return UI.mark.UNKNOWN
end
P.qualityMark=qualityMark
-- 来源质量的语义色（对齐原版状态色；形状与文字仍是主编码，颜色仅辅助）。
-- 未知一律取未知色，绝不因配色而显得已就绪。
local function qualityColor(text)
 if type(text)~="string" then return UI.status.unknown end
 if text:find("过期",1,true) then return UI.status.stale end
 if text:find("仅原生",1,true) then return UI.status.visual end
 if text:find("模拟",1,true) then return UI.status.simulated end
 if text:find("未配置",1,true) then return UI.status.unconfigured end
 if text:find("未知",1,true) then return UI.status.unknown end
 if text:find("公开",1,true) then return UI.status.public end
 return UI.status.unknown
end
P.qualityColor=qualityColor
-- 结构化状态行：徽标(文字+形状) + 字段标签 + 值 + 短因。
-- 只做呈现：值沿用原有 state* / plain 计算，文案一字不改；长原因另存 Tooltip 数据。
local function statusRow(quality,label,value,note)
 local mark=qualityMark(quality)
 local line=mark.." "..quality.."　"..label.."："..(value==nil and "未知" or tostring(value))
 if note and note~="" then line=line.."　"..note end
 return line
end
P.statusRow=statusRow
-- 结构化行 + 提示：tip 为完整原因，供后续 Tooltip 挂载；不改写任何状态判定。
local function statusRows(list)
 local out,tips={},{}
 for _,row in ipairs(list) do
  out[#out+1]=statusRow(row[1],row[2],row[3],row[4])
  if row[5] then tips[#tips+1]={text=out[#out],tip=row[5]} end
 end
 return out,tips
end
P.statusRows=statusRows
-- 分页容量 4 → 8：只压缩列表行距，翻页/表单/动作区坐标保持原样，降低实机重叠风险。
-- 行距 23：第八行底边 -371，仍高于翻页按钮 -372，避免重叠。
local PAGE_SIZE=8
local ROW_STEP=23
local ROW_HEIGHT=22
local window,fields,rows,db=nil,{aura={},cdm={}}, {},nil
local class,kind,page,selected=nil,"aura",1,nil
local draftState,pending,setting,deleted,onClose=nil,false,false,nil,nil
local viewMode="slots"
local catalogCategory=nil
local catalogChoice=nil
local refreshCDMPreview
local categoryNames={[0]="核心冷却",[1]="功能冷却",[2]="增益图标",[3]="增益条"}
local pageOrder={"overview","basic","aura","cdm","controls","assets","diagnostics"}
local pageNames={overview="状态总览",basic="基础观察",aura="光环管理",cdm="CDM 管理",
 controls="运行控制",assets="资源索引",diagnostics="诊断中心"}
local pageShortNames={overview="总览",basic="基础",aura="光环",cdm="CDM",
 controls="运行",assets="资源",diagnostics="诊断"}
local activePage="aura"
local pageButtons,editorControls={},{}
local trackingEditor=false
local function trackEditor(control)
 if trackingEditor then editorControls[#editorControls+1]=control end
 return control
end
local function setEditorVisible(visible)
 for _,control in ipairs(editorControls) do
  if control and type(control.SetShown)=="function" then control:SetShown(visible) end
 end
end
local function clone(value)
 if type(value)~="table" then return value end
 local out={}; for k,v in pairs(value) do out[k]=clone(v) end; return out
end
local function equal(a,b)
 if type(a)~=type(b) then return false end
 if type(a)~="table" then return a==b end
 for k,v in pairs(a) do if not equal(v,b[k]) then return false end end
 for k in pairs(b) do if a[k]==nil then return false end end
 return true
end
local function currentClass()
 if type(UnitClass)~="function" or type(issecretvalue)~="function" then return nil end
 local ok,_,raw=pcall(UnitClass,"player"); if not ok then return nil end
 local checked,secret=pcall(issecretvalue,raw)
 if not checked or secret~=false or type(raw)~="string" then return nil end
 return lab.ObservationValidator.class(raw)
end
local function loadProfile()
 class=currentClass()
 if not class then return nil,"职业未知，无法编辑当前角色观察槽" end
 return lab.CharacterProfile.read(TEF10DB,class)
end
local function getDraft()
 if draftState then return draftState end
 local profile,why=loadProfile(); if not profile then return nil,why end
 draftState={profile=profile,base=clone(profile),dirty=false,class=class}
 return draftState
end
local function status(text)
 if window and window.status and (activePage=="aura" or activePage=="cdm") then
  window.status:SetText(text or "")
 elseif window and window.pageNotice then
  window.pageNotice:SetText(text or "")
 end
end
-- 字体层级对齐原版 Studio：正文14/辅助12/小节16/页标题18/窗口标题20。
-- 用客户端字体路径 + SetFont，仅改呈现，不改任何控件语义或回调。
local FONT={body=14,hint=12,section=16,page=18,title=20}
-- 暴雪 GameFontHighlight 等字体自带 1px 阴影偏移，深底上呈现为"重影"。
-- SetFont 的 flags 只控制 OUTLINE，管不到阴影，必须显式关闭。
local function clearShadow(fs)
 if type(fs)~="table" and type(fs)~="userdata" then return end
 if type(fs.SetShadowColor)~="function" or type(fs.SetShadowOffset)~="function" then return end
 pcall(fs.SetShadowColor,fs,0,0,0,0)
 pcall(fs.SetShadowOffset,fs,0,0)
end
P.clearShadow=clearShadow
-- clearFlags=true 时清空 OUTLINE/THICKOUTLINE，并关闭字体阴影（真正的重影来源）。
local function applyFont(fs,size,clearFlags)
 if type(fs)~="table" and type(fs)~="userdata" then return end
 if type(fs.GetFont)=="function" and type(fs.SetFont)=="function" then
  local ok,path,_,flags=pcall(fs.GetFont,fs)
  if ok and type(path)=="string" then
   pcall(fs.SetFont,fs,path,size or FONT.body,clearFlags and "" or flags)
  end
 end
 -- 关键：SetFont 会把阴影重置为字体对象默认偏移；必须在其之后再关阴影，否则重影依旧。
 clearShadow(fs)
end
P.applyFont=applyFont
local function makeLabel(parent,text,x,y,width,size,color)
 local label=parent:CreateFontString(nil,"OVERLAY","GameFontHighlight")
 label:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 if width then label:SetWidth(width); label:SetJustifyH("LEFT") end
 label:SetText(text); applyFont(label,size or FONT.body)
 -- 冷白蓝正文色覆盖 GameFontHighlight 默认金黄；可传 color 覆盖（如次级说明）。
 if type(label.SetTextColor)=="function" then pcall(label.SetTextColor,label,unpack(color or UI.text)) end
 return trackEditor(label)
end
local function buttonFont(button)
 if type(button.GetFontString)=="function" then
  local ok,fs=pcall(button.GetFontString,button); if ok and fs then return fs end
 end
 return button.Text
end
-- 按钮冷蓝绘制：对齐原版 Studio 的 CreateActionButton（BackdropTemplate + WHITE8X8）。
-- 暴雪 UIPanelButtonTemplate 自带红金贴图，设置文字色无法改变背景，故改用纯色 backdrop。
-- 保留 item.Text FontString 路径与 OnEnter/OnLeave 语义色恢复，兼容既有测试与点击语义。
local BTN_BACKDROP={bgFile="Interface\\Buttons\\WHITE8X8",edgeFile="Interface\\Buttons\\WHITE8X8",edgeSize=1}
local function paintButton(item,hover)
 if type(item.SetBackdropColor)~="function" then return end
 local base=item._qualityColor and UI.input or UI.button
 if hover then base=UI.hover end
 pcall(item.SetBackdropColor,item,unpack(base))
 pcall(item.SetBackdropBorderColor,item,unpack(hover and UI.accent or UI.border))
end
local function makeButton(parent,text,x,y,width,height,callback)
 local item=CreateFrame("Button",nil,parent,"BackdropTemplate")
 item:SetSize(width,height or 28); item:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 if type(item.SetBackdrop)=="function" then pcall(item.SetBackdrop,item,BTN_BACKDROP) end
 -- 单一文字层：先记下模板可能内建的 Text，自建 FontString 后立刻隐藏旧对象，
 -- 避免两个 FontString 同时渲染同一段文字形成"重影"。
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
 if not fs then fs=buttonFont(item) end
 if fs then
  -- 清空描边：深底上的 OUTLINE 会呈现为第二个错位文字；GameFontHighlight 本体已足够清晰。
  applyFont(fs,FONT.body,true)
  if type(fs.SetTextColor)=="function" then pcall(fs.SetTextColor,fs,unpack(UI.text)) end
 end
 -- 仍调用 rawSetText 以兼容依赖 .text 字段的既有 mock/测试；内建 Text 已在上方 Hide，
 -- 即使旧 SetText 写入它也不会渲染，真正可见的文字只有自建 self.Text 一处。
 local rawSetText=item.SetText
 item.GetFontString=function(self) return self.Text end
 item.SetText=function(self,value)
  if type(rawSetText)=="function" then pcall(rawSetText,self,value) end
  self.value=value
  local target=self.Text
  if target and type(target.SetText)=="function" then pcall(target.SetText,target,value or "") end
 end
 item.GetText=function(self) return self.value end
 item:SetText(text); item:SetScript("OnClick",callback)
 -- 悬停强调：文字转青绿焦点色 + 边框/背景提亮；离开恢复来源语义色或冷白蓝。
 item:SetScript("OnEnter",function(self)
  paintButton(self,true)
  local f=buttonFont(self); if f and type(f.SetTextColor)=="function" then pcall(f.SetTextColor,f,unpack(UI.accent)) end
 end)
 item:SetScript("OnLeave",function(self)
  paintButton(self,false)
  local f=buttonFont(self); if f and type(f.SetTextColor)=="function"
   then pcall(f.SetTextColor,f,unpack(self._qualityColor or UI.text)) end
 end)
 paintButton(item,false)
 return trackEditor(item)
end
-- 共享控件绘制层（仅呈现层）：导出已验证的冷蓝绘制原语，供同插件其它 UI（如 RuntimeControls）
-- 复用，消除「各画各的」红金模板。不改变任何判定、文案、回调、门禁或派发路径。
local function paintInput(edit)
 if type(edit.SetBackdrop)=="function" then pcall(edit.SetBackdrop,edit,BTN_BACKDROP) end
 if type(edit.SetBackdropColor)=="function" then
  pcall(edit.SetBackdropColor,edit,unpack(UI.input))
  pcall(edit.SetBackdropBorderColor,edit,unpack(UI.border))
 end
end
local function paintText(fs,color)
 if fs and type(fs.SetTextColor)=="function" then pcall(fs.SetTextColor,fs,unpack(color or UI.text)) end
end
local Theme={
 UI=UI, backdrop=BTN_BACKDROP,
 paintButton=paintButton, buttonFont=buttonFont, paintInput=paintInput, paintText=paintText,
}
P.UITheme=Theme
lab.UITheme=lab.UITheme or Theme
local function makeInput(parent,x,y,width,key,group)
 local edit=CreateFrame("EditBox",nil,parent,"InputBoxTemplate")
 edit:SetSize(width,26); edit:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 edit:SetAutoFocus(false); edit:SetMaxLetters(24)
 -- 输入框冷蓝背景+边框（对齐原版 CreateEditBox）；保留输入与草稿行为。
 if type(edit.SetBackdrop)=="function" then pcall(edit.SetBackdrop,edit,BTN_BACKDROP) end
 if type(edit.SetBackdropColor)=="function" then
  pcall(edit.SetBackdropColor,edit,unpack(UI.input))
  pcall(edit.SetBackdropBorderColor,edit,unpack(UI.border))
 end
 -- 输入焦点语义：accent 文字色标示当前焦点，失焦回主文字色（不改输入与草稿行为）。
 edit:SetScript("OnEditFocusGained",function(self) self:SetTextColor(unpack(UI.accent)) end)
 edit:SetScript("OnEditFocusLost",function(self) self:SetTextColor(unpack(UI.text)) end)
 edit:SetTextColor(unpack(UI.text))
 edit:SetScript("OnTextChanged",function(_,user) if user and not setting then pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end end)
 edit:SetScript("OnEscapePressed",function(self) self:ClearFocus() end)
 edit:SetScript("OnEnterPressed",function(self) self:ClearFocus() end)
 fields[group][key]=edit; return trackEditor(edit)
end
local function entryName(row)
 if row.catalog and row.name then
  if kind=="aura" then return row.name.." · 法术 ID "..row.spellID end
  return row.name.." · "..(categoryNames[row.category] or "类别未知").." · 提示 SpellID "..(row.spellID or "未知").." · 冷却 ID "..row.cooldownID
 end
 local id=row.spellID
 local name
 if type(id)=="number" and type(C_Spell)=="table" and type(C_Spell.GetSpellName)=="function" then
  local ok,value=pcall(C_Spell.GetSpellName,id)
  if ok and type(issecretvalue)=="function" then
   local checked,secret=pcall(issecretvalue,value)
   if checked and secret==false and type(value)=="string" then name=value end
  end
 end
 if kind=="aura" then return (name and (name.." · ") or "").."法术 "..row.spellID.." · "..(row.unit or "未知").." · "..(row.filter or "未知")..(row.threshold and (" · ≥"..row.threshold.."层") or " · 存在") end
 return (name and (name.." · ") or "")..(categoryNames[row.category] or "类别未知").." · CDM SpellID "..(row.spellID or "未解析").." · 冷却 ID "..row.cooldownID
end
local function publicValue(value,expected)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=expected then return nil end
 return value
end
local function publicStatus(row)
 if kind=="aura" then
  if row.mode=="threshold" then return "未知·层数公开值未验证" end
  if row.unit~="player" then return "未知·目标观察待验证" end
  if row.filter~="HELPFUL" then return "未知·减益公开查询待验证" end
  local api=type(C_UnitAuras)=="table" and C_UnitAuras.GetPlayerAuraBySpellID
  if type(api)~="function" then return "未知·光环 API 不可用" end
  local ok,aura=pcall(api,row.spellID)
  if not ok or type(issecretvalue)~="function" then return "未知·光环查询失败" end
  local checked,secret=pcall(issecretvalue,aura)
  if not checked or secret~=false then return "未知·光环值受限" end
  if aura==nil then return "公开不存在" end
  if publicValue(aura,"table")~=aura then return "未知·光环身份不可读" end
  local read,id,helpful=pcall(function() return aura.spellId,aura.isHelpful end)
  id=read and publicValue(id,"number"); helpful=read and publicValue(helpful,"boolean")
  if id~=row.spellID or helpful~=true then return "未知·光环身份不匹配" end
  return "公开存在"
 end
 local api=type(C_CooldownViewer)=="table" and C_CooldownViewer.GetCooldownViewerCooldownInfo
 if type(api)~="function" then return "未知·CDM API 不可用" end
 local ok,info=pcall(api,row.cooldownID); info=ok and publicValue(info,"table")
 if not info then return "未知·CDM 身份不可读" end
 if row.spellID then
  local got,rawSpell=pcall(function() return info.spellID end)
  if not got or publicValue(rawSpell,"number")~=row.spellID then return "未知·CDM 技能身份不匹配" end
 end
 local got,rawActive=pcall(function() return info.isActive end)
 local active=got and publicValue(rawActive,"boolean")
 if active==nil then return "未知·CDM 状态非公开" end
 return active and "公开活动" or "公开不活动"
end
local classNames={[1]="战士",[2]="圣骑士",[3]="猎人",[4]="潜行者",[5]="牧师",[6]="死亡骑士",
 [7]="萨满祭司",[8]="法师",[9]="术士",[10]="武僧",[11]="德鲁伊",[12]="恶魔猎手",[13]="唤魔师"}
local function publicState()
 if not lab.Format10PublicState or type(lab.Format10PublicState.collect)~="function" then return nil end
 local ok,value=pcall(lab.Format10PublicState.collect)
 return ok and type(value)=="table" and value or nil
end
local function stateNumber(values,index)
 return values and publicValue(values[index],"number") or nil
end
local function stateBoolean(values,index)
 local value=stateNumber(values,index)
 if value==0 then return "否" end
 if value==1 then return "是" end
 return "未知"
end
local function stateClass(values)
 local value=stateNumber(values,1)
 return value and value~=255 and (classNames[value] or "未知职业") or "未知"
end
local function stateLevel(values)
 local value=stateNumber(values,2)
 return value and value~=255 and value>=1 and tostring(value) or "未知"
end
local function stateCast(values)
 local value=stateNumber(values,9)
 if value==0 then return "空闲" end
 if value==1 then return "普通读条" end
 if value==2 then return "引导" end
 return "未知"
end
local function plain(value,expected,fallback)
 local checked=publicValue(value,expected)
 return checked~=nil and tostring(checked) or (fallback or "未知")
end
local function profileCounts()
 local draft=getDraft()
 if not draft or not draft.profile then return "配置不可读取" end
 return "光环 "..#draft.profile.aura.."/16 · CDM "..#draft.profile.cdm.."/16"
end
local function refreshWorkspacePage(force)
 if not window or not window.pageBody then return end
 local values=publicState()
 local current=currentClass()
 window.class:SetText("当前职业："..(current or "未知").." · 配置范围：当前角色")
 window.pageTitle:SetText(pageNames[activePage] or "设置")
 local lines={}
 -- 源值为“未知”时用未知徽标，其余为公开来源；仅决定呈现徽标，不改变任何状态值。
 local function qv(value) return value=="未知" and "未知" or "公开" end
 if activePage=="overview" then
  local alive,moving=stateBoolean(values,3),stateBoolean(values,5)
  local combat,targetExists=stateBoolean(values,4),stateBoolean(values,6)
  local hostile,targetAlive,casting=stateBoolean(values,7),stateBoolean(values,8),stateCast(values)
  lines={"Format 10 设置工作台 · 公开状态只读实验",""}
  for _,row in ipairs(statusRows({
   {"公开","实时职业",current or "未知"},
   {qv(stateLevel(values)),"等级",stateLevel(values)},
   {qv(alive),"存活",alive},
   {qv(combat),"战斗",combat},
   {qv(moving),"移动",moving},
   {qv(targetExists),"目标存在",targetExists},
   {qv(hostile),"目标敌对",hostile},
   {qv(targetAlive),"目标存活",targetAlive},
   {qv(casting),"施法",casting},
  })) do lines[#lines+1]=row end
  lines[#lines+1]=""
  lines[#lines+1]="观察配置："..profileCounts()
  lines[#lines+1]="数据来源：Format10PublicState.collect()；接口失败、受限值及未知均保持“未知”。"
  lines[#lines+1]="运行许可、AP信号和门禁可在本设置窗口的“运行”页管理；AP 信号框 Ctrl+左键启停、Ctrl+右键打开本设置窗口。"
 elseif activePage=="basic" then
  local alive,combat,moving=stateBoolean(values,3),stateBoolean(values,4),stateBoolean(values,5)
  local targetExists,hostile,targetAlive=stateBoolean(values,6),stateBoolean(values,7),stateBoolean(values,8)
  local casting=stateCast(values)
  lines={"基础状态采用公开 API 只读采集；此页显示当前快照，不把未知值转换成“否”。",""}
  for _,row in ipairs(statusRows({
   {"公开","职业",stateClass(values)},
   {qv(stateLevel(values)),"等级",stateLevel(values)},
   {qv(alive),"玩家存活",alive},
   {qv(combat),"战斗",combat},
   {qv(moving),"移动",moving},
   {qv(targetExists),"目标存在",targetExists},
   {qv(hostile),"目标敌对",hostile},
   {qv(targetAlive),"目标存活",targetAlive},
   {qv(casting),"施法状态",casting},
  })) do lines[#lines+1]=row end
  lines[#lines+1]=""
  lines[#lines+1]="来源：Format10PublicState.collect()（公开状态）。"
  lines[#lines+1]="生命、当前资源、法力和目标生命的颜色区间属于 NATIVE_VISUAL 观察；此页不把它们转换成公开精确值。"
  lines[#lines+1]="未知编码为 255；未配置、接口不可用或受限值均保持未知。"
 elseif activePage=="controls" then
  lines={
   "下方统一设置运行许可、AP信号、模式、门禁和快捷键。AP 信号框 Ctrl+左键启停、Ctrl+右键打开本设置页。",
   "门禁放行不代表 AP 有效、策略满足或按键已发送；TEK 仍会执行自己的保护复核。",
  }
 elseif activePage=="assets" then
  local assets=lab.Format10Assets and lab.Format10Assets.snapshot() or nil
  local spellbook=lab.SpellbookCatalog and lab.SpellbookCatalog.snapshot() or nil
  local client=assets and assets.client
  local clientText=type(client)=="table" and (plain(client.product,"string").." Build "..plain(client.build,"number")) or "客户端版本未知"
  local partial=assets and publicValue(assets.partial,"boolean")
  local count=assets and plain(assets.count,"number","0") or "0"
  local reason=assets and plain(assets.reason,"string") or "尚未建立"
  local sb=spellbook and plain(spellbook.status,"string") or "未知"
  local sbCount=spellbook and plain(spellbook.count,"number","0") or "0"
  local sbReason=spellbook and plain(spellbook.reason,"string") or "尚未扫描"
  lines={}
  for _,row in ipairs(statusRows({
   {"公开","资源索引",count.." 项 · "..clientText},
   {qv(reason),"索引状态",reason},
   {partial==false and "公开" or "未知","完整性",partial==false and "完整" or "部分未知／未建立"},
   {"公开","法术书目录",sb.." · "..sbCount.." 项 · "..sbReason},
  })) do lines[#lines+1]=row end
  lines[#lines+1]="法术身份按精确 ID 保存；动作栏、法术书、光环和 CDM 来源分别保留。"
 elseif activePage=="diagnostics" then
  local aura=lab.Format10Aura and lab.Format10Aura.snapshot() or nil
  local plan=lab.ActiveObservationPlan and lab.ActiveObservationPlan.current(TEF10DB) or nil
  local catalog=lab.CDMCatalog
  local result=catalog and catalog.result
  local spellbook=lab.SpellbookCatalog and lab.SpellbookCatalog.snapshot() or nil
  local auraReady=aura and publicValue(aura.ready,"boolean")
  local auraActive=aura and publicValue(aura.active,"number")
  local auraCapacity=aura and publicValue(aura.capacity,"number")
  local planCount=plan and type(plan.entries)=="table" and #plan.entries or nil
  local cdmCount=result and type(result.rows)=="table" and #result.rows or nil
  local cdmPartial=result and publicValue(result.partial,"boolean")
  local auraState=aura and ((auraReady==true and "就绪" or "未就绪").." · 活动 "
    ..(auraActive and tostring(auraActive) or "未知").."/"..(auraCapacity and tostring(auraCapacity) or "未知")
    ..(aura.reason and (" · "..aura.reason) or "")) or "尚未初始化"
  local cdmState=cdmCount and (cdmCount.." 项 · "..(cdmPartial==false and "完整" or "部分未知")
    .." · 代次 "..tostring(catalog.revision)) or "尚未扫描"
  local planState=planCount and (planCount.." 项 · 代次 "..tostring(lab.ActiveObservationPlan.revision)) or "未知"
  lines={}
  for _,row in ipairs(statusRows({
   {values and "公开" or "未知","公开基础快照",values and "可采集" or "未知／采集失败"},
   {"公开","当前职业",current or "未知"},
   {qv(planState),"观察计划",planState},
   {qv(auraState),"光环容器",auraState},
   {qv(cdmState),"CDM 目录",cdmState},
   {qv(spellbook and plain(spellbook.status,"string") or "未知"),"法术书",
     spellbook and (plain(spellbook.status,"string").." · "..plain(spellbook.count,"number","0").." 项") or "未知"},
  })) do lines[#lines+1]=row end
  lines[#lines+1]="观察配置："..profileCounts()
  lines[#lines+1]="诊断只展示缓存与公开状态；未验证的 API、数据质量或实机行为不标记为通过。"
 else
  lines={"未知设置页面。"}
 end
 if activePage=="controls" and lab.RuntimeControls and lab.RuntimeControls.buildInline then
  window.runtimeControls=lab.RuntimeControls.buildInline(window.pagePanel)
 end
 window.pageBody:SetText(table.concat(lines,"\n"))
 if type(window.pageBody.SetHeight)=="function" then window.pageBody:SetHeight(activePage=="controls" and 48 or 340) end
 if window.pageNotice and window.pageNotice:GetText()=="" then
  window.pageNotice:SetText(force and "已刷新当前页。" or "光环和 CDM 编辑仅保存到当前角色；切换页不会自动保存草稿。")
 end
 if window.intentButton and lab.RuntimeControls and type(lab.RuntimeControls.snapshot)=="function" then
  local snap=lab.RuntimeControls.snapshot()
  window.intentButton:SetText(snap and snap.intent and "撤销意图" or "开启意图")
 end
 if window.pageRefresh then
  window.pageRefresh:SetText(activePage=="assets" and "刷新资源索引" or "刷新当前页")
  window.pageRefresh:SetShown(activePage~="controls")
 end
 if window.pageRuntime then window.pageRuntime:SetShown(activePage=="overview") end
 if window.pageNotice then window.pageNotice:SetShown(activePage~="controls") end
 if window.runtimeControls then window.runtimeControls:SetShown(activePage=="controls") end
end
local function queryMatches(query,...)
 if query=="" then return true end
 local values={}; for index=1,select("#",...) do local value=select(index,...); values[index]=tostring(value or "") end
 local text=string.lower(table.concat(values," "))
 return text:find(query,1,true)~=nil
end
local function catalogEntries()
 local result={}; local query=window and window.search and string.lower(window.search:GetText():match("^%s*(.-)%s*$") or "") or ""
 if kind=="aura" then
  local catalog=lab.ActionCatalog
  for _,row in ipairs(catalog and catalog.rows or {}) do
   if row.id and not row.item then
    local name=row.name or (lab.ObservationNames and lab.ObservationNames.spell(row.id))
    name=name or "名称未知"
    if queryMatches(query,name,row.id) then result[#result+1]={catalog=true,name=name,spellID=row.id} end
   end
  end
 else
  local catalog=lab.CDMCatalog and lab.CDMCatalog.discover()
  for _,row in ipairs(catalog and catalog.rows or {}) do
   local categoryPublic=false
   for _,state in ipairs(catalog and catalog.categories or {}) do
    if state.category==row.category and state.quality=="PUBLIC" then categoryPublic=true; break end
   end
   if categoryPublic and row.quality=="PUBLIC" and (catalogCategory==nil or row.category==catalogCategory)
    and queryMatches(query,row.name or "名称未知",row.cooldownID,row.spellID or "",categoryNames[row.category] or "") then
    result[#result+1]={catalog=true,name=row.name or "名称未知",category=row.category,cooldownID=row.cooldownID,spellID=row.spellID}
   end
  end
 end
 return result
end
local function visibleSlots(list)
 local query=window and window.search and string.lower(window.search:GetText():match("^%s*(.-)%s*$") or "") or ""
 if query=="" then
  local result={}; for i,row in ipairs(list) do result[#result+1]={index=i,row=row} end; return result
 end
 local result={}
 for i,row in ipairs(list) do
  local name=entryName(row)
  if queryMatches(query,name,row.spellID or "",row.cooldownID or "") then result[#result+1]={index=i,row=row} end
 end
 return result
end
local function fieldsFor(row)
 setting=true
 local active=fields[kind]
 local function put(key,value) active[key]:SetText(value==nil and "" or tostring(value)) end
 if kind=="aura" then
  put("id",row and row.spellID); put("threshold",row and row.threshold); put("priority",row and row.priority or 50)
  if row and row.mode=="unresolved" then P.unit=nil; P.filter=nil
  else P.unit=row and row.unit or "player"; P.filter=row and row.filter or "HELPFUL" end
  window.auraForm.unit:SetText("单位："..(P.unit=="player" and "自身" or P.unit=="target" and "目标" or "待定义"))
  window.auraForm.filter:SetText("类型："..(P.filter=="HELPFUL" and "增益" or P.filter=="HARMFUL" and "减益" or "待定义"))
  window.auraForm.enabled:SetChecked(row==nil or row.enabled==true)
 else
  local displaySpell=row and row.spellID
  if row and not displaySpell and lab.CDMCatalog and type(lab.CDMCatalog.resolveIdentity)=="function" then
   local resolved=lab.CDMCatalog.resolveIdentity(row.category,row.cooldownID)
   displaySpell=resolved and resolved.spellID
  end
  put("spellID",displaySpell); put("priority",row and row.priority or 50)
  catalogChoice=nil
  for index,button in ipairs(window.cdmForm.categories) do
   local category=index-1
   button:SetText((catalogCategory==category and "● " or "○ ")..categoryNames[category])
  end
  if window.cdmForm.categoryAll then window.cdmForm.categoryAll:SetText((catalogCategory==nil and "● " or "○ ").."全部类型") end
  window.cdmForm.enabled:SetChecked(row==nil or row.enabled==true)
  if refreshCDMPreview then refreshCDMPreview() end
 end
 setting=false; pending=false
 window.editor:SetText(selected and ("编辑第 "..selected.." 项") or "新增观察项")
end
local function selectCategory(category)
 if viewMode=="catalog" then
  catalogCategory=category
  for index,button in ipairs(window.cdmForm.categories) do local value=index-1; button:SetText((catalogCategory==value and "● " or "○ ")..categoryNames[value]) end
  if window.cdmForm.categoryAll then window.cdmForm.categoryAll:SetText((catalogCategory==nil and "● " or "○ ").."全部类型") end
  refresh(); return
 end
end
local function navigationAllowed()
 if pending then status("有输入尚未暂存；请先暂存条目或放弃当前输入。") return false end
 return true
end
local refresh
local function fieldText(key) return fields[kind][key]:GetText():match("^%s*(.-)%s*$") end
refreshCDMPreview=function()
 if not window or not window.cdmForm or not window.cdmForm.identity then return end
 local text=fields.cdm.spellID and fields.cdm.spellID:GetText():match("^%s*(.-)%s*$") or ""
 local spellID=tonumber(text)
 if not spellID or spellID%1~=0 or spellID<1 or spellID>16777215 then
  local existing=selected and draftState and draftState.profile.cdm[selected]
  if existing and not existing.spellID then
   window.cdmForm.identity:SetText("现有目录身份："..(categoryNames[existing.category] or "类别未知")..
    " · 冷却 ID "..tostring(existing.cooldownID).."；未解析 Tooltip SpellID，原身份会保留。")
  else
   window.cdmForm.identity:SetText("填写 CDM 提示框里的 SpellID，或打开目录选择；系统会自动识别类别和冷却 ID。")
  end
  return
 end
 if not lab.CDMCatalog or type(lab.CDMCatalog.resolveSpellID)~="function" then
  window.cdmForm.identity:SetText("公开 CDM 目录不可用；不能解析 SpellID。")
  return
 end
 local entry,why
 if catalogChoice and catalogChoice.spellID==spellID then
  entry,why=lab.CDMCatalog.resolveIdentity(catalogChoice.category,catalogChoice.cooldownID)
  if entry and entry.spellID~=spellID then entry=nil; why="所选目录身份已变化，请刷新目录后重新选择" end
 else
  local existing=selected and draftState and draftState.profile.cdm[selected]
  if existing and existing.spellID==spellID then
   entry=lab.CDMCatalog.resolveIdentity(existing.category,existing.cooldownID)
   if entry and entry.spellID~=spellID then entry=nil end
  end
  if not entry then entry,why=lab.CDMCatalog.resolveSpellID(spellID) end
 end
 if entry then
  window.cdmForm.identity:SetText("识别结果："..(entry.name or "名称未知").." · "..
   (categoryNames[entry.category] or "类别未知").." · 冷却 ID "..entry.cooldownID..
   " · CDM SpellID "..entry.spellID)
 else
  window.cdmForm.identity:SetText("暂不能识别："..tostring(why or "公开目录未匹配"))
 end
end
local function integerText(key,optional,min,max)
 local text=fieldText(key)
 if optional and text=="" then return nil,true end
 local value=tonumber(text)
 if not value or value%1~=0 or value<min or value>max then return nil,false end
 return value,true
end
local function canonicalCDM(row)
 local catalog=lab.CDMCatalog
 if not catalog or type(catalog.resolveSpellID)~="function" or type(catalog.resolveIdentity)~="function" then
  return nil,"当前公开 CDM 目录不可用；不能解析 CDM SpellID"
 end
 local entry,why
 if type(row.spellID)=="number" then
  if catalogChoice and catalogChoice.spellID==row.spellID then
   entry,why=catalog.resolveIdentity(catalogChoice.category,catalogChoice.cooldownID)
   if entry and entry.spellID~=row.spellID then entry=nil; why="所选目录身份已变化，请刷新目录后重新选择" end
  else
   local existing=selected and draftState and draftState.profile.cdm[selected]
   if existing and existing.spellID==row.spellID then
    entry=catalog.resolveIdentity(existing.category,existing.cooldownID)
    if entry and entry.spellID~=row.spellID then entry=nil end
   end
   if not entry then entry,why=catalog.resolveSpellID(row.spellID) end
  end
  if not entry then return nil,why or "不能唯一解析 CDM SpellID；请从公开目录选择" end
  row.category=entry.category; row.cooldownID=entry.cooldownID; row.spellID=entry.spellID
  return row,nil,"已识别："..(entry.name or "名称未知").." · "..
   (categoryNames[entry.category] or "类别未知").." · 冷却 ID "..entry.cooldownID..
   "（CDM SpellID "..entry.spellID.."）。"
 end

 -- 旧配置没有关联 SpellID 时，编辑其他字段不抹掉已有的精确身份。
 if type(row.category)=="number" and type(row.cooldownID)=="number" then
  entry=catalog.resolveIdentity(row.category,row.cooldownID)
  if entry then row.spellID=entry.spellID end
  return row,nil,entry and ("已识别旧条目："..(categoryNames[entry.category] or "类别未知")..
   " · 冷却 ID "..entry.cooldownID.." · CDM SpellID "..entry.spellID.."。") or
   "保留现有 CDM 精确身份；当前公开目录未能解析其 SpellID。"
 end
 return nil,"请输入 CDM 提示框中的 SpellID，或从公开 CDM 目录选择条目"
end
local function rowFromFields()
 local form=kind=="aura" and window.auraForm or window.cdmForm
 local enabled=form.enabled:GetChecked()==true
 local priority,ok=integerText("priority",false,1,100)
 if not ok then return nil,"优先级需为 1～100 的整数" end
 if kind=="aura" then
  local spell,spellOK=integerText("id",false,1,16777215)
  local threshold,thresholdOK=integerText("threshold",true,1,255)
  if not spellOK then return nil,"法术 ID 需为有效正整数" end
  if not thresholdOK then return nil,"层数阈值需为 1～255 的整数，留空表示只判断存在" end
  if not P.unit or not P.filter then
   if threshold then return nil,"待定义光环不能设置层数；请先明确单位和增益／减益类型" end
   return {spellID=spell,mode="unresolved",unit=nil,filter=nil,threshold=nil,priority=priority,enabled=enabled}
  end
  return {spellID=spell,unit=P.unit or "player",filter=P.filter or "HELPFUL",mode=threshold and "threshold" or "presence",threshold=threshold,priority=priority,enabled=enabled}
 end
 local spellID,spellOK=integerText("spellID",true,1,16777215)
 if not spellOK then return nil,"CDM 提示中的 SpellID 需为有效正整数" end
 if spellID then return {spellID=spellID,priority=priority,enabled=enabled} end
 local d=getDraft(); local old=selected and d and d.profile.cdm[selected]
 if old and not old.spellID then
  local row=clone(old); row.priority=priority; row.enabled=enabled; return row
 end
 return nil,"请输入 CDM 提示框中的 SpellID，或从公开 CDM 目录选择条目"
end
local function stage()
 local d,why=getDraft(); if not d then status(why); return false end
 local row,reason=rowFromFields(); if not row then status("未暂存："..reason); return false end
 local identityNotice
 if kind=="cdm" then
  row,reason,identityNotice=canonicalCDM(row)
  if not row then status("未暂存："..reason); return false end
 end
 local profile=clone(d.profile); local list=profile[kind]
 if selected then list[selected]=row
 else
  if #list>=16 then status("每类最多配置 16 个观察槽。") return false end
  list[#list+1]=row
 end
 local clean,invalid=lab.ObservationValidator.profile(profile)
 if not clean then status("未暂存："..(invalid or "观察配置无效")); return false end
 d.profile=clean; d.dirty=true; selected=nil; fieldsFor(nil); refresh()
 status(identityNotice or "条目已暂存；点击“保存当前角色”后才会生效。")
 return true
end
-- 自动探测当前光环条目的类型并统一同一 spellID 的所有阈值 filter。
-- 探测值来自公开 isHelpful（PUBLIC），只写入配置草稿，不改运行时观察/来源标签；
-- 结果仍需用户显式暂存并保存才生效。探测失败或身份不符时保持原配置不变。
local function probeAndUnify(spellOverride)
 if not lab.AuraTypeProbe or type(lab.AuraTypeProbe.detect)~="function"
  or type(lab.AuraTypeProbe.unifyFilter)~="function" then
  status("类型探测模块不可用；配置未改动。"); return
 end
 local spell,ok
 if spellOverride~=nil then
  spell=spellOverride; ok=(type(spell)=="number" and spell==spell and spell>=1 and spell%1==0)
 else
  spell,ok=integerText("id",false,1,16777215)
 end
 if not ok then status("请先填写有效法术 ID 再探测类型；配置未改动。"); return end
 local filter,why=lab.AuraTypeProbe.detect(spell)
 if not filter then
  status("类型探测未确定："..(why or "不可确认").."；配置未改动。"); return
 end
 local d,drawWhy=getDraft(); if not d then status(drawWhy); return end
 local clean,count=lab.AuraTypeProbe.unifyFilter(d.profile,spell,filter)
 if not clean then status("统一类型失败："..tostring(count).."；配置未改动。"); return end
 d.profile=clean; d.dirty=true
 P.filter=filter
 window.auraForm.filter:SetText("类型："..(filter=="HELPFUL" and "增益" or "减益"))
 refresh()
 status("已公开探测到法术 "..spell.." 为"..(filter=="HELPFUL" and "增益" or "减益")
   .."，统一 "..tostring(count).." 条观察；仍需暂存并保存当前角色。")
 return count,filter
end
P.probeAndUnify=probeAndUnify
local function selectKind(value)
 if not navigationAllowed() then return end
 kind=value; activePage=value; page=1; selected=nil; fieldsFor(nil); refresh()
end
local function updatePageButtons()
 for _,key in ipairs(pageOrder) do
  local button=pageButtons[key]
  if button then
   button:SetText((key==activePage and "● " or "")..pageShortNames[key])
   -- 不用 SetNormalFontObject：它会把文字重新绑定暴雪字体对象，恢复默认金黄+阴影，
   -- 推翻 makeButton 里自建 FontString 的冷白蓝/无描边/无阴影（截图「运行」页签金黄重影）。
   -- 选中态改用强调色 + 保留已清理的字体，语义不丢且不再引入重影。
   local fs=buttonFont(button)
   if fs then
    applyFont(fs,FONT.body,true)
    if type(fs.SetTextColor)=="function" then
     pcall(fs.SetTextColor,fs,unpack(key==activePage and UI.accent or UI.text))
    end
   end
  end
 end
end
local function selectSettingsPage(value)
 if not pageNames[value] or not navigationAllowed() then return end
 if value=="aura" or value=="cdm" then
  if kind~=value then kind=value; page=1; selected=nil; viewMode="slots"; fieldsFor(nil) end
 end
 activePage=value
 if window and window.pageNotice then window.pageNotice:SetText("") end
 refresh()
end
local function selectCatalog(row)
 if not navigationAllowed() or not row or not row.catalog then return end
 local d,why=getDraft(); if not d then status(why); return end
 local current=selected and d.profile[kind][selected] or nil
 fieldsFor(current)
 if kind=="aura" then
  fields.aura.id:SetText(tostring(row.spellID))
 else
  fields.cdm.spellID:SetText(row.spellID and tostring(row.spellID) or "")
  catalogChoice={category=row.category,cooldownID=row.cooldownID,spellID=row.spellID,name=row.name,quality=row.quality}
  if refreshCDMPreview then refreshCDMPreview() end
 end
 pending=true; viewMode="slots"; page=selected and math.floor((selected-1)/PAGE_SIZE)+1 or 1
 window.search:SetText(""); refresh()
 status("已选择 CDM 技能；SpellID 与目录类别、冷却 ID 已带入草稿输入，点击“暂存条目”后生效。")
end
refresh=function()
 if not window then return end
 local editing=activePage=="aura" or activePage=="cdm"
 setEditorVisible(editing)
 if window.pagePanel then window.pagePanel:SetShown(not editing) end
 updatePageButtons()
 if not editing then
  if window.runtimeControls then window.runtimeControls:SetShown(activePage=="controls") end
  refreshWorkspacePage(); return
 end
 kind=activePage
 if window.auraForm then window.auraForm:SetShown(kind=="aura") end
 if window.cdmForm then
  window.cdmForm:SetShown(kind=="cdm")
  local inCatalog=kind=="cdm" and viewMode=="catalog"
   if window.cdmForm.categoryFilter then window.cdmForm.categoryFilter:SetShown(inCatalog) end
   if window.cdmForm.categoryAll then window.cdmForm.categoryAll:SetShown(inCatalog) end
  for _,button in ipairs(window.cdmForm.categories) do button:SetShown(inCatalog) end
  if window.cdmForm.identity then window.cdmForm.identity:SetShown(kind=="cdm" and not inCatalog) end
  if window.cdmForm.enabled then window.cdmForm.enabled:SetShown(kind=="cdm" and not inCatalog) end
  fields.cdm.spellID:SetEnabled(not inCatalog)
  fields.cdm.priority:SetEnabled(not inCatalog)
 end
 window.searchLabel:SetText(viewMode=="catalog" and (kind=="cdm" and "CDM 名称／SpellID 搜索" or "技能／光环目录搜索") or "当前清单搜索")
 window.catalogToggle:SetText(viewMode=="catalog" and "返回观察槽" or (kind=="cdm" and "选择 CDM 技能" or "打开技能目录"))
 window.catalogRefresh:SetShown(viewMode=="catalog")
 local assets=lab.Format10Assets and lab.Format10Assets.snapshot()
 if assets then
  local client=assets.client and (tostring(assets.client.product).." Build "..tostring(assets.client.build)) or "客户端版本未知"
  window.assetStatus:SetText("资源索引："..tostring(assets.count).." 项 · "..client.." · "..tostring(assets.reason))
 else window.assetStatus:SetText("资源索引：尚未建立") end
 local d,why=getDraft()
 local activeClass=currentClass()
 if activeClass~=class and draftState and (pending or draftState.dirty) then
  window.class:SetText("角色已切换 · 当前草稿归属 "..tostring(draftState.class or class or "未知"))
  status("当前角色已变化；请放弃草稿后重新载入，避免保存到错误角色。")
 else window.class:SetText(class and ("当前角色："..class) or (why or "角色未知")) end
 window.kind:SetText(kind=="aura" and "自身／目标光环" or "CDM 冷却与增益")
 if not d then status(why); return end
 local list=d.profile[kind]
 local visible=viewMode=="catalog" and catalogEntries() or visibleSlots(list)
 local maxPage=math.max(1,math.ceil(#visible/PAGE_SIZE)); page=math.max(1,math.min(page,maxPage))
 window.summary:SetText("光环 "..#d.profile.aura.."/16 · CDM "..#d.profile.cdm.."/16 · "..(d.dirty and "有未保存修改" or "已载入配置"))
 for i,item in ipairs(rows) do
  local index=(page-1)*PAGE_SIZE+i; local entry=visible[index]
  if entry then
   if viewMode=="catalog" then
    item.catalog=entry; item.index=nil
    item:SetText("目录 · "..entryName(entry).." · 点击带入编辑框")
   else
    local row=entry.row; item.catalog=nil; item.index=entry.index
    local quality=publicStatus(row)
    item:SetText((selected==entry.index and "▶ " or "")..entry.index..". "..entryName(row).."　"..(row.enabled and "启用" or "停用").."　优先级 "..row.priority.."　"..qualityMark(quality).." "..quality)
    -- 语义色只作辅助通道；形状+文字编码与选中态 ▶ 前缀不变。
    local fs=buttonFont(item); item._qualityColor=qualityColor(quality)
    if fs and type(fs.SetTextColor)=="function" then pcall(fs.SetTextColor,fs,unpack(item._qualityColor)) end
   end
   item:Show()
  else item.index=nil; item.catalog=nil; item:Hide() end
 end
 window.page:SetText((viewMode=="catalog" and "目录 " or "观察槽 ")..page.." / "..maxPage.." · "..#visible.." 项")
 window.undo:SetEnabled(deleted~=nil and deleted.kind==kind and deleted.class==class)
 window.moveUp:SetEnabled(viewMode=="slots" and selected~=nil and selected>1)
 window.moveDown:SetEnabled(viewMode=="slots" and selected~=nil and selected<#list)
end
local function moveSelected(delta)
 if viewMode~="slots" or not navigationAllowed() then return end
 local d=getDraft(); if not d or not selected then status("请先选择一个观察槽。") return end
 local list=d.profile[kind]; local target=selected+delta
 if target<1 or target>#list then return end
 list[selected],list[target]=list[target],list[selected]
 selected=target; d.dirty=true; page=math.floor((selected-1)/PAGE_SIZE)+1
 fieldsFor(list[selected]); refresh(); status("观察顺序已暂存；点击保存后生效。")
end
local function toggleCatalog()
 if not navigationAllowed() then return end
 viewMode=viewMode=="catalog" and "slots" or "catalog"
 if viewMode=="catalog" then
  if kind=="cdm" and lab.CDMCatalog then catalogCategory=nil; lab.CDMCatalog.discover(true) end
  if kind=="aura" and lab.ActionCatalog and lab.ActionCatalog.dirty then pcall(lab.ActionCatalog.refresh) end
 end
 page=1; refresh()
end
local function deleteSelected()
 if not navigationAllowed() then return end
 local d=getDraft(); if not d or not selected then status("请先选择要删除的条目。") return end
 deleted={class=class,kind=kind,index=selected,row=table.remove(d.profile[kind],selected)}
 d.dirty=true; selected=nil; fieldsFor(nil); refresh(); status("删除已暂存，可撤销；保存后才会生效。")
end
local function save()
 if pending and not stage() then return end
 local d,why=getDraft(); if not d then status(why); return end
 if currentClass()~=d.class then status("当前角色已变化；为避免串写，请放弃草稿并重新打开观察配置。") return end
 local current,readWhy=lab.CharacterProfile.read(TEF10DB,d.class)
 if not current or not equal(current,d.base) then status("保存冲突：当前角色配置已变化，请放弃草稿并重新加载。") return end
 local ok,reason=lab.CharacterProfile.write(d.class,d.profile)
 if not ok then status("保存失败："..(reason or "配置未通过校验")); return end
 d.base=clone(d.profile); d.dirty=false; deleted=nil; refresh()
 local combat=false; if type(InCombatLockdown)=="function" then local called,value=pcall(InCombatLockdown); combat=called and value==true end
 status(combat and "已保存当前角色；光环容器将在脱战后更新。" or "已保存当前角色配置；观察计划已刷新。")
end
local function discard()
 pending=false; draftState=nil; deleted=nil; selected=nil
 local d,why=getDraft(); fieldsFor(nil); refresh(); status(d and "已放弃未保存修改并重新载入。" or why)
end
local function close()
 local d=draftState
 if pending or (d and d.dirty) then status("仍有未保存修改；请先保存，或点击“放弃草稿”再关闭。") return false end
 window:Hide(); local callback=onClose; onClose=nil; if callback then callback() end; return true
end
local function build()
 local f=CreateFrame("Frame","TEF10ObservationPanel",UIParent,"BasicFrameTemplateWithInset"); window=f
 f:SetSize(760,720); f:SetPoint("CENTER"); f:SetFrameStrata("DIALOG"); f:SetMovable(true); f:EnableMouse(true); f:RegisterForDrag("LeftButton"); f:SetClampedToScreen(true)
 -- 冷蓝面板底色覆盖暴雪默认纹理（呈现层）。BasicFrameTemplateWithInset 的 Inset 由暴雪绘制，
 -- 这里只改 SetBackdropColor/BorderColor；不改标题栏按钮、拖拽与关闭语义。
 if type(f.SetBackdropColor)=="function" then
  pcall(f.SetBackdropColor,f,unpack(UI.panel))
  pcall(f.SetBackdropBorderColor,f,unpack(UI.border))
 end
 f:SetScript("OnDragStart",f.StartMoving); f:SetScript("OnDragStop",f.StopMovingOrSizing)
  f.TitleText:SetText("TEF Next · 战术工作区")
 applyFont(f.TitleText,FONT.section)
 -- 冷白蓝标题：原版暴雪金黄 + 阴影破坏冷蓝主题，且阴影在深底上显"重影"。
 if type(f.TitleText.SetTextColor)=="function" then pcall(f.TitleText.SetTextColor,f.TitleText,unpack(UI.text)) end
 -- 标题左对齐，避免与右上主操作按钮重叠（原居中 20 号字压到「开启意图」）。
 if type(f.TitleText.ClearAllPoints)=="function" then pcall(f.TitleText.ClearAllPoints,f.TitleText) end
 if type(f.TitleText.SetPoint)=="function" then pcall(f.TitleText.SetPoint,f.TitleText,"TOPLEFT",f,"TOPLEFT",34,-12) end
 if type(f.TitleText.SetJustifyH)=="function" then pcall(f.TitleText.SetJustifyH,f.TitleText,"LEFT") end
 if f.CloseButton then f.CloseButton:SetScript("OnClick",close) end
  -- 单行说明保留完整口径（含「光环／CDM 各最多 16 槽」），宽度限定在 360px
  -- 以内，与右侧主操作组（x>=404）水平分离，互不遮罩。
  makeLabel(f,"Format 10 · 光环／CDM 各最多 16 槽 · 状态只读",24,-46,360,FONT.hint)
 -- 右上主操作对齐原版 Studio：开启/撤销运行意图复用 RuntimeControls 现有门禁接口；
 -- 保存当前角色复用本面板 save()（含冲突校验）。不新增任何派发或写盘路径。
 local function toggleIntentFromPanel()
  local rc=lab.RuntimeControls
  if not rc or type(rc.snapshot)~="function" then status("运行控制模块不可用，未更改意图。"); return end
  local snap=rc.snapshot(); if not snap then status("运行控制状态不可读，未更改意图。"); return end
  local ok,reason
  if snap.intent then ok,reason=rc.stopFromHUD()
  else ok,reason=rc.startFromHUD() end
  status(ok and (reason or "运行意图已更新") or ("未更改："..tostring(reason)))
 end
 -- 主操作组移到标题栏下方的内容区（y=-46），与说明文字同行；右边界严格对齐
 -- 页签行右边界 716（24+6*100+92），并与面板边框/红 X 保持 44px 安全距离。
 -- 原 y=-16 压在标题栏与内容区分界线上，视觉上像"在边框外"。
 -- 从右向左显式累加宽度+间距：关闭 72、保存 120、意图 108、间距 6。
 local HEADER_RIGHT=716; local GAP=6; local edge=HEADER_RIGHT
 edge=edge-72;         makeButton(f,"关闭",edge,-42,72,28,close)
 edge=edge-GAP-120;    makeButton(f,"保存当前角色",edge,-42,120,28,function() save() end)
 edge=edge-GAP-108;    f.intentButton=makeButton(f,"开启意图",edge,-42,108,28,toggleIntentFromPanel)
  f.class=makeLabel(f,"",24,-108,712)
  for index,key in ipairs(pageOrder) do
   local pageKey=key
   pageButtons[pageKey]=makeButton(f,pageShortNames[pageKey],24+(index-1)*100,-74,92,28,function() selectSettingsPage(pageKey) end)
  end
  trackingEditor=true
  f.kind=makeLabel(f,"",24,-138,300); f.summary=makeLabel(f,"",24,-164,380)
  f.searchLabel=makeLabel(f,"搜索当前清单或目录",420,-138,220)
  f.search=trackEditor(CreateFrame("EditBox",nil,f,"InputBoxTemplate")); f.search:SetSize(210,24); f.search:SetPoint("TOPLEFT",f,"TOPLEFT",420,-158); f.search:SetAutoFocus(false); f.search:SetMaxLetters(64)
  if type(f.search.SetBackdrop)=="function" then pcall(f.search.SetBackdrop,f.search,BTN_BACKDROP) end
  if type(f.search.SetBackdropColor)=="function" then
   pcall(f.search.SetBackdropColor,f.search,unpack(UI.input)); pcall(f.search.SetBackdropBorderColor,f.search,unpack(UI.border))
  end
  f.search:SetTextColor(unpack(UI.text))
 f.search:SetScript("OnTextChanged",function() page=1; refresh() end)
  f.catalogRefresh=makeButton(f,"刷新目录",642,-160,94,28,function()
  if viewMode=="catalog" then
   if kind=="aura" and lab.ActionCatalog then lab.ActionCatalog.dirty=true; pcall(lab.ActionCatalog.refresh) end
   if kind=="cdm" and lab.CDMCatalog then lab.CDMCatalog.discover(true) end
   page=1; refresh(); status("目录已刷新；状态来源仍按公开 API 逐项标注。")
  end
 end)
  for i=1,PAGE_SIZE do
   local item=makeButton(f,"",24,-188-(i-1)*ROW_STEP,712,ROW_HEIGHT,function(self)
   if self.catalog then selectCatalog(self.catalog); return end
   if not navigationAllowed() or not self.index then return end
   selected=self.index; fieldsFor(getDraft().profile[kind][selected]); refresh()
  end); rows[i]=item
 end
  makeButton(f,"上一页",24,-372,96,28,function() if navigationAllowed() then page=page-1; selected=nil; fieldsFor(nil); refresh() end end)
  makeButton(f,"下一页",128,-372,96,28,function() if navigationAllowed() then page=page+1; selected=nil; fieldsFor(nil); refresh() end end)
  f.page=makeLabel(f,"",232,-379,144)
  f.moveUp=makeButton(f,"上移",384,-372,64,28,function() moveSelected(-1) end)
  f.moveDown=makeButton(f,"下移",452,-372,64,28,function() moveSelected(1) end)
  makeButton(f,"新增",524,-372,96,28,function() if navigationAllowed() then viewMode="slots"; selected=nil; fieldsFor(nil); refresh() end end)
  f.catalogToggle=makeButton(f,"技能目录",624,-372,112,28,toggleCatalog)
  f.editor=makeLabel(f,"新增观察项",24,-412,250)
  local auraForm=trackEditor(CreateFrame("Frame",nil,f)); auraForm:SetPoint("TOPLEFT",f,"TOPLEFT",0,-428); auraForm:SetSize(760,132); f.auraForm=auraForm
  local cdmForm=trackEditor(CreateFrame("Frame",nil,f)); cdmForm:SetPoint("TOPLEFT",f,"TOPLEFT",0,-428); cdmForm:SetSize(760,132); f.cdmForm=cdmForm
 local function field(parent,group,x,y,title,key,width)
  makeLabel(parent,title,x,y,218); makeInput(parent,x,y-20,width or 210,key,group)
 end
 field(auraForm,"aura",24,-12,"法术 ID","id",216); field(auraForm,"aura",264,-12,"层数阈值（空＝只判断存在）","threshold",216); field(auraForm,"aura",504,-12,"优先级（1～100）","priority",216)
 auraForm.unit=makeButton(auraForm,"单位：自身",24,-70,128,28,function() P.unit=P.unit=="player" and "target" or P.unit=="target" and "player" or "player"; auraForm.unit:SetText("单位："..(P.unit=="player" and "自身" or "目标")); pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end)
 auraForm.filter=makeButton(auraForm,"类型：增益",160,-70,128,28,function() P.filter=P.filter=="HELPFUL" and "HARMFUL" or P.filter=="HARMFUL" and "HELPFUL" or "HELPFUL"; auraForm.filter:SetText("类型："..(P.filter=="HELPFUL" and "增益" or "减益")); pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end)
 auraForm.probe=makeButton(auraForm,"自动探测类型",440,-70,148,28,probeAndUnify)
 field(cdmForm,"cdm",24,-12,"CDM 提示框里的 SpellID","spellID",216); field(cdmForm,"cdm",264,-12,"优先级（1～100）","priority",216)
 cdmForm.identity=makeLabel(cdmForm,"填写 CDM 提示框里的 SpellID，或打开目录选择；系统会自动识别类别和冷却 ID。",24,-64,712)
 fields.cdm.spellID:SetScript("OnTextChanged",function(_,user)
  if user and not setting then
   catalogChoice=nil; pending=true
   status("SpellID 已修改；待按公开 CDM 目录解析，暂存前不会改变当前配置。")
   if refreshCDMPreview then refreshCDMPreview() end
  end
 end)
 cdmForm.categories={}
  cdmForm.categoryFilter=makeLabel(cdmForm,"目录筛选：",24,-60,96)
  cdmForm.categoryAll=makeButton(cdmForm,"全部类型",128,-82,104,28,function() selectCategory(nil) end)
 for index=1,4 do
  local value=index-1
   cdmForm.categories[index]=makeButton(cdmForm,categoryNames[value],240+(index-1)*112,-82,104,28,function() selectCategory(value) end)
 end
 cdmForm.enabled=trackEditor(CreateFrame("CheckButton",nil,cdmForm,"InterfaceOptionsCheckButtonTemplate")); cdmForm.enabled:SetPoint("TOPLEFT",cdmForm,"TOPLEFT",504,-88); cdmForm.enabled.Text:SetText("启用此槽")
 if cdmForm.enabled.Text then
  clearShadow(cdmForm.enabled.Text)
  if type(cdmForm.enabled.Text.SetTextColor)=="function" then pcall(cdmForm.enabled.Text.SetTextColor,cdmForm.enabled.Text,unpack(UI.text)) end
 end
 cdmForm.enabled:SetScript("OnClick",function() if not setting then pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end end)
  auraForm.enabled=trackEditor(CreateFrame("CheckButton",nil,auraForm,"InterfaceOptionsCheckButtonTemplate")); auraForm.enabled:SetPoint("TOPLEFT",auraForm,"TOPLEFT",304,-68); auraForm.enabled.Text:SetText("启用此槽")
 if auraForm.enabled.Text then
  clearShadow(auraForm.enabled.Text)
  if type(auraForm.enabled.Text.SetTextColor)=="function" then pcall(auraForm.enabled.Text.SetTextColor,auraForm.enabled.Text,unpack(UI.text)) end
 end
 auraForm.enabled:SetScript("OnClick",function() if not setting then pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end end)
  f.status=makeLabel(f,"",24,-544,712)
  local actions=trackEditor(CreateFrame("Frame",nil,f)); actions:SetPoint("TOPLEFT",f,"TOPLEFT",24,-568); actions:SetSize(712,60)
 makeButton(actions,"暂存条目",0,-14,128,32,stage)
 makeButton(actions,"删除所选",136,-14,128,32,deleteSelected)
 f.undo=makeButton(actions,"撤销删除",272,-14,128,32,function()
  if not navigationAllowed() then return end
  if not deleted or deleted.class~=class or deleted.kind~=kind then status("当前清单没有可撤销的删除。") return end
  local d=getDraft(); table.insert(d.profile[kind],math.min(deleted.index,#d.profile[kind]+1),deleted.row)
  local clean,why=lab.ObservationValidator.profile(d.profile); if not clean then status("撤销失败："..(why or "配置无效")); return end
  d.profile=clean; d.dirty=true; deleted=nil; refresh(); status("已撤销删除；仍需保存当前角色。")
 end)
 makeButton(actions,"放弃草稿",408,-14,128,32,discard)
 makeButton(actions,"保存当前角色",544,-14,168,32,save)
   makeLabel(f,"CDM 只需输入提示框中的 SpellID 或从目录选择；系统按公开目录识别类别与冷却 ID。目录不完整或身份多义时不会猜测。",24,-638,712)
  f.assetStatus=makeLabel(f,"",24,-666,712)
 auraForm.inputs=fields.aura; cdmForm.inputs=fields.cdm
  trackingEditor=false
  local pagePanel=CreateFrame("Frame",nil,f); pagePanel:SetSize(760,720); pagePanel:SetPoint("TOPLEFT",f,"TOPLEFT",0,0); f.pagePanel=pagePanel
  f.pageTitle=makeLabel(pagePanel,"",24,-138,712,FONT.page)
  f.pageBody=makeLabel(pagePanel,"",24,-170,712,FONT.body)
  if type(f.pageBody.SetJustifyV)=="function" then f.pageBody:SetJustifyV("TOP") end
  if type(f.pageBody.SetWordWrap)=="function" then f.pageBody:SetWordWrap(true) end
  if type(f.pageBody.SetHeight)=="function" then f.pageBody:SetHeight(340) end
  f.pageNotice=makeLabel(pagePanel,"",24,-520,712)
  f.pageRefresh=makeButton(pagePanel,"刷新当前页",24,-566,144,32,function()
   if activePage=="assets" and lab.Format10Assets then pcall(lab.Format10Assets.update) end
   if window.pageNotice then window.pageNotice:SetText("") end
   refreshWorkspacePage(true)
  end)
  f.pageRuntime=makeButton(pagePanel,"派发设置",176,-566,160,32,function()
   if P.open then P.open("controls") else status("运行设置页不可用。") end
  end)
  pagePanel:Hide()
 f:Hide(); return f
end
function P.isShown() return window and window:IsShown() or false end
function P.open(section,callback)
 if type(section)=="function" then callback=section; section="aura" end
 if section==nil then section="aura" end
 if not pageNames[section] then section="aura" end
 if not window then build() end
 local activeClass=currentClass()
 if activeClass~=class then
  if draftState and (pending or draftState.dirty) then
   onClose=callback; window:Show(); status("当前角色已变化；请先放弃旧角色草稿，再编辑当前角色配置。")
   return false
  end
  class=activeClass; draftState=nil; pending=false; selected=nil; deleted=nil
 end
 if section~=activePage and pending then
  onClose=callback; window:Show(); status("当前输入尚未暂存；请先暂存条目或放弃输入后再切换页面。")
  return false
 end
 activePage=section
 if section=="aura" or section=="cdm" then kind=section end
 if not P.isShown() and not draftState then getDraft() end
 onClose=callback; refresh(); fieldsFor(nil); window:Show(); return draftState~=nil
end
function P.close() return close() end
