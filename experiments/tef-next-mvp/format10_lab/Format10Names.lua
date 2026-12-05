local _,lab=...
local M={}; lab.Format10Names=M
local cursor,part,repeatCount,key,revision=1,0,0,nil,nil
function M.write(payload)
 for i=2081,2098 do payload[i]=0 end
 local cat=lab.ActionCatalog
 if not cat or not cat.available then key=nil; return end
 if revision~=cat.revision then cursor,part,repeatCount,key,revision=1,0,0,nil,cat.revision end
 local names=cat.nameRows or {}; if #names==0 then key=nil; return end
 cursor=(cursor-1)%#names+1
 local row=names[cursor]
 local identity=(row.item and "item:" or "spell:")..row.id..":"..row.name
 if key~=identity then key=identity; part=0; repeatCount=0 end
 payload[2081]=row.item and 202 or 201
 payload[2082]=math.floor(row.id/65536)%256; payload[2083]=math.floor(row.id/256)%256; payload[2084]=row.id%256
 payload[2085]=part; payload[2086]=#row.name
 for i=1,12 do payload[2086+i]=row.name:byte(part*12+i) or 0 end
 repeatCount=repeatCount+1
 if repeatCount>=2 then
  repeatCount=0; part=part+1
  if part>=math.ceil(#row.name/12) then cursor=cursor%#names+1; key=nil end
 end
end
