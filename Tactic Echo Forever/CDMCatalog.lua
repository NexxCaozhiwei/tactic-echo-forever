local _,lab=...
local C={dirty=true,revision=0,result=nil}; lab.CDMCatalog=C
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil end
 return value
end
local function id(value)
 local n=public(value,"number")
 if n and n>=1 and n<=16777215 and n%1==0 then return n end
end
local function signature(result)
 local parts={}
 for _,row in ipairs(result.rows or {}) do
  parts[#parts+1]=table.concat({row.category,row.cooldownID,row.spellID or 0,row.name or ""},":")
 end
 return table.concat(parts,"|")
end
function C.invalidate() C.dirty=true end
function C.discover(force)
 if not force and not C.dirty and C.result then return C.result end
 if lab.Performance then lab.Performance.count("CDM目录扫描",1) end
 local result={rows={},partial=false,categories={}}
 if type(C_CooldownViewer)~="table" or type(C_CooldownViewer.GetCooldownViewerCategorySet)~="function"
  or type(C_CooldownViewer.GetCooldownViewerCooldownInfo)~="function" then
  result.partial=true
 else
  for category=0,3 do
   local state={category=category,quality="PUBLIC",count=0}; result.categories[category+1]=state
   local ok,raw=pcall(C_CooldownViewer.GetCooldownViewerCategorySet,category,true)
   if lab.Performance then lab.Performance.count("CDM分类目录API",1) end
   local list=ok and public(raw,"table")
   local measured,count=pcall(function() return list and #list end)
   if not measured or not count or count>128 then state.quality="UNKNOWN"; result.partial=true
   else
    local seen={}
    for index=1,count do
     local got,entry=pcall(function() return list[index] end); local cooldown=got and id(entry)
     if not cooldown then state.quality="PARTIAL"; result.partial=true
     elseif not seen[cooldown] then
      seen[cooldown]=true
      local good,rawInfo=pcall(C_CooldownViewer.GetCooldownViewerCooldownInfo,cooldown)
      if lab.Performance then lab.Performance.count("CDM条目身份API",1) end
      local info=good and public(rawInfo,"table")
      local spell
      if info then local valid,value=pcall(function() return info.spellID end); if valid then spell=id(value) end end
      if not info or not spell then state.quality="PARTIAL"; result.partial=true end
      local row={category=category,cooldownID=cooldown,spellID=spell,quality=spell and "PUBLIC" or "UNKNOWN"}
      row.name=lab.ObservationNames.observation("cdm",row)
      result.rows[#result.rows+1]=row; state.count=state.count+1
     end
    end
   end
  end
 end
 table.sort(result.rows,function(a,b)
  if a.category~=b.category then return a.category<b.category end
  if a.name~=b.name then
   if not a.name then return false end
   if not b.name then return true end
   return a.name<b.name
  end
  return a.cooldownID<b.cooldownID
 end)
 local nextSignature=signature(result)
 if C.signature~=nextSignature then C.revision=C.revision%255+1 end
 C.signature=nextSignature; C.result=result; C.dirty=false
 return result
end

local function directoryComplete(result)
 if type(result)~="table" or type(result.categories)~="table" then return false end
 for category=0,3 do
  local state=result.categories[category+1]
  if type(state)~="table" or state.category~=category or state.quality~="PUBLIC" then return false end
 end
 return true
end

local function copyEntry(row)
 return {category=row.category,cooldownID=row.cooldownID,spellID=row.spellID,name=row.name,quality=row.quality}
end

-- 用户输入 CDM 提示框显示的 SpellID 时，只有四类目录都完整且唯一匹配才返回内部身份。
function C.resolveSpellID(spellID)
 local wanted=id(spellID)
 if not wanted then return nil,"CDM 提示中的 SpellID 必须是有效正整数" end
 local result=C.discover()
 if not directoryComplete(result) then return nil,"当前公开 CDM 目录不完整，无法唯一解析 SpellID" end
 local matches={}
 for _,row in ipairs(result.rows or {}) do
  if row.quality=="PUBLIC" and row.spellID==wanted then matches[#matches+1]=row end
 end
 if #matches==1 then return copyEntry(matches[1]) end
 if #matches>1 then return nil,"该 SpellID 对应多个 CDM 条目；请从目录中选择具体类别" end
 return nil,"当前公开 CDM 目录中找不到该 SpellID"
end

-- 编辑旧配置时按已保存的精确类别／冷却 ID 回查 Tooltip SpellID，不改写不完整身份。
function C.resolveIdentity(category,cooldownID)
 local value=public(category,"number")
 if not value or value%1~=0 or value<0 or value>3 then
  return nil,"CDM 类别无效"
 end
 local wanted=id(cooldownID)
 if not wanted then return nil,"CDM 冷却 ID 无效" end
 local result=C.discover()
 local state=type(result.categories)=="table" and result.categories[value+1] or nil
 if type(state)~="table" or state.category~=value or state.quality~="PUBLIC" then
  return nil,"该 CDM 类别的公开目录不完整，无法校验该身份"
 end
 local matches={}
 for _,row in ipairs(result.rows or {}) do
  if row.quality=="PUBLIC" and row.category==value and row.cooldownID==wanted then matches[#matches+1]=row end
 end
 if #matches==1 then return copyEntry(matches[1]) end
 if #matches>1 then return nil,"该类别下的 CDM 冷却身份重复" end
 return nil,"当前公开 CDM 目录中找不到该类别／冷却 ID"
end
