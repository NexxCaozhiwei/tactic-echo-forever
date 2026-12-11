local _,lab=...
-- 停止宏与当前施法的公开身份编码，供桌面自动停止宏／抢占／读条尾部派发使用。
-- 所有值必须来自游戏内公开 API 且非 Secret；未确认、冲突或失败一律写 255/0，不猜测。
local M={}; lab.Format10Lifecycle=M
local BASE=1472  -- 零基公开区起点；对应 payload[1473]，位于 CDM(1216..1471) 之后、事件(1920) 之前。

local function public(value,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or type(secret)~="boolean" or secret then return nil,false end
 if value==nil then return nil,true end
 if type(value)~=kind then return nil,false end
 if kind=="number" and (value~=value or value==math.huge or value==-math.huge) then return nil,false end
 return value,true
end
local function id(v)
 v=public(v,"number")
 if v and v>=1 and v<=16777215 and v%1==0 then return v end
end
local function trim(s) return s:match("^%s*(.-)%s*$") end
local function put32(out,offset,v)
 out[offset+1]=math.floor(v/16777216)%256; out[offset+2]=math.floor(v/65536)%256
 out[offset+3]=math.floor(v/256)%256; out[offset+4]=v%256
end

-- 与正式 ActionSources:StopMacro 一致：宏名恰为 Stop、正文 trim 后恰为 /stopcasting。
function M:StopMacro(index)
 if not self:index(index) or type(GetMacroInfo)~="function" then return nil end
 local ok,name,_,body=pcall(GetMacroInfo,index)
 name=ok and public(name,"string"); body=ok and public(body,"string")
 if not name or name~="Stop" or not body then return nil end
 if trim(body)~="/stopcasting" then return nil end
 return {macroID=index,name=name,body=body}
end
function M:begin()
 self.rows={}; self.catalog=nil; self.layout=nil
 if type(GetNumMacros)~="function" then return end
 local ok,a,c=pcall(GetNumMacros); a=ok and public(a,"number"); c=ok and public(c,"number")
 local raw=MAX_ACCOUNT_MACROS
 local checked,secret=pcall(issecretvalue,raw)
 local limit=checked and secret==false and (raw==nil and 120 or public(raw,"number"))
 if a and c and limit and limit>=a and a+c<=256 and limit+c<=256 and a%1==0 and c%1==0 and limit%1==0 then
  self.layout={account=a,character=c,limit=limit}
 end
end
function M:index(index)
 local l=self.layout
 return index and l and (index<=l.account or (index>l.limit and index<=l.limit+l.character))
end
local function keyToken(key)
 local prefix,base=key:match("^(%u+)%-(.+)$"); local modifier=0
 if prefix then modifier=({ALT=1,CTRL=2,SHIFT=3})[prefix]; if not modifier then return nil end; key=base end
 local codes={Q=1,E=2,R=3,F=4,["1"]=5,["2"]=6,["3"]=7,["4"]=8,["5"]=9,Z=10,X=11,C=12,V=13,T=14,G=15,F1=16,F2=17,F3=18,F4=19,["`"]=20,["6"]=24,["7"]=25,["8"]=26,["9"]=27,["0"]=28,["-"]=29,["="]=30,MOUSEWHEELUP=21,MOUSEWHEELDOWN=22,BUTTON3=23}
 local code=codes[key]
 return code and code+modifier*64 or nil
end
local buttonNames={"ActionButton","MultiBarBottomLeftButton","MultiBarBottomRightButton","MultiBarRightButton","MultiBarLeftButton","MultiBar5Button","MultiBar6Button","MultiBar7Button"}
local commands={"ACTIONBUTTON","MULTIACTIONBAR1BUTTON","MULTIACTIONBAR2BUTTON","MULTIACTIONBAR3BUTTON","MULTIACTIONBAR4BUTTON","MULTIACTIONBAR5BUTTON","MULTIACTIONBAR6BUTTON","MULTIACTIONBAR7BUTTON"}

-- 仿 Dispatch.StopMacroBindings：扫动作栏，要求宏身份、公开宏名与生效绑定三者一致。
-- 返回唯一停止宏绑定；多义时返回 nil,"AMBIGUOUS"。
function M:Detect()
 if not self.layout then self:begin() end
 if not self.layout then return nil,"NO_LAYOUT" end
 local found={}
 for bar,name in ipairs(buttonNames) do for n=1,12 do
  local button=_G[name..n]
  if button then
   local ok,rawSlot=pcall(function() return button:GetAttribute("action") end)
   local slot=ok and public(rawSlot,"number")
   if not slot then local good,value=pcall(function() return button.action end); slot=good and public(value,"number") end
   if slot and slot>=1 and slot<=180 and slot%1==0 then
    local gok,rawKind,rawID=pcall(type(C_ActionBar)=="table" and C_ActionBar.GetActionInfo or GetActionInfo,slot)
    local kind=gok and public(rawKind,"string")
    if kind=="macro" then
     local mid=id(rawID)
     local macro=mid and self:StopMacro(mid)
     if macro then
      local label
      if type(GetActionText)=="function" then local lok,lv=pcall(GetActionText,slot); label=lok and public(lv,"string") end
      if label=="Stop" then
       local command=commands[bar]..n
       local token,key
       if type(GetBindingKey)=="function" and type(GetBindingAction)=="function" then
        local bok,k1,k2=pcall(GetBindingKey,command)
        if bok then for i=1,2 do
         local rawKey=i==1 and k1 or k2
         local k=public(rawKey,"string")
         if k and #k>0 and #k<=32 then
          local cok,action=pcall(GetBindingAction,k,true)
          if cok and public(action,"string")==command then
           local t=keyToken(k)
           if t and not token then token,key=t,k end
          end
         end
        end end
       end
       if token then found[#found+1]={slot=slot,token=token,key=key,macroID=mid,body=macro.body,command=command} end
      end
     end
    end
   end
  end
 end end
 if #found==0 then return nil,"NOT_FOUND" end
 local first=found[1]
 for i=2,#found do if found[i].slot~=first.slot or found[i].token~=first.token then return nil,"AMBIGUOUS" end end
 return first
end

-- 发键前复核：槽位、宏身份、生效绑定必须仍与封存一致。
function M:Verify(binding)
 if not binding then return nil,"UNVERIFIED" end
 local slot=binding.slot
 local ok,rawSlot=pcall(function() return _G[buttonNames[1]..1]:GetAttribute("action") end)
 -- 复核槽位按任意动作栏按钮的实际 action 属性比较，不假设固定按钮。
 local matched=false
 for bar,name in ipairs(buttonNames) do for n=1,12 do
  local button=_G[name..n]
  if button then
   local aok,raw=pcall(function() return button:GetAttribute("action") end)
   local s=aok and public(raw,"number")
   if not s then local good,value=pcall(function() return button.action end); s=good and public(value,"number") end
   if s==slot then matched=true; break end
  end
 end end
 if not matched then return nil,"SLOT_CHANGED" end
 local gok,rawKind,rawID=pcall(type(C_ActionBar)=="table" and C_ActionBar.GetActionInfo or GetActionInfo,slot)
 local kind=gok and public(rawKind,"string"); local mid=id(rawID)
 if kind~="macro" or mid~=binding.macroID then return nil,"IDENTITY_CHANGED" end
 local macro=self:StopMacro(mid)
 if not macro or macro.body~=binding.body then return nil,"IDENTITY_CHANGED" end
 local command=binding.command
 if type(GetBindingKey)=="function" and type(GetBindingAction)=="function" then
  local bok,k1,k2=pcall(GetBindingKey,command)
  if bok then for i=1,2 do
   local k=public(i==1 and k1 or k2,"string")
   if k then local cok,action=pcall(GetBindingAction,k,true)
    if cok and public(action,"string")==command and keyToken(k)==binding.token then return binding end
   end
  end end
 end
 return nil,"BINDING_CHANGED"
end

local function currentCast(who)
 if type(UnitCastingInfo)~="function" or type(UnitChannelInfo)~="function" then return nil end
 local cast={pcall(UnitCastingInfo,who)}; local channel={pcall(UnitChannelInfo,who)}
 if not cast[1] or not channel[1] then return nil end
 local cname=public(cast[2],"string"); local chname=public(channel[2],"string")
 if cname then
  local startMs=public(cast[5],"number"); local endMs=public(cast[6],"number"); local spell=id(cast[10])
  if startMs and endMs and spell and endMs>startMs then return 1,spell,startMs,endMs end
 elseif chname then
  -- UnitChannelInfo: name,text,texture,startTimeMS,endTimeMS,isTradeSkill,notInterruptible,spellID
  -- pcall 结果第 1 项是调用成功标志，故 spellID 落在第 9 项。
  local startMs=public(channel[5],"number"); local endMs=public(channel[6],"number"); local spell=id(channel[9])
  if startMs and endMs and spell and endMs>startMs then return 2,spell,startMs,endMs end
 elseif public(cast[2],"string")==nil and public(channel[2],"string")==nil then
  return 0,0,0,0
 end
 return nil
end

-- 停止宏发现结果缓存；每 0.5 秒或目录代次变化重扫一次。
M.binding=nil; M.bindingReason=nil; M.lastScan=0

function M.update(now)
 if type(now)~="number" then return end
 if now-M.lastScan>=0.5 or M.binding==nil then
  M.lastScan=now
  local found,reason=M:Detect()
  if found then
   local verified,vwhy=M:Verify(found)
   if verified then M.binding=verified; M.bindingReason=nil
   else M.binding=nil; M.bindingReason=vwhy end
  else M.binding=nil; M.bindingReason=reason end
 end
 M._castKind,M._spell,M._start,M._end=currentCast("player")
end

-- 编码到空闲公开区：标记 + 停止宏 token/slot/macroID + 当前施法精确起止。
function M.write(payload)
 if type(payload)~="table" then return false end
 local b=BASE
 payload[b+1]=239 -- 生命周期页标记
 local bind=M.binding
 payload[b+2]=bind and 1 or 0
 payload[b+3]=bind and bind.token or 0
 put32(payload,b+3,bind and bind.slot or 0)          -- b+4..b+7
 put32(payload,b+7,bind and bind.macroID or 0)       -- b+8..b+11
 local kind=M._castKind
 payload[b+12]=kind or 255
 put32(payload,b+12,M._spell or 0)                   -- b+13..b+16
 put32(payload,b+16,M._start or 0)                   -- b+17..b+20
 put32(payload,b+20,M._end or 0)                     -- b+21..b+24
 return true
end
return M
