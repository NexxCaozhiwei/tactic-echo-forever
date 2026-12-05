local _,lab=...
local M={}; lab.Format10Environment=M
local values={}; for i=0,14 do values[i]=4095 end
local page=0
function M.resetTarget()
 for _,i in ipairs({0,1,2,11,12,13}) do values[i]=4095 end
end
function M.reset()
 for i=0,14 do values[i]=4095 end
 page=0
end
function M.write(payload)
 local ok,value=pcall(lab.Environment.page,page)
 if not ok or type(value)~="number" or value<0 or value>4095 or value%1~=0 then value=4095 end
 values[page]=value; page=(page+1)%15
 for i=0,14 do
  local v=values[i]; payload[33+i*2]=math.floor(v/256); payload[34+i*2]=v%256
 end
 payload[63]=226
end
