local _,lab=...
local C={reason="配置法术尚未收集"}; lab.ConfigCatalog=C
-- 只读扫描原版 TEF_DB 的配置区，收集配置引用到的精确法术与物品 ID。
-- 诊断与历史区（*Diagnostics、*Evicted）属于运行记录，不是配置引用，不参与收集。
local SKIP={deliveryDiagnostics=true,deliveryEvicted=true,queueDiagnostics=true,queueEvicted=true,
 resourceDiagnostics=true,resourceEvicted=true,rangeDiagnostics=true,rangeEvicted=true}
local MAX_ENTRIES=4096
local MAX_NODES=20000
local function integer(value)
 if type(value)~="number" or value%1~=0 or value<1 or value>2147483647 then return nil end
 return value
end
-- 返回 {{kind="spell"|"item",id=number},...}；同一 ID 只保留一次。
function C.collect(db)
 local root=type(db)=="table" and db or nil
 if not root then return {}, "原版配置不可用" end
 local out,seen,pending,visiting={}, {}, {root}, 0
 while #pending>0 and #out<MAX_ENTRIES and visiting<MAX_NODES do
  local node=table.remove(pending)
  if type(node)=="table" and not seen[node] then
   seen[node]=true; visiting=visiting+1
   for key,value in pairs(node) do
    if key=="spellID" or key=="itemID" then
     local object=integer(value)
     if object then
      local kind=key=="spellID" and "spell" or "item"
      local identity=kind..":"..object
      if not seen[identity] then
       seen[identity]=true; out[#out+1]={kind=kind,id=object}
      end
     end
    elseif type(value)=="table" and not SKIP[key] then
     pending[#pending+1]=value
    end
   end
  end
 end
 local reason="配置引用已收集"
 if #out>=MAX_ENTRIES then reason="配置引用过多，已截断"
 elseif visiting>=MAX_NODES then reason="配置结构过大，已截断" end
 C.reason=reason
 return out, reason
end
