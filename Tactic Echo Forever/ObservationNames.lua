local _,lab=...
local codec=lab.Format10Codec

local N={}; lab.ObservationNames=N
function N.spell(spellID)
 spellID=codec.id(spellID,16777215)
 if not spellID or type(C_Spell)~="table" or type(C_Spell.GetSpellInfo)~="function" then return nil end
 local ok,raw=pcall(C_Spell.GetSpellInfo,spellID)
 local info=ok and codec.public(raw,"table")
 if not info then return nil end
 local got,name,reported=pcall(function() return info.name,info.spellID end)
 if not got or codec.id(reported,16777215)~=spellID then return nil end
 name=codec.public(name,"string")
 if not name or #name==0 or #name>240 or name:find("[%c]") then return nil end
 return name
end
function N.observation(kind,row)
 if kind=="aura" then return N.spell(row.spellID) end
 if kind~="cdm" then return nil end
 local spell=codec.id(row.spellID,16777215)
 if not spell and type(C_CooldownViewer)=="table" and type(C_CooldownViewer.GetCooldownViewerCooldownInfo)=="function" then
  local cooldown=codec.id(row.cooldownID,16777215)
  if cooldown then
   local ok,raw=pcall(C_CooldownViewer.GetCooldownViewerCooldownInfo,cooldown)
   local info=ok and codec.public(raw,"table")
   if info then local good,value=pcall(function() return info.spellID end); if good then spell=codec.id(value,16777215) end end
  end
 end
 return spell and N.spell(spell) or nil
end
