local _,lab=...
local M={}; lab.Format10Events=M
local kinds={UNIT_SPELLCAST_SENT=3,UNIT_SPELLCAST_START=4,UNIT_SPELLCAST_STOP=5,UNIT_SPELLCAST_CHANNEL_START=6,
 UNIT_SPELLCAST_CHANNEL_STOP=7,UNIT_SPELLCAST_SUCCEEDED=8,UNIT_SPELLCAST_FAILED=9,UNIT_SPELLCAST_INTERRUPTED=10,UNIT_SPELLCAST_FAILED_QUIET=11}
local sequence,queue=0,{}
-- 目标代次只用于标记本次插件运行期间发生过 PLAYER_TARGET_CHANGED；
-- 它不是目标实体身份，不能单独用于“每个目标一次”的配置。
local targetGeneration=0
local guidTokens,guidOrder,nextToken={}, {},0
-- 只缓存近期活动施法身份；不能因整次登录累计达到上限而永久失去新令牌。
local IDENTITY_CAP=256
local function touchGuid(guid)
 for i,value in ipairs(guidOrder) do
  if value==guid then table.remove(guidOrder,i); break end
 end
 guidOrder[#guidOrder+1]=guid
end
local function forgetGuid(guid)
 if not guid or not guidTokens[guid] then return end
 guidTokens[guid]=nil
 for i,value in ipairs(guidOrder) do
  if value==guid then table.remove(guidOrder,i); break end
 end
end
local function tokenFor(guid)
 if not guid then return nil end
 local token=guidTokens[guid]
 if token then touchGuid(guid); return token end
 if #guidOrder>=IDENTITY_CAP then forgetGuid(guidOrder[1]) end
 if nextToken>=4294967295 then return nil end
 nextToken=nextToken+1; guidTokens[guid]=nextToken; touchGuid(guid)
 return nextToken
end
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,s=pcall(issecretvalue,v); if not ok or s~=false or type(v)~=kind then return nil end
 return v
end
function M.event(event,who,...)
 if event=="PLAYER_TARGET_CHANGED" then
  if targetGeneration and targetGeneration<4294967295 then targetGeneration=targetGeneration+1
  else targetGeneration=nil end
  return
 end
 if event=="PLAYER_LEAVING_WORLD" then queue={}; guidTokens={}; guidOrder={}; return end
 local kind=kinds[event]; if not kind or public(who,"string")~="player" then return end
 local first,second,third=...; local guid=event=="UNIT_SPELLCAST_SENT" and second or first
 local spell=event=="UNIT_SPELLCAST_SENT" and third or second
 if sequence>=4294967295 then queue={}; return end
 sequence=sequence+1
 local id=public(spell,"number")
 local castGuid=public(guid,"string"); if not castGuid or #castGuid<1 or #castGuid>128 then castGuid=nil end
 local token=tokenFor(castGuid)
 if not id or id<1 or id>16777215 or id%1~=0 then id=0; kind=0; token=0 end
 queue[#queue+1]={kind,id,token or 0}; if #queue>8 then table.remove(queue,1) end
 -- 成功、失败和中断事件后仍保留 GUID，直到对应 STOP；表本身有界并按近期使用淘汰。
 if castGuid and (kind==5 or kind==7) then forgetGuid(castGuid) end
end
function M.write(payload)
 payload[1921]=214
 payload[1922]=math.floor(sequence/16777216)%256; payload[1923]=math.floor(sequence/65536)%256
 payload[1924]=math.floor(sequence/256)%256; payload[1925]=sequence%256
 payload[1926]=#queue
 for i=1,8 do
  local entry=queue[i] or {0,0,0}; local id=entry[2]; local token=entry[3]; local base=1926+(i-1)*8
  payload[base+1]=entry[1]; payload[base+2]=math.floor(id/65536)%256
  payload[base+3]=math.floor(id/256)%256; payload[base+4]=id%256
  payload[base+5]=math.floor(token/16777216)%256; payload[base+6]=math.floor(token/65536)%256
  payload[base+7]=math.floor(token/256)%256; payload[base+8]=token%256
 end
 -- 施法事件区后方预留的 5 格：标记 + 32 位目标变更代次。
 -- 236 表示字段有效，255 表示计数溢出后不可用；旧插件不会写此字段。
 payload[1991]=targetGeneration and 236 or 255
 local target=targetGeneration or 0
 payload[1992]=math.floor(target/16777216)%256; payload[1993]=math.floor(target/65536)%256
 payload[1994]=math.floor(target/256)%256; payload[1995]=target%256
end
