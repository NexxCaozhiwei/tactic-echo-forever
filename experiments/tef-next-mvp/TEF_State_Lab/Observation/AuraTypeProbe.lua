local _, lab = ...
-- 光环类型探测：用客户端公开的 C_UnitAuras.GetPlayerAuraBySpellID().isHelpful
-- 判定某个法术 ID 当前在玩家身上是 HELPFUL 还是 HARMFUL，仅用于配置录入辅助。
-- 探测结果属于 PUBLIC 公开值，不写入运行时观察、不改变 NATIVE_VISUAL/OBSERVATION_ONLY 标签，
-- 不参与资格判定；只有公开可确认的身份与类型才返回，其余一律 UNKNOWN（不伪装真值）。
local P={}; lab.AuraTypeProbe=P

local function public(v,kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or secret~=false or type(v)~=kind then return nil end
 return v
end

-- detect(spellID) -> filter|nil, reason|nil
-- filter 仅可能是 "HELPFUL" 或 "HARMFUL"；任何受限、缺失、身份不符都返回 nil + 原因。
function P.detect(spellID)
 spellID=public(spellID,"number")
 if not spellID or spellID~=spellID or spellID<1 or spellID>16777215 or spellID%1~=0 then
  return nil,"光环 ID 无效"
 end
 if type(C_UnitAuras)~="table" or type(C_UnitAuras.GetPlayerAuraBySpellID)~="function" then
  return nil,"光环公开查询接口不可用"
 end
 local ok,aura=pcall(C_UnitAuras.GetPlayerAuraBySpellID,spellID)
 if not ok or aura==nil then
  return nil,"玩家身上没有该光环的公开观察，无法判定类型"
 end
 aura=public(aura,"table")
 if not aura then return nil,"光环查询结果为受限值" end
 local got,id=pcall(function() return aura.spellId end)
 id=got and public(id,"number")
 if id~=spellID then return nil,"光环身份不匹配，不能判定类型" end
 local checked,rawHelpful=pcall(function() return aura.isHelpful end)
 local helpful=checked and public(rawHelpful,"boolean")
 if helpful==nil then
  return nil,"光环类型 isHelpful 非公开值，保持未知"
 end
 return helpful and "HELPFUL" or "HARMFUL",nil
end
