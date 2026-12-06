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
