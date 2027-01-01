-- 格式10共享编码与公共基础工具：未接入游戏事件、TEK 或实际派发。
local M={WIDTH=160,HEIGHT=16,CELLS=2560}
local _,namespace=...
if type(namespace)=="table" then namespace.Format10Codec=M end
local visual={}
for i=0,95 do for j=4,7 do visual[160+8*i+j]=true end end
for i=0,31 do visual[960+16*i+15]=true end
for i=1600,1689 do visual[i]=true end
for i=1760,1791 do visual[i]=true end
visual[1807]=true -- 自身可驱散二态视觉格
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
-- 公共 Secret 安全读取：仅接受 issecretvalue 公开为 false 的精确类型值。
function M.public(value,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil end
 return value
end
function M.id(value,max)
 local n=M.public(value,"number")
 if n and n>=1 and n<=(max or 2147483647) and n%1==0 then return n end
end
function M.textureID(value)
 local file=M.id(value)
 if file then return file end
 local path=M.public(value,"string")
 if path and type(GetFileIDFromPath)=="function" then
  local ok,raw=pcall(GetFileIDFromPath,path)
  if ok then return M.id(raw) end
 end
end
-- 1 基偏移写 4 字节；put32Zero 为 0 基偏移，供自动攻击图标页使用。
function M.put32(out,offset,value)
 local v=value or 0
 out[offset+1]=math.floor(v/16777216)%256; out[offset+2]=math.floor(v/65536)%256
 out[offset+3]=math.floor(v/256)%256; out[offset+4]=v%256
end
function M.put32Zero(out,offset,value)
 local v=value or 0
 out[offset]=math.floor(v/16777216)%256; out[offset+1]=math.floor(v/65536)%256
 out[offset+2]=math.floor(v/256)%256; out[offset+3]=v%256
end
-- 公共字体与按钮文字层：SetFont 会重置阴影，必须在之后关闭阴影避免深底重影。
function M.clearShadow(fs)
 if type(fs)~="table" and type(fs)~="userdata" then return end
 if type(fs.SetShadowColor)~="function" or type(fs.SetShadowOffset)~="function" then return end
 pcall(fs.SetShadowColor,fs,0,0,0,0); pcall(fs.SetShadowOffset,fs,0,0)
end
function M.setFontSize(fs,size,clearFlags)
 if type(fs)~="table" and type(fs)~="userdata" then return end
 if type(fs.GetFont)=="function" and type(fs.SetFont)=="function" then
  local ok,path,_,flags=pcall(fs.GetFont,fs)
  if ok and type(path)=="string" then pcall(fs.SetFont,fs,path,size or 14,clearFlags and "" or flags) end
 end
 M.clearShadow(fs)
end
function M.ensureButtonText(item,size,color)
 local builtin=item.Text
 local fs
 if type(item.CreateFontString)=="function" then
  local ok,created=pcall(item.CreateFontString,item,nil,"OVERLAY","GameFontHighlight")
  if ok and created then
   if type(created.SetPoint)=="function" then pcall(created.SetPoint,created,"CENTER",item,"CENTER",0,0) end
   if type(created.SetJustifyH)=="function" then pcall(created.SetJustifyH,created,"CENTER") end
   if type(created.SetJustifyV)=="function" then pcall(created.SetJustifyV,created,"CENTER") end
   item.Text=created; fs=created
  end
 end
 if builtin and builtin~=fs and type(builtin.Hide)=="function" then pcall(builtin.Hide,builtin) end
 if not fs then
  if type(item.GetFontString)=="function" then
   local ok,got=pcall(item.GetFontString,item); if ok then fs=got end
  end
  if not fs then fs=item.Text end
 end
 if fs then
  M.setFontSize(fs,size or 14,true)
  if type(fs.SetTextColor)=="function" then pcall(fs.SetTextColor,fs,unpack(color or {0.94,0.96,1.00,1})) end
 end
 local rawSetText=item.SetText
 item.GetFontString=function(self) return self.Text end
 item.SetText=function(self,value)
  if type(rawSetText)=="function" then pcall(rawSetText,self,value) end
  self.value=value
  local target=self.Text
  if target and type(target.SetText)=="function" then pcall(target.SetText,target,value or "") end
 end
 item.GetText=function(self) return self.value end
 return fs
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
 M.put32(out,6,session); M.put32(out,10,sequence)
 out[15],out[16]=math.floor(revision/256),revision%256
 out[17],out[18]=mode,size
 local a,b=1,0
 for i=0,M.CELLS-1 do
  if not visual[i] and (i<156 or i>159) then a=(a+out[i+1])%65521; b=(b+a)%65521 end
 end
 M.put32(out,156,b*65536+a)
 return out
end
return M
