local _,lab=...
-- 潜行者连击点公开观察：按原版 1.1.11／1.1.12 技术文档读取 UnitPower(ComboPoints)。
-- 只输出公开整数标量；Secret、缺失、非整数、越界或非潜行者均为未知，不推断目标连击点。
local M={quality='UNKNOWN',reason='尚未采集',value=nil,maximum=nil,class_token=nil,reason_code=4}
lab.Format10ComboPoints=M
local BASE=1506  -- 零基公开区起点；对应 Lua payload[1507..1513]，位于自动攻击图标页(1496..1505)之后。
local CLASS_IDS={WARRIOR=1,PALADIN=2,HUNTER=3,ROGUE=4,PRIEST=5,DEATHKNIGHT=6,
 SHAMAN=7,MAGE=8,WARLOCK=9,MONK=10,DRUID=11,DEMONHUNTER=12,EVOKER=13}
M.REASONS={[0]='PUBLIC',[1]='CLASS_UNSUPPORTED',[2]='POWER_TYPE_UNKNOWN',
 [3]='API_UNAVAILABLE',[4]='SECRET_OR_UNKNOWN',[5]='INVALID_VALUE'}

local function public(value,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil,false end
 if kind=="number" and (value~=value or value==math.huge or value==-math.huge) then return nil,false end
 return value,true
end
local function playerClass()
 if type(UnitClass)~="function" then return nil end
 -- UnitClass 返回本地化职业名与英文职业标记；与 PublicState／Format10CDM 一致取第二返回值。
 local ok,_,english=pcall(UnitClass,"player")
 if not ok then return nil end
 local value,known=public(english,"string")
 if not known or type(value)~="string" or not value:match("^[A-Z_]+$") then return nil end
 return value
end
local function comboPowerType()
 local ok,value=pcall(function()
  local enumeration=_G.Enum
  if type(enumeration)~="table" then return nil end
  local power=enumeration.PowerType
  if type(power)~="table" then return nil end
  return power.ComboPoints
 end)
 if not ok then return nil end
 local id,known=public(value,"number")
 if not known or not id or id<0 or id>100 or id%1~=0 then return nil end
 return id
end
local function unknown(class,code,reason)
 M.quality='UNKNOWN'; M.value=nil; M.maximum=nil
 M.class_token=class; M.reason_code=code; M.reason=reason
 return false
end
function M.update()
 local class=playerClass()
 if class~="ROGUE" then
  return unknown(class,1,class and '当前职业不支持连击点条件' or '职业身份未知')
 end
 local id=comboPowerType()
 if not id then return unknown(class,2,'Enum.PowerType.ComboPoints 不可用或受限') end
 if type(UnitPower)~="function" then return unknown(class,3,'UnitPower 接口不可用') end
 local ok,raw=pcall(UnitPower,"player",id)
 local value,known=public(raw,"number")
 if not known or value==nil then return unknown(class,4,'公开连击点数值不可用') end
 if value<0 or value>10 or value%1~=0 then return unknown(class,5,'公开连击点数值越界或非整数') end
 local maximum=nil
 if type(UnitPowerMax)=="function" then
  local mok,mraw=pcall(UnitPowerMax,"player",id)
  local m,mknown=public(mraw,"number")
  if mknown and m and m>=0 and m<=10 and m%1==0 then maximum=m end
 end
 M.quality='PUBLIC'; M.value=value; M.maximum=maximum; M.class_token=class; M.reason_code=0
 M.reason='公开 UnitPower(ComboPoints) 数值'
 return true
end
function M.snapshot()
 return {quality=M.quality,value=M.value,maximum=M.maximum,class_token=M.class_token,
         reason_code=M.reason_code,reason=M.reason}
end
function M.write(payload)
 local b=BASE
 payload[b+1]=242 -- 标记；零基 p[1506]，与生命周期 239、自动攻击图标 240、动作图标目录 241 区分。
 payload[b+2]=1   -- 版本
 payload[b+3]=M.quality=="PUBLIC" and 1 or 0
 payload[b+4]=M.value or 255
 payload[b+5]=M.maximum or 255
 payload[b+6]=M.reason_code or 4
 payload[b+7]=CLASS_IDS[M.class_token or ""] or 255
end
return M
