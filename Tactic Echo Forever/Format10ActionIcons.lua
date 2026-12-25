-- 动作栏实时图标页：把 96 个动作槽的公开 FileDataID 分 7 页写入 Format 10 矩阵，
-- 桌面端按实时身份提取图标，不再依赖滞后的磁盘资源清单。只输出公开 API 数值，
-- Secret、负数临时 ID 或查询失败一律写 0（UNKNOWN），不猜测图标。
local _,lab=...
local codec=lab.Format10Codec

local M={nextPage=0,pageCount=7,pageSize=15,revision=0,reason="尚未采集"}; lab.Format10ActionIcons=M
local BASE=2496  -- 零基公开区起点；对应 payload[2497]，位于 240 自动攻击图标页之后
local MARKER=241
local PAGES=7
local PER_PAGE=15
local function iconFor(row)
 if not row or not row.id then return nil end
 if row.slot and type(GetActionTexture)=="function" then
  local ok,raw=pcall(GetActionTexture,row.slot)
  if ok then local file=codec.textureID(raw); if file then return file end end
 end
 if row.item then
  if type(C_Item)=="table" and type(C_Item.GetItemIconByID)=="function" then
   local ok,raw=pcall(C_Item.GetItemIconByID,row.id)
   if ok then return codec.textureID(raw) end
  end
 else
  if type(C_Spell)=="table" and type(C_Spell.GetSpellTexture)=="function" then
   local ok,raw=pcall(C_Spell.GetSpellTexture,row.id)
   if ok then return codec.textureID(raw) end
  end
  if type(GetSpellTexture)=="function" then
   local ok,raw=pcall(GetSpellTexture,row.id)
   if ok then return codec.textureID(raw) end
  end
 end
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
  codec.put32(payload,BASE+4+j*4,available==1 and iconFor(button) or nil)
 end
 M.reason=available==1 and "动作图标页已更新" or "动作栏目录不可用"
 return true
end
