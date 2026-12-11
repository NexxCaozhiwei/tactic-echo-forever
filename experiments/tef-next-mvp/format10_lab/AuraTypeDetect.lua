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

-- unifyFilter(profile, spellID, filter) -> cleanProfile|nil, count|reason
-- 只把同一 spellID 的所有光环观察条目 filter 统一为探测值，不改 mode/threshold/unit/优先级。
-- 探测值来自公开 isHelpful（PUBLIC），仅用于配置录入；返回的是配置草稿，必须经用户暂存并保存才生效，
-- 不写入运行时观察、不改变 NATIVE_VISUAL／OBSERVATION_ONLY 标签、不参与资格判定。
function P.unifyFilter(profile,spellID,filter)
 if type(issecretvalue)~="function" then return nil,"受限值检测器不可用" end
 local okSid,secretSid=pcall(issecretvalue,spellID)
 if not okSid or secretSid~=false or type(spellID)~="number"
  or spellID~=spellID or spellID<1 or spellID%1~=0 then return nil,"光环 ID 无效" end
 if filter~="HELPFUL" and filter~="HARMFUL" then return nil,"光环类型无效" end
 if type(profile)~="table" or type(profile.aura)~="table" then return nil,"观察配置无效" end
 local copy={}
 for k,v in pairs(profile) do copy[k]=v end
 copy.aura={}
 local count=0
 for i,row in ipairs(profile.aura) do
  local r={}; for k,v in pairs(row) do r[k]=v end
  if r.spellID==spellID and r.filter~=filter then r.filter=filter; count=count+1 end
  copy.aura[i]=r
 end
 if not lab.ObservationValidator or type(lab.ObservationValidator.profile)~="function" then
  return nil,"配置校验器不可用"
 end
 local clean,invalid=lab.ObservationValidator.profile(copy)
 if not clean then return nil,invalid or "统一类型后配置无效" end
 return clean,count
end

-- unifyFilter(profile, spellID, filter) -> cleanProfile|nil, count|reason
-- 只把同一 spellID 的所有光环观察条目 filter 统一为探测值，不改 mode/threshold/unit/优先级。
-- 探测值来自公开 isHelpful（PUBLIC），仅用于配置录入；返回的是配置草稿，必须经用户暂存并保存才生效，
-- 不写入运行时观察、不改变 NATIVE_VISUAL／OBSERVATION_ONLY 标签、不参与资格判定。
function P.unifyFilter(profile,spellID,filter)
 local okSid,secretSid=pcall(issecretvalue,spellID)
 if type(issecretvalue)~="function" or not okSid or secretSid~=false
  or type(spellID)~="number" or spellID~=spellID or spellID<1 or spellID%1~=0 then
  return nil,"光环 ID 无效"
 end
 if filter~="HELPFUL" and filter~="HARMFUL" then return nil,"光环类型无效" end
 if type(profile)~="table" or type(profile.aura)~="table" then return nil,"观察配置无效" end
 local copy={}
 for k,v in pairs(profile) do copy[k]=v end
 copy.aura={}
 local count=0
 for i,row in ipairs(profile.aura) do
  local r={}; for k,v in pairs(row) do r[k]=v end
  if r.spellID==spellID and r.filter~=filter then r.filter=filter; count=count+1 end
  copy.aura[i]=r
 end
 if count==0 then return copy,0 end
 if not lab.ObservationValidator or type(lab.ObservationValidator.profile)~="function" then
  return nil,"配置校验器不可用"
 end
 local clean,invalid=lab.ObservationValidator.profile(copy)
 if not clean then return nil,invalid or "统一类型后配置无效" end
 return clean,count
end

-- hint(spellID) -> 供配置面板行文本使用的短探测提示；探测失败一律给未知标记，不伪装真值。
function P.hint(spellID)
 local filter,why=P.detect(spellID)
 if filter=="HELPFUL" then return "公开探测：增益" end
 if filter=="HARMFUL" then return "公开探测：减益" end
 return "公开探测：未知（"..(why or "不可确认").."）"
end
