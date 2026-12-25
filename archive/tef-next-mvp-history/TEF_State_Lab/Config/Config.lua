local _, lab = ...
-- 格式9的槽序属于线协议；只能返回副本，用户清单不会修改它。
local frozen={
 {id=10157,filter="HELPFUL"},{id=10220,filter="HELPFUL"},{id=22783,filter="HELPFUL"},
 {id=460939,filter="HELPFUL"},{id=10937,filter="HELPFUL"},{id=14818,filter="HELPFUL"},
 {id=400670,filter="HELPFUL"},{id=400589,filter="HELPFUL"},{id=12536,filter="HELPFUL"},
 {id=400573,filter="HARMFUL"},{id=400625,filter="HELPFUL",threshold=3},
}
local C={classes={WARRIOR=true,PALADIN=true,HUNTER=true,ROGUE=true,PRIEST=true,
 SHAMAN=true,MAGE=true,WARLOCK=true,DRUID=true},
 defaultBudget={aura=16,cdm=16,total=32}, hardLimit={aura=128,cdm=128,total=256}}
lab.Config=C
function C.frozenSlots()
 local out={}
 for i,v in ipairs(frozen) do out[i]={id=v.id,filter=v.filter,threshold=v.threshold} end
 return out
end
function C.defaultProfile(class)
 local b=C.defaultBudget
 local p={version=1,budgets={aura=b.aura,cdm=b.cdm,total=b.total},aura={},cdm={}}
 if class=="MAGE" then
  for _,v in ipairs(frozen) do
   p.aura[#p.aura+1]={spellID=v.id,unit="player",filter=v.filter,
     mode=v.threshold and "threshold" or "presence",threshold=v.threshold,enabled=true,priority=50}
  end
 end
 return p
end
