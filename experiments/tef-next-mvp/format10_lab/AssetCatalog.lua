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
 if kind=="spell" and type(C_Spell)=="table" and type(C_Spell.GetSpellInfo)=="function" then
  local ok,raw=pcall(C_Spell.GetSpellInfo,object); local info=ok and public(raw,"table")
  if info then
   local got,identity,value=pcall(function() return info.spellID,info.iconID end)
   if got and id(identity)==object then return id(value) end
  end
 elseif kind=="item" and type(C_Item)=="table" and type(C_Item.GetItemIconByID)=="function" then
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
function A.build(catalog,cdm)
 local result={schemaVersion=2,entries={},partial=false,client=clientIdentity()}; local seen={}
 if not catalog or not catalog.available then result.partial=true; return result end
 for index=1,96 do
  local row=(catalog.buttons or {})[index]
  if row and row.id then
   local object=id(row.id); local kind=row.item and "item" or "spell"
   if object then
    local key=kind..":"..object
    if not seen[key] then
     seen[key]=true
     local file=icon(kind,object)
     result.entries[#result.entries+1]={category=kind,objectID=object,fileDataID=file,source="ActionCatalog",quality=file and "PUBLIC" or "UNKNOWN"}
     if not file then result.partial=true end
    end
   else result.partial=true end
  end
 end
 if not cdm then result.partial=true end
 if cdm then
  if cdm.partial then result.partial=true end
  for _,row in ipairs(cdm.rows or {}) do
   if row.quality=="PUBLIC" and id(row.spellID) then
    local file=icon("spell",row.spellID)
    result.entries[#result.entries+1]={category="cdm",objectID=row.cooldownID,cdmCategory=row.category,spellID=row.spellID,fileDataID=file,source="CDMCatalog",quality=file and "PUBLIC" or "UNKNOWN"}
    if not file then result.partial=true end
   else result.partial=true end
  end
 end
 if not result.client then result.partial=true end
 return result
end
function A.export(db,catalog,cdm)
 local root=public(db,"table")
 if not root then return false,"实验配置不可用" end
 if not catalog or not catalog.available then return false,"动作目录尚未建立" end
 local manifest=A.build(catalog,cdm)
 local ok=pcall(function() root.assetManifest=manifest end)
 if not ok then return false,"资源目录写入失败" end
 return true,manifest
end
