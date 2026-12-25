-- 仅编码公开玩家与目标事实；未确认、受限或接口失败均为255。
local _,lab=...
local M={UNKNOWN=255}; lab.Format10PublicState=M
local classes={WARRIOR=1,PALADIN=2,HUNTER=3,ROGUE=4,PRIEST=5,DEATHKNIGHT=6,SHAMAN=7,MAGE=8,WARLOCK=9,MONK=10,DRUID=11,DEMONHUNTER=12,EVOKER=13}
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false then return nil,false end
 if value==nil then return nil,true end
 if type(value)~=kind then return nil,false end
 if kind=="number" and (value~=value or value==math.huge or value==-math.huge) then return nil,false end
 return value,true
end
local function query(name,kind,...)
 local fn=_G[name]; if type(fn)~="function" then return nil,false end
 local ok,value=pcall(fn,...); if not ok then return nil,false end
 return public(value,kind)
end
local function boolean(name,...)
 local value,known=query(name,"boolean",...)
 if not known or value==nil then return 255 end
 return value and 1 or 0
end
local function alive(unit)
 local dead=boolean("UnitIsDeadOrGhost",unit)
 return dead==255 and 255 or 1-dead
end
local function cast()
 local a,ak=query("UnitCastingInfo","string","player")
 local b,bk=query("UnitChannelInfo","string","player")
 if ak and a then return 1 end
 if bk and b then return 2 end
 if ak and bk and a==nil and b==nil then return 0 end
 return 255
end
function M.collect()
 local id=255
 if type(UnitClass)=="function" then
  local ok,_,raw=pcall(UnitClass,"player")
  if ok then local value,known=public(raw,"string"); if known and value then id=classes[value] or 255 end end
 end
 local level,lk=query("UnitLevel","number","player")
 if not lk or not level or level<1 or level>254 or level%1~=0 then level=255 end
 -- IsPlayerMoving 在战斗中仍返回公开布尔值；GetUnitSpeed 在战斗中会被 secret 化，
 -- 只能作为旧客户端或接口缺失时的回退，不能让站定/移动条件长期保持未知。
 local moving=255
 local mv,mk=query("IsPlayerMoving","boolean")
 if mk and mv~=nil then moving=mv and 1 or 0
 else
  local speed,sk=query("GetUnitSpeed","number","player")
  if sk and speed and speed>=0 then moving=speed>0 and 1 or 0 end
 end
 local exists=boolean("UnitExists","target")
 local hostile,targetAlive=255,255
 if exists==1 then hostile=boolean("UnitCanAttack","player","target"); targetAlive=alive("target") end
 return {id,level,alive("player"),boolean("UnitAffectingCombat","player"),moving,exists,hostile,targetAlive,cast()}
end
