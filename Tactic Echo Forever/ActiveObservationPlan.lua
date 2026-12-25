local _,lab=...
local P={revision=0,dirty=true,cursor=0}; lab.ActiveObservationPlan=P
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or secret~=false or type(v)~=kind then return nil end
 return v
end
function P.invalidate() P.dirty=true end
function P.prepare(db,class)
 local valid=lab.ObservationValidator.class(class)
 if not valid then return nil,"当前职业未知" end
 local profile,reason=lab.CharacterProfile.read(db,valid)
 if not profile then return nil,reason or "观察配置不可读取" end
 local plan={class=valid,entries={}}
 for _,kind in ipairs({"aura","cdm"}) do
  for index,row in ipairs(profile[kind]) do
   local id=kind=="aura" and table.concat({kind,row.spellID,row.unit or "?",row.filter or "?",row.mode,row.threshold or 0},":") or table.concat({kind,row.category,row.cooldownID,row.spellID or 0},":")
   plan.entries[#plan.entries+1]={kind=kind,index=index,identity=id,enabled=row.enabled,row=row,
    status=row.enabled and (kind=="aura" and row.mode=="unresolved" and "UNRESOLVED" or "NOT_WIRED") or "DISABLED"}
  end
 end
 return plan
end
local function character()
 if type(UnitClass)~="function" then return nil end
 local ok,_,class=pcall(UnitClass,"player"); return ok and public(class,"string") or nil
end
function P.current(db)
 local class=character()
 if class~=P.class then P.dirty=true end
 if P.dirty or not P.plan then
  P.class=class; P.plan,P.error=P.prepare(db,class); P.dirty=false; P.cursor=0; P.hold=0
  P.revision=P.revision%65535+1
  if P.plan and #P.plan.entries>255 then P.plan=nil; P.error="观察目录超过传输容量" end
 end
 return P.plan
end
local viewers={[0]="EssentialCooldownViewer",[1]="UtilityCooldownViewer",[2]="BuffIconCooldownViewer",[3]="BuffBarCooldownViewer"}
local activeAura
local function activeCDM(row,publicOnly,slot)
 if lab.Performance then lab.Performance.count("CDM公开状态查询",1) end
 if type(C_CooldownViewer)~="table" or type(C_CooldownViewer.GetCooldownViewerCategorySet)~="function" then return 0,4 end
 local catalogOK,rawCatalog=pcall(C_CooldownViewer.GetCooldownViewerCategorySet,row.category,true)
 local catalog=catalogOK and public(rawCatalog,"table")
 if not catalog or #catalog>128 then return 0,4 end
 local count=0
 for _,rawID in ipairs(catalog) do
  local id=public(rawID,"number")
  if not id then return 0,6 end
  if id==row.cooldownID then count=count+1 end
 end
 if count~=1 then return 0,6 end
 local viewer=public(_G[viewers[row.category]],"table")
 if not viewer or type(viewer.GetChildren)~="function" then return 0,4 end
 local ok,visible=pcall(viewer.IsVisible,viewer)
 if not ok or public(visible,"boolean")~=true then return 0,5 end
 local got,children=pcall(function() return {viewer:GetChildren()} end)
 if not got then return 0,4 end
 local match
 for i=1,math.min(#children,200) do
  local child=children[i]; local read,id=pcall(function() return child.cooldownID end)
  local checked=read and public(id,"number")
  if checked==row.cooldownID then
   if match then return 0,6 end
   match=child
  end
 end
 if not match then return 0,4 end
 if type(C_CooldownViewer)~="table" or type(C_CooldownViewer.GetCooldownViewerCooldownInfo)~="function" then return 0,4 end
 local gotInfo,raw=pcall(C_CooldownViewer.GetCooldownViewerCooldownInfo,row.cooldownID)
 local info=gotInfo and public(raw,"table")
 if not info then return 0,4 end
 local field,spell=pcall(function() return info.spellID end)
 spell=field and public(spell,"number")
 if row.spellID and spell~=row.spellID then return 0,6 end
 local vOK,rawShown=pcall(match.IsVisible,match)
 local shown
 if vOK then shown=public(rawShown,"boolean") end
 local aOK,rawValue=pcall(function() return match.isActive end)
 if not aOK or type(issecretvalue)~="function" then return 0,5 end
 local secretOK,secret=pcall(issecretvalue,rawValue)
 if not secretOK or type(secret)~="boolean" then return 0,5 end
 if not secret and type(rawValue)~="boolean" then return 0,5 end
 if not publicOnly and shown==true and lab.Native and lab.Native.paintConfiguredBoolean then
  if lab.Native.paintConfiguredBoolean(rawValue) then return 0,8 end
 end
 local value
 if not secret then value=rawValue end
 -- 配置槽身份已由分类目录、唯一冷却 ID、唯一子控件及可选 SpellID 逐项确认。
 -- 原生布尔可直接送入颜色接口；子控件隐藏本身不代表不活动，也不应阻止染色。
 if publicOnly and secret and slot and lab.Native and lab.Native.paintIndependentBoolean and lab.Native.paintIndependentBoolean(slot,rawValue) then return 0,8 end
 if shown==true and value~=nil then return value and 1 or 2,0 end
 if shown==false and row.category>=2 and value==false then
  local fOK,hide,allow=pcall(function() return match.hideWhenInactive,match.allowHideWhenInactive end)
  if fOK and public(hide,"boolean")==true and public(allow,"boolean")==true then return 2,0 end
 end
 return 0,5
end
-- 每类最多16个独立槽；受限值不转为公开状态。
function P.independent(db)
 local plan=P.current(db)
 if not plan then return nil,P.revision end
 local groups={aura={},cdm={}}
 if lab.Native then for slot=0,31 do if slot<16 and lab.Native.clearIndependentAura then lab.Native.clearIndependentAura(slot) elseif lab.Native.resetIndependent then lab.Native.resetIndependent(slot) end end end
 for _,entry in ipairs(plan.entries) do
  if entry.index>16 then return nil,P.revision end
  local row=entry.row; local value,why=0,1
  if entry.enabled then
   if entry.kind=="aura" then
    if lab.Native and lab.Native.selectIndependentAura and lab.Native.selectIndependentAura(row,entry.index-1) then value,why=0,9 else value,why=activeAura(row) end
   else value,why=activeCDM(row,true,15+entry.index) end
  end
  local flags=entry.kind=="aura" and ((row.unit=="target" and 1 or 0)+(row.filter=="HARMFUL" and 2 or 0)+(row.mode=="threshold" and 4 or row.mode=="unresolved" and 8 or 0)) or (row.category or 0)
  groups[entry.kind][entry.index]={kind=entry.kind=="aura" and 1 or 2,enabled=entry.enabled==true,status=value,flags=flags,reason=why,spellID=row.spellID or 0,cooldownID=row.cooldownID or 0,threshold=row.threshold or 0}
 end
 return groups,P.revision
end
activeAura=function(row)
 if lab.Performance then lab.Performance.count("公开光环查询",1) end
 if row.mode=="unresolved" or row.unit~="player" or row.mode~="presence" then return 0,2 end
 if type(C_UnitAuras)~="table" or type(C_UnitAuras.GetPlayerAuraBySpellID)~="function" then return 0,4 end
 local ok,raw=pcall(C_UnitAuras.GetPlayerAuraBySpellID,row.spellID)
 local aura=ok and public(raw,"table")
 if not aura then return 0,3 end
 local got,id=pcall(function() return aura.spellId end)
 if got and public(id,"number")==row.spellID then
  local checked,rawHelpful=pcall(function() return aura.isHelpful end)
  local helpful
  if checked then helpful=public(rawHelpful,"boolean") end
  if helpful==nil or helpful~=(row.filter=="HELPFUL") then return 0,6 end
  return 1,0
 end
 return 0,6
end
function P.next(db)
 if lab.Native and lab.Native.resetConfigured then lab.Native.resetConfigured() end
 local plan=P.current(db)
 if not plan then if lab.Native and lab.Native.resetConfiguredAura then lab.Native.resetConfiguredAura() end; return nil,P.revision,0,nil,7 end
 local n=#plan.entries
 if n==0 then if lab.Native and lab.Native.resetConfiguredAura then lab.Native.resetConfiguredAura() end; return nil,P.revision,0,nil,0 end
 if not P.hold or P.hold>=3 or P.cursor==0 then P.cursor=P.cursor%n+1; P.hold=0 end
 P.hold=P.hold+1; local entry=plan.entries[P.cursor]
 local value,why=0,1
 if entry.enabled and entry.kind=="aura" and lab.Native and lab.Native.selectConfiguredAura and lab.Native.selectConfiguredAura(entry.row) then
  value,why=0,9
 else
  if lab.Native and lab.Native.resetConfiguredAura then lab.Native.resetConfiguredAura() end
  if entry.enabled then
   if entry.kind=="aura" then value,why=activeAura(entry.row) else value,why=activeCDM(entry.row) end
  end
 end
 return entry,P.revision,n,value,why,P.cursor
end
