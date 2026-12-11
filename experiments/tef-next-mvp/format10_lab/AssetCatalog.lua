local _,lab=...
local A={}; lab.AssetCatalog=A
local function public(value,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,value)
 if not ok or secret~=false or type(value)~=kind then return nil end
 return value
end
local function id(value)
 local n=public(value,"number")
 if n and n>=1 and n<=2147483647 and n%1==0 then return n end
end
local function icon(kind,object)
 -- 自动攻击 6603：游戏内按钮显示当前主手武器图标，实时数据优先于固定法术图标，
 -- 使清单里的 6603 指向真实图标，桌面同步资源时可正确缓存该 PNG。
 if kind=="spell" and object==6603 and lab.Format10AutoAttack then
  local live=lab.Format10AutoAttack.fileDataID
  if live then return live end
 end
 if kind=="spell" and type(C_Spell)=="table" and type(C_Spell.GetSpellInfo)=="function" then
  if lab.Performance then lab.Performance.count("法术图标资源API",1) end
  local ok,raw=pcall(C_Spell.GetSpellInfo,object); local info=ok and public(raw,"table")
  if info then
   local got,identity,value=pcall(function() return info.spellID,info.iconID end)
   if got and id(identity)==object then return id(value) end
  end
 elseif kind=="item" and type(C_Item)=="table" and type(C_Item.GetItemIconByID)=="function" then
  if lab.Performance then lab.Performance.count("物品图标资源API",1) end
  local ok,raw=pcall(C_Item.GetItemIconByID,object); if ok then return id(raw) end
 end
end
local function clientIdentity()
 if type(GetBuildInfo)~="function" then return nil end
 local ok,version,build=pcall(GetBuildInfo)
 if not ok then return nil end
 version=public(version,"string")
 local buildNumber=id(tonumber(public(build,"string") or ""))
 if not buildNumber and type(build)=="number" then buildNumber=id(public(build,"number")) end
 if not buildNumber then return nil end
 -- 此实验插件仅面向 Forever 客户端；客户端 CASC 产品标识为 wowf。
 return {product="wowf",build=buildNumber,version=version}
end
function A.build(catalog,cdm,spellbook,plan,config)
 local result={schemaVersion=3,entries={},partial=false,client=clientIdentity()}; local seen={}
 if not catalog or not catalog.available then result.partial=true
 else
  for index=1,96 do
   local row=(catalog.buttons or {})[index]
   if row and row.id then
    local object=id(row.id); local kind=row.item and "item" or "spell"
    if object then
     local key="ActionCatalog:"..kind..":"..object
     if not seen[key] then
      seen[key]=true
      local file=icon(kind,object)
      result.entries[#result.entries+1]={category=kind,objectID=object,fileDataID=file,source="ActionCatalog",quality=file and "PUBLIC" or "UNKNOWN"}
      if not file then result.partial=true end
     end
    else result.partial=true end
   end
  end
 end
 if not spellbook or spellbook.status=="UNKNOWN" or spellbook.status=="UNSUPPORTED" then result.partial=true end
 if spellbook then
  if spellbook.status~="PUBLIC" then result.partial=true end
  for _,row in ipairs(spellbook.rows or {}) do
   local object=id(row.spellID)
   if object then
    local key="SpellbookCatalog:spell:"..object
    if not seen[key] then
     seen[key]=true
     local file=icon("spell",object)
     result.entries[#result.entries+1]={category="spell",objectID=object,fileDataID=file,source="SpellbookCatalog",quality=file and row.quality=="PUBLIC" and "PUBLIC" or "UNKNOWN"}
     if not file or row.quality~="PUBLIC" then result.partial=true end
    end
   else result.partial=true end
  end
 end
 if plan then
  for _,entry in ipairs(plan.entries or {}) do
   local row=entry.row or {}; local object=entry.kind=="aura" and id(row.spellID) or nil
   if object then
    local key="AuraObservationConfig:"..object
    if not seen[key] then
     seen[key]=true
     local file=icon("spell",object)
     result.entries[#result.entries+1]={category="aura",objectID=object,fileDataID=file,source="AuraObservationConfig",quality=file and "PUBLIC" or "UNKNOWN"}
     if not file then result.partial=true end
    end
   end
  end
 else result.partial=true end
 if not cdm then result.partial=true end
 if cdm then
  if cdm.partial then result.partial=true end
  for _,row in ipairs(cdm.rows or {}) do
   if row.quality=="PUBLIC" and id(row.spellID) then
    local file=icon("spell",row.spellID)
    local identity="CDMCatalog:"..tostring(row.category)..":"..tostring(row.cooldownID)..":"..tostring(row.spellID)
    if not seen[identity] then
     seen[identity]=true
     result.entries[#result.entries+1]={category="cdm",objectID=row.cooldownID,cdmCategory=row.category,spellID=row.spellID,fileDataID=file,source="CDMCatalog",quality=file and "PUBLIC" or "UNKNOWN"}
    end
    if not file then result.partial=true end
   else result.partial=true end
  end
 end
 -- 配置引用（原版 TEF_DB）不只是当前角色的法术书，其他职业与方案的条目也从这里补图标。
 -- 这类条目缺失图标不算清单残缺：配置引用的技能可能尚未学会，品质记为 UNKNOWN。
 if type(config)=="table" then
  for _,row in ipairs(config) do
   local object=type(row)=="table" and id(row.id) or nil
   if object then
    local kind=row.kind=="item" and "item" or "spell"
    local key="ConfigCatalog:"..kind..":"..object
    if not seen[key] then
     seen[key]=true
     local file=icon(kind,object)
     result.entries[#result.entries+1]={category=kind,objectID=object,fileDataID=file,source="ConfigCatalog",quality=file and "PUBLIC" or "UNKNOWN"}
    end
   end
  end
 end
 if not result.client then result.partial=true end
 return result
end
function A.export(db,catalog,cdm,spellbook,plan,config)
 local root=public(db,"table")
 if not root then return false,"实验配置不可用" end
 local manifest=A.build(catalog,cdm,spellbook,plan,config)
 local ok=pcall(function() root.assetManifest=manifest end)
 if not ok then return false,"资源目录写入失败" end
 return true,manifest
end
