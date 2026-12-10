local _, lab=...
local P={}; lab.Workspace=P
local classes={{"战士","WARRIOR"},{"圣骑士","PALADIN"},{"猎人","HUNTER"},{"潜行者","ROGUE"},{"牧师","PRIEST"},{"萨满祭司","SHAMAN"},{"法师","MAGE"},{"术士","WARLOCK"},{"德鲁伊","DRUID"}}
local pages={"状态总览","动作目录","光环管理","CDM 管理","AP 设置","资源索引","诊断中心"}
local frame,model,classIndex,page= nil,nil,7,1
local nav={}
local cdmCatalog,cdmCatalogClass=nil,nil
local catalogPage,selectedPage,selectedIndex=1,1,nil
local catalogSearch=""
local removed
local actionPage=1
local actionKind,actionBound,actionSearch=1,false,""
local assetSummary
local actionKinds={"全部","技能","宏","物品"}
local cdmCategoryNames={[0]="核心冷却",[1]="功能冷却",[2]="增益图标",[3]="增益条"}
local keyNames={"Q","E","R","F","1","2","3","4","5","Z","X","C","V","T","G","F1","F2","F3","F4","\x60"}
keyNames[24]="6"; keyNames[25]="7"; keyNames[26]="8"; keyNames[27]="9"; keyNames[28]="0"; keyNames[29]="-"; keyNames[30]="="
local function binding(token)
 if type(token)~="number" or token==0 then return "未识别" end
 local prefix=({[0]="",[1]="ALT-",[2]="CTRL-",[3]="SHIFT-"})[math.floor(token/64)]
 local key=keyNames[token%64]
 return prefix and key and prefix..key or "未识别"
end
local refresh
local anchors={CENTER=true,TOP=true,BOTTOM=true,LEFT=true,RIGHT=true,TOPLEFT=true,TOPRIGHT=true,BOTTOMLEFT=true,BOTTOMRIGHT=true}
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil end
 if kind=="number" and (value~=value or value < -10000 or value > 10000) then return nil end
 return value
end
local function savedPosition(db)
 local ok,point,relative,x,y=pcall(function()
  local p=public(db.workspaceWindow,"table"); if not p or public(p.version,"number")~=1 then return end
  return public(p.point,"string"),public(p.relative,"string"),public(p.x,"number"),public(p.y,"number")
 end)
 if ok and anchors[point] and anchors[relative] and x and y then return point,relative,x,y end
end
local function class() return classes[classIndex][2] end
local function playerClass()
 if type(UnitClass)~="function" then return nil end
 local ok,_,token=pcall(UnitClass,"player")
 return ok and public(token,"string") or nil
end
local function ensureCDMCatalog(force)
 local token=playerClass()
 if not token or token~=class() then return false end
 if force or not cdmCatalog or cdmCatalogClass~=token then
  cdmCatalog=lab.CDMCatalog.discover(); cdmCatalogClass=token; catalogPage=1
 end
 return true
end
local function setStatus(s) frame.status:SetText(s) end
local function label(parent,text,x,y,width,font)
 local f=parent:CreateFontString(nil,"OVERLAY",font or "GameFontHighlight")
 f:SetPoint("TOPLEFT",x,y); if width then f:SetWidth(width); f:SetJustifyH("LEFT") end
 local color=font=="GameFontNormalLarge" and lab.UITheme.colors.accent or lab.UITheme.colors.text
 f:SetTextColor(unpack(color))
 f:SetText(text); return f
end
local function button(parent,text,x,y,w,fn)
 return lab.UITheme.button(parent,text,x,y,w,fn)
end
local function hideRow(row)
 if GameTooltip and GameTooltip:IsOwned(row) then GameTooltip:Hide() end
 row:Hide()
end
local function textQuality(obs,kind)
 if not obs then return "未初始化" end
 if obs.quality=="STALE" then return "过期／不可用" end
 if obs.quality=="UNKNOWN" then return "未知" end
 if obs.quality=="UNCONFIGURED" then return "未配置" end
 if obs.quality=="VISUAL_ONLY" then return "仅原生显示" end
 local prefix=obs.quality=="SIMULATED" and "模拟：" or (obs.quality=="PUBLIC" and "公开：" or nil)
 if not prefix then return "未知" end
 local v=obs.value
 if kind=="boolean" then
  if v==1 then return prefix.."是" elseif v==0 then return prefix.."否" end
 elseif kind=="cast" then
  return prefix..(v==0 and "空闲" or v==1 and "普通读条" or v==2 and "引导" or "未知")
 elseif type(v)=="number" then return prefix..v end
 return prefix.."未知"
end
local function optional(v,suffix)
 if type(v)~="number" then return "未测" end
 return string.format("%.2f",v)..(suffix or "")
end
local function changeClass(delta)
 classIndex=(classIndex-1+delta)%#classes+1
 selectedIndex=nil; selectedPage=1
 if page==4 then ensureCDMCatalog(false) end
 refresh()
end
local function build()
 local f=CreateFrame("Frame","TEFNextWorkspace",UIParent,"BackdropTemplate"); frame=f
 f:SetSize(880,560); f:SetPoint("CENTER"); f:SetFrameStrata("DIALOG"); f:SetMovable(true)
 f:SetClampedToScreen(true); f:EnableMouse(true); f:RegisterForDrag("LeftButton")
 f:SetScript("OnDragStart",function(self) self:StartMoving() end)
 f:SetScript("OnDragStop",function(self)
  self:StopMovingOrSizing()
  local ok,point,parent,relative,x,y=pcall(self.GetPoint,self,1)
  if not ok or type(issecretvalue)~="function" then return end
  local checked,secret=pcall(issecretvalue,parent)
  if not checked or secret~=false or parent~=UIParent then return end
  point,relative,x,y=public(point,"string"),public(relative,"string"),public(x,"number"),public(y,"number")
  if anchors[point] and anchors[relative] and x and y then
   TEF_StateLabDB.workspaceWindow={version=1,point=point,relative=relative,x=x,y=y}
  end
 end)
 local point,relative,x,y=savedPosition(TEF_StateLabDB)
 if point then f:ClearAllPoints(); f:SetPoint(point,UIParent,relative,x,y) end
 lab.UITheme.panel(f)
 -- 标题用途标识（呈现层）：本窗为只读诊断，配置请到 Format10 唯一入口；不改任何编辑或保存逻辑。
 label(f,"TEF NEXT  ·  只读诊断观察窗",24,-20,450,"GameFontNormalLarge")
 f.classLabel=label(f,"",490,-24,260)
 button(f,"关闭",784,-15,72,function() f:Hide() end)
 button(f,"上个职业",174,-54,96,function() changeClass(-1) end)
 button(f,"下个职业",278,-54,96,function() changeClass(1) end)
 f.runtime=label(f,"",390,-61,460)
 for i,title in ipairs(pages) do
  nav[i]=button(f,title,16,-98-(i-1)*42,142,function()
   if i~=page and (i==3 or i==4) then catalogSearch=""; if f.catalogSearch then f.catalogSearch:SetText("") end end
   page=i; selectedIndex=nil; selectedPage=1; catalogPage=1
   if i==4 then ensureCDMCatalog(false) end
   if f.scroll then f.scroll:SetVerticalScroll(0) end; refresh()
  end)
 end
 local scroll=CreateFrame("ScrollFrame",nil,f,"UIPanelScrollFrameTemplate")
 f.scroll=scroll
 scroll:SetPoint("TOPLEFT",f,"TOPLEFT",174,-98); scroll:SetSize(668,366); scroll:EnableMouseWheel(true)
 scroll:SetScript("OnMouseWheel",function(self,delta)
  local max=self:GetVerticalScrollRange(); local value=self:GetVerticalScroll()-delta*48
  self:SetVerticalScroll(math.max(0,math.min(max,value)))
 end)
 local content=CreateFrame("Frame",nil,scroll); content:SetSize(642,680); scroll:SetScrollChild(content)
 f.title=label(content,"",8,-8,610,"GameFontNormalLarge")
 f.body=label(content,"",8,-44,610); f.body:SetJustifyV("TOP"); f.body:SetHeight(580)
 f.observationHint=label(content,"点击左侧添加，选择右侧排序。草稿不改变实际信号。",8,-44,440)
 f.catalogTitle=label(content,"可添加目录",8,-78,288,"GameFontNormal")
 f.selectedTitle=label(content,"已选观察项",332,-78,288,"GameFontNormal")
 f.catalogRows={}; f.selectedRows={}
 for i=1,5 do
  local index=i
  f.catalogRows[i]=button(content,"",8,-100-(i-1)*32,288,function(self)
   local row=self.entry
   if not row then return end
   local ok,why
   if page==3 then ok,why=model:addAura(class(),row.id)
   else
    local token=playerClass()
    if not token or token~=class() then setStatus("只能添加当前角色职业的 CDM 目录。"); return end
    ok,why=model:addCDM(class(),row)
   end
   if not ok then setStatus("未添加："..(why or "目录项不可用")); return end
   refresh(); setStatus("已加入草稿；保存后尝试应用当前角色配置，未支持项保持未知。")
  end)
  f.selectedRows[i]=button(content,"",332,-100-(i-1)*32,288,function(self)
   if self.entryIndex then selectedIndex=self.entryIndex; refresh() end
  end)
  for _,rowButton in ipairs({f.catalogRows[i],f.selectedRows[i]}) do
   rowButton:HookScript("OnEnter",function(self)
    if GameTooltip and (self.entry or self.entryIndex) then
     GameTooltip:SetOwner(self,"ANCHOR_RIGHT"); GameTooltip:SetText(self:GetText()); GameTooltip:Show()
    end
   end)
   rowButton:HookScript("OnLeave",function(self)
    if GameTooltip and GameTooltip:IsOwned(self) then GameTooltip:Hide() end
   end)
  end
 end
 f.catalogPrev=button(content,"目录上一页",8,-264,120,function() catalogPage=math.max(1,catalogPage-1); refresh() end)
 f.catalogNext=button(content,"目录下一页",136,-264,120,function() catalogPage=catalogPage+1; refresh() end)
 f.selectedPrev=button(content,"清单上一页",332,-264,120,function() selectedPage=math.max(1,selectedPage-1); selectedIndex=nil; refresh() end)
 f.selectedNext=button(content,"清单下一页",460,-264,120,function() selectedPage=selectedPage+1; selectedIndex=nil; refresh() end)
 f.catalogSearchLabel=label(content,"搜索名称／ID",8,-304,296)
 f.catalogSearch=lab.UITheme.input(content,16,-328,144); f.catalogSearch:SetMaxLetters(64)
 f.catalogSearch:SetScript("OnTextChanged",function(self,user) if user then catalogSearch=self:GetText():lower(); catalogPage=1; refresh() end end)
 f.catalogSearch:SetScript("OnEscapePressed",function(self) self:ClearFocus() end)
 f.catalogSearch:SetScript("OnEnterPressed",function(self) self:ClearFocus() end)
 f.addAuraID=button(content,"添加光环 ID",170,-328,126,function()
  local value=tonumber(f.catalogSearch:GetText())
  local ok,why=model:addAura(class(),value)
  if not ok then setStatus("未添加："..(why or "光环 ID 无效")); return end
  local known=false
  for _,row in ipairs(lab.Config.frozenSlots()) do if row.id==value then known=true; break end end
  catalogSearch=""; f.catalogSearch:SetText(""); f.catalogSearch:ClearFocus()
  refresh(); setStatus(known and "已加入草稿；实际信号不变。" or "已加入草稿；保存后按玩家有益／有害存在性观察。")
 end)
 f.addCDMID=button(content,"添加 CDM ID",170,-328,126,function()
  local value=tonumber(f.catalogSearch:GetText())
  if not value or value~=value or value<1 or value>16777215 or value%1~=0 then setStatus("请输入有效的冷却 ID 或法术 ID。"); return end
  if playerClass()~=class() then setStatus("请选择当前角色职业。"); return end
  if not cdmCatalog or cdmCatalogClass~=class() then setStatus("CDM 目录未就绪，请先刷新目录。"); return end
  local found,count,matchedByCooldown,unknownCollision=nil,0,false,false
  for _,row in ipairs(cdmCatalog.rows) do
   if row.quality=="PUBLIC" and (row.cooldownID==value or row.spellID==value) then
    found=row; count=count+1
    if row.cooldownID==value then matchedByCooldown=true end
   elseif row.quality~="PUBLIC" and row.cooldownID==value then unknownCollision=true end
  end
  if count==0 and not unknownCollision then setStatus("当前 CDM 目录没有该 ID；请确认后刷新或搜索。"); return end
  if unknownCollision or count>1 or (cdmCatalog.partial and not matchedByCooldown) then
   setStatus("该 ID 无法唯一确认，请在左侧选择具体 CDM 条目。"); return
  end
  local ok,why=model:addCDM(class(),found)
  if not ok then setStatus("未添加："..(why or "目录项不可用")); return end
  catalogSearch=""; f.catalogSearch:SetText(""); f.catalogSearch:ClearFocus()
  refresh(); setStatus("CDM 已加入草稿，请保存；实际信号不变。")
 end)
 local function move(delta)
  local ok,value=model:move(class(),page==3 and "aura" or "cdm",selectedIndex,delta)
  if not ok then setStatus(value or "请先选择条目"); return end
  selectedIndex=value; selectedPage=math.floor((value-1)/5)+1; refresh(); setStatus("顺序已暂存，请保存配置。")
 end
 f.moveUp=button(content,"上移",332,-300,88,function() move(-1) end)
 f.moveDown=button(content,"下移",428,-300,88,function() move(1) end)
 f.remove=button(content,"删除",524,-300,88,function()
  local kind=page==3 and "aura" or "cdm"; local index=selectedIndex
  local ok,row=model:remove(class(),kind,index)
  if not ok then setStatus(row or "请先选择条目"); return end
  removed={class=class(),scope=model.scope,kind=kind,index=index,row=row}
  selectedIndex=nil; refresh(); setStatus("已暂存删除；可撤销或取消修改。")
 end)
 f.undo=button(content,"撤销删除",332,-332,120,function()
  local kind=page==3 and "aura" or "cdm"
  if not removed or removed.class~=class() or removed.scope~=model.scope or removed.kind~=kind then setStatus("没有可撤销的删除。"); return end
  local ok,why=model:restore(class(),kind,removed.index,removed.row)
  if not ok then setStatus(why or "无法撤销删除"); return end
  selectedIndex=removed.index; selectedPage=math.floor((selectedIndex-1)/5)+1; removed=nil; refresh(); setStatus("已撤销删除。")
 end)
 f.refresh=button(content,"刷新显示",8,-404,120,function() refresh(); setStatus("已读取现有快照；没有触发新的采样。") end)
 f.show=button(content,"显示 AP",136,-404,120,function() SlashCmdList.TEFSTATELAB("show"); refresh() end)
 f.hide=button(content,"隐藏 AP",264,-404,120,function() SlashCmdList.TEFSTATELAB("hide"); refresh() end)
 f.discover=button(content,"刷新 CDM 目录",466,-44,150,function()
  if not ensureCDMCatalog(true) then setStatus("请切换到当前角色职业后刷新 CDM 目录。"); return end
  refresh(); setStatus(cdmCatalog.partial and "CDM 目录部分未知；只显示身份可确认的条目。" or "已刷新当前角色的 CDM 目录；目录不代表技能已学或状态生效。")
 end)
 f.actionPrevious=button(content,"上一组按钮",8,-450,120,function() actionPage=math.max(1,actionPage-1); refresh() end)
 f.actionNext=button(content,"下一组按钮",136,-450,120,function() actionPage=actionPage+1; refresh() end)
 f.actionType=button(content,"分类：全部",264,-450,120,function()
  actionKind=actionKind%#actionKinds+1; actionPage=1; refresh()
 end)
 f.actionBound=button(content,"按键：全部",392,-450,120,function()
  actionBound=not actionBound; actionPage=1; refresh()
 end)
 f.searchLabel=label(content,"搜索名称、ID 或槽位",8,-490,220)
 f.search=lab.UITheme.input(content,16,-512,220); f.search:SetMaxLetters(64)
 f.search:SetScript("OnTextChanged",function(self,user) if user then actionSearch=self:GetText():lower(); actionPage=1; refresh() end end)
 f.search:SetScript("OnEscapePressed",function(self) self:ClearFocus() end)
 f.search:SetScript("OnEnterPressed",function(self) self:ClearFocus() end)
 f.exportAssets=button(content,"生成公开资源清单",8,-450,180,function()
  local ok,value=lab.AssetCatalog.export(TEF_StateLabDB,lab.ActionCatalog,cdmCatalog)
  if not ok then setStatus("资源清单未生成："..(value or "未知错误")); return end
  assetSummary={count=#value.entries,partial=value.partial}
  refresh(); setStatus("已保存公开元数据；请正常退出游戏或重载以写入 SavedVariables。")
 end)
 f.status=label(f,"",174,-485,660)
 f.scope=button(f,"切换角色覆盖",400,-514,152,function()
  model:setScope(model.scope=="class" and "character" or "class")
  selectedIndex=nil; selectedPage=1
  refresh()
 end)
 button(f,"取消修改",568,-514,120,function()
  local ok,why=model:cancel(class()); if not ok then setStatus("取消失败："..(why or "读取失败")); return end
  selectedIndex=nil; removed=nil; refresh(); setStatus("已恢复当前配置；其他职业草稿保留。")
 end)
 button(f,"保存配置",704,-514,120,function()
  local ok,why=model:save(class()); if not ok then setStatus("保存失败："..(why or "配置无效")); return end
  removed=nil; refresh(); setStatus("当前配置已保存；当前角色观察将更新，不支持的条目保持未知。")
 end)
 f:Hide()
end
refresh=function()
 local p,why=model:profile(class())
 frame.classLabel:SetText((model.scope=="class" and "职业默认：" or "角色覆盖：")..classes[classIndex][1].."（"..class().."）")
 frame.scope:SetText(model.scope=="class" and "切换角色覆盖" or "切换职业默认")
 frame.title:SetText(pages[page])
 for i,b in ipairs(nav) do b:SetText((i==page and "当前 · " or "")..pages[i]); lab.UITheme.select(b,i==page) end
 if not p then
  frame.body:SetText("配置不可读取："..(why or "未知")); frame.body:Show()
  for i=1,5 do frame.catalogRows[i].entry=nil; hideRow(frame.catalogRows[i]); frame.selectedRows[i].entryIndex=nil; hideRow(frame.selectedRows[i]) end
  for _,control in ipairs({frame.observationHint,frame.catalogTitle,frame.selectedTitle,frame.catalogPrev,frame.catalogNext,
    frame.selectedPrev,frame.selectedNext,frame.catalogSearchLabel,frame.catalogSearch,frame.moveUp,frame.moveDown,frame.remove,frame.undo,frame.discover,frame.addAuraID,frame.addCDMID}) do control:Hide() end
  setStatus("配置未更改。"); return
 end
 local snapshot=lab.publicSnapshot()
 local o=snapshot.observations
 local view=snapshot.pattern and "测试图案" or (snapshot.mode==0 and "模拟模式" or "实机模式")
 local display=snapshot.visible and "显示" or "隐藏"
 local catalog=snapshot.catalog
 frame.runtime:SetText("观察："..view.." · AP "..display.." · 世界"..(snapshot.world and "已进入" or "未进入"))
 local details
 if page==1 then
  details="数据来自现有采样快照；显示过期时不沿用旧值。\n\n"
   .."当前角色职业编号："..textQuality(o["职业"]).."    等级："..textQuality(o["等级"]).."\n"
   .."玩家存活："..textQuality(o["玩家存活"],"boolean").."\n"
   .."战斗："..textQuality(o["战斗"],"boolean").."    移动："..textQuality(o["移动"],"boolean").."\n"
   .."目标存在："..textQuality(o["目标存在"],"boolean").."    敌对："..textQuality(o["目标敌对"],"boolean").."\n"
   .."玩家施法："..textQuality(o["施法"],"cast").."\n\n"
   .."Format 9：32 × 37 格，每格 3 × 3 物理像素。\n"
   .."当前职业观察草稿：光环 "..#p.draft.aura.."，CDM "..#p.draft.cdm.."。"
 elseif page==2 then
  details="沿用现有目录：96 个原生按钮，动作槽扫描范围 1～180。\n"
   .."本页不重新扫描，不改变技能、宏、物品及绑定兼容。\n\n"
   .."目录状态："..(catalog.available and "已建立" or "未知／未初始化").."\n"
   .."目录代次："..catalog.revision.."    技能身份："..catalog.rows.."\n"
   .."未解析宏："..catalog.macros.."    未知身份："..catalog.unknown.."\n"
   .."目录待刷新："..(catalog.dirty and "是" or "否").."\n\n"
   .."原生按钮目录（不重新采样）：\n"
  local buttons=lab.ActionCatalog.buttons or {}
  local names={}
  for _,entry in ipairs(lab.ActionCatalog.nameRows or {}) do names[(entry.item and "i:" or "s:")..entry.id]=entry.name end
  local filtered={}
  for i=1,96 do
   local row=buttons[i]
   local typ=row and (row.item and "物品" or (row.macro and "宏" or (row.id and "技能" or "未知／空"))) or "未初始化"
   local name=row and row.id and names[(row.item and "i:" or "s:")..row.id] or nil
   local line=i.."  "..typ.."  "..(name or "名称未知").."  ID "..(row and row.id or "未知").."  槽 "..(row and row.slot or "未知").."  按键 "..binding(row and row.token)
   if (actionKind==1 or typ==actionKinds[actionKind]) and (not actionBound or (row and row.token and row.token~=0))
    and (actionSearch=="" or line:lower():find(actionSearch,1,true)) then
    filtered[#filtered+1]=line
   end
  end
  local pages=math.max(1,math.ceil(#filtered/8)); actionPage=math.min(actionPage,pages)
  details=details.."筛选结果 "..#filtered.." 条，第 "..actionPage.." / "..pages.." 页\n"
  for i=(actionPage-1)*8+1,math.min(actionPage*8,#filtered) do details=details..filtered[i].."\n" end
  details=details.."仅显示可识别按键；未识别不等于未绑定。"
 elseif page==3 then
  details=""
 elseif page==4 then
  details=""
 elseif page==5 then
  details="当前实验信号：Format 9 基础帧及独立槽扩展，32 × 54，共 1728 格。\n"
   .."每格 3 × 3 物理像素；客户区坐标 16、128。\n"
   .."现有显示／隐藏命令保持原行为，隐藏不等于关闭本窗口。\n\n"
   .."候选预览（仅算术模拟，不绘制信号）：\n"
   .."160 × 16 = 2560 格；3 × 3 像素时为 480 × 48 像素。\n"
   .."候选方案未批准、未接入协议、未实测；位置调整与拖动尚未实现。"
 elseif page==6 then
  details="可从已有动作目录和已刷新 CDM 目录生成公开资源元数据。\n"
   .."只保存对象 ID、公开 FileDataID、来源和质量，不导出图片或宏正文。\n"
   ..(assetSummary and ("本次清单："..assetSummary.count.." 条"..(assetSummary.partial and "（部分／未知）" or "（已读取）")) or "本次会话尚未生成清单。").."\n"
   .."SavedVariables 在正常重载或退出时落盘。\n"
   .."本地 CASC、BLP 提取及客户端兼容性尚未验证。"
 else
  details="状态来源：现有采样快照（模拟模式会明确标记）。\n"
   .."世界："..(snapshot.world and "已进入" or "未进入").."    布局："..(snapshot.layoutReady and "已初始化" or "未知／未初始化").."\n"
   .."编码错误："..(snapshot.encodingError and "是" or "否").."    错误计数："..snapshot.errors.."\n"
   .."采样次数："..snapshot.samples.."    绘制次数："..snapshot.draws.."\n"
   .."最近采集："..optional(snapshot.collectMs," 毫秒").."    最近绘制："..optional(snapshot.drawMs," 毫秒").."\n\n"
   .."采样耗时为插件现有局部计时，不是完整性能结论。\n"
   .."CPU、内存、完整帧识别率与 30 分钟实测：尚未测量。"
 end
 frame.body:SetText(details)
 local observing=page==3 or page==4
 if observing then frame.body:Hide() else frame.body:Show() end
 local controls={frame.observationHint,frame.catalogTitle,frame.selectedTitle,frame.catalogPrev,frame.catalogNext,
  frame.selectedPrev,frame.selectedNext,frame.catalogSearchLabel,frame.catalogSearch,frame.moveUp,frame.moveDown,frame.remove,frame.undo}
 for _,control in ipairs(controls) do if observing then control:Show() else control:Hide() end end
 if observing then
  local kind=page==3 and "aura" or "cdm"
  frame.catalogSearchLabel:SetText(page==3 and "搜索名称／ID；可输入光环 ID 添加" or "搜索名称／法术 ID／冷却 ID")
  if page==4 and cdmCatalog and cdmCatalog.partial and #cdmCatalog.rows==0 then
   frame.observationHint:SetText("CDM 目录未就绪或不可读取；请稍后点击刷新。")
  elseif page==4 then
   frame.observationHint:SetText("点击目录添加；条目可能未学，草稿不改变实际信号。")
  else frame.observationHint:SetText("点击左侧添加，选择右侧排序。草稿不改变实际信号。") end
  local entries=page==3 and lab.Config.frozenSlots() or ((cdmCatalog and cdmCatalogClass==class() and playerClass()==class()) and cdmCatalog.rows or {})
  local filtered={}
  for _,row in ipairs(entries) do
   local name=page==3 and lab.ObservationNames.spell(row.id) or row.name
   local id=page==3 and row.id or row.cooldownID
   local text=(name or "名称未知").." · "..id
   if page==4 then text=text.." · "..(cdmCategoryNames[row.category] or "未知分类") end
   local searchText=text..(page==4 and (" "..tostring(row.spellID or "")) or "")
   if (page==3 or row.quality=="PUBLIC") and (catalogSearch=="" or searchText:lower():find(catalogSearch,1,true)) then filtered[#filtered+1]={row=row,text=text} end
  end
  local maxCatalog=math.max(1,math.ceil(#filtered/5)); catalogPage=math.min(catalogPage,maxCatalog)
  local list=p.draft[kind]; local maxSelected=math.max(1,math.ceil(#list/5)); selectedPage=math.min(selectedPage,maxSelected)
  local catalogStatus
  if page==3 then catalogStatus=" · 历史定义"
  elseif not playerClass() or playerClass()~=class() then catalogStatus=" · 请选当前职业"
  elseif not cdmCatalog or cdmCatalogClass~=class() then catalogStatus=" · 待刷新"
  else catalogStatus=cdmCatalog.partial and " · 部分未知" or " · 当前角色" end
  frame.catalogTitle:SetText("可添加目录 "..#filtered.."项 "..catalogPage.."/"..maxCatalog..catalogStatus)
  frame.selectedTitle:SetText("已选观察项 "..#list.." · "..selectedPage.."/"..maxSelected)
  for i=1,5 do
   local candidate=filtered[(catalogPage-1)*5+i]; local cb=frame.catalogRows[i]
   if candidate then cb.entry=candidate.row; cb:SetText(candidate.text); cb:Show() else cb.entry=nil; hideRow(cb) end
   local index=(selectedPage-1)*5+i; local row=list[index]; local sb=frame.selectedRows[i]
   if row then
    local name=lab.ObservationNames.observation(kind,row) or "名称未知"
    local id=kind=="aura" and row.spellID or row.cooldownID
    local category=kind=="cdm" and (" · "..(cdmCategoryNames[row.category] or "未知分类")) or (row.mode=="unresolved" and " · 玩家有益／有害存在" or "")
    sb.entryIndex=index; sb:SetText((selectedIndex==index and "已选 " or "")..index..". "..name.." · "..id..category..(row.enabled and "" or " · 已停用"))
    lab.UITheme.select(sb,selectedIndex==index); sb:Show()
   else sb.entryIndex=nil; hideRow(sb) end
  end
 else
  for i=1,5 do hideRow(frame.catalogRows[i]); hideRow(frame.selectedRows[i]) end
 end
 if page==1 or page==5 or page==7 then frame.refresh:Show() else frame.refresh:Hide() end
 if page==5 then frame.show:Show(); frame.hide:Show() else frame.show:Hide(); frame.hide:Hide() end
 if page==4 then frame.discover:Show() else frame.discover:Hide() end
 if page==3 then frame.addAuraID:Show() else frame.addAuraID:Hide() end
 if page==4 then frame.addCDMID:Show() else frame.addCDMID:Hide() end
 frame.actionType:SetText("分类："..actionKinds[actionKind])
 frame.actionBound:SetText(actionBound and "按键：已识别" or "按键：全部")
 for _,control in ipairs({frame.actionPrevious,frame.actionNext,frame.actionType,frame.actionBound,frame.search,frame.searchLabel}) do if page==2 then control:Show() else control:Hide() end end
 if page==6 then frame.exportAssets:Show() else frame.exportAssets:Hide() end
 setStatus("Format 9 · 只读实验 · "..(p.dirty and "当前配置有未保存修改" or "当前配置无未保存修改"))
end
function P.isShown() return frame and frame:IsShown() or false end
function P.openObservation(db)
 if not P.isShown() then P.toggle(db) end
 if page~=3 then catalogSearch=""; frame.catalogSearch:SetText("") end
 page=3; selectedIndex=nil; selectedPage=1; catalogPage=1; if frame.scroll then frame.scroll:SetVerticalScroll(0) end; refresh()
end
function P.invalidateCDMCatalog()
 cdmCatalog=nil; cdmCatalogClass=nil; catalogPage=1
 if P.isShown() and page==4 then refresh(); setStatus("CDM 数据已变化；请刷新目录后添加。") end
end
function P.toggle(db)
 if not model then model=lab.WorkspaceModel.new(db) end
 if not frame then
  if type(UnitClass)=="function" and type(issecretvalue)=="function" then
   local ok,_,token=pcall(UnitClass,"player")
   if ok then local checked,secret=pcall(issecretvalue,token); if checked and secret==false and type(token)=="string" then
    for i,v in ipairs(classes) do if v[2]==token then classIndex=i; break end end
   end end
  end
  build()
 end
 if frame:IsShown() then frame:Hide() else
  local ok,w,h=pcall(function() return UIParent:GetWidth(),UIParent:GetHeight() end)
  if ok then
   w,h=public(w,"number"),public(h,"number")
   if w and h and w>0 and h>0 then frame:SetScale(math.min(1,math.max(0.5,math.min((w-16)/880,(h-16)/560)))) end
  end
  if page==4 then ensureCDMCatalog(false) end
  refresh(); frame:Show()
 end
end
