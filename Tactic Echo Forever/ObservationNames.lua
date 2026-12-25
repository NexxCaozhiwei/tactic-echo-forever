local _,lab=...
local N={}; lab.ObservationNames=N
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
function N.spell(spellID)
 spellID=id(spellID)
 if not spellID or type(C_Spell)~="table" or type(C_Spell.GetSpellInfo)~="function" then return nil end
 local ok,raw=pcall(C_Spell.GetSpellInfo,spellID)
 local info=ok and public(raw,"table")
 if not info then return nil end
 local got,name,reported=pcall(function() return info.name,info.spellID end)
 if not got or id(reported)~=spellID then return nil end
 name=public(name,"string")
 if not name or #name==0 or #name>240 or name:find("[%c]") then return nil end
 return name
end
function N.observation(kind,row)
 if kind=="aura" then return N.spell(row.spellID) end
 if kind~="cdm" then return nil end
 local spell=id(row.spellID)
 if not spell and type(C_CooldownViewer)=="table" and type(C_CooldownViewer.GetCooldownViewerCooldownInfo)=="function" then
  local cooldown=id(row.cooldownID)
  if cooldown then
   local ok,raw=pcall(C_CooldownViewer.GetCooldownViewerCooldownInfo,cooldown)
   local info=ok and public(raw,"table")
   if info then local good,value=pcall(function() return info.spellID end); if good then spell=id(value) end end
  end
 end
 return spell and N.spell(spell) or nil
end
