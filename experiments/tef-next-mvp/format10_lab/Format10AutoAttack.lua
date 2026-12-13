local _,lab=...
-- 自动攻击图标实时采集：游戏内自动攻击按钮显示的是当前主手武器图标，
-- 各职业／各武器不同。这里只读取公开 API 的公开数值，不猜测 Secret。
local M={quality='UNKNOWN',reason='尚未采集',itemID=nil,fileDataID=nil,revision=0}; lab.Format10AutoAttack=M
local BASE=1496  -- 零基公开区起点；对应 payload[1497]，位于生命周期页(1472..1495)之后。

local function public(value,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil,false end
 return value,true
end
local function id(value)
 local n=public(value,"number")
 if n and n>=1 and n<=2147483647 and n%1==0 then return n end
end
-- 注意索引约定：本函数从 offset 起直接写 4 字节（out[offset..offset+3]），
-- 与 Format10Codec/Format10Lifecycle 的 put32（写 out[offset+1..offset+4]）不同。
-- 差异来自 Lua payload 为 1 基、帧缓冲为零基的映射；调用处的 b+3/b+7 已按本约定核对过绝对字节位置，
-- 修改此处必须同步核对 Format10AutoAttack.write 的注释与桌面 format10_observer 的解码偏移。
local function put32(out,offset,value)
 local v=value or 0
 out[offset]=math.floor(v/16777216)%256
 out[offset+1]=math.floor(v/65536)%256
 out[offset+2]=math.floor(v/256)%256
 out[offset+3]=v%256
end
local function defaultAttackIcon()
 if type(C_Spell)~="table" or type(C_Spell.GetSpellInfo)~="function" then return nil end
 local ok,raw=pcall(C_Spell.GetSpellInfo,6603); local info=ok and public(raw,"table")
 if not info then return nil end
 local got,identity,value=pcall(function() return info.spellID,info.iconID end)
 if got and id(identity)==6603 then return id(value) end
end
function M.update()
 -- INVSLOT_MAINHAND = 16；GetInventoryItemID 返回当前主手物品，是公开身份。
 local itemOK,rawItem,itemID=false,nil,nil
 if type(GetInventoryItemID)=="function" then
  local ok,raw=pcall(GetInventoryItemID,"player",16)
  if ok then itemOK=true; rawItem=raw; itemID=id(raw) end
 end
 local fileID=nil
 if itemID and type(C_Item)=="table" and type(C_Item.GetItemIconByID)=="function" then
  local ok,raw=pcall(C_Item.GetItemIconByID,itemID)
  if ok then fileID=id(raw) end
 elseif itemOK and rawItem==nil then
  -- 确认空手（返回真 nil，不是 Secret／未知）：自动攻击按钮回落到 6603 的默认公开图标。
  fileID=defaultAttackIcon()
 end
 local quality=fileID and "PUBLIC" or "UNKNOWN"
 if quality~=M.quality or itemID~=M.itemID or fileID~=M.fileDataID then M.revision=M.revision%255+1 end
 M.quality=quality; M.itemID=itemID; M.fileDataID=fileID
 M.reason=fileID and (itemID and "主手武器公开图标" or "空手默认自动攻击图标")
   or (itemOK and "主手武器图标接口不可用或身份未知" or "主手物品接口不可用")
 return quality=="PUBLIC"
end
function M.snapshot()
 return {quality=M.quality,itemID=M.itemID,fileDataID=M.fileDataID,reason=M.reason,revision=M.revision}
end
function M.write(payload)
 local b=BASE
 payload[b+1]=240 -- 标记；零基 p[1496]，与生命周期页 239 区分。
 payload[b+2]=M.quality=="PUBLIC" and 1 or 0
 put32(payload,b+3,M.itemID)     -- Lua payload[1499..1502] → 零基 p[1498..1501]
 put32(payload,b+7,M.fileDataID) -- Lua payload[1503..1506] → 零基 p[1502..1505]
end
