-- 动作栏实时图标页：把 96 个动作槽的公开 FileDataID 分 7 页写入 Format 10 矩阵，
-- 桌面端按实时身份提取图标，不再依赖滞后的磁盘资源清单。只输出公开 API 数值，
-- Secret、负数临时 ID 或查询失败一律写 0（UNKNOWN），不猜测图标。
local _,lab=...
local M={nextPage=0,pageCount=7,pageSize=15,revision=0,reason="尚未采集"}; lab.Format10ActionIcons=M
local BASE=2496  -- 零基公开区起点；对应 payload[2497]，位于 240 自动攻击图标页之后
local MARKER=241
local PAGES=7
local PER_PAGE=15
local MAX_ID=2147483647
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil end
 return value
end
local function id(value)
 local n=public(value,"number")
 if n and n>=1 and n<=MAX_ID and n%1==0 then return n end
end
local function textureID(value)
 local file=id(value)
 if file then return file end
 local path=public(value,"string")
 if path and type(GetFileIDFromPath)=="function" then
  local ok,raw=pcall(GetFileIDFromPath,path)
  if ok then return id(raw) end
 end
end
local function iconFor(row)
 if not row or not row.id then return nil end
 if row.slot and type(GetActionTexture)=="function" then
  local ok,raw=pcall(GetActionTexture,row.slot)
  if ok then local file=textureID(raw); if file then return file end end
 end
 if row.item then
  if type(C_Item)=="table" and type(C_Item.GetItemIconByID)=="function" then
   local ok,raw=pcall(C_Item.GetItemIconByID,row.id)
   if ok then return textureID(raw) end
  end
 else
  if type(C_Spell)=="table" and type(C_Spell.GetSpellTexture)=="function" then
   local ok,raw=pcall(C_Spell.GetSpellTexture,row.id)
   if ok then return textureID(raw) end
  end
  if type(GetSpellTexture)=="function" then
   local ok,raw=pcall(GetSpellTexture,row.id)
   if ok then return textureID(raw) end
  end
 end
end
local function put32(payload,offset,value)
 local n=value or 0
 payload[offset+1]=math.floor(n/16777216)%256
 payload[offset+2]=math.floor(n/65536)%256
 payload[offset+3]=math.floor(n/256)%256
 payload[offset+4]=n%256
end
function M.write(payload)
 local catalog=lab.ActionCatalog
 local revision=catalog and catalog.revision or 0
 if revision~=M.revision then M.revision=revision; M.nextPage=0 end
 local page=M.nextPage
 M.nextPage=(page+1)%PAGES
 payload[BASE+1]=MARKER
 payload[BASE+2]=page
 local available=catalog and catalog.available and 1 or 0
 payload[BASE+3]=available
 payload[BASE+4]=revision%256
 local buttons=catalog and catalog.buttons or {}
 for j=0,PER_PAGE-1 do
  local button=buttons[page*PER_PAGE+j+1]
  put32(payload,BASE+4+j*4,available==1 and iconFor(button) or nil)
 end
 M.reason=available==1 and "动作图标页已更新" or "动作栏目录不可用"
 return true
end
function M.snapshot()
 return {nextPage=M.nextPage,pageCount=PAGES,pageSize=PER_PAGE,revision=M.revision,reason=M.reason}
end
