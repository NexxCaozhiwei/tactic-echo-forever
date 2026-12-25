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
-- 接口导入导出均经过完整校验；显示层的文本分享属于后续阶段。
M.export=M.read
M.import=M.replace
