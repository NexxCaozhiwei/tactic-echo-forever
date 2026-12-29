local _,lab=...
-- CDM 观察区：保留公开状态与仅供观察的原生颜色两条路径。
local M={}; lab.Format10CDM=M
local N={}; lab.Native=N
local host,cells,cell=nil,{},0
local latest,revision,elapsed=nil,0,1
local V=lab.Format10Codec.VISUAL
local unknown={V.unknown[1]/255,V.unknown[2]/255,V.unknown[3]/255}
local function position(t,i)
 local offset=1216+16*(i-1)+15
 t:ClearAllPoints(); t:SetPoint("TOPLEFT",host,"TOPLEFT",(offset%160)*cell,-math.floor(offset/160)*cell); t:SetSize(cell,cell)
end
function M.layout(parent,size,live)
 if not host then
  host=CreateFrame("Frame",nil,parent); host:SetAllPoints(parent); host:EnableMouse(false)
  for i=1,16 do cells[i]=host:CreateTexture(nil,"OVERLAY"); cells[i]:SetColorTexture(unknown[1],unknown[2],unknown[3],1) end
 end
 cell=size; for i,t in ipairs(cells) do position(t,i) end
 if live then host:Show() else host:Hide() end
 elapsed=1
end
function N.resetIndependent(slot)
 local t=cells[slot-15]; if t then t:SetColorTexture(unknown[1],unknown[2],unknown[3],1) end
end
function N.paintIndependentBoolean(slot,value)
 local t=cells[slot-15]
 if not t or type(C_CurveUtil)~="table" or type(C_CurveUtil.EvaluateColorFromBoolean)~="function" or type(CreateColor)~="function" then return false end
 local ok=pcall(function()
  -- 与桌面端 Format10Observer.cdm_visual_state 共用已验证的绿／红编码；光环使用另一组绿／黄编码。
  local color=C_CurveUtil.EvaluateColorFromBoolean(value,CreateColor(40/255,1,40/255,1),CreateColor(1,40/255,40/255,1))
  t:SetColorTexture(color:GetRGBA())
 end)
 if not ok then N.resetIndependent(slot) end
 return ok
end
local function put24(payload,offset,value)
 payload[offset+1]=math.floor(value/65536)%256; payload[offset+2]=math.floor(value/256)%256; payload[offset+3]=value%256
end
function M.write(payload,dt)
 elapsed=elapsed+dt
 if elapsed>=0.2 then
  elapsed=0
  local ok,groups,rev=pcall(lab.ActiveObservationPlan.independent,TEF10DB)
  if ok and groups then latest=groups.cdm; revision=rev else latest=nil; revision=0 end
 end
 for i=1,16 do
  local base=1216+16*(i-1)
  for j=1,15 do payload[base+j]=0 end
  local row=latest and latest[i]
  if row then
   payload[base+1]=row.kind; payload[base+2]=row.enabled and 1 or 0
   payload[base+3]=row.status; payload[base+4]=row.flags; payload[base+5]=row.reason
   put24(payload,base+5,row.spellID); put24(payload,base+8,row.cooldownID)
  end
 end
 payload[30]=latest and 1 or 0; payload[31]=revision%256
end
local function class()
 if type(UnitClass)~="function" or type(issecretvalue)~="function" then return nil end
 local ok,_,value=pcall(UnitClass,"player"); if not ok then return nil end
 local good,secret=pcall(issecretvalue,value)
 return good and secret==false and lab.ObservationValidator.class(value) or nil
end
function M.command(text)
 local args={}; for part in text:gmatch("%S+") do args[#args+1]=part end
 local cls=class(); if not cls then print("Tactic Echo Forever：职业未知，无法读取观察配置。") return end
 local profile,why=lab.CharacterProfile.read(TEF10DB,cls)
 if not profile then print("Tactic Echo Forever：观察配置不可读取："..tostring(why)); return end
 if args[1]=="list" then
  print("Tactic Echo Forever：当前角色 CDM 观察槽 "..#profile.cdm.."/16")
  for i,row in ipairs(profile.cdm) do print(i,"分类",row.category,"冷却ID",row.cooldownID,"技能ID",row.spellID or "未知",row.enabled and "启用" or "停用") end
  return
 elseif args[1]=="add" then
  if #profile.cdm>=16 then print("Tactic Echo Forever：CDM 槽已满。") return end
  local category,id,spell=tonumber(args[2]),tonumber(args[3]),args[4] and tonumber(args[4]) or nil
  if not category or not id or (args[4] and not spell) then print("格式：/tef10probe cdm add 分类0-3 冷却ID [技能ID]") return end
  profile.cdm[#profile.cdm+1]={category=category,cooldownID=id,spellID=spell,enabled=true,priority=50}
 elseif args[1]=="del" then
  local index=tonumber(args[2]); if not index or index%1~=0 or index<1 or index>#profile.cdm then print("Tactic Echo Forever：槽位无效。") return end
  table.remove(profile.cdm,index)
 else print("格式：/tef10probe cdm list | add 分类0-3 冷却ID [技能ID] | del 序号") return end
 local ok,reason=lab.CharacterProfile.write(cls,profile)
 if ok then elapsed=1; print("Tactic Echo Forever：当前角色 CDM 观察配置已保存。")
 else print("Tactic Echo Forever：配置未保存："..tostring(reason)) end
end
function M.auraCommand(text)
 local args={}; for part in text:gmatch("%S+") do args[#args+1]=part end
 local cls=class(); if not cls then print("Tactic Echo Forever：职业未知，无法读取光环配置。") return end
 local profile,why=lab.CharacterProfile.read(TEF10DB,cls)
 if not profile then print("Tactic Echo Forever：光环配置不可读取："..tostring(why)); return end
 if args[1]=="list" then
  print("Tactic Echo Forever：当前角色自身光环槽 "..#profile.aura.."/16")
  for i,row in ipairs(profile.aura) do print(i,"技能ID",row.spellID,row.filter or "未知",row.threshold or "存在",row.enabled and "启用" or "停用") end
  return
 elseif args[1]=="add" then
  if #profile.aura>=16 then print("Tactic Echo Forever：光环槽已满。") return end
  local spell=tonumber(args[2]); local filter=args[3]; local threshold=args[4] and tonumber(args[4]) or nil
  if not spell or (filter~="HELPFUL" and filter~="HARMFUL") or (args[4] and not threshold) then print("格式：/tef10probe aura add 技能ID HELPFUL|HARMFUL [层数]") return end
  profile.aura[#profile.aura+1]={spellID=spell,unit="player",filter=filter,mode=threshold and "threshold" or "presence",threshold=threshold,enabled=true,priority=50}
 elseif args[1]=="del" then
  local index=tonumber(args[2]); if not index or index%1~=0 or index<1 or index>#profile.aura then print("Tactic Echo Forever：光环槽位无效。") return end
  table.remove(profile.aura,index)
 else print("格式：/tef10probe aura list | add 技能ID HELPFUL|HARMFUL [层数] | del 序号") return end
 local ok,reason=lab.CharacterProfile.write(cls,profile)
 if ok then elapsed=1; print("Tactic Echo Forever：角色光环配置已保存，容器将在脱战时更新。")
 else print("Tactic Echo Forever：配置未保存："..tostring(reason)) end
end
