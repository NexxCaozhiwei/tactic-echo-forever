local _,lab=...
local C={}; lab.CharacterProfile=C
local function public(v,kind)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or secret~=false then return nil,false end
 if v==nil then return nil,true end
 if type(v)~=kind then return nil,false end
 return v,true
end
local function own(class)
 if type(UnitClass)~="function" then return false end
 local ok,_,raw=pcall(UnitClass,"player")
 local token,known=public(raw,"string")
 return ok and known and token~=nil and token==class
end
function C.read(db,class)
 if not own(class) then return nil,"角色覆盖仅支持当前角色职业" end
 local ok,value,why=pcall(function()
  local root,valid=public(TEF_StateLabCharacterDB,"table")
  if not valid then return nil,"角色配置不可读取" end
  if not root then return lab.ObservationManager.read(db,class) end
  local version,vok=public(root.version,"number")
  local savedClass,cok=public(root.class,"string")
  if not vok or version~=1 or not cok or savedClass~=class then return nil,"角色配置版本或职业无效" end
  return lab.ObservationValidator.profile(root.profile)
 end)
 if not ok then return nil,"角色配置读取失败" end
 return value,why
end
function C.write(class,profile)
 if not own(class) then return false,"角色覆盖仅支持当前角色职业" end
 local clean,why=lab.ObservationValidator.profile(profile); if not clean then return false,why end
 local root,valid=public(TEF_StateLabCharacterDB,"table")
 if not valid then return false,"角色配置不可写入" end
 if root then
  local old,reason=C.read({},class); if not old then return false,reason end
 end
 local ok=pcall(function() TEF_StateLabCharacterDB={version=1,class=class,profile=clean} end)
 if ok and lab.ActiveObservationPlan then lab.ActiveObservationPlan.invalidate() end
 if not ok then return false,"角色配置写入失败" end
 return true
end
