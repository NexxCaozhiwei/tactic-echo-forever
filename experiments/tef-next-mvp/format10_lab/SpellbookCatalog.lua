-- 仅读取当前角色公开法术书；不从名称反推 SpellID，也不使用动作栏代替技能库。
local _,lab=...
local C={rows={},dirty=true,revision=0,status="UNKNOWN",reason="尚未扫描法术书"}; lab.SpellbookCatalog=C
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false then return nil,false end
 if value==nil then return nil,true end
 if type(value)~=kind then return nil,false end
 return value,true
end
local function validID(value)
 local id,known=public(value,"number")
 if known and id and id>=1 and id<=2147483647 and id%1==0 then return id end
end
local function sameRows(left,right)
 if #left~=#right then return false end
 for i,row in ipairs(left) do
  local old=right[i]
  if not old or row.spellID~=old.spellID or row.name~=old.name or row.skillLine~=old.skillLine
    or row.learned~=old.learned or row.passive~=old.passive or row.lowRank~=old.lowRank
    or row.slot~=old.slot or row.actionID~=old.actionID or row.itemType~=old.itemType
    or row.iconID~=old.iconID or row.originalIconID~=old.originalIconID
    or row.minRange~=old.minRange or row.maxRange~=old.maxRange or row.harmful~=old.harmful
    or row.helpful~=old.helpful or row.selfBuff~=old.selfBuff or row.hasRange~=old.hasRange or row.targetProfile~=old.targetProfile
    or row.targetProfileQuality~=old.targetProfileQuality then return false end
 end
 return true
end
local function spellTargetMetadata(id)
 local result={targetProfile="unknown",targetProfileQuality="UNKNOWN"}
 local api=C_Spell
 if type(api)~="table" or type(api.GetSpellInfo)~="function" then return result end
 local ok,raw=pcall(api.GetSpellInfo,id)
 local info,infoPublic=public(raw,"table")
 if not ok or not infoPublic or not info then return result end
 local read,rawID,rawMin,rawMax=pcall(function() return info.spellID,info.minRange,info.maxRange end)
 local infoID,idPublic=public(rawID,"number")
 local minimum,minPublic=public(rawMin,"number")
 local maximum,maxPublic=public(rawMax,"number")
 if not read or not idPublic or infoID~=id or not minPublic or not maxPublic
  or minimum<0 or maximum<0 or minimum>10000 or maximum>10000 then return result end
 local function readFlag(name)
  if type(api[name])~="function" then return nil end
  local called,rawValue=pcall(api[name],id)
  local value,known=public(rawValue,"boolean")
  if called and known then return value end
 end
 local harmful=readFlag("IsSpellHarmful")
 local helpful=readFlag("IsSpellHelpful")
 local selfBuff=readFlag("IsSelfBuff")
 local hasRange=readFlag("SpellHasRange")
 result.minRange,result.maxRange,result.harmful,result.helpful=minimum,maximum,harmful,helpful
 result.selfBuff,result.hasRange=selfBuff,hasRange
 if hasRange~=nil and hasRange~=(minimum>0 or maximum>0) then return result end
 if minimum==0 and maximum==0 and harmful==false then result.targetProfile="self"
 elseif harmful==true then result.targetProfile="enemy"
 elseif helpful==true and harmful==false then result.targetProfile="friendly"
 else return result end
 result.targetProfileQuality="PUBLIC"
 return result
end
-- 图标在采集当帧取回，避免清单阶段二次查询时形态/覆盖改变结果。
local function spellIconMetadata(id)
 local result={}
 local api=C_Spell
 if type(api)=="table" then
  if type(api.GetSpellTexture)=="function" then
   local ok,raw,rawOriginal=pcall(api.GetSpellTexture,id)
   local icon,original=validID(raw),validID(rawOriginal)
   if ok and icon then result.iconID=icon end
   if ok and original then result.originalIconID=original end
  end
  if not result.iconID and type(api.GetSpellInfo)=="function" then
   local ok,raw=pcall(api.GetSpellInfo,id)
   local info,infoPublic=public(raw,"table")
   if ok and infoPublic and info then
    local fieldOK,rawID,rawIcon,rawOriginal=pcall(function() return info.spellID,info.iconID,info.originalIconID end)
    local identity,idPublic=public(rawID,"number")
    if fieldOK and idPublic and identity==id then
     result.iconID=validID(rawIcon)
     result.originalIconID=validID(rawOriginal)
    end
   end
  end
 end
 return result
end
local function playerClass()
 if type(UnitClass)~="function" then return nil end
 local ok,_,raw=pcall(UnitClass,"player")
 local class,known=public(raw,"string")
 return ok and known and type(class)=="string" and class:match("^[A-Z_]+$") and class or nil
end
local function client()
 if type(GetBuildInfo)~="function" then return nil end
 local ok,version,build=pcall(GetBuildInfo)
 local v,vok=public(version,"string"); local b,bok=public(build,"string")
 local number=bok and b and tonumber(b) or nil
 if not number then number=validID(build) end
 if not ok or not number then return nil end
 number=validID(number)
 if not number then return nil end
 return {product="wowf",build=number,version=vok and v or nil}
end
local function character()
 local name,realm
 if type(UnitName)=="function" then
  local ok,raw=pcall(UnitName,"player"); local value,valid=public(raw,"string")
  if ok and valid and value and #value>0 and #value<=96 and not value:find("[%c]") then name=value end
 end
 if type(GetRealmName)=="function" then
  local ok,raw=pcall(GetRealmName); local value,valid=public(raw,"string")
  if ok and valid and value and #value>0 and #value<=96 and not value:find("[%c]") then realm=value end
 end
 if name then return {name=name,realm=realm} end
end
local function scan()
 local api=C_SpellBook
 if type(api)~="table" or type(api.GetNumSpellBookSkillLines)~="function"
   or type(api.GetSpellBookSkillLineInfo)~="function" or type(api.GetSpellBookItemType)~="function"
   or not Enum or not Enum.SpellBookSpellBank or Enum.SpellBookSpellBank.Player==nil
   or not Enum.SpellBookItemType or Enum.SpellBookItemType.Spell==nil then
  return {},"UNSUPPORTED","Forever 法术书 API 或枚举不存在",nil
 end
 local ok,rawCount=pcall(api.GetNumSpellBookSkillLines)
 local lines,linesKnown=public(rawCount,"number")
 if not ok or not linesKnown or not lines or lines<0 or lines>256 or lines%1~=0 then
  return {},"UNKNOWN","技能行数量调用失败、受限或类型异常",nil
 end
 local rows,partial,seenSlot={},false,0
 local player=Enum.SpellBookSpellBank.Player; local spellType=Enum.SpellBookItemType.Spell
 local futureSpellType=Enum.SpellBookItemType.FutureSpell
 for line=1,lines do
  local got,rawInfo=pcall(api.GetSpellBookSkillLineInfo,line)
  local info,infoKnown
  if got then info,infoKnown=public(rawInfo,"table") end
  if not infoKnown or not info then partial=true
  else
   local fieldOK,rawOffset,rawItems,rawName=pcall(function() return info.itemIndexOffset,info.numSpellBookItems,info.name end)
   local offset,offsetKnown=public(rawOffset,"number"); local count,countKnown=public(rawItems,"number")
   local skillLine,nameKnown=public(rawName,"string")
   if nameKnown and (type(skillLine)~="string" or #skillLine==0 or #skillLine>240 or skillLine:find("[%c]")) then skillLine=nil; nameKnown=false end
   if not fieldOK or not offsetKnown or not countKnown or not offset or not count or offset<0 or count<0
     or offset%1~=0 or count%1~=0 or offset+count>4096 then
    partial=true
   else
    for slot=offset+1,offset+count do
     if lab.Performance then lab.Performance.count("法术书槽位扫描",1) end
     seenSlot=seenSlot+1
     local itemOK,rawKind,rawAction,rawSpell=pcall(api.GetSpellBookItemType,slot,player)
     local kind,kindKnown=public(rawKind,type(spellType))
     if not itemOK or not kindKnown then partial=true
     elseif kind==spellType or (futureSpellType~=nil and kind==futureSpellType) then
      if lab.Performance then lab.Performance.count("法术书法术条目",1) end
      local actionID=validID(rawAction); local spellID=validID(rawSpell)
      local _,spellIdentityPublic=public(rawSpell,"number")
      local isFuture=futureSpellType~=nil and kind==futureSpellType
      local exactID=spellIdentityPublic and spellID or (not isFuture and rawSpell==nil) and actionID or nil
      if not exactID then partial=true
      else
       local name
       if type(api.GetSpellBookItemName)=="function" then
        local nameOK,rawNameValue=pcall(api.GetSpellBookItemName,slot,player)
        local parsed,valid=public(rawNameValue,"string")
        if nameOK and valid and parsed and #parsed>0 and #parsed<=240 and not parsed:find("[%c]") then name=parsed end
       end
       local passive,lowRank,learned
       if type(api.IsSpellBookItemPassive)=="function" then
        local good,raw=pcall(api.IsSpellBookItemPassive,slot,player); local value,valid=public(raw,"boolean"); if good and valid then passive=value end
       end
       local passiveAPI=type(C_Spell)=="table" and C_Spell.IsSpellPassive or nil
       if type(passiveAPI)~="function" then passiveAPI=IsPassiveSpell end
       if type(passiveAPI)=="function" then
        local good,raw=pcall(passiveAPI,exactID); local value,valid=public(raw,"boolean")
        if good and valid then
         if passive~=nil and passive~=value then passive=nil; partial=true
         else passive=value end
        end
       end
       if type(api.IsSpellBookItemLowRank)=="function" then
        local good,raw=pcall(api.IsSpellBookItemLowRank,slot,player); local value,valid=public(raw,"boolean"); if good and valid then lowRank=value end
       end
       if type(api.IsSpellKnown)=="function" then
        local good,raw=pcall(api.IsSpellKnown,exactID,player); local value,valid=public(raw,"boolean"); if good and valid then learned=value end
       end
       if not name or not skillLine or passive==nil or lowRank==nil or learned==nil then partial=true end
       local targetMetadata=spellTargetMetadata(exactID)
       local iconMetadata=spellIconMetadata(exactID)
       rows[#rows+1]={spellID=exactID,actionID=actionID,name=name,skillLine=skillLine,slot=slot,itemType=isFuture and "FUTURE_SPELL" or "SPELL",
        learned=learned,passive=passive,lowRank=lowRank,source="C_SpellBook",quality=name and skillLine and "PUBLIC" or "UNKNOWN",
        iconID=iconMetadata.iconID,originalIconID=iconMetadata.originalIconID,
        minRange=targetMetadata.minRange,maxRange=targetMetadata.maxRange,harmful=targetMetadata.harmful,helpful=targetMetadata.helpful,
        selfBuff=targetMetadata.selfBuff,hasRange=targetMetadata.hasRange,
        targetProfile=targetMetadata.targetProfile,targetProfileQuality=targetMetadata.targetProfileQuality,
        targetProfileSource="C_Spell.GetSpellInfo+C_Spell.IsSpellHarmful+C_Spell.IsSpellHelpful+C_Spell.SpellHasRange"}
       if #rows>=2048 then partial=true; break end
      end
     end
    end
   end
  end
  if #rows>=2048 then break end
 end
 if lines>0 and seenSlot==0 then partial=true end
 local status=partial and "PARTIAL" or "PUBLIC"
 return rows,status,partial and "法术书已读取，部分字段未知或超出安全上限" or "当前角色公开法术书已完整读取",client()
end
function C.invalidate() C.dirty=true end
function C.refresh()
 if not C.dirty then return C.status end
 local old=C.rows
 local performance=lab.Performance; local started=performance and performance.active and type(debugprofilestop)=="function" and debugprofilestop()
 if performance then performance.count("法术书目录扫描",1) end
 local ok,rows,status,reason,clientInfo=pcall(scan)
 if started then performance.record("法术书目录扫描耗时",debugprofilestop()-started) end
 if not ok then rows,status,reason,clientInfo={},"UNKNOWN","法术书扫描异常",nil end
 if not sameRows(old,rows) or C.status~=status or C.reason~=reason then C.revision=C.revision%65535+1 end
 C.rows,C.status,C.reason,C.client,C.dirty=rows,status,reason,clientInfo,false
 local class=playerClass()
 if class and type(TEF10SpellbookCharacterDB)=="table" then
  local snapshot={schemaVersion=1,class=class,status=status,reason=reason,source="C_SpellBook",
   capturedAt=type(time)=="function" and time() or nil,client=clientInfo,character=character(),rows=rows}
  pcall(function() TEF10SpellbookCharacterDB={schemaVersion=1,catalog=snapshot} end)
 end
 return C.status
end
function C.snapshot()
 return {status=C.status,reason=C.reason,revision=C.revision,count=#C.rows,class=playerClass(),client=C.client}
end
