local _, lab = ...
local V={}; lab.ObservationValidator=V
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or type(secret)~="boolean" or secret or type(v)~=kind then return nil,false end
 return v,true
end
local function integer(v,min,max)
 local x,ok=public(v,"number")
 return ok and x==x and x>=min and x<=max and x%1==0 and x or nil
end
local function optional(v,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or type(secret)~="boolean" or secret then return nil,false end
 if v==nil then return nil,true end
 return public(v,kind)
end
local function onlyKeys(t,allowed)
 for k in pairs(t) do
  local key,ok=public(k,"string")
  if not ok or not allowed[key] then return false end
 end
 return true
end
function V.class(value)
 local s,ok=public(value,"string")
 return ok and lab.Config.classes[s] and s or nil
end
function V.profile(raw)
 local ok,result,reason=pcall(function()
  local p,valid=public(raw,"table"); if not valid then return nil,"配置不是公开表" end
  if not onlyKeys(p,{version=true,budgets=true,aura=true,cdm=true}) then return nil,"配置包含未知字段" end
  if integer(p.version,1,1)~=1 then return nil,"配置版本无效" end
  local budget,bok=public(p.budgets,"table"); if not bok then return nil,"预算无效" end
  if not onlyKeys(budget,{aura=true,cdm=true,total=true}) then return nil,"预算包含未知字段" end
  local aura,aok=public(p.aura,"table"); local cdm,cok=public(p.cdm,"table")
  if not aok or not cok then return nil,"目录无效" end
  local limits=lab.Config.hardLimit
  local ab=integer(budget.aura,0,limits.aura); local cb=integer(budget.cdm,0,limits.cdm)
  local tb=integer(budget.total,0,limits.total)
  if ab==nil or cb==nil or tb==nil then return nil,"预算超出硬上限" end
  local out={version=1,budgets={aura=ab,cdm=cb,total=tb},aura={},cdm={}}
  local seen={}; local enabled={aura=0,cdm=0}
  for _,kind in ipairs({"aura","cdm"}) do
   local source=kind=="aura" and aura or cdm
   local n=0
   for k in pairs(source) do
    if not integer(k,1,limits[kind]) then return nil,"目录下标无效" end
    n=n+1; if n>limits[kind] then return nil,"目录超过硬上限" end
   end
   for i=1,n do
    local row,rok=public(source[i],"table"); if not rok then return nil,"目录不连续或条目无效" end
    local allowed=kind=="aura" and {spellID=true,unit=true,filter=true,mode=true,threshold=true,enabled=true,priority=true}
      or {category=true,cooldownID=true,spellID=true,enabled=true,priority=true}
    if not onlyKeys(row,allowed) then return nil,"条目包含未知字段" end
    local enabledValue,eok=public(row.enabled,"boolean")
    local priority=integer(row.priority,1,100)
    if not eok or not priority then return nil,"启用状态或优先级无效" end
    local r={enabled=enabledValue,priority=priority}; local key
    if kind=="aura" then
     r.spellID=integer(row.spellID,1,16777215)
     local mode,mok=public(row.mode,"string")
     if not r.spellID or not mok then return nil,"光环身份或观察方式无效" end
     r.mode=mode
     if mode=="unresolved" then
      local unit,uok=optional(row.unit,"string"); local filter,fok=optional(row.filter,"string")
      local threshold,tok=optional(row.threshold,"number")
      if not uok or unit~=nil or not fok or filter~=nil or not tok or threshold~=nil then return nil,"待定义光环不能预设观察参数" end
      key=table.concat({kind,r.spellID,mode},":")
     else
      local unit,uok=public(row.unit,"string"); local filter,fok=public(row.filter,"string")
      if not uok or (unit~="player" and unit~="target") or not fok or (filter~="HELPFUL" and filter~="HARMFUL") or (mode~="presence" and mode~="threshold") then return nil,"光环身份或观察方式无效" end
      r.unit,r.filter=unit,filter
      if mode=="threshold" then r.threshold=integer(row.threshold,1,255); if not r.threshold then return nil,"层数阈值无效" end
      else local threshold,tok=optional(row.threshold,"number"); if not tok or threshold~=nil then return nil,"存在性不能配置层数阈值" end end
      key=table.concat({kind,r.spellID,unit,filter,mode,r.threshold or 0},":")
     end
    else
     r.category=integer(row.category,0,3); r.cooldownID=integer(row.cooldownID,1,16777215)
     if r.category==nil or not r.cooldownID then return nil,"CDM分类或冷却身份无效" end
     local rawSpell,spok=optional(row.spellID,"number"); if not spok then return nil,"CDM技能身份无效" end
     if rawSpell~=nil then r.spellID=integer(rawSpell,1,16777215); if not r.spellID then return nil,"CDM技能身份无效" end end
     key=table.concat({kind,r.category,r.cooldownID},":")
    end
    if seen[key] then return nil,"观察身份重复" end
    seen[key]=true; out[kind][#out[kind]+1]=r
    if enabledValue then enabled[kind]=enabled[kind]+1 end
   end
  end
  if enabled.aura>ab or enabled.cdm>cb or enabled.aura+enabled.cdm>tb then return nil,"已启用观察目标超出预算" end
  return out
 end)
 if not ok then return nil,"配置含受限值或读取失败" end
 return result,reason
end
