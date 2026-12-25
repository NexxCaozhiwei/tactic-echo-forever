-- 格式10纯编码原型：未接入游戏事件、TEK 或实际派发。
local M={WIDTH=160,HEIGHT=16,CELLS=2560}
local _,namespace=...
if type(namespace)=="table" then namespace.Format10Codec=M end
local visual={}
for i=0,95 do for j=4,7 do visual[160+8*i+j]=true end end
for i=0,31 do visual[960+16*i+15]=true end
for i=1600,1689 do visual[i]=true end
for i=1760,1791 do visual[i]=true end
for i=0,15 do visual[2240+16*i+15]=true end
M.visual=visual
-- 与 tek_lab/format10_palette.py 共用同一套 RGB 定义，跨语言测试逐项比对。
M.VISUAL={matched={45,225,120},unmatched={250,145,35},unknown={128,132,138},channel={185,85,235}}
M.RESOURCE_BANDS={
 [5]={{235,70,60},{245,160,45},{240,225,65},{70,210,130},{45,175,235}},
 [10]={{220,55,55},{235,90,45},{245,130,40},{245,170,40},{240,210,50},
       {195,225,60},{120,220,80},{65,210,140},{50,190,200},{45,150,235}},
}
M.FAMILIES={{28,88,48},{24,48,110},{96,30,132},{120,56,24}}
local function uint(v,max,min)
 return type(v)=="number" and v==v and v%1==0 and v>=(min or 0) and v<=max
end
local function put32(out,offset,v)
 out[offset+1]=math.floor(v/16777216)%256; out[offset+2]=math.floor(v/65536)%256
 out[offset+3]=math.floor(v/256)%256; out[offset+4]=v%256
end
function M.color(value)
 if not uint(value,255) then return nil,"字节值无效" end
 local family=M.FAMILIES[math.floor(value/64)+1]
 return family[1]+12*(value%8),family[2]+12*(math.floor(value/8)%8),family[3]
end
function M.encode(payload,session,sequence,revision,mode,size)
 if type(payload)~="table" or not uint(session,4294967295,1) or not uint(sequence,4294967295) or not uint(revision,65535,1) or not uint(mode,1) or not uint(size,4,1) then return nil,"帧身份无效" end
 local out={}
 for i=1,M.CELLS do
  local value=payload[i]
  if not uint(value,255) then return nil,"公开数据无效" end
  out[i]=visual[i-1] and 0 or value
 end
 out[1],out[2],out[3],out[4]=84,83,76,10
 out[5],out[6]=160,16
 put32(out,6,session); put32(out,10,sequence)
 out[15],out[16]=math.floor(revision/256),revision%256
 out[17],out[18]=mode,size
 local a,b=1,0
 for i=0,M.CELLS-1 do
  if not visual[i] and (i<156 or i>159) then a=(a+out[i+1])%65521; b=(b+a)%65521 end
 end
 put32(out,156,b*65536+a)
 return out
end
return M
