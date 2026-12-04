local _, lab = ...
local M=lab.ObservationManager
local function usage()
 print("观察清单：obs list 职业；add aura 职业 ID HELPFUL|HARMFUL [层数]；add cdm 职业 分类0-3 冷却ID [技能ID]")
 print("观察清单：obs on|off|del 职业 aura|cdm 序号；priority 职业 分类 序号 1-100；budget 职业 光环 CDM 总数")
 print("注意：保存会更新当前角色配置观察；固定格位保持原样，受限或不支持时未知。")
end
function M.command(text,db)
 local args={}; for token in text:gmatch("%S+") do args[#args+1]=token end
 local cmd=args[1]; local ok,why
 if cmd=="list" then
  local profile,reason=M.read(db,args[2]); if not profile then print("观察清单：",reason); return end
  print("观察清单",args[2],"光环",#profile.aura,"CDM",#profile.cdm,"预算",profile.budgets.aura,profile.budgets.cdm,profile.budgets.total,"；保存的当前角色配置用于分页观察")
  for _,kind in ipairs({"aura","cdm"}) do
   for i,row in ipairs(profile[kind]) do
    local name=lab.ObservationNames.observation(kind,row) or "名称未知"
    if kind=="aura" then print("光环",i,name,row.spellID,row.unit,row.filter,row.mode,row.threshold or "—",row.enabled and "启用" or "禁用","优先级",row.priority)
    else print("CDM",i,name,"分类",row.category,"冷却ID",row.cooldownID,"技能ID",row.spellID or "未知",row.enabled and "启用" or "禁用","优先级",row.priority) end
   end
  end
  return
 elseif cmd=="add" and args[2]=="aura" then
  local threshold=args[6] and tonumber(args[6]) or nil
  if args[6] and not threshold then print("观察清单：层数阈值无效"); return end
  ok,why=M.add(db,args[3],"aura",{spellID=tonumber(args[4]),unit="player",filter=args[5],mode=threshold and "threshold" or "presence",threshold=threshold,enabled=true,priority=50})
 elseif cmd=="add" and args[2]=="cdm" then
  local spell=args[6] and tonumber(args[6]) or nil
  if args[6] and not spell then print("观察清单：技能ID无效"); return end
  ok,why=M.add(db,args[3],"cdm",{category=tonumber(args[4]),cooldownID=tonumber(args[5]),spellID=spell,enabled=true,priority=50})
 elseif cmd=="on" or cmd=="off" then ok,why=M.setEnabled(db,args[2],args[3],tonumber(args[4]),cmd=="on")
 elseif cmd=="del" then ok,why=M.remove(db,args[2],args[3],tonumber(args[4]))
 elseif cmd=="priority" then ok,why=M.priority(db,args[2],args[3],tonumber(args[4]),tonumber(args[5]))
 elseif cmd=="budget" then ok,why=M.budgets(db,args[2],tonumber(args[3]),tonumber(args[4]),tonumber(args[5]))
 else usage(); return end
 if ok then print("观察清单已保存；当前角色生效配置受角色覆盖优先规则影响。")
 else print("观察清单未保存：",why or "配置无效") end
end
