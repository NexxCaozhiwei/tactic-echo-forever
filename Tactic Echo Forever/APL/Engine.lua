local _,TEF=...
local A=TEF.APL
for _,template in pairs(A.Packs.MAGE.templates) do for _,rows in pairs(template.lists) do for _,rule in ipairs(rows) do
 if (rule.status=="KEEP" or rule.status=="ADAPT") and A.Abilities[rule.action] then
  A.Abilities[rule.action].ruleStatus="PARTIAL"
 end
end end end
function A:RuleNeedsReady(rule,key)
 if rule.requireReady==true then return true end
 for _,term in ipairs(rule.if_all or {}) do
  if term.op=="action" and term.key==key and term.field=="ready" then return true end
 end
 return self.Abilities[key] and self.Abilities[key].readinessPolicy=="public_cooldown_required" or false
end
function A:NeedsReady(config,key)
 local pack=self.Packs.MAGE
 for name,template in pairs(pack.templates) do
  if config.template=="auto" or name==config.template then
   for _,rows in pairs(template.lists) do for _,rule in ipairs(rows) do
    local action=rule.fallback and config.filler~="auto" and config.filler or rule.action
    if rule.status~="DROP" and rule.status~="BLOCKED" and action==key and self:RuleNeedsReady(rule,key) then return true end
   end end
  end
 end
 return false
end
function A:SelectTemplate(state,config)
 if config.template~="auto" then return {template=config.template,confidence="MANUAL_OVERRIDE",reasons={"用户策略覆盖"}} end
 return self.BuildSelector:Select(state.talents or {},state.actions or {})
end
function A:RuleSummary()
 local counts={total=0,active=0,blocked=0,dropped=0}
 for _,template in pairs(self.Packs.MAGE.templates) do for _,rows in pairs(template.lists) do for _,rule in ipairs(rows) do
  counts.total=counts.total+1
  local key=rule.status=="BLOCKED" and "blocked" or rule.status=="DROP" and "dropped" or "active"
  counts[key]=counts[key]+1
 end end end
 return counts.total .. " total / " .. counts.active .. " active / " .. counts.blocked .. " blocked / " .. counts.dropped .. " dropped",counts
end
function A:RuleAllowed(state,rule,config)
 if rule.status=="DROP" or rule.status=="BLOCKED" then return false,rule.reason end
 if rule.id:match(":aoe:") then
  if state.scene~="multi" then return false,"MANUAL_MULTI_REQUIRED" end
  if state.enemy_count==nil then return nil,"UNKNOWN:enemy_count" end
  if state.enemy_count<3 then return false,"VISIBLE_COUNT_TOO_LOW" end
 end
 local allowed,reason=self.Conditions:All(state,rule.if_all,config)
 if allowed~=true or rule.call then return allowed,reason end
 local key=rule.fallback and config.filler~="auto" and config.filler or rule.action
 -- Selection is a read-only preview, including automatic standby. Combat
 -- belongs to Allowed/Runtime transport gates, not mandatory eligibility.
 local terms=self.Conditions:ActionTerms(key,self:RuleNeedsReady(rule,key))
 local good,why=self.Conditions:All(state,terms,config)
 return good,why,key
end
function A:Evaluate(state,config,class)
 local pack=self.Packs[class]; local trace={}
 if state.maintenance or config.template=="custom" then return self.Custom:Evaluate(state,config,class) end
 if not pack then return nil,"APL_CLASS_UNSUPPORTED",trace end
 local selection=self:SelectTemplate(state,config)
 local template=pack.templates[selection.template]
 if not template then return nil,"APL_TEMPLATE_UNRESOLVED",trace end
 local visited,budget={},0
 local function walk(list,depth)
  if depth>4 or visited[list] then return nil end
  visited[list]=true
  for _,rule in ipairs(template.lists[list] or {}) do
   budget=budget+1; if budget>96 then break end
   local allowed,reason,key=self:RuleAllowed(state,rule,config)
   trace[#trace+1]={rule=rule.id,result=rule.status=="DROP" and "DISABLED" or rule.status=="BLOCKED" and "BLOCKED" or allowed==nil and "UNKNOWN" or allowed and "TRUE" or "FALSE",reason=reason}
   if allowed==true then
    if rule.call then
     local result=walk(rule.call,depth+1); if result then return result end
    else
     local action=state.actions[key]
     if action and action.spellID then return {spellID=action.spellID,action=key,rule=rule.id} end
    end
   end
  end
  visited[list]=nil
 end
 local candidate=walk("default",1)
 return candidate,candidate and "APL_CANDIDATE" or "APL_NO_PUBLIC_ELIGIBLE_RULE",trace
end
function A:Ledger(e)
 local config=e.db.apl; if config.template=="custom" then return self.Custom:Ledger(e) end
 local selection=self:SelectTemplate(e.aplSnapshot or {talents={},actions={}},config)
 local template=self.Packs.MAGE.templates[selection.template]
 if not template then return "自动推荐模板：未解析（" .. selection.confidence .. "）；请手选APL策略模板。依据：" .. table.concat(selection.reasons,"；")
  .. "\n完整源规则已导入；当前只执行已闭合子集。" .. self:RuleSummary() end
 local results={}; for _,r in ipairs(e.aplTrace and e.aplTrace.rules or {}) do results[r.rule]=r end
 local lines={"APL策略模板：" .. selection.template .. "；依据：" .. table.concat(selection.reasons,"；"),
  "完整源规则已导入；当前只执行已闭合子集。" .. self:RuleSummary(),
  "KEEP保留；ADAPT适配；DROP停用；BLOCKED未支持。",
  "待命也评估推荐；技能须通过公开已学、可用、资源、范围；自身冷却仅显式声明时检查。派发另要求战斗，不检测GCD。"}
 for _,list in ipairs({"default","aoe","combustion","2T10","precombat"}) do
  if template.lists[list] then
   lines[#lines+1]="【" .. list .. "】"
   for _,rule in ipairs(template.lists[list]) do
    local result=results[rule.id]; local key=rule.fallback and config.filler~="auto" and config.filler or rule.action
    local name=self.Abilities[key] and self.Abilities[key].name or key
    lines[#lines+1]=rule.id .. " · " .. name .. " · " .. rule.status .. " / " .. (result and result.result or "未评估")
    lines[#lines+1]="原条件：" .. (rule.criteria~="" and rule.criteria or "无") .. "；" .. (result and result.reason or rule.reason)
   end
  end
 end
 return table.concat(lines,"\n")
end
function A:IsActive(e) return TEF.Recommendation:Source(e)=="apl" end
function A:Invalidate(static,cause) self.State:Invalidate(static,cause) end
function A:Refresh(e)
 if e.maintenanceActive then return end
 if not self:IsActive(e) then return end
 -- A current public initiation owns its exact identity until success/failure.
 if e:RecommendationLocked() then
  local now=self.State.Time(); local last=e.aplPreviewSnapshot and e.aplPreviewSnapshot.sampledAt
  if now and (not last or now<last or now-last>=TEF.ConditionSampleInterval) then
   local state=self.State:Sample(e)
   if state then
    self.Custom:ObservePreemptPolicies(e,state)
    e.aplPreviewSnapshot=state; if TEF.HUD and TEF.HUD.engine==e then TEF.HUD:Refresh() end
   end
  end
  return
 end
 local now=self.State.Time(); local last=self.State.last
 if now and last and now>=last and now-last<TEF.ConditionSampleInterval and e.aplSnapshot
  and e.aplSnapshot.generation==e.generation and e.aplSnapshot.receiptSerial==(e.receiptSerial or 0) then return end
 local state=TEF.Dispatch:PreparedAPLState(e)
 local reason
 if not state then state,reason=self.State:Sample(e) end
 if not self:IsActive(e) then return end
 if not state then
  if TEF.Runtime.e==e then TEF.Runtime:ReplaceRecommendation(nil) else e:ReplaceRecommendation(nil) end
  self:Invalidate(); e.aplCandidate=nil; e.aplSnapshot=nil
  self.Trace:Record(e,{},reason,nil,nil); return
 end
 local candidate,why,trace=self:Evaluate(state,e.db.apl,e.classToken)
 local followup=TEF.Dispatch:PreemptFollowupCandidate(e,state)
 if followup then
  trace[#trace+1]={rule="preempt_followup",result="TRUE",reason="PREEMPT_FOLLOWUP_OVERRIDE",
   ordinarySpellID=candidate and candidate.spellID,ordinaryRule=candidate and candidate.rule,
   selectedSpellID=followup.spellID,selectedRule=followup.rule}
  candidate,why=followup,"PREEMPT_FOLLOWUP_CANDIDATE"
 end
 local rows=candidate and {{name=candidate.name or self.Abilities[candidate.action].name,
  spellID=candidate.spellID,matchIDs={candidate.spellID},repeatCount=1}} or nil
 local previous=e.steps and e.steps[e.index]
 if (previous and previous.spellID or nil)~=(candidate and candidate.spellID or nil) then
  local runtime=TEF.Runtime
  local replaced
  if runtime.e==e then replaced=runtime:ReplaceRecommendation(rows)
  else replaced=e:ReplaceRecommendation(rows) end
  if not replaced then return end
 end
 e.aplCandidate=candidate
 if state.revision~=(self.State.revision or 0) or state.receiptSerial~=(e.receiptSerial or 0) then
  e.aplCandidate=nil; e.aplSnapshot=nil; return
 end
 state.generation=e.generation; state.receiptSerial=e.receiptSerial or 0
 e.aplSnapshot=state; self.State.last=state.sampledAt
 e.aplPreviewSnapshot=state
 self.Trace:Record(e,trace,why,candidate,state)
 if TEF.HUD and TEF.HUD.engine==e then TEF.HUD:Refresh() end
end
function A:QueueTargetIdentity(e)
 local exists=self.State.Boolean("UnitExists","target")
 if exists==false then return "NONE:" .. (e.usageTargetSerial or 0) end
 if exists~=true then return end
 local ok,value=TEF.Safety.Call("UnitGUID","target")
 local guid=ok and TEF.Safety.Identity(value)
 return guid and (guid .. ":" .. (e.usageTargetSerial or 0))
end
function A:PrepareQueueCandidate(e,state)
 if e.maintenanceActive or e.groupRun or e.db.apl.template~="custom" then return end
 state=state or self.State:Sample(e); if not state then return end
 state.readOnly=true
 local candidate=self:Evaluate(state,e.db.apl,e.classToken)
 local row=candidate and self.Custom:Rows(e)[candidate.customIndex]
 if not row or row.group or (row.behavior and row.behavior.trigger~="continuous") then return end
 return candidate,state,row
end
-- 仅记录最终复核的拒绝细节，沿用现有阻断原因和派发门禁。
local function stale(e,id,queue,s,c,now,phase,why)
 local state=A.State
 local d=TEF.Dispatch
 if e==TEF.engine and d.pending then
  d:TraceQueue("APL_SNAPSHOT_REJECTED",nil,id,nil,queue,{
   aplPhase=phase,aplCause=why,aplInvalidation=state.invalidationCause,
   aplCandidateID=c and c.spellID,aplCandidateIndex=c and c.customIndex,
   aplSnapshotGeneration=s and s.generation,aplSnapshotSerial=s and s.receiptSerial,
   aplSnapshotRevision=s and s.revision,aplRevision=state.revision or 0,
   aplSampledAt=s and s.sampledAt,aplCheckedAt=now,
  })
 end
 return false,"APL_STALE_OR_UNKNOWN"
end

local function staleCause(e,s,c,id,now)
 if not s then return "SNAPSHOT_MISSING" end
 if not c then return "CANDIDATE_MISSING" end
 if c.spellID~=id then return "CANDIDATE_CHANGED" end
 if s.generation~=e.generation then return "GENERATION_CHANGED" end
 if s.receiptSerial~=(e.receiptSerial or 0) then return "RECEIPT_CHANGED" end
 if s.revision~=(A.State.revision or 0) then return "REVISION_CHANGED" end
 if not now or not s.sampledAt then return "CLOCK_UNKNOWN" end
 if now<s.sampledAt then return "CLOCK_REVERSED" end
 if now-s.sampledAt>1 then return "SNAPSHOT_TOO_OLD" end
end

function A:Allowed(e,id,queue)
 if not self:IsActive(e) then return true end
 local s,c=queue and queue.snapshot or e.aplSnapshot,queue and queue.candidate or e.aplCandidate; local now=self.State.Time()
 if queue then
  if not queue.targetIdentity or queue.targetIdentity~=self:QueueTargetIdentity(e) then return false,"APL_QUEUE_TARGET_CHANGED" end
 end
 local mismatch=staleCause(e,s,c,id,now)
 if mismatch then return stale(e,id,queue,s,c,now,"before_live_check",mismatch) end
 -- 推荐预览不授予输入资格；派发复查公开战斗或显式手动脱战授权。
 local combat=self.State.Boolean("InCombatLockdown")
 if not TEF.Runtime:CombatAllowed(e,combat) then return false,"APL_DISPATCH_COMBAT_REQUIRED" end
 -- Re-read the selected action immediately before transport. User-authorized:
 -- no GCD condition or 61304 query in APL selection/dispatch.
 if e.maintenanceActive or e.db.apl.template=="custom" then
  local row=self.Custom:Rows(e)[c.customIndex]
  if not row or row.spellID~=id then return false,"APL_RULE_UNKNOWN" end
  local action=self.Custom:Read(id,row.requireReady,row.targetMode)
  if row.activity~="any" then local ok,record=TEF.Safety.Call("C_Spell.GetSpellCooldown",id); if ok then action.active=TEF.Safety.Field(record,"isActive","boolean") end end
  local live={combat={in_combat=self.State.Boolean("InCombatLockdown")},actions={[c.action]=action},moving=self.State.Boolean("IsPlayerMoving")}
  if not TEF.Runtime:CombatAllowed(e,live.combat.in_combat) then return false,"APL_DISPATCH_COMBAT_REQUIRED" end
  live.readOnly=queue~=nil; TEF.Maintenance:Context(e,live)
  if e.maintenanceActive and not TEF.Maintenance:BuffSpell(id) then return false,"MAINTENANCE_BUFF_REQUIRED" end
  local isolated={}
  for i=1,c.customIndex do isolated[i]=i==c.customIndex and row or {enabled=false,cdmKind="none"} end
  self.PublicConditions:Sample(live,isolated)
  self.Custom:SampleStrategies(live,isolated,e)
  if row.enemyMin or row.enemyMax then local v=TEF.Research:CountVisible(); if v.state=="PUBLIC_VALUE" then live.enemy_count=v.value end end
  local allowed=self.Custom:Check(live,row,c.customIndex)
  if allowed~=true then return false,"APL_LIVE_DEPENDENCY_BLOCKED" end
  local changed=staleCause(e,s,c,id,now)
  if changed then return stale(e,id,queue,s,c,now,"after_live_check",changed) end
  return true
 end
 local action=self.State:ReadAction(c.action,{known=true,spellID=id,reason="CURRENT_CANDIDATE"},self:NeedsReady(e.db.apl,c.action))
 action.known=self.State.Boolean("C_SpellBook.IsSpellKnown",id)
 local live={combat={in_combat=self.State.Boolean("InCombatLockdown")},gcd={},
  actions={[c.action]=action},talents=s.talents,enemy_count=s.enemy_count,scene=s.scene,moving=self.State.Boolean("IsPlayerMoving")}
 if not TEF.Runtime:CombatAllowed(e,live.combat.in_combat) then return false,"APL_DISPATCH_COMBAT_REQUIRED" end
 local pack=self.Packs[e.classToken]
 local selection=self:SelectTemplate(s,e.db.apl)
 local template=pack and pack.templates[selection.template]
 if not template then return false,"APL_TEMPLATE_UNKNOWN" end
 for _,rows in pairs(template.lists) do for _,rule in ipairs(rows) do if rule.id==c.rule then
  local allowed,_,key=self:RuleAllowed(live,rule,e.db.apl)
  if allowed~=true or key~=c.action then return false,"APL_LIVE_DEPENDENCY_BLOCKED" end
  local changed=staleCause(e,s,c,id,now)
  if changed then return stale(e,id,queue,s,c,now,"after_live_check",changed) end
  return true
 end end end
 return false,"APL_RULE_UNKNOWN"
end
function A:Configure(e,key,value)
 local raw=self.Clean(e.db.apl)
 if key=="template" then
  if value~="custom" then return false,"APL_TEMPLATE_INVALID" end
  raw.template=value
 elseif key=="filler" then
  if value~="auto" and value~="fireball" and value~="frostbolt" and value~="scorch" and value~="arcane_missiles" and value~="arcane_blast" then return false,"APL_FILLER_INVALID" end
  raw.filler=value
 elseif key=="aoeThreshold" then raw.aoeThreshold=value
 elseif key=="exactID" then
  if raw.filler=="auto" then return false,"APL_FILLER_SELECTION_REQUIRED" end
  if value~=nil and not TEF.Safety.ID(value) then return false,"APL_EXACT_ID_INVALID" end
  raw.exactIDs[raw.filler]=value
 else raw[key]=value end
 e:Reset(); e.db.apl=self.Clean(raw); self:Invalidate(true)
 if self:IsActive(e) then e.steps=nil end
 return true
end
