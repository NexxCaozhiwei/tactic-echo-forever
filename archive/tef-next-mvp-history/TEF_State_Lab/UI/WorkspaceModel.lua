local _, lab = ...
local V=lab.ObservationValidator
local M=lab.ObservationManager
local W={}; W.__index=W; lab.WorkspaceModel=W
local function same(a,b)
 if type(a)~=type(b) then return false end
 if type(a)~="table" then return a==b end
 for k,v in pairs(a) do if not same(v,b[k]) then return false end end
 for k in pairs(b) do if a[k]==nil then return false end end
 return true
end
function W.new(db) return setmetatable({db=db,profiles={},scope="class"},W) end
function W:setScope(scope)
 if scope~="class" and scope~="character" then return false end
 self.scope=scope; return true
end
function W:read(class)
 if self.scope=="character" then return lab.CharacterProfile.read(self.db,class) end
 return M.read(self.db,class)
end
function W:profile(class)
 if not V.class(class) then return nil,"职业无效" end
 local key=self.scope..":"..class
 if not self.profiles[key] then
  local value,why=self:read(class); if not value then return nil,why end
  self.profiles[key]={base=V.profile(value),draft=value,dirty=false}
 end
 return self.profiles[key]
end
function W:setBudgets(class,aura,cdm,total)
 local p,why=self:profile(class); if not p then return false,why end
 local copy=V.profile(p.draft)
 copy.budgets={aura=aura,cdm=cdm,total=total}
 local clean,reason=V.profile(copy); if not clean then return false,reason end
 p.draft=clean; p.dirty=not same(p.base,p.draft); return true
end
function W:addCDM(class,row)
 local p,why=self:profile(class); if not p then return false,why end
 if not row or row.quality~="PUBLIC" or not row.spellID then return false,"目录身份未知，不能加入观察配置" end
 local copy=V.profile(p.draft)
 copy.cdm[#copy.cdm+1]={category=row.category,cooldownID=row.cooldownID,spellID=row.spellID,enabled=true,priority=50}
 local clean,reason=V.profile(copy); if not clean then return false,reason end
 p.draft=clean; p.dirty=not same(p.base,p.draft); return true
end
function W:addAura(class,spellID)
 local p,why=self:profile(class); if not p then return false,why end
 if type(issecretvalue)~="function" then return false,"受限值检测器不可用" end
 local ok,secret=pcall(issecretvalue,spellID)
 if not ok or secret~=false or type(spellID)~="number" or spellID~=spellID or spellID<1 or spellID>16777215 or spellID%1~=0 then return false,"光环 ID 无效" end
 local found
 for _,row in ipairs(lab.Config.frozenSlots()) do if row.id==spellID then found=row; break end end
 local copy=V.profile(p.draft)
 for _,row in ipairs(copy.aura) do if row.spellID==spellID then return false,"该光环 ID 已在清单中" end end
 if found then
  copy.aura[#copy.aura+1]={spellID=found.id,unit="player",filter=found.filter,
   mode=found.threshold and "threshold" or "presence",threshold=found.threshold,enabled=true,priority=50}
 else copy.aura[#copy.aura+1]={spellID=spellID,mode="unresolved",enabled=true,priority=50} end
 local clean,reason=V.profile(copy); if not clean then return false,reason end
 p.draft=clean; p.dirty=not same(p.base,p.draft); return true
end
local function checkedIndex(index,count)
 if type(issecretvalue)~="function" then return nil end
 local ok,secret=pcall(issecretvalue,index)
 if not ok or secret~=false or type(index)~="number" or index%1~=0 or index<1 or index>count then return nil end
 return index
end
function W:move(class,kind,index,delta)
 local p,why=self:profile(class); if not p then return false,why end
 if kind~="aura" and kind~="cdm" then return false,"分类无效" end
 local copy=V.profile(p.draft); local list=copy[kind]
 index=checkedIndex(index,#list)
 if not index or (delta~=-1 and delta~=1) or index+delta<1 or index+delta>#list then return false,"无法继续移动" end
 list[index],list[index+delta]=list[index+delta],list[index]
 local clean,reason=V.profile(copy); if not clean then return false,reason end
 p.draft=clean; p.dirty=not same(p.base,p.draft); return true,index+delta
end
function W:remove(class,kind,index)
 local p,why=self:profile(class); if not p then return false,why end
 if kind~="aura" and kind~="cdm" then return false,"分类无效" end
 local copy=V.profile(p.draft); index=checkedIndex(index,#copy[kind])
 if not index then return false,"请先选择条目" end
 local row=table.remove(copy[kind],index)
 local clean,reason=V.profile(copy); if not clean then return false,reason end
 p.draft=clean; p.dirty=not same(p.base,p.draft); return true,row
end
function W:restore(class,kind,index,row)
 local p,why=self:profile(class); if not p then return false,why end
 if kind~="aura" and kind~="cdm" then return false,"分类无效" end
 local copy=V.profile(p.draft); index=checkedIndex(index,#copy[kind]+1)
 if not index then return false,"恢复位置无效" end
 table.insert(copy[kind],index,row)
 local clean,reason=V.profile(copy); if not clean then return false,reason end
 p.draft=clean; p.dirty=not same(p.base,p.draft); return true
end
function W:cancel(class)
 local p,why=self:profile(class); if not p then return false,why end
 local saved,reason=self:read(class); if not saved then return false,reason end
 p.base=V.profile(saved); p.draft=saved; p.dirty=false; return true
end
function W:save(class)
 local p,why=self:profile(class); if not p then return false,why end
 local saved,reason=self:read(class); if not saved then return false,reason end
 if not same(saved,p.base) then return false,"职业配置已在其他入口改变，请先取消修改并重新编辑" end
 local ok,err
 if self.scope=="character" then ok,err=lab.CharacterProfile.write(class,p.draft)
 else ok,err=M.replace(self.db,class,p.draft) end
 if not ok then return false,err end
 p.base=V.profile(p.draft); p.dirty=false; return true
end
