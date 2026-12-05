local _,lab=...
local P={}; lab.ObservationPanel=P
local PAGE_SIZE=4
local window,fields,rows,db=nil,{aura={},cdm={}}, {},nil
local class,kind,page,selected=nil,"aura",1,nil
local draftState,pending,setting,deleted,onClose=nil,false,false,nil,nil
local viewMode="slots"
local catalogCategory=0
local categoryNames={[0]="核心冷却",[1]="功能冷却",[2]="增益图标",[3]="增益条"}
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
 if window and window.status then window.status:SetText(text or "") end
end
local function makeLabel(parent,text,x,y,width)
 local label=parent:CreateFontString(nil,"OVERLAY","GameFontHighlight")
 label:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 if width then label:SetWidth(width); label:SetJustifyH("LEFT") end
 label:SetText(text); return label
end
local function makeButton(parent,text,x,y,width,height,callback)
 local item=CreateFrame("Button",nil,parent,"UIPanelButtonTemplate")
 item:SetSize(width,height or 28); item:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 item:SetText(text); item:SetScript("OnClick",callback); return item
end
local function makeInput(parent,x,y,width,key,group)
 local edit=CreateFrame("EditBox",nil,parent,"InputBoxTemplate")
 edit:SetSize(width,26); edit:SetPoint("TOPLEFT",parent,"TOPLEFT",x,y)
 edit:SetAutoFocus(false); edit:SetMaxLetters(24)
 edit:SetScript("OnTextChanged",function(_,user) if user and not setting then pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end end)
 edit:SetScript("OnEscapePressed",function(self) self:ClearFocus() end)
 edit:SetScript("OnEnterPressed",function(self) self:ClearFocus() end)
 fields[group][key]=edit; return edit
end
local function entryName(row)
 if row.catalog and row.name then
  if kind=="aura" then return row.name.." · 法术 ID "..row.spellID end
  return row.name.." · "..(categoryNames[row.category] or "分类未知").." · CDM "..row.cooldownID.." · 技能 "..(row.spellID or "未知")
 end
 local id=kind=="aura" and row.spellID or row.spellID or row.cooldownID
 local name
 if type(id)=="number" and type(C_Spell)=="table" and type(C_Spell.GetSpellName)=="function" then
  local ok,value=pcall(C_Spell.GetSpellName,id)
  if ok and type(issecretvalue)=="function" then
   local checked,secret=pcall(issecretvalue,value)
   if checked and secret==false and type(value)=="string" then name=value end
  end
 end
 if kind=="aura" then return (name and (name.." · ") or "").."法术 "..row.spellID.." · "..(row.unit or "未知").." · "..(row.filter or "未知")..(row.threshold and (" · ≥"..row.threshold.."层") or " · 存在") end
 return (name and (name.." · ") or "")..(categoryNames[row.category] or "未知分类").." · 冷却 "..row.cooldownID.." · 技能 "..(row.spellID or "未指定")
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
   if row.category==catalogCategory and queryMatches(query,row.name or "名称未知",row.cooldownID,row.spellID or "",categoryNames[row.category] or "") then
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
  put("cooldownID",row and row.cooldownID); put("spellID",row and row.spellID); put("priority",row and row.priority or 50)
  P.category=row and row.category or 0
  for index,button in ipairs(window.cdmForm.categories) do
   local category=index-1; local activeCategory=viewMode=="catalog" and catalogCategory or P.category
   button:SetText((activeCategory==category and "● " or "○ ")..categoryNames[category])
  end
  window.cdmForm.enabled:SetChecked(row==nil or row.enabled==true)
 end
 setting=false; pending=false
 window.editor:SetText(selected and ("编辑第 "..selected.." 项") or "新增观察项")
end
local function selectCategory(category)
 if viewMode=="catalog" then
  catalogCategory=category
  for index,button in ipairs(window.cdmForm.categories) do local value=index-1; button:SetText((catalogCategory==value and "● " or "○ ")..categoryNames[value]) end
  refresh(); return
 end
 if P.category==category then return end
 P.category=category
 for index,button in ipairs(window.cdmForm.categories) do
  local value=index-1; button:SetText((P.category==value and "● " or "○ ")..categoryNames[value])
 end
 pending=true; status("CDM 分类有未暂存修改；请暂存条目后再切换。")
end
local function navigationAllowed()
 if pending then status("有输入尚未暂存；请先暂存条目或放弃当前输入。") return false end
 return true
end
local refresh
local function fieldText(key) return fields[kind][key]:GetText():match("^%s*(.-)%s*$") end
local function integerText(key,optional,min,max)
 local text=fieldText(key)
 if optional and text=="" then return nil,true end
 local value=tonumber(text)
 if not value or value%1~=0 or value<min or value>max then return nil,false end
 return value,true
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
 local cooldownID,idOK=integerText("cooldownID",false,1,16777215)
 local spellID,spellOK=integerText("spellID",true,1,16777215)
 if not idOK then return nil,"CDM 冷却 ID 需为有效正整数" end
 if not spellOK then return nil,"技能 ID 需为有效正整数，未知时可留空" end
 return {category=P.category or 0,cooldownID=cooldownID,spellID=spellID,priority=priority,enabled=enabled}
end
local function stage()
 local d,why=getDraft(); if not d then status(why); return false end
 local row,reason=rowFromFields(); if not row then status("未暂存："..reason); return false end
 local profile=clone(d.profile); local list=profile[kind]
 if selected then list[selected]=row
 else
  if #list>=16 then status("每类最多配置 16 个观察槽。") return false end
  list[#list+1]=row
 end
 local clean,invalid=lab.ObservationValidator.profile(profile)
 if not clean then status("未暂存："..(invalid or "观察配置无效")); return false end
 d.profile=clean; d.dirty=true; selected=nil; fieldsFor(nil); refresh()
 status("条目已暂存；点击“保存当前角色”后才会生效。")
 return true
end
local function selectKind(value)
 if not navigationAllowed() then return end
 kind=value; page=1; selected=nil; fieldsFor(nil); refresh()
end
local function selectCatalog(row)
 if not navigationAllowed() or not row or not row.catalog then return end
 local d,why=getDraft(); if not d then status(why); return end
 local current=selected and d.profile[kind][selected] or nil
 fieldsFor(current)
 if kind=="aura" then
  fields.aura.id:SetText(tostring(row.spellID))
 else
  P.category=row.category; fields.cdm.cooldownID:SetText(tostring(row.cooldownID))
  fields.cdm.spellID:SetText(row.spellID and tostring(row.spellID) or "")
  for index,button in ipairs(window.cdmForm.categories) do local value=index-1; button:SetText((P.category==value and "● " or "○ ")..categoryNames[value]) end
 end
 pending=true; viewMode="slots"; page=selected and math.floor((selected-1)/PAGE_SIZE)+1 or 1
 window.search:SetText(""); refresh()
 status("已带入精确目录身份；尚未修改草稿，点击“暂存条目”后才会加入或替换。")
end
refresh=function()
 if not window then return end
 if window.auraForm then window.auraForm:SetShown(kind=="aura") end
 if window.cdmForm then window.cdmForm:SetShown(kind=="cdm") end
 window.searchLabel:SetText(viewMode=="catalog" and "技能／光环目录搜索" or "当前清单搜索")
 window.catalogToggle:SetText(viewMode=="catalog" and "返回观察槽" or "打开技能目录")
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
 window.summary:SetText("光环 "..#d.profile.aura.." / 16　·　CDM "..#d.profile.cdm.." / 16　·　"..(d.dirty and "有未保存修改" or "已载入当前角色配置"))
 for i,item in ipairs(rows) do
  local index=(page-1)*PAGE_SIZE+i; local entry=visible[index]
  if entry then
   if viewMode=="catalog" then
    item.catalog=entry; item.index=nil
    item:SetText("目录 · "..entryName(entry).." · 点击带入编辑框")
   else
    local row=entry.row; item.catalog=nil; item.index=entry.index
    item:SetText((selected==entry.index and "▶ " or "")..entry.index..". "..entryName(row).."　"..(row.enabled and "启用" or "停用").."　优先级 "..row.priority.."　"..publicStatus(row))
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
  if kind=="cdm" and lab.CDMCatalog then catalogCategory=P.category; lab.CDMCatalog.discover(true) end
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
 f:SetScript("OnDragStart",f.StartMoving); f:SetScript("OnDragStop",f.StopMovingOrSizing)
 f.TitleText:SetText("TEF Next · 光环与 CDM 观察配置")
 if f.CloseButton then f.CloseButton:SetScript("OnClick",close) end
 makeLabel(f,"编辑仅作用于当前角色；光环／CDM 各最多 16 槽。未接入或待定义的状态保持未知。",24,-48,712)
 makeButton(f,"关闭",640,-16,96,28,close)
 f.class=makeLabel(f,"",24,-82,352)
 makeButton(f,"光环",400,-74,120,28,function() selectKind("aura") end)
 makeButton(f,"CDM",528,-74,120,28,function() selectKind("cdm") end)
 f.kind=makeLabel(f,"",24,-118,300); f.summary=makeLabel(f,"",24,-146,380)
 f.searchLabel=makeLabel(f,"搜索当前清单或目录",420,-118,220)
 f.search=CreateFrame("EditBox",nil,f,"InputBoxTemplate"); f.search:SetSize(210,24); f.search:SetPoint("TOPLEFT",f,"TOPLEFT",420,-138); f.search:SetAutoFocus(false); f.search:SetMaxLetters(64)
 f.search:SetScript("OnTextChanged",function() page=1; refresh() end)
 f.catalogRefresh=makeButton(f,"刷新目录",642,-140,94,28,function()
  if viewMode=="catalog" then
   if kind=="aura" and lab.ActionCatalog then lab.ActionCatalog.dirty=true; pcall(lab.ActionCatalog.refresh) end
   if kind=="cdm" and lab.CDMCatalog then lab.CDMCatalog.discover(true) end
   page=1; refresh(); status("目录已刷新；状态来源仍按公开 API 逐项标注。")
  end
 end)
 for i=1,PAGE_SIZE do
  local item=makeButton(f,"",24,-168-(i-1)*44,712,40,function(self)
   if self.catalog then selectCatalog(self.catalog); return end
   if not navigationAllowed() or not self.index then return end
   selected=self.index; fieldsFor(getDraft().profile[kind][selected]); refresh()
  end); rows[i]=item
 end
 makeButton(f,"上一页",24,-352,96,28,function() if navigationAllowed() then page=page-1; selected=nil; fieldsFor(nil); refresh() end end)
 makeButton(f,"下一页",128,-352,96,28,function() if navigationAllowed() then page=page+1; selected=nil; fieldsFor(nil); refresh() end end)
 f.page=makeLabel(f,"",232,-359,144)
 f.moveUp=makeButton(f,"上移",384,-352,64,28,function() moveSelected(-1) end)
 f.moveDown=makeButton(f,"下移",452,-352,64,28,function() moveSelected(1) end)
 makeButton(f,"新增",524,-352,96,28,function() if navigationAllowed() then viewMode="slots"; selected=nil; fieldsFor(nil); refresh() end end)
 f.catalogToggle=makeButton(f,"技能目录",624,-352,112,28,toggleCatalog)
 f.editor=makeLabel(f,"新增观察项",24,-392,250)
 local auraForm=CreateFrame("Frame",nil,f); auraForm:SetPoint("TOPLEFT",f,"TOPLEFT",0,-408); auraForm:SetSize(760,132); f.auraForm=auraForm
 local cdmForm=CreateFrame("Frame",nil,f); cdmForm:SetPoint("TOPLEFT",f,"TOPLEFT",0,-408); cdmForm:SetSize(760,132); f.cdmForm=cdmForm
 local function field(parent,group,x,y,title,key,width)
  makeLabel(parent,title,x,y,218); makeInput(parent,x,y-20,width or 210,key,group)
 end
 field(auraForm,"aura",24,-12,"法术 ID","id",216); field(auraForm,"aura",264,-12,"层数阈值（空＝只判断存在）","threshold",216); field(auraForm,"aura",504,-12,"优先级（1～100）","priority",216)
 auraForm.unit=makeButton(auraForm,"单位：自身",24,-70,128,28,function() P.unit=P.unit=="player" and "target" or P.unit=="target" and "player" or "player"; auraForm.unit:SetText("单位："..(P.unit=="player" and "自身" or "目标")); pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end)
 auraForm.filter=makeButton(auraForm,"类型：增益",160,-70,128,28,function() P.filter=P.filter=="HELPFUL" and "HARMFUL" or P.filter=="HARMFUL" and "HELPFUL" or "HELPFUL"; auraForm.filter:SetText("类型："..(P.filter=="HELPFUL" and "增益" or "减益")); pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end)
 field(cdmForm,"cdm",24,-12,"CDM 冷却 ID","cooldownID",216); field(cdmForm,"cdm",264,-12,"关联技能 ID（可空）","spellID",216); field(cdmForm,"cdm",504,-12,"优先级（1～100）","priority",216)
 cdmForm.categories={}
 for index=1,4 do
  local value=index-1
  cdmForm.categories[index]=makeButton(cdmForm,categoryNames[value],24+(index-1)*112,-70,104,28,function() selectCategory(value) end)
 end
 cdmForm.enabled=CreateFrame("CheckButton",nil,cdmForm,"InterfaceOptionsCheckButtonTemplate"); cdmForm.enabled:SetPoint("TOPLEFT",cdmForm,"TOPLEFT",472,-68); cdmForm.enabled.Text:SetText("启用此槽")
 cdmForm.enabled:SetScript("OnClick",function() if not setting then pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end end)
 auraForm.enabled=CreateFrame("CheckButton",nil,auraForm,"InterfaceOptionsCheckButtonTemplate"); auraForm.enabled:SetPoint("TOPLEFT",auraForm,"TOPLEFT",304,-68); auraForm.enabled.Text:SetText("启用此槽")
 auraForm.enabled:SetScript("OnClick",function() if not setting then pending=true; status("字段有未暂存修改；请暂存条目后再切换。") end end)
 f.status=makeLabel(f,"",24,-524,712)
 local actions=CreateFrame("Frame",nil,f); actions:SetPoint("TOPLEFT",f,"TOPLEFT",24,-548); actions:SetSize(712,60)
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
 makeLabel(f,"公开状态只采用可公开 API；目标光环、层数和受限 CDM 值会明确显示未知。目录选择保留精确 ID。",24,-620,712)
 f.assetStatus=makeLabel(f,"",24,-648,712)
 auraForm.inputs=fields.aura; cdmForm.inputs=fields.cdm
 f:Hide(); return f
end
function P.isShown() return window and window:IsShown() or false end
function P.open(callback)
 if not window then build() end
 local activeClass=currentClass()
 if activeClass~=class then
  if draftState and (pending or draftState.dirty) then
   onClose=callback; window:Show(); status("当前角色已变化；请先放弃旧角色草稿，再编辑当前角色配置。")
   return false
  end
  class=activeClass; draftState=nil; pending=false; selected=nil; deleted=nil
 end
 if not P.isShown() and not draftState then getDraft() end
 onClose=callback; refresh(); fieldsFor(nil); window:Show(); return draftState~=nil
end
function P.close() return close() end
