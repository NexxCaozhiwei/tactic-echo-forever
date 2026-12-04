local _, lab = ...
local P={}; lab.ProfileManager=P
local function inspect(v)
 if type(issecretvalue)~="function" then return nil,false end
 local ok,secret=pcall(issecretvalue,v)
 if not ok or type(secret)~="boolean" or secret then return nil,false end
 if v==nil then return nil,true end
 if type(v)~="table" then return nil,false end
 return v,true
end
function P.read(db,class)
 class=lab.ObservationValidator.class(class); if not class then return nil,"职业无效" end
 local ok,result,reason=pcall(function()
  local root,valid=inspect(db); if not valid or not root then return nil,"实验配置不可用" end
  local profiles,good=inspect(root.observationProfiles); if not good then return nil,"职业目录不可读取" end
  if not profiles then return lab.ObservationValidator.profile(lab.Config.defaultProfile(class)) end
  local raw,known=inspect(profiles[class]); if not known then return nil,"职业配置不可读取" end
  if not raw then return lab.ObservationValidator.profile(lab.Config.defaultProfile(class)) end
  return lab.ObservationValidator.profile(raw)
 end)
 if not ok then return nil,"职业配置读取失败" end
 return result,reason
end
function P.write(db,class,profile)
 class=lab.ObservationValidator.class(class); if not class then return false,"职业无效" end
 local clean,why=lab.ObservationValidator.profile(profile); if not clean then return false,why end
 local ok,result,reason=pcall(function()
  local root,valid=inspect(db); if not valid or not root then return false,"实验配置不可用" end
  local profiles,known=inspect(root.observationProfiles); if not known then return false,"职业目录不可写入" end
  if not profiles then profiles={}; root.observationProfiles=profiles end
  profiles[class]=clean
  if lab.ActiveObservationPlan then lab.ActiveObservationPlan.invalidate() end
  return true
 end)
 if not ok then return false,"职业配置写入失败" end
 return result,reason
end
