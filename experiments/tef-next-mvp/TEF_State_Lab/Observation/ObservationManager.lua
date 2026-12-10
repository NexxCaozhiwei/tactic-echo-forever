local _, lab = ...
local M={}; lab.ObservationManager=M
local function category(kind)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,kind)
 if not ok or type(secret)~="boolean" or secret or type(kind)~="string" then return nil end
 return (kind=="aura" or kind=="cdm") and kind or nil
end
function M.read(db,class) return lab.ProfileManager.read(db,class) end
function M.replace(db,class,profile) return lab.ProfileManager.write(db,class,profile) end
function M.add(db,class,kind,row)
 kind=category(kind); if not kind then return false,"观察分类无效" end
 local profile,why=M.read(db,class); if not profile then return false,why end
 if #profile[kind]>=lab.Config.hardLimit[kind] then return false,"目录达到硬上限" end
 profile[kind][#profile[kind]+1]=row
 return M.replace(db,class,profile)
end
local function indexValue(index,count)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,index)
 if not ok or type(secret)~="boolean" or secret or type(index)~="number" then return nil end
 if index~=index or index<1 or index>count or index%1~=0 then return nil end
 return index
end
function M.setEnabled(db,class,kind,index,enabled)
 kind=category(kind); if not kind then return false,"观察分类无效" end
 local profile,why=M.read(db,class); if not profile then return false,why end
 index=indexValue(index,#profile[kind]); if not index then return false,"条目序号无效" end
 if type(issecretvalue)~="function" then return false,"受限值检测器不可用" end
 local ok,secret=pcall(issecretvalue,enabled)
 if not ok or type(secret)~="boolean" or secret or type(enabled)~="boolean" then return false,"启用状态无效" end
 profile[kind][index].enabled=enabled
 return M.replace(db,class,profile)
end
function M.remove(db,class,kind,index)
 kind=category(kind); if not kind then return false,"观察分类无效" end
 local profile,why=M.read(db,class); if not profile then return false,why end
 index=indexValue(index,#profile[kind]); if not index then return false,"条目序号无效" end
 table.remove(profile[kind],index)
 return M.replace(db,class,profile)
end
function M.budgets(db,class,aura,cdm,total)
 local profile,why=M.read(db,class); if not profile then return false,why end
 profile.budgets={aura=aura,cdm=cdm,total=total}
 return M.replace(db,class,profile)
end
function M.priority(db,class,kind,index,priority)
 kind=category(kind); if not kind then return false,"观察分类无效" end
 local profile,why=M.read(db,class); if not profile then return false,why end
 index=indexValue(index,#profile[kind]); if not index then return false,"条目序号无效" end
 profile[kind][index].priority=priority
 return M.replace(db,class,profile)
end
-- 显式回填光环类型：filter 来自公开探测结果；unresolved 条目一并落实为有据可依的
-- 玩家存在观察（unit=player 来自 GetPlayerAuraBySpellID 语义，mode=presence 为最保守选择，不猜层数）。
-- 已经确定的 presence/threshold 条目只改 filter，保留 unit/mode/threshold。全程经完整 profile 校验。
function M.patchFilter(db,class,kind,index,filter)
 kind=category(kind); if not kind or kind~="aura" then return false,"只能回填光环条目的类型" end
 local profile,why=M.read(db,class); if not profile then return false,why end
 index=indexValue(index,#profile.aura); if not index then return false,"条目序号无效" end
 if type(issecretvalue)~="function" then return false,"受限值检测器不可用" end
 local ok,secret=pcall(issecretvalue,filter)
 if not ok or secret~=false or (filter~="HELPFUL" and filter~="HARMFUL") then return false,"类型无效" end
 local copy=lab.ObservationValidator.profile(profile)
 if not copy then return false,"当前配置无效" end
 local row=copy.aura[index]
 if row.mode=="unresolved" then
  copy.aura[index]={spellID=row.spellID,unit="player",filter=filter,mode="presence",enabled=row.enabled,priority=row.priority}
 elseif row.unit=="player" and (row.mode=="presence" or row.mode=="threshold") then
  row.filter=filter
 else
  return false,"该条目不是可回填类型的玩家光环观察"
 end
 local clean,reason=lab.ObservationValidator.profile(copy)
 if not clean then return false,reason or "回填后配置无效" end
 return M.replace(db,class,clean)
end
-- 接口导入导出均经过完整校验；显示层的文本分享属于后续阶段。
M.export=M.read
M.import=M.replace
