local _,lab=...
local C={}; lab.CDMCatalog=C
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or secret~=false or type(v)~=kind then return nil end
 return v
end
local function id(v)
 local n=public(v,"number")
 if n and n>=1 and n<=16777215 and n%1==0 then return n end
end
function C.discover()
 local result={rows={},partial=false,categories={}}
 if type(C_CooldownViewer)~="table" or type(C_CooldownViewer.GetCooldownViewerCategorySet)~="function"
  or type(C_CooldownViewer.GetCooldownViewerCooldownInfo)~="function" then
  result.partial=true; return result
 end
 for category=0,3 do
  local state={category=category,quality="PUBLIC",count=0}; result.categories[category+1]=state
  local ok,raw=pcall(C_CooldownViewer.GetCooldownViewerCategorySet,category,true)
  local list=ok and public(raw,"table")
  local measured,count=pcall(function() return list and #list end)
  if not measured or not count or count>128 then state.quality="UNKNOWN"; result.partial=true
  else
   local seen={}
   for i=1,count do
    local got,entry=pcall(function() return list[i] end); local cooldown=got and id(entry)
    if not cooldown then state.quality="PARTIAL"; result.partial=true
    elseif not seen[cooldown] then
     seen[cooldown]=true
     local good,rawInfo=pcall(C_CooldownViewer.GetCooldownViewerCooldownInfo,cooldown)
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
 table.sort(result.rows,function(a,b)
  if a.name~=b.name then
   if not a.name then return false end
   if not b.name then return true end
   return a.name<b.name
  end
  if a.category~=b.category then return a.category<b.category end
  return a.cooldownID<b.cooldownID
 end)
 return result
end
