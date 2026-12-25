local _, lab = ...
local M=lab.ObservationManager
local P={}; lab.ObservationPanel=P
local classes={{"战士","WARRIOR"},{"圣骑士","PALADIN"},{"猎人","HUNTER"},{"潜行者","ROGUE"},{"牧师","PRIEST"},{"萨满祭司","SHAMAN"},{"法师","MAGE"},{"术士","WARLOCK"},{"德鲁伊","DRUID"}}
local drafts={}; local window,db
local classIndex,kind,page,selected=7,"aura",1,nil
local pending=false; local setting=false; local deleted
local onClose
local fields,rows={},{}
local categoryNames={[0]="核心冷却",[1]="功能冷却",[2]="增益图标",[3]="增益条"}
local refresh,loadFields
local function equal(a,b)
 if type(a)~=type(b) then return false end
 if type(a)~="table" then return a==b end
 for k,v in pairs(a) do if not equal(v,b[k]) then return false end end
 for k in pairs(b) do if a[k]==nil then return false end end
 return true
end
local labels={aura={"法术 ID","单位 player / target","类型 HELPFUL / HARMFUL","层数阈值（空为存在）","优先级 1～100","启用 1 / 0"},cdm={"冷却 ID","分类 0～3","技能 ID（可空）","优先级 1～100","启用 1 / 0",""}}
local function currentClass() return classes[classIndex][2] end
local function status(text) window.status:SetText(text) end
local function draft()
 local key=currentClass()
 if not drafts[key] then
  local profile,why=M.read(db,key)
  if not profile then return nil,why end
  drafts[key]={profile=profile,base=lab.ObservationValidator.profile(profile),dirty=false}
 end
 return drafts[key]
end
local function cleanNavigation()
 if pending then status("输入尚未暂存，请先暂存条目或放弃输入。") return false end
 return true
end
local function validate(profile)
 local clean,why=lab.ObservationValidator.profile(profile)
 if not clean then status("未暂存："..(why or "配置无效")); return nil end
 return clean
end
local function makeText(parent,text,x,y,width)
 local label=parent:CreateFontString(nil,"OVERLAY","GameFontHighlight")
 label:SetPoint("TOPLEFT",x,y); if width then label:SetWidth(width); label:SetJustifyH("LEFT") end
 label:SetTextColor(unpack(lab.UITheme.colors.text))
 label:SetText(text); return label
end
local function button(parent,text,x,y,width,fn)
 return lab.UITheme.button(parent,text,x,y,width,fn)
end
local function input(parent,x,y,width)
 local e=lab.UITheme.input(parent,x,y,width); e:SetMaxLetters(24)
 e:SetScript("OnTextChanged",function(_,user) if user and not setting then pending=true; status("输入未暂存；请点击暂存条目。") end end)
 e:SetScript("OnEscapePressed",function(self) self:ClearFocus() end)
 e:SetScript("OnEnterPressed",function(self) self:ClearFocus() end)
 return e
end
local function text(i) return fields[i].box:GetText():match("^%s*(.-)%s*$") end
local function put(i,value) fields[i].box:SetText(value==nil and "" or tostring(value)) end
local function indexToFields(row)
 if kind=="aura" then
  put(1,row and row.spellID); put(2,row and row.unit or "player"); put(3,row and row.filter or "HELPFUL")
  put(4,row and row.threshold); put(5,row and row.priority or 50); put(6,row and (row.enabled and 1 or 0) or 1)
 else
  put(1,row and row.cooldownID); put(2,row and row.category or 0); put(3,row and row.spellID)
  put(4,row and row.priority or 50); put(5,row and (row.enabled and 1 or 0) or 1); put(6,"")
 end
end
loadFields=function()
 setting=true
 local d=draft(); local row=d and selected and d.profile[kind][selected]
 for i=1,6 do fields[i].label:SetText(labels[kind][i]); if kind=="cdm" and i==6 then fields[i].box:Hide() else fields[i].box:Show() end end
 indexToFields(row); setting=false; pending=false
 window.editor:SetText(selected and ("编辑条目 "..selected) or "新增条目")
end
local function rowFromFields()
 local enabledText=kind=="aura" and text(6) or text(5)
 if enabledText~="0" and enabledText~="1" then return nil,"启用请输入 1 或 0" end
 local enabled=enabledText=="1"
 if kind=="aura" then
  local threshold=text(4); if threshold~="" and not tonumber(threshold) then return nil,"层数阈值必须是整数或留空" end
  return {spellID=tonumber(text(1)),unit=text(2),filter=text(3),mode=threshold=="" and "presence" or "threshold",threshold=threshold~="" and tonumber(threshold) or nil,priority=tonumber(text(5)),enabled=enabled}
 end
 local spell=text(3); if spell~="" and not tonumber(spell) then return nil,"技能 ID 必须是整数或留空" end
 return {cooldownID=tonumber(text(1)),category=tonumber(text(2)),spellID=spell~="" and tonumber(spell) or nil,priority=tonumber(text(4)),enabled=enabled}
end
-- 用公开 isHelpful 探测字段中的法术 ID；成功只填入类型字段（字段 3），仍需用户显式暂存。
-- 探测来源为 PUBLIC，仅服务配置录入；不写运行时观察、不改来源标签，光环不可见时保持未知。
local function probeType()
 if kind~="aura" then status("只有光环条目可以探测类型。"); return end
 if not lab.AuraTypeProbe then status("类型探测模块不可用。"); return end
 local id=tonumber(text(1))
 local filter,reason=lab.AuraTypeProbe.detect(id)
 if not filter then status("类型未知，未改动输入："..(reason or "公开值不可确认")); return end
 put(3,filter); pending=true; status("已探测为 "..filter.."（公开值）；请核对后暂存条目。")
end
local function stage()
 local d,why=draft(); if not d then status(why); return end
 local row,reason=rowFromFields(); if not row then status("未暂存："..reason); return end
 local p=lab.ObservationValidator.profile(d.profile); if not p then status("当前草稿无效"); return end
 if selected then p[kind][selected]=row else p[kind][#p[kind]+1]=row end
 local clean=validate(p); if not clean then return end
 d.profile=clean; d.dirty=true; selected=nil; loadFields(); refresh(); status("条目已暂存，点击保存职业清单后才会持久化。")
end
local function removeSelected()
 if not cleanNavigation() then return end
 local d=draft(); if not d or not selected then status("请先选择要删除的条目。") return end
 deleted={class=currentClass(),kind=kind,index=selected,row=table.remove(d.profile[kind],selected)}
 d.dirty=true; selected=nil; loadFields(); refresh(); status("条目已暂存删除，保存前可撤销。")
end
refresh=function()
 local d,why=draft(); window.class:SetText("编辑职业："..classes[classIndex][1].."（"..currentClass().."）")
 window.kind:SetText(kind=="aura" and "光环清单" or "CDM 清单")
 if window.probe then if kind=="aura" then window.probe:Show() else window.probe:Hide() end end
 if not d then status(why or "配置不可用"); for _,r in ipairs(rows) do r:Hide() end; return end
 local list=d.profile[kind]; local pages=math.max(1,math.ceil(#list/5)); page=math.max(1,math.min(page,pages))
 window.page:SetText("第 "..page.." / "..pages.." 页    条目 "..#list)
 window.summary:SetText("光环 "..#d.profile.aura.." / "..d.profile.budgets.aura.."    CDM "..#d.profile.cdm.." / "..d.profile.budgets.cdm.."    总预算 "..d.profile.budgets.total..(d.dirty and "    有未保存修改" or "    已载入"))
 for i,r in ipairs(rows) do
  local index=(page-1)*5+i; local row=list[index]
  if row then
   local name=lab.ObservationNames.observation(kind,row) or "名称未知"
   local value=kind=="aura" and (name.." · "..row.spellID.."  "..row.unit.."  "..row.filter..(row.threshold and ("  ≥"..row.threshold.."层") or "  存在")) or (name.."  "..(categoryNames[row.category] or "未知分类").."("..row.category..")  冷却 "..row.cooldownID.."  技能 "..(row.spellID or "未填"))
   r:SetText((selected==index and "已选择  " or "")..index..". "..value.."  "..(row.enabled and "启用" or "停用").."  优先级 "..row.priority); r.index=index; r:Show()
  else r.index=nil; r:Hide() end
 end
end
local function build()
 local f=CreateFrame("Frame","TEFStateLabObservationPanel",UIParent,"BackdropTemplate"); window=f
 f:SetSize(760,640); f:SetPoint("CENTER"); f:SetFrameStrata("DIALOG"); f:SetMovable(true); f:EnableMouse(true); f:RegisterForDrag("LeftButton"); f:SetClampedToScreen(true)
 f:SetScript("OnDragStart",function(self) self:StartMoving() end); f:SetScript("OnDragStop",function(self) self:StopMovingOrSizing() end)
 lab.UITheme.panel(f)
 makeText(f,"TEF 实验观察管理",24,-20); makeText(f,"配置草稿不影响格式 9 的实际信号；保存不代表已经监控。",24,-48,700)
 button(f,"返回",652,-16,80,function() P.close() end)
 f.class=makeText(f,"",24,-88,250); f.kind=makeText(f,"",380,-88,160)
 button(f,"上个职业",24,-112,100,function() if cleanNavigation() then classIndex=(classIndex-2)%#classes+1; page=1; selected=nil; loadFields(); refresh() end end)
 button(f,"下个职业",132,-112,100,function() if cleanNavigation() then classIndex=classIndex%#classes+1; page=1; selected=nil; loadFields(); refresh() end end)
 button(f,"光环",380,-112,100,function() if cleanNavigation() then kind="aura"; page=1; selected=nil; loadFields(); refresh() end end)
 button(f,"CDM",488,-112,100,function() if cleanNavigation() then kind="cdm"; page=1; selected=nil; loadFields(); refresh() end end)
 f.summary=makeText(f,"",24,-152,700)
 for i=1,5 do
  local row=button(f,"",24,-176-(i-1)*32,700,function(self) if cleanNavigation() and self.index then selected=self.index; loadFields(); refresh() end end); rows[i]=row
 end
 button(f,"上一页",24,-340,96,function() if cleanNavigation() then page=page-1; selected=nil; loadFields(); refresh() end end)
 button(f,"下一页",128,-340,96,function() if cleanNavigation() then page=page+1; selected=nil; loadFields(); refresh() end end)
 f.page=makeText(f,"",240,-347,270)
 button(f,"新增条目",512,-340,100,function() if cleanNavigation() then selected=nil; loadFields(); refresh() end end)
 button(f,"删除所选",620,-340,100,removeSelected)
 f.editor=makeText(f,"",24,-383,250)
 f.probe=button(f,"探测类型",512,-383,130,probeType)
 for i=1,6 do
  local col=(i-1)%3; local line=math.floor((i-1)/3); local x=24+col*236; local y=-407-line*56
  fields[i]={label=makeText(f,"",x,y,220),box=input(f,x+8,y-20,212)}
 end
 f.status=makeText(f,"",24,-530,700)
 button(f,"放弃输入",24,-560,100,function() loadFields(); status("已放弃当前输入，已暂存的清单保持不变。") end)
 button(f,"暂存条目",132,-560,100,stage)
 button(f,"撤销删除",240,-560,100,function()
  if not cleanNavigation() then return end
  if not deleted or deleted.class~=currentClass() or deleted.kind~=kind then status("当前清单没有可撤销的删除。") return end
  local d=draft(); if not d then return end
  local p=lab.ObservationValidator.profile(d.profile); if not p then status("当前草稿无效"); return end
  table.insert(p[kind],math.min(deleted.index,#p[kind]+1),deleted.row)
  local clean=validate(p); if not clean then return end
  d.profile=clean; d.dirty=true; deleted=nil; refresh(); status("已撤销删除，仍需保存职业清单。")
 end)
 button(f,"保存职业清单",576,-560,144,function()
  if not cleanNavigation() then return end
  local d,why=draft(); if not d then status(why); return end
  local saved,readWhy=M.read(db,currentClass())
  if not saved then status("保存失败："..(readWhy or "无法读取已保存配置")); return end
  if not equal(saved,d.base) then status("保存失败：职业配置已在其他入口改变，请重载后重新编辑。") return end
  local ok,reason=M.replace(db,currentClass(),d.profile)
  if not ok then status("保存失败："..(reason or "配置无效")); return end
  d.base=lab.ObservationValidator.profile(d.profile); d.dirty=false; deleted=nil; refresh(); status("已保存当前职业清单；实际信号没有改变。")
 end)
 f:Hide()
 return f
end
function P.isShown() return window and window:IsShown() or false end
function P.close()
 if not P.isShown() then return end
 window:Hide()
 local callback=onClose; onClose=nil
 if callback then callback() end
end
function P.open(database,requestedClass,requestedKind,callback)
 db=database
 if not window then build() end
 local wanted=classIndex
 if requestedClass then for i,item in ipairs(classes) do if item[2]==requestedClass then wanted=i; break end end end
 local wantedKind=(requestedKind=="aura" or requestedKind=="cdm") and requestedKind or kind
 if pending and (wanted~=classIndex or wantedKind~=kind) then return false,"观察编辑器有未暂存输入，请先处理" end
 if not pending then
  if wanted~=classIndex or wantedKind~=kind then selected=nil; page=1 end
  classIndex=wanted; kind=wantedKind; loadFields()
 end
 onClose=callback; refresh(); window:Show(); return true
end
function P.toggle(database)
 if P.isShown() then P.close() else P.open(database) end
end
