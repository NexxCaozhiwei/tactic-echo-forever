-- 独立观察槽位的纯编码；尚未接入实时绘制或输入链。
local M = {}
local _, lab = ...
if type(lab)=="table" then lab.IndependentSlots=M end
local function uint(value, maximum)
 return type(value)=="number" and value>=0 and value<=maximum and value%1==0
end
local function append24(out,value)
 out[#out+1]=math.floor(value/65536)%256
 out[#out+1]=math.floor(value/256)%256
 out[#out+1]=value%256
end
function M.encode(row,session,tick,revision,index)
 if type(row)~="table" or not uint(session,255) or not uint(tick,255) or not uint(revision,65535) or not uint(index,31) then return nil,"身份无效" end
 local kind,enabled,status=row.kind,row.enabled,row.status
 local flags,reason,spell,cooldown,threshold=row.flags or 0,row.reason or 0,row.spellID or 0,row.cooldownID or 0,row.threshold or 0
 if not uint(kind,2) or type(enabled)~="boolean" or not uint(status,4) or not uint(flags,255) or not uint(reason,255) or not uint(spell,16777215) or not uint(cooldown,16777215) or not uint(threshold,255) then return nil,"槽位字段无效" end
 local expected=index<16 and 1 or 2
 if kind~=0 and kind~=expected then return nil,"槽位类别不匹配" end
 if kind==0 and (enabled or status~=0 or spell~=0 or cooldown~=0) then return nil,"空槽状态无效" end
 if kind==1 and spell==0 then return nil,"技能身份未知" end
 if kind==2 and cooldown==0 then return nil,"冷却身份未知" end
 if not enabled and status~=0 then return nil,"停用槽状态无效" end
 local out={kind,enabled and 1 or 0,status,flags,reason}
 append24(out,spell); append24(out,cooldown); out[#out+1]=threshold; out[#out+1]=0
 local a,b=0,0
 for _,v in ipairs(out) do a=(a+v)%256; b=(b+a)%255 end
 for _,v in ipairs({session,tick,math.floor(revision/256),revision%256,index}) do a=(a+v)%256; b=(b+a)%255 end
 out[#out+1]=a; out[#out+1]=b
 return out
end
return M
