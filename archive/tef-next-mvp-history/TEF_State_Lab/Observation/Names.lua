local _,lab=...
local N={}; lab.ObservationNames=N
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
function N.spell(spellID)
 spellID=id(spellID)
 if not spellID or type(C_Spell)~="table" or type(C_Spell.GetSpellInfo)~="function" then return nil end
 local ok,raw=pcall(C_Spell.GetSpellInfo,spellID)
 if not ok then return nil end
 local info=public(raw,"table"); if not info then return nil end
 local got,name,reported=pcall(function() return info.name,info.spellID end)
 if not got then return nil end
 if id(reported)~=spellID then return nil end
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
   if info then local got,value=pcall(function() return info.spellID end); if got then spell=id(value) end end
  end
 end
 return spell and N.spell(spell) or nil
end
