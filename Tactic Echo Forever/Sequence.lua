local _, TEF = ...
local S = TEF.Safety
local Engine = {}
Engine.__index = Engine
TEF.Engine = Engine

local observed = {
    UNIT_SPELLCAST_SENT = true, UNIT_SPELLCAST_START = true,
    UNIT_SPELLCAST_SUCCEEDED = true, UNIT_SPELLCAST_STOP = true,
    UNIT_SPELLCAST_CHANNEL_START = true, UNIT_SPELLCAST_CHANNEL_STOP = true,
    UNIT_SPELLCAST_FAILED = true, UNIT_SPELLCAST_FAILED_QUIET = true,
    UNIT_SPELLCAST_INTERRUPTED = true,
}
TEF.Events = observed

function Engine:Log(kind, reason, spellID, current, nextStep, event, attempt, attemptRequest)
    local d = self.db.diagnostics
    if #d >= 128 then table.remove(d, 1); self.db.evicted = self.db.evicted + 1 end
    d[#d + 1] = { session = self.session, generation = self.generation,
        time=TEF.APL.State.Time(),attempt=S.Public(attempt,"number"),attemptRequest=S.Public(attemptRequest,"number"),
        cycle=TEF.Runtime and TEF.Runtime.e==self and TEF.Runtime.cycle or nil,
        request=TEF.Runtime and TEF.Runtime.e==self and TEF.Runtime.requestSerial or nil,
        current = current or self.index, next = nextStep or self.index,
        castCount=self.stepCasts or 0, requiredCasts=self.steps and self.steps[self.index] and self.steps[self.index].repeatCount or nil,
        kind = kind, reason = reason, spellID = spellID,
        scene = self.scene, version=TEF.Version,
        event = observed[event] and event or nil }
    if kind == "probe" then return end
    self.lastReason = reason
    if self.groupRun and not self.maintenanceActive then
        local row=d[#d]; row.groupName=self.groupRun.group.name; row.groupRound=self.groupRun.round; row.groupIndex=self.index
    end
    if TEF.Dispatch and TEF.Dispatch.TraceQueue and self==TEF.engine then
        TEF.Dispatch:TraceQueue(reason,event,spellID)
    end
end

local function configuration(config,limit)
    if type(config) ~= "table" or #config == 0 or #config > (limit or 16) then return nil end
    local steps = {}
    for i, row in ipairs(config) do
        if type(row) ~= "table" then return nil end
        local id = S.ID(row.spellID)
        local name = S.Public(row.name, "string")
        local repeats, reason=S.Field(row,"repeatCount","number")
        if reason=="NO_DATA" then repeats=1 end
        if not repeats or repeats<1 or repeats>99 or repeats%1~=0 then return nil end
        if id==6603 then repeats=1 end
        local policy,policyReason=S.Field(row,"usagePolicy","string")
        if policyReason=="NO_DATA" then policy="always" end
        if policy~="always" and policy~="target" and policy~="combat" then return nil end
        local pending = row.unverified == true and row.spellID == 0 and type(row.matchIDs)=="table" and #row.matchIDs==0
        if pending and name and #name>0 and #name<=128 then
            steps[i]={name=name,spellID=0,matches={},unverified=true,repeatCount=repeats,usagePolicy=policy,skipUnavailable=S.Field(row,"skipUnavailable","boolean")==true}
        else
        if not id or id==7268 or not name or #name == 0 or #name > 128 or type(row.matchIDs) ~= "table"
            or #row.matchIDs == 0 or #row.matchIDs > 16 then return nil end
        local matches = {}
        for _, raw in ipairs(row.matchIDs) do
            local match = S.ID(raw)
            -- Channel tick is deliberately forbidden even in manual configuration.
            if not match or match == 7268 then return nil end
            matches[match] = true
        end
        steps[i] = {name = name, spellID = id, matches = matches,repeatCount=repeats,usagePolicy=policy,skipUnavailable=S.Field(row,"skipUnavailable","boolean")==true}
        end
    end
    for i,row in ipairs(config) do
        local policies,error=TEF.APL.Custom.CleanStrategies(S.Field(row,"strategies","table"))
        local _,classification=S.Field(row,"strategies","table")
        if error or (classification~="NO_DATA" and classification~="PUBLIC") then return nil end
        local enabled,enabledType=S.Field(row,"enabled","boolean")
        if enabledType~="PUBLIC" and enabledType~="NO_DATA" then return nil end
        local group,kind=S.Field(row,"group","table")
        if kind~="NO_DATA" then
            if kind~="PUBLIC" then return nil end
            local clean=TEF.SkillGroups:Clean(group); if not clean then return nil end
            steps[i].group=clean
        end
        if not TEF.APL.Custom:CopyBehavior(row,steps[i]) then return nil end
        TEF.APL.Custom.PolicyIdentities[steps[i]]=TEF.APL.Custom.PolicyIdentities[row] or row
        steps[i].strategies=policies; steps[i].enabled=enabled~=false
        local mode,modeType=S.Field(row,"targetMode","string")
        if modeType~="NO_DATA" and (modeType~="PUBLIC" or not ({auto=true,self=true,friendly=true,enemy=true,ground=true})[mode]) then return nil end
        steps[i].targetMode=mode
    end
    return steps
end
Engine.Validate = configuration

function Engine.New(config, db)
    -- Only TEF's own data is accepted. No active state or event GUID is restored.
    db = type(db) == "table" and db or {}
    local oldSession = S.ID(db.session) or 0
    local looping = S.Public(db.loop, "boolean")
    local loopMode = S.Field(db,"loopMode","string")
    local validModes={none=true,normal=true,target=true,combat=true}
    if not validModes[loopMode] then loopMode=looping==true and "normal" or "none" end
    local position
    if type(db.position) == "table" then
        local x = S.Public(db.position.x, "number")
        local y = S.Public(db.position.y, "number")
        if x and y and math.abs(x) <= 10000 and math.abs(y) <= 10000 then position = {x=x,y=y} end
    end
    -- Rebuild a scalar whitelist for old history; don't carry arbitrary DB fields.
    local clean = {schema=1, version=TEF.Version, session=oldSession + 1,
        loop=loopMode~="none", loopMode=loopMode, position=position, diagnostics={}, evicted=0}
    local kinds = {transport=true, match=true, completed=true, deviation=true, ignored=true, unknown=true,
        lifecycle=true, duplicate=true, associated=true, observed=true, display=true, error=true, probe=true}
    if type(db.diagnostics) == "table" then
        for i = math.max(1, #db.diagnostics - 127), #db.diagnostics do
            local r = db.diagnostics[i]
            if type(r) == "table" then
                local kind = S.Public(r.kind, "string")
                local reason = S.Public(r.reason, "string")
                local session, generation = S.ID(r.session), S.ID(r.generation)
                local current, following = S.ID(r.current), S.ID(r.next)
                local event = S.Public(r.event, "string")
                if kind and kinds[kind] and reason and #reason <= 80 and reason:match("^[A-Za-z_][A-Za-z0-9_:]*$")
                    and session and generation and current and following then
                    clean.diagnostics[#clean.diagnostics+1] = {kind=kind,reason=reason,
                        session=session,generation=generation,current=current,next=following,spellID=S.ID(r.spellID),
                        event=observed[event] and event or nil,
                        scene=({single=true,multi=true,third=true})[S.Field(r,"scene","string")] and S.Field(r,"scene","string") or "single",
                        version=S.Field(r,"version","string"),
                        cycle=S.Field(r,"cycle","number"),request=S.Field(r,"request","number"),
                        time=S.Field(r,"time","number"),attempt=S.ID(S.Field(r,"attempt","number")),attemptRequest=S.Field(r,"attemptRequest","number"),
                        castCount=S.Field(r,"castCount","number"),requiredCasts=S.Field(r,"requiredCasts","number"),
                        groupName=TEF.SkillGroups:LogName(r),groupRound=TEF.SkillGroups:LogNumber(r,"groupRound",99),groupIndex=TEF.SkillGroups:LogNumber(r,"groupIndex",TEF.SkillGroups.MaxSteps),
                        research=TEF.Research and TEF.Research.CleanSummary(S.Field(r,"research","table")) or nil,
                        apl=TEF.APL and TEF.APL.Trace.Clean(S.Field(r,"apl","table")) or nil,
                        policy=TEF.APL and TEF.APL.Trace.Clean(S.Field(r,"policy","table")) or nil}
                end
            end
        end
    end
    local evicted = S.Public(db.evicted, "number")
    if evicted and evicted >= 0 and evicted % 1 == 0 then clean.evicted = evicted end
    clean.resourceDiagnostics={}; clean.resourceEvicted=0
    local resources=S.Field(db,"resourceDiagnostics","table")
    local size=resources and #resources or 0
    for i=math.max(1,size-255),size do
        local row=TEF.APL.State.CleanResourceProbe(S.Field(resources,i,"table"))
        if row then clean.resourceDiagnostics[#clean.resourceDiagnostics+1]=row end
    end
    local lost=S.Field(db,"resourceEvicted","number"); if lost and lost>=0 and lost%1==0 then clean.resourceEvicted=lost end
    clean.queueDiagnostics={}; clean.queueEvicted=0
    clean.deliveryDiagnostics={}; clean.deliveryEvicted=S.Field(db,"deliveryEvicted","number") or 0
    local deliveries=S.Field(db,"deliveryDiagnostics","table")
    for i=math.max(1,(deliveries and #deliveries or 0)-127),(deliveries and #deliveries or 0) do
        local raw=S.Field(deliveries,i,"table"); local row={}
        for _,key in ipairs({"session","generation","request","spellID","token","requestedAt","firstPublishedAt","lastPublishedAt","firstSequence","lastSequence","firstFreshness","lastFreshness","initiatedAt"}) do row[key]=S.Field(raw,key,"number") end
        row.guid=S.Identity(S.Field(raw,"guid","string"))
        local arcane=S.Field(raw,"arcaneBlast","table")
        if arcane then
            local info={conditions={}}
            for _,key in ipairs({"stacks","windowStartedAt","windowExpiresAt","index","groupIndex","groupRound"}) do
                info[key]=S.Field(arcane,key,"number")
            end
            local source,plan=S.Field(arcane,"source","string"),S.Field(arcane,"plan","string")
            if source=="manual" or source=="apl" then info.source=source end
            if plan=="single" or plan=="multi" or plan=="third" then info.plan=plan end
            info.queued=S.Field(arcane,"queued","boolean")
            local conditions=S.Field(arcane,"conditions","table")
            for j=1,64 do
                local condition=S.Field(conditions,j,"table"); if not condition then break end
                local mode=S.Field(condition,"mode","string")
                if mode=="use" or mode=="skip" then
                    local entry={mode=mode}
                    for _,key in ipairs({"strategyIndex","conditionIndex","min","max"}) do entry[key]=S.Field(condition,key,"number") end
                    info.conditions[#info.conditions+1]=entry
                end
            end
            row.arcaneBlast=info
        end
        if row.session and row.request and row.spellID and row.token and row.firstSequence and row.lastSequence
            and row.firstFreshness and row.lastFreshness and row.firstPublishedAt then clean.deliveryDiagnostics[#clean.deliveryDiagnostics+1]=row end
    end
    clean.rangeDiagnostics={}; clean.rangeEvicted=0
    local ranges=S.Field(db,"rangeDiagnostics","table")
    local rangeCount=ranges and #ranges or 0
    for i=math.max(1,rangeCount-31),rangeCount do
        local raw=S.Field(ranges,i,"table")
        local reason=S.Field(raw,"reason","string"); local session=S.Field(raw,"session","number")
        if reason and #reason<=80 and session then
            local guid=S.Field(raw,"targetGUID","string")
            clean.rangeDiagnostics[#clean.rangeDiagnostics+1]={reason=reason,session=session,
                targetGUID=guid and #guid<=128 and guid or nil,low=S.Field(raw,"low","number"),
                high=S.Field(raw,"high","number"),time=S.Field(raw,"time","number"),version=S.Field(raw,"version","string")}
        end
    end
    clean.rangeEvicted=S.Field(db,"rangeEvicted","number") or 0
    local history=S.Field(db,"queueDiagnostics","table")
    local count=history and #history or 0
    for i=math.max(1,count-511),count do
        local raw=S.Field(history,i,"table")
        local row={}
        for _,key in ipairs({"reason","event","guid","originGUID","queuedGUID","currentGUID","loopMode","version","source","windowReason","windowKind","stopBinding","stopCommand","stopBindingReason"}) do
            local value=S.Field(raw,key,"string")
            if value and #value<=128 then row[key]=value end
        end
        for _,key in ipairs({"aplPhase","aplCause","aplInvalidation","gatePhase"}) do
            local value=S.Field(raw,key,"string")
            if value and #value<=128 then row[key]=value end
        end
        for _,key in ipairs({"aplCandidateID","aplCandidateIndex","aplSnapshotGeneration","aplSnapshotSerial","aplSnapshotRevision","aplRevision","aplSampledAt","aplCheckedAt",
            "stopSequence","originRemaining","originSpellID","candidateConfirmedAt","originEndedAt","publishedSequence","followupPublishedAt","stopSlot","stopMacroID"}) do
            row[key]=S.Field(raw,key,"number")
        end
        for _,key in ipairs({"session","generation","cycle","request","time","spellID","index","count","receiptSerial","queueRequest","queueIndex","nextIndex","queueSpellID","queueSerial","lead","retryDelay","clientWindow","remaining","effectiveLead","worldLatency","homeLatency","latencyAllowance","windowSampledAt","windowAge"}) do
            row[key]=S.Field(raw,key,"number")
        end
        row.gateOpenedAt=S.Field(raw,"gateOpenedAt","number")
        for _,key in ipairs({"gateCombat","gateIntent","gateHUD"}) do row[key]=S.Field(raw,key,"boolean") end
        if row.reason and row.session then clean.queueDiagnostics[#clean.queueDiagnostics+1]=row end
    end
    local queueEvicted=S.Field(db,"queueEvicted","number")
    if queueEvicted and queueEvicted>=0 then clean.queueEvicted=queueEvicted end
    local self = setmetatable({db=clean,session=clean.session,generation=1,index=1,stepCasts=0,
        running=false,completed=false,seen={},seenCount=0,associations={},associationCount=0,
        steps=configuration(config)}, Engine)
    if TEF.Profiles then TEF.Profiles:Initialize(self, db) end
    self:Log("lifecycle", "LOGIN_PAUSED")
    if not self.steps then self:Log("error", "CONFIG_INVALID") end
    return self
end

function Engine:Invalidate(reason)
    self.shootHandoff=nil; self.groupObservedCast=nil
    -- Public initiation identities already accepted by Handle must stay retired
    -- across reset/pause. A late START must not recreate an old association in
    -- the new generation. Share the existing bounded identity budget.
    for guid in pairs(self.associations) do
        if not self.seen[guid] then
            if self.seenCount>=4096 then self.identitySaturated=true; break end
            self.seen[guid]="retired"; self.seenCount=self.seenCount+1
        end
    end
    if TEF.Runtime then TEF.Runtime:Invalidated(self) end
    if TEF.Dispatch then TEF.Dispatch:StopContinuous("CONTINUOUS_LIFECYCLE_STOP") end
    if TEF.Presentation then TEF.Presentation.bindings={} end
    if TEF.Dispatch then TEF.Dispatch:Cancel("TEK_LIFECYCLE_INVALIDATED") end
    self.generation = self.generation + 1
    self.associations, self.associationCount = {}, 0
    if TEF.Research then TEF.Research:Invalidate() end
    -- Successful identities remain tombstones across pause/reset/restart.
    self:Log("lifecycle", reason)
end

function Engine:Start()
    self:ClearUsage()
    self:Invalidate("START")
    self.index, self.completed, self.stepCasts, self.skipStreak, self.attackActivationStreak = 1, false, 0, 0, 0
    self.policySkipStreak=0
    self.running = self.steps ~= nil and not self.identitySaturated
end
function Engine:Pause()
    self.running = false
    self:Invalidate("PAUSE")
end
function Engine:Resume()
    self:Invalidate("RESUME")
    self.running = self.steps ~= nil and not self.completed and not self.identitySaturated
    -- Resume retains a selected action, but Packet still requires fresh live
    -- dependencies. Pause/reset snapshots fail generation checks until sampled.
    if TEF.APL and TEF.APL:IsActive(self) and self.aplSnapshot then self.aplSnapshot.generation=self.generation end
end
function Engine:Reset()
    self:ClearUsage()
    self.running = false
    self:Invalidate("RESET")
    self.index, self.completed, self.stepCasts, self.skipStreak, self.attackActivationStreak = 1, false, 0, 0, 0
end
function Engine:RecommendationLocked()
    local step=self.steps and self.steps[self.index]
    for guid,a in pairs(self.associations) do
        if step and not self.seen[guid] and not a.failed and a.generation==self.generation
            and a.index==self.index and a.receiptSerial==(self.receiptSerial or 0)
            and step.matches[a.spellID] then return true end
    end
    local d=TEF.Dispatch
    return d and ((self==TEF.engine and d:WaitingPreemptReceipt()) or d:HasCurrentInitiation() or (not d:CastIdle() and not d:ChannelTailAllowed())) or false
end
function Engine:ReplaceRecommendation(rows)
    if self:RecommendationLocked() then return false end
    local wasRunning=self.running
    -- Reuse identity retirement and transport revocation, under Runtime's
    -- internal ownership; this is not a user/configuration reset.
    self:Invalidate("APL_RECOMMENDATION_REPLACED")
    self.steps=configuration(rows,self.groupRun and TEF.SkillGroups.MaxSteps or nil)
    self.index,self.completed,self.stepCasts=1,false,0
    self.running=wasRunning and self.steps~=nil and not self.identitySaturated
    return true
end
function Engine:SetLoop(value)
    self.db.loop = value == true
    if not self.db.loop then self.db.loopMode="none"
    elseif self.db.loopMode=="none" then self.db.loopMode="normal" end
    self:Log("lifecycle", self.db.loop and "LOOP_ON" or "LOOP_OFF")
end
function Engine:SetLoopMode(mode)
    if mode~="none" and mode~="normal" and mode~="target" and mode~="combat" then return false end
    self.db.loopMode=mode; self.db.loop=mode~="none"
    self:Log("lifecycle","LOOP_MODE_" .. mode:upper()); return true
end

function Engine:LoopsParent()
    local runtime=TEF.Runtime
    return not self.groupRun and (self.db.loop or (runtime and runtime.e==self and runtime.intent and runtime.gateRound~=nil and not (runtime.gateBase and runtime.gateBase.hud)))
end

-- Explicit optional step omission is distinct from a successful cast.
function Engine:SkipUnavailable(policyReason)
    local step=self.steps and self.steps[self.index]
    local policy=policyReason=="STRATEGY_STEP_SKIPPED"
    if not step or (not policy and (not step.skipUnavailable or step.spellID==5019 or step.spellID==6603 or step.spellID==75)) or step.unverified
        or TEF.Recommendation:Source(self)~="manual" or self:RecommendationLocked() then return false end
    if (policy and (self.policySkipStreak or 0) or (self.skipStreak or 0))>=#self.steps then return false end
    local previous=self.index
    self:Invalidate(policy and "STRATEGY_STEP_SKIPPED" or "UNAVAILABLE_STEP_SKIPPED")
    if policy then self.policySkipStreak=(self.policySkipStreak or 0)+1 else self.skipStreak=(self.skipStreak or 0)+1 end
    self.stepCasts=0
    if self.index<#self.steps then self.index=self.index+1
    elseif self:LoopsParent() then self.index=1
    else self.completed=true; self.running=false end
    self:Log("observed",policy and "STRATEGY_STEP_SKIPPED" or "UNAVAILABLE_STEP_SKIPPED",step.spellID,previous,self.index)
    return true
end
function Engine:ConfirmAttackEnabled(generation,index,serial)
    local step=self.steps and self.steps[self.index]
    if not self.running or self.completed or not step or step.spellID~=6603
        or generation~=self.generation or index~=self.index or serial~=(self.receiptSerial or 0)
        or (self.attackActivationStreak or 0)>=#self.steps then return false end
    local allowed,_,usageContext=self:UsageEligibility()
    if not allowed or generation~=self.generation or index~=self.index or serial~=(self.receiptSerial or 0) then return false end
    -- 开启状态确认是用户选择的步骤语义，不伪造施法起始或成功回执。
    self:Invalidate("ATTACK_ENABLE_CONFIRMED")
    if self.generation~=generation+1 or self.index~=index or serial~=(self.receiptSerial or 0) or not self.running or self.identitySaturated then return false end
    self:MarkUsage(usageContext)
    self.receiptSerial=(self.receiptSerial or 0)+1
    self.attackActivationStreak=(self.attackActivationStreak or 0)+1
    self.stepCasts=1; self.skipStreak=0; self.policySkipStreak=0
    local current,following=self.index,self.index+1
    if following>#self.steps then
        if self:LoopsParent() then following=1 else following=current; self.completed=true; self.running=false end
    end
    self:Log("observed","ATTACK_ENABLE_CONFIRMED",6603,current,following)
    self.index=following; self.shootHandoff=nil
    if not self.completed then self.stepCasts=0 end
    return true
end
function Engine:PromoteQueuedRound(q,guid)
    local e=self
    if q.nextRound and guid==q.originGUID and e.generation==q.generation and e.completed
        and e.groupRun==q.groupRun and q.nextRound==e.groupRun.round+1
        and q.nextRound<=e.groupRun.group.rounds and (e.receiptSerial or 0)==q.receiptSerial+1 then
        e.groupRun.round=q.nextRound; e.completed=false; e.running=true; e.index=1; e.stepCasts=0
        e.usageProgress=nil; e.policyProgress=nil
        e.skipStreak=0; e.policySkipStreak=0; e.attackActivationStreak=0
        e:Log("observed","GROUP_QUEUE_NEXT_ROUND"); return true
    end
    return false
end
function Engine:Handle(generation, event, unitRaw, guidRaw, spellRaw)
    if not observed[event] then return end
    local logAttempt,logRequest
    local function log(kind, reason, spellID, current, nextStep)
        self:Log(kind, reason, spellID, current, nextStep, event,logAttempt,logRequest)
    end
    if generation ~= self.generation then log("ignored", "STALE_GENERATION"); return end
    -- Independently classify each field. Never persist any raw argument.
    local unit, ur = S.Public(unitRaw, "string")
    local spellID, sr = S.ID(spellRaw)
    local guid, gr = S.Identity(guidRaw)
    if generation ~= self.generation then log("ignored", "STALE_GENERATION"); return end
    if not unit then log("unknown", "UNIT_" .. ur); return end
    if unit ~= "player" then return end
    if not spellID then log("unknown", "SPELL_" .. sr); return end
    if not guid then log("unknown", "IDENTITY_" .. gr, spellID); return end
    local observedAssociation=self.associations[guid]
    if observedAssociation then logAttempt,logRequest=observedAssociation.attempt,observedAssociation.request end
    if TEF.Runtime and TEF.Runtime.ObserveTakeover then TEF.Runtime:ObserveTakeover(self,event,spellID) end
    if self.steps and self.steps[self.index] and self.steps[self.index].group then log("ignored","GROUP_NOT_ENTERED",spellID); return end
    if spellID==6603 or (self.steps and self.steps[self.index] and self.steps[self.index].spellID==6603) then
        log("observed","ATTACK_CAST_NOT_ACTIVATION",spellID); return
    end
    if not self.running then log("ignored", "PAUSED_IGNORED", spellID); return end
    if self.seen[guid] then
        if self.seen[guid]=="retired" then log("ignored","RETIRED_IDENTITY",spellID)
        elseif event == "UNIT_SPELLCAST_SUCCEEDED" then log("duplicate", "DUPLICATE_SUCCESS", spellID)
        else log("observed", "CONSUMED_IDENTITY_EVENT", spellID) end
        return
    end
    if event == "UNIT_SPELLCAST_SENT" or event == "UNIT_SPELLCAST_START" then
        local policyRow=TEF.APL.Custom:CurrentPolicyRow(self)
        if policyRow and policyRow.behavior and TEF.APL.Custom:PolicyAllowed(self,policyRow)~=true then log("ignored","POLICY_INITIATION_BLOCKED",spellID); return end
        if self.steps[self.index].matches[spellID] then self.shootHandoff=nil end
        local allowed,_,usageContext=self:UsageEligibility()
        if not allowed or generation~=self.generation then log("ignored","SEQUENCE_USAGE_RECEIPT_REJECTED",spellID); return end
        -- SENT observes initiation only; no target argument is consumed.
        if not self.associations[guid] then
            if self.associationCount >= 256 then
                self.running=false; self:Invalidate("ASSOCIATION_CAPACITY_PAUSED"); return
            end
            self.associationCount=self.associationCount+1
            self.attemptSerial=(self.attemptSerial or 0)+1
            self.associations[guid] = {generation=generation,spellID=spellID,index=self.index,receiptSerial=self.receiptSerial or 0,usageContext=usageContext,policyRow=TEF.APL.Custom:CurrentPolicyRow(self),policyStamp=TEF.APL.Custom:PolicyStamp(self,TEF.APL.Custom:CurrentPolicyRow(self))}
            local record=self.associations[guid]; record.attempt=self.attemptSerial; record.request=TEF.Runtime and TEF.Runtime.e==self and TEF.Runtime.requestSerial or nil
            if TEF.Dispatch and self==TEF.engine then TEF.Dispatch:ObserveDeliveryInitiation(spellID,guid) end
            logAttempt,logRequest=record.attempt,record.request
            log("associated", "PUBLIC_INITIATION", spellID)
        end
        return
    end
    if event ~= "UNIT_SPELLCAST_SUCCEEDED" then
        if event == "UNIT_SPELLCAST_INTERRUPTED" or event == "UNIT_SPELLCAST_FAILED"
            or event == "UNIT_SPELLCAST_FAILED_QUIET" then
            local a = self.associations[guid]
            if a then a.failed=true end
        end
        log("observed", event, spellID)
        return
    end
    if spellID == 7268 then log("ignored", "CHANNEL_CHILD_IGNORED", spellID); return end
    if not self.steps[self.index].matches[spellID] then
        log("deviation", "OUT_OF_SEQUENCE", spellID); return
    end
    local a = self.associations[guid]
    if not a or a.generation ~= generation or a.spellID ~= spellID or a.index ~= self.index
        or a.receiptSerial~=(self.receiptSerial or 0) then
        log("ignored", "NO_CURRENT_INITIATION", spellID); return
    end
    local policyStamp=TEF.APL.Custom:PolicyStamp(self,a.policyRow)
    if self.finishOldTargetReceipt and a.policyRow and a.policyRow.behavior and a.policyRow.behavior.trigger=="target" then policyStamp=a.policyStamp end
    if (a.policyRow and a.policyRow.behavior and a.policyStamp==nil) or a.policyStamp~=policyStamp then log("ignored","POLICY_RECEIPT_CONTEXT_CHANGED",spellID); return end
    if a.failed then log("ignored", "FAILED_INITIATION", spellID); return end
    local allowed,_,usageContext=self:UsageEligibility()
    if self.finishOldTargetReceipt then allowed,usageContext=true,a.usageContext end
    if not allowed or generation~=self.generation or not self:SameUsageContext(a.usageContext,usageContext)
        or (self.usageProgress and not self:SameUsageContext(self.usageProgress,usageContext)) then
        log("ignored","SEQUENCE_USAGE_RECEIPT_REJECTED",spellID); return
    end
    -- Never evict success tombstones: on saturation fail closed until reload.
    if self.seenCount >= 4096 then
        self.running=false; self:Invalidate("IDENTITY_CAPACITY_PAUSED"); return
    end
    self.skipStreak=0; self.policySkipStreak=0
    self.attackActivationStreak=0
    self.seen[guid], self.seenCount = true, self.seenCount+1
    self.receiptSerial=(self.receiptSerial or 0)+1
    if TEF.Dispatch then TEF.Dispatch:ObserveChannelSuccess(self,spellID,guid) end
    self:MarkStrategySuccess(spellID,guid)
    if self.groupRun and not self.maintenanceActive then self.groupRun.successful=true end
    self.associations[guid]=nil; self.associationCount=self.associationCount-1
    if TEF.APL and TEF.APL:IsActive(self) then
        TEF.APL.Custom:PolicySucceeded(self,a.policyRow,self.finishOldTargetReceipt and a.policyStamp or nil)
        if self.maintenanceActive then TEF.Maintenance:Succeeded(self,spellID) end
        self.stepCasts=0
        log("match","APL_MATCH",spellID,self.index,self.index)
        TEF.APL:Invalidate()
        if TEF.Dispatch then TEF.Dispatch:SequenceSucceeded(guid) end
        return
    end
    self.usageProgress=usageContext
    self.stepCasts=self.stepCasts+1
    if a.policyRow and a.policyRow.behavior and (a.policyRow.behavior.trigger=="target" or a.policyRow.behavior.trigger=="combat") then self.policyProgress={row=a.policyRow,stamp=a.policyStamp} end
    if self.stepCasts<self.steps[self.index].repeatCount then
        log("match","STEP_REPEAT_MATCH",spellID,self.index,self.index)
        if TEF.Dispatch then TEF.Dispatch:SequenceSucceeded(guid) end
        return
    end
    TEF.APL.Custom:PolicySucceeded(self,a.policyRow,self.finishOldTargetReceipt and a.policyStamp or nil)
    self.policyProgress=nil
    self:MarkUsage(usageContext)
    local current, following = self.index, self.index+1
    if following > #self.steps then
        local loop=self:LoopsParent()
        if loop then following=1
        else following=current; self.completed=true; self.running=false end
        log("completed", loop and "LOOP_COMPLETED" or "COMPLETED", spellID, current, following)
    else log("match", "CURRENT_MATCH", spellID, current, following) end
    self.index=following
    if spellID==5019 and not self.completed and following~=current
        and self.steps[following].spellID~=5019 then
        self.shootHandoff={generation=self.generation,index=following,receiptSerial=self.receiptSerial}
        log("observed","SHOOT_SUCCESS_HANDOFF",spellID,current,following)
    else self.shootHandoff=nil end
    if not self.completed then self.stepCasts=0 end
    if TEF.Dispatch then TEF.Dispatch:SequenceSucceeded(guid) end
    -- No polling, scheduled advance, cast-state write, or automatic input.
end
