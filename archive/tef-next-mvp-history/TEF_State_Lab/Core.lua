local _, lab = ...
local U = 255
local state = { mode = 0, tick = 0, session = math.random(1, 255), event = 0,
    samples = 0, draws = 0, errors = 0, dirty = true, world = false, observations = {}, spellEvents = {0,0,0}, eventBySpell={}, batchPage=0, batchRound=0, targetRevision=0, receiptSequence=0, receiptKind=0, receiptSpell=0, receiptQueue={} }
local frame = CreateFrame("Frame", nil, UIParent)
lab.SignalFrame = frame
frame:SetFrameStrata("TOOLTIP")
frame:SetMovable(false)
frame:SetClampedToScreen(true)
frame:EnableMouse(false)
local cells, previous = {}, {}
for i = 0, 1727 do
    local t = frame:CreateTexture(nil, "ARTWORK")
    t:SetPoint("TOPLEFT", frame, "TOPLEFT", (i % 32) * 3, -math.floor(i / 32) * 3)
    t:SetSize(3, 3)
    cells[i + 1] = t
end

-- 返回值先经官方受限值检测，再允许类型判断或比较。
local function safe(value, kind)
    if type(issecretvalue) ~= "function" then return nil, false, 6 end
    local ok, secret = pcall(issecretvalue, value)
    if not ok or type(secret) ~= "boolean" then return nil, false, 6 end
    if secret then return nil, false, 3 end
    local checked, result, valid = pcall(function()
        if value == nil then return nil, true, 5 end
        if type(value) ~= kind then return nil, false, 4 end
        if kind == "number" and (value ~= value or value == math.huge or value == -math.huge) then return nil, false, 4 end
        return value, true, 0
    end)
    if checked then return result, valid, result == nil and (valid and 5 or 4) or 0 end
    return nil, false, 4
end
local function read(name, kind, ...)
    local fn = _G[name]
    if type(fn) ~= "function" then return nil, false, 1 end
    local ok, a = pcall(fn, ...)
    if not ok then state.errors = state.errors + 1; return nil, false, 2 end
    return safe(a, kind)
end
-- 只返回现有采样的公开副本；不触发采集，也不回读原生视觉控件。
function lab.publicSnapshot()
    local now=read("GetTime","number")
    local visible=frame:IsShown()
    local result={world=state.world,visible=visible,mode=state.mode,pattern=state.pattern~=nil,
        layoutReady=state.layoutReady==true,encodingError=state.encodingError==true,
        samples=state.samples,draws=state.draws,errors=state.errors,
        collectMs=state.lastCollectMs,drawMs=state.lastDrawMs,session=state.session,observations={}}
    for name,obs in pairs(state.observations) do
        local quality=obs.quality
        if not state.world or not visible or state.pattern or state.encodingError or not now or not obs.updated or now<obs.updated or now-obs.updated>1.5 then
            quality="STALE"
        end
        local entry={quality=quality,source=obs.source,updated=obs.updated}
        if quality=="PUBLIC" or quality=="SIMULATED" or quality=="UNCONFIGURED" then entry.value=obs.value end
        result.observations[name]=entry
    end
    local c=lab.ActionCatalog
    result.catalog={available=c.available==true,dirty=c.dirty==true,complete=c.complete==true,
        revision=c.revision,rows=#c.rows,macros=c.macros,unknown=c.unknown}
    return result
end
local function bool(name, ...)
    local value, known = read(name, "boolean", ...)
    if not known then return U end
    if value == nil or value == false then return 0 end
    return 1
end
local function percent(a, b)
    if a and b and b > 0 and a >= 0 and a <= b then return math.floor(a / b * 100) end
    return U
end
local function spellIdentity(id)
    if id == 0 then return 2, 5 end
    if type(C_Spell) ~= "table" or type(C_Spell.GetSpellInfo) ~= "function" then return U, 1 end
    local ok, raw = pcall(C_Spell.GetSpellInfo, id)
    if not ok then return U, 2 end
    local record, valid, reason = safe(raw, "table")
    if not valid or not record then return U, reason end
    local fieldOK, value = pcall(function() return record.spellID end)
    if not fieldOK then return U, 2 end
    local found, known, why = safe(value, "number")
    if not known or found == nil then return U, why end
    if found <= 0 or found % 1 ~= 0 then return U, 7 end
    return found == id and 1 or 0, 0
end
local function spellRead(id)
    if id == 0 then return 2, 2, 5, 5, 2, 5, 2, 5 end
    local usable, usableReason = U, 1
    local shortage, shortageReason = U, 1
    if type(C_Spell) == "table" and type(C_Spell.IsSpellUsable) == "function" then
        local ok, raw, rawShortage = pcall(C_Spell.IsSpellUsable, id)
        if ok then
            local value, known, reason = safe(raw, "boolean"); usableReason = reason
            if known and value ~= nil then usable = value and 1 or 0 end
            local insufficient, valid, why = safe(rawShortage, "boolean"); shortageReason = why
            if valid and insufficient ~= nil then shortage = insufficient and 1 or 0 end
        else usableReason = 2; shortageReason = 2 end
    end
    local distance, distanceReason = U, 1
    if type(C_Spell) == "table" and type(C_Spell.IsSpellInRange) == "function" then
        local ok, raw = pcall(C_Spell.IsSpellInRange, id, "target")
        if ok then
            local value, known, reason = safe(raw, "boolean"); distanceReason = reason
            if known and value ~= nil then distance = value and 1 or 0 end
        else distanceReason = 2 end
    end
    local cooldown, cooldownReason = U, 1
    if type(C_Spell) == "table" and type(C_Spell.GetSpellCooldown) == "function" then
        local ok, raw = pcall(C_Spell.GetSpellCooldown, id)
        if not ok then cooldownReason = 2 else
            local record, known, why = safe(raw, "table"); cooldownReason = why
            if known and record then
                local fieldOK, a, b = pcall(function() return record.startTime, record.duration end)
                if not fieldOK then cooldownReason = 2 else
                    local start, startOK, startWhy = safe(a, "number")
                    local duration, durationOK, durationWhy = safe(b, "number")
                    if not startOK or start == nil then cooldownReason = startWhy
                    elseif not durationOK or duration == nil then cooldownReason = durationWhy
                    elseif start < 0 or duration < 0 then cooldownReason = 7
                    else cooldownReason = 0; cooldown = start == 0 and duration == 0 and 1 or 0 end
                end
            end
        end
    end
    return usable, cooldown, usableReason, cooldownReason, shortage, shortageReason, distance, distanceReason
end
local classes = { WARRIOR=1, PALADIN=2, HUNTER=3, ROGUE=4, PRIEST=5, DEATHKNIGHT=6,
    SHAMAN=7, MAGE=8, WARLOCK=9, MONK=10, DRUID=11, DEMONHUNTER=12, EVOKER=13 }
local function classID()
    if type(UnitClass) ~= "function" then return U end
    local ok, _, token = pcall(UnitClass, "player")
    if not ok then state.errors = state.errors + 1; return U end
    local value, known = safe(token, "string")
    if known and value then return classes[value] or U end
    return U
end
local function casting()
    local cast, ck = read("UnitCastingInfo", "string", "player")
    local channel, hk = read("UnitChannelInfo", "string", "player")
    if ck and cast then return 1 end
    if hk and channel then return 2 end
    if ck and hk and cast == nil and channel == nil then return 0 end
    return U
end
local function collect()
    state.samples = state.samples + 1
    if state.mode == 0 then
        return {8,60,1,1,0,1,1,1,1,100,72,1,1,1,2,2,2}
    end
    local level = read("UnitLevel", "number", "player")
    local speed = read("GetUnitSpeed", "number", "player")
    local health, _, hr = read("UnitHealth", "number", "player")
    local healthMax, _, hmr = read("UnitHealthMax", "number", "player")
    local power, _, pr = read("UnitPower", "number", "player")
    local powerMax, _, pmr = read("UnitPowerMax", "number", "player")
    state.resourceReasons = {hr, hmr, pr, pmr}
    if percent(health, healthMax) == U and hr == 0 and hmr == 0 then state.resourceReasons[2] = 7 end
    if percent(power, powerMax) == U and pr == 0 and pmr == 0 then state.resourceReasons[4] = 7 end
    local exists = bool("UnitExists", "target")
    local relation, alive = U, U
    if exists == 1 then
        relation = bool("UnitCanAttack", "player", "target")
        local dead = bool("UnitIsDeadOrGhost", "target")
        if dead ~= U then alive = 1 - dead end
    end
    local dead = bool("UnitIsDeadOrGhost", "player")
    local playerAlive = dead == U and U or 1 - dead
    local result = {classID(), level and level >= 1 and level <= 254 and math.floor(level) or U,
        playerAlive, bool("UnitAffectingCombat", "player"), speed and (speed > 0 and 1 or 0) or U,
        exists, relation, alive, casting(), percent(health, healthMax), percent(power, powerMax),
        state.event, 1, type(issecretvalue) == "function" and 1 or 0, 0, 0, 0}
    state.skillDetails = {}
    for i = 1, 3 do
        local id = state.activeSpells[i]
        local knownValue, knownOK, knownReason
        if id > 0 then knownValue, knownOK, knownReason = read("IsPlayerSpell", "boolean", id) end
        result[14+i] = id == 0 and 2 or (knownOK and knownValue ~= nil and (knownValue and 1 or 0) or U)
        local usable, cooldown, ur, cr, shortage, shortageReason, distance, distanceReason = spellRead(id)
        local identity, identityReason = spellIdentity(id)
        state.skillDetails[i] = {usable, cooldown, ur, cr, state.spellEvents[i], knownReason or 5, identity, identityReason, shortage, shortageReason, distance, distanceReason}
    end
    return result
end
local function draw()
    local start = read("debugprofilestop", "number")
    local cat=lab.ActionCatalog
    local batch=state.mode==1 and cat.available
    local rows=cat.rows
    local startIndex=0
    state.activeSpells={0,0,0}
    if batch and #rows>0 then
        local pages=math.ceil(#rows/3)
        state.batchPage=state.batchPage%pages
        startIndex=state.batchPage*3+1
        for i=1,3 do local row=rows[startIndex+i-1]; if row then state.activeSpells[i]=row.id end end
        state.batchPage=state.batchPage+1
        if state.batchPage>=pages then state.batchPage=0; state.batchRound=state.batchRound+1 end
    elseif not batch then
        for i=1,3 do state.activeSpells[i]=TEF_StateLabDB.spells[i] end
    end
    for i=1,3 do state.spellEvents[i]=state.eventBySpell[state.activeSpells[i]] or 0 end
    local b = {84,83,76,9,state.session,state.tick,state.mode}
    for i = 8, 126 do b[i] = 0 end
    -- 独立事件扩展：零基145～154；校验绑定会话和心跳，不改变基础帧。
    local seq=state.receiptSequence
    local eventBytes={212,math.floor(seq/65536)%256,math.floor(seq/256)%256,seq%256,state.receiptKind,
        math.floor(state.receiptSpell/65536)%256,math.floor(state.receiptSpell/256)%256,state.receiptSpell%256}
    local ea,eb=0,0
    for _,v in ipairs(eventBytes) do ea=(ea+v)%256; eb=(eb+ea)%255 end
    ea=(ea+state.session)%256; eb=(eb+ea)%255; ea=(ea+state.tick)%256; eb=(eb+ea)%255
    eventBytes[9],eventBytes[10]=ea,eb
    for i=1,10 do b[145+i]=eventBytes[i] end
    -- 末尾两行中的39格：最近8条事件，按序排列，校验绑定会话与心跳。
    local queue={213,math.floor(seq/65536)%256,math.floor(seq/256)%256,seq%256,#state.receiptQueue}
    for i=1,8 do
        local entry=state.receiptQueue[i] or {0,0}; local id=entry[2]
        queue[#queue+1]=entry[1]; queue[#queue+1]=math.floor(id/65536)%256; queue[#queue+1]=math.floor(id/256)%256; queue[#queue+1]=id%256
    end
    ea,eb=0,0
    for _,v in ipairs(queue) do ea=(ea+v)%256; eb=(eb+ea)%255 end
    ea=(ea+state.session)%256; eb=(eb+ea)%255; ea=(ea+state.tick)%256; eb=(eb+ea)%255
    queue[38],queue[39]=ea,eb
    for i=1,39 do b[1120+i]=queue[i] end

    -- 配置观察分页：保留原有固定格位；身份和状态绑定同一心跳校验。
    local entry,revision,total,value,why,index
    if lab.ActiveObservationPlan then
        local ok,a,b,c,d,e,f=pcall(lab.ActiveObservationPlan.next,TEF_StateLabDB)
        if ok then entry,revision,total,value,why,index=a,b,c,d,e,f
        else revision,total,why=lab.ActiveObservationPlan.revision,0,7; if not revision or revision<1 then revision=1 end end
    else revision,total,why=1,0,7 end
    local row=entry and entry.row or {}; local spell=row.spellID or 0; local cooldown=row.cooldownID or 0
    local flags=entry and entry.kind=="aura" and ((row.unit=="target" and 1 or 0)+(row.filter=="HARMFUL" and 2 or 0)+(row.mode=="threshold" and 4 or row.mode=="unresolved" and 8 or 0)) or (row.category or 0)
    local bytes={214,math.floor(revision/256),revision%256,index or 0,total,entry and (entry.kind=="aura" and 1 or 2) or 0,
      entry and entry.enabled and 1 or 0,value or 0,why or (entry and 1 or 7),math.floor(spell/65536)%256,math.floor(spell/256)%256,spell%256,
      math.floor(cooldown/65536)%256,math.floor(cooldown/256)%256,cooldown%256,flags,row.threshold or 0}
    local ca,cb=0,0
    for _,v in ipairs(bytes) do ca=(ca+v)%256; cb=(cb+ca)%255 end
    ca=(ca+state.session)%256; cb=(cb+ca)%255; ca=(ca+state.tick)%256; cb=(cb+ca)%255
    bytes[18],bytes[19]=ca,cb
    for i=1,19 do b[1159+i]=bytes[i] end
    -- 独立槽扩展绑定同一会话、心跳及配置代次；任何编码错误整帧失效。
    local independent,slotRevision
    if lab.IndependentSlots and lab.ActiveObservationPlan and lab.ActiveObservationPlan.independent then independent,slotRevision=lab.ActiveObservationPlan.independent(TEF_StateLabDB) end
    if not independent or slotRevision~=revision then independent={aura={},cdm={}} end
    for slot=0,31 do if lab.IndependentSlots then
        local group=slot<16 and independent.aura or independent.cdm
        local row=group[slot%16+1] or {kind=0,enabled=false,status=0}
        local encoded=lab.IndependentSlots.encode(row,state.session,state.tick,revision,slot)
        if not encoded then error("INDEPENDENT_SLOT_INVALID") end
        for j=1,15 do b[1184+slot*15+j]=encoded[j] end
    end end
    -- 奥术智慧专项资格；与动作目录轮换无关，严格保留受限和未知。
    local sid=10157
    local learned,learnedOK,learnedReason=read("IsPlayerSpell","boolean",sid)
    local known=learnedOK and learned~=nil and (learned and 1 or 0) or U
    local usable,_,usableReason,_,shortage,shortageReason=spellRead(sid)
    local identity,identityReason=spellIdentity(sid)
    local q={215,0,39,173,known,learnedReason or 5,identity,identityReason,usable,usableReason,shortage,shortageReason}
    if state.mode~=1 then q={215,0,39,173,U,5,U,5,U,5,U,5} end
    local qa,qb=0,0
    for _,v in ipairs(q) do qa=(qa+v)%256; qb=(qb+qa)%255 end
    for _,v in ipairs({state.session,state.tick}) do qa=(qa+v)%256; qb=(qb+qa)%255 end
    q[13],q[14]=qa,qb
    for i=1,14 do b[1696+i]=q[i] end

    local page
    if state.tick%4==0 then page=10
    elseif state.tick%4==2 then page=14
    else
        state.environmentPage=((state.environmentPage or -1)+1)%13
        page=state.environmentPage>=10 and state.environmentPage+1 or state.environmentPage
    end
    local success,value=pcall(function() return lab.Environment.page(page) end)
    if not success or type(value)~="number" or value<0 or value>4095 or value%1~=0 then value=4095 end
    b[1022]=page*16+math.floor(value/256); b[1023]=value%256
    b[1024]=(b[1022]+b[1023]+state.tick+71)%256
    if batch then
        local a,c=0,0
        for button=1,96 do
            local row=cat.buttons and cat.buttons[button] or {}
            local id=row.id or 0
            local values={math.floor(id/65536)%256,math.floor(id/256)%256,id%256,row.token or 0}
            for field=1,4 do
                local index=(button-1)*8+field-1
                local position=index<720 and 160+index or 1024+index-720
                b[position+1]=values[field]; a=(a+values[field])%256; c=(c+a)%255
            end
        end
        for group=1,12 do
            local flags=0
            for bit=0,7 do
                local row=cat.buttons and cat.buttons[(group-1)*8+bit+1]
                if row and row.macro then flags=flags+2^bit end
            end
            b[1076+group]=flags; a=(a+flags)%256; c=(c+a)%255
        end
        for group=1,12 do
            local flags=0
            for bit=0,7 do
                local row=cat.buttons and cat.buttons[(group-1)*8+bit+1]
                if row and row.item then flags=flags+2^bit end
            end
            b[1088+group]=flags; a=(a+flags)%256; c=(c+a)%255
        end
        b[1073],b[1074],b[1075],b[1076]=184,cat.revision,a,c
        local names=cat.nameRows or {}
        if #names>0 then
            state.nameCursor=((state.nameCursor or 1)-1)%#names+1
            local entry=names[state.nameCursor]
            local key=(entry.item and "item:" or "spell:")..entry.id..":"..entry.name
            if state.nameKey~=key then state.nameKey=key; state.namePart=0; state.nameRepeat=0 end
            local part=state.namePart or 0
            b[1101]=entry.item and 202 or 201
            b[1102]=math.floor(entry.id/65536)%256; b[1103]=math.floor(entry.id/256)%256; b[1104]=entry.id%256
            b[1105]=part; b[1106]=#entry.name
            for n=1,12 do b[1106+n]=entry.name:byte(part*12+n) or 0 end
            local x,y=0,0
            for n=1101,1118 do x=(x+b[n])%256; y=(y+x)%255 end
            x=(x+state.session)%256; y=(y+x)%255; x=(x+state.tick)%256; y=(y+x)%255
            b[1119],b[1120]=x,y
            state.nameRepeat=(state.nameRepeat or 0)+1
            if state.nameRepeat>=2 then
                state.nameRepeat=0; state.namePart=part+1
                if state.namePart>=math.ceil(#entry.name/12) then state.nameCursor=state.nameCursor%#names+1; state.nameKey=nil end
            end
        else state.nameKey=nil end
    end
    b[20],b[21],b[22] = lab.Native and lab.Native.status or 0,11,1
    lab.Resources.update(state.mode)
    for i = 1, 3 do b[22+i] = lab.Resources.status[i] end
    b[26] = lab.Resources.powerType
    b[27] = 1
    lab.Cooldowns.update(state.mode,state.activeSpells)
    for i = 1, 3 do b[39+i] = lab.Cooldowns.status[i] end
    b[43] = 1
    if batch then
        b[44],b[45],b[46],b[47]=1,cat.revision,#rows,startIndex
        b[48]=lab.Cooldowns.updateBatch(rows,cat.revision)*4
        b[63],b[64]=cat.macros,cat.unknown
        local which=state.batchRound%3
        local row=rows[startIndex+which]
        local binding=math.floor(state.batchRound/3)%2==1
        local text=row and (binding and row.bindings or row.name)
        if type(text)=="string" and #text>0 and #text<=255 then
            local chunks=math.ceil(#text/12)
            local part=math.floor(state.batchRound/6)%chunks
            b[48],b[49],b[50]=b[48]+which+1,part+(binding and 128 or 0),#text
            for n=1,12 do b[50+n]=text:byte(part*12+n) or 0 end
        end
    end
    local values = collect()
    local collected = read("debugprofilestop", "number")
    if start and collected then state.lastCollectMs = collected - start end
    local names = {"职业", "等级", "玩家存活", "战斗", "移动", "目标存在", "目标敌对", "目标存活",
        "施法", "生命", "资源", "事件", "世界", "检测器", "技能1", "技能2", "技能3"}
    local sources = {"UnitClass", "UnitLevel", "UnitIsDeadOrGhost", "UnitAffectingCombat", "GetUnitSpeed",
        "UnitExists", "UnitCanAttack", "UnitIsDeadOrGhost", "UnitCastingInfo/UnitChannelInfo",
        "UnitHealth/UnitHealthMax", "UnitPower/UnitPowerMax", "event", "lifecycle", "issecretvalue",
        "IsPlayerSpell", "IsPlayerSpell", "IsPlayerSpell"}
    local now = read("GetTime", "number")
    local observations = {}
    for i = 1, 17 do
        observations[names[i]] = {value = values[i], valueType = "number",
            quality = values[i] == U and "UNKNOWN" or (i >= 15 and values[i] == 2 and "UNCONFIGURED" or (state.mode == 0 and "SIMULATED" or "PUBLIC")),
            source = state.mode == 0 and "simulation" or sources[i], updated = now}
    end
    observations["光环"] = {quality = "VISUAL_ONLY", valueType = "visual", source = "AP_MATRIX", updated = now}
    state.observations = observations
    for i = 1, 9 do b[7+i] = values[i] end
    b[17], b[18], b[19] = values[12], values[13]+state.targetRevision*2, values[14]
    b[65], b[66] = values[10], values[11]
    for i = 1, 3 do b[66+i] = values[14+i] end
    for i = 1, 3 do
        local id = state.activeSpells[i]
        b[69 + (i-1)*3 + 1] = math.floor(id / 65536) % 256
        b[69 + (i-1)*3 + 2] = math.floor(id / 256) % 256
        b[69 + (i-1)*3 + 3] = id % 256
    end
    if state.mode == 1 then lab.Auras.update() end
    for i = 1, 10 do
        local a = lab.Auras.values[i]
        b[105+i*2], b[106+i*2] = a[1], a[2]
    end
    local reasons = state.mode == 0 and {0,0,0,0} or state.resourceReasons
    for i = 1, 4 do b[78+i] = reasons[i] end
    for i = 1, 3 do
        local detail = state.mode == 0 and {2,2,5,5,0,5,2,5,2,5,2,5} or state.skillDetails[i]
        for j = 1, 6 do b[82+(i-1)*6+j] = detail[j] end
        b[100+(i-1)*2+1], b[100+(i-1)*2+2] = detail[7], detail[8]
        for j = 1, 4 do b[27+(i-1)*4+j] = detail[8+j] end
    end
    for i = 1, 126 do
        if type(b[i]) ~= "number" or b[i] < 0 or b[i] > 255 or b[i] % 1 ~= 0 then error("STATE_LAB_ENCODING_ERROR") end
    end
    local a, c = 0, 0
    for i = 1, 126 do a = (a + b[i]) % 256; c = (c + a) % 255 end
    b[127], b[128] = a, c
    for i = 1, 1728 do
        local v = b[i] or 0
        if previous[i] ~= v then
            cells[i]:SetColorTexture(v / 255, (255-v) / 255, (v % 16) / 15, 1)
            previous[i] = v
        end
    end
    state.draws = state.draws + 1
    local finish = read("debugprofilestop", "number")
    if collected and finish then state.lastDrawMs = finish - collected end
end
local function refresh()
    if not state.layoutReady then frame:Hide(); return false end
    if lab.Native and lab.Native.updateCDMProbe then pcall(lab.Native.updateCDMProbe) end
    if lab.ActionCatalog.dirty and lab.ActionCatalog.refresh() then
        state.batchPage=0; state.batchRound=0; state.eventBySpell={}; state.session=state.session%255+1
    end
    if state.pattern then
        if lab.Casts then lab.Casts.clear() end
        lab.Resources.visible(false)
        lab.Cooldowns.visible(false)
        local edges = {0, 1, 15, 16, 127, 128, 254, 255}
        for i = 1, 1728 do
            local value = state.pattern == 1 and 0 or state.pattern == 2 and ((i % 2) * 255)
                or state.pattern == 3 and edges[(i - 1) % 8 + 1] or state.pattern == 4 and ((i - 1) % 256)
                or 255
            if previous[i] ~= value then
                cells[i]:SetColorTexture(value / 255, (255-value) / 255, (value % 16) / 15, 1)
                previous[i] = value
            end
        end
        state.draws = state.draws + 1
        return true
    end
    state.tick = (state.tick + 1) % 256
    lab.Resources.visible(true)
    lab.Cooldowns.visible(true)
    if lab.Casts then pcall(lab.Casts.update,state.mode) end
    local ok = pcall(draw)
    if not ok then
        state.errors = state.errors + 1; state.encodingError = true
        frame:Hide()
        print("TEF 状态实验：采集或编码异常，观察已停止；使用 status 查看")
    else state.encodingError = false end
    return ok
end
local function configure()
    local db = TEF_StateLabDB
    if type(db) ~= "table" then db = {}; TEF_StateLabDB = db end
    if type(db.visible) ~= "boolean" then db.visible = false end
    if db.mode ~= 1 then db.mode = 0 end
    local layout = lab.PixelGeometry.Layout
    db.scale, db.x, db.y = layout.matrixCell, layout.matrixX, -layout.matrixY
    -- 对齐正式版 ConditionSampleInterval；旧保存值不应继续覆盖本次实验频率。
    db.interval = 0.05
    if type(db.spells) ~= "table" then db.spells = {} end
    for i = 1, 3 do
        local id = db.spells[i]
        if type(id) ~= "number" or id < 0 or id > 16777215 or id % 1 ~= 0 then db.spells[i] = 0 end
    end
    state.mode = db.mode
    local units = lab.PixelGeometry.UIUnitsPerPixel()
    if not units then state.layoutReady = false; frame:Hide(); return end
    state.layoutReady = true
    -- 设置和桌面采样均以物理像素为单位，不继承UI缩放后的分数格宽。
    local cell = db.scale * units
    frame:SetScale(1)
    frame:ClearAllPoints()
    if type(db.x) == "number" and type(db.y) == "number" then frame:SetPoint("TOPLEFT", UIParent, "TOPLEFT", db.x*units, db.y*units)
    else frame:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 40*units, -40*units) end
    frame:SetSize(cell*32, cell*54)
    for i, texture in ipairs(cells) do
        texture:ClearAllPoints()
        texture:SetPoint("TOPLEFT", frame, "TOPLEFT", ((i-1)%32)*cell, -math.floor((i-1)/32)*cell)
        texture:SetSize(cell, cell)
    end
    if lab.Native then lab.Native.layout(units) end
    if lab.Resources then lab.Resources.layout(units) end
    if lab.Cooldowns then lab.Cooldowns.layout(units) end
    if lab.Casts then lab.Casts.layout(units) end
end
local events = { PLAYER_REGEN_DISABLED=1, PLAYER_REGEN_ENABLED=2, PLAYER_TARGET_CHANGED=3,
    UNIT_SPELLCAST_START=4, UNIT_SPELLCAST_STOP=5, UNIT_SPELLCAST_CHANNEL_START=6,
    UNIT_SPELLCAST_CHANNEL_STOP=7, UNIT_SPELLCAST_SUCCEEDED=8, UNIT_SPELLCAST_FAILED=9 }
for name in pairs(events) do pcall(frame.RegisterEvent, frame, name) end
frame:RegisterEvent("PLAYER_ENTERING_WORLD")
frame:RegisterEvent("PLAYER_LEAVING_WORLD")
frame:RegisterEvent("ADDON_LOADED")
pcall(frame.RegisterEvent, frame, "UNIT_AURA")
pcall(frame.RegisterEvent, frame, "ACTIONBAR_SLOT_CHANGED")
pcall(frame.RegisterEvent, frame, "ACTIONBAR_PAGE_CHANGED")
pcall(frame.RegisterEvent, frame, "SPELLS_CHANGED")
for _,event in ipairs({"UPDATE_BINDINGS","UPDATE_OVERRIDE_ACTIONBAR","UPDATE_BONUS_ACTIONBAR","UPDATE_SHAPESHIFT_FORM","UPDATE_MACROS","MODIFIER_STATE_CHANGED","PLAYER_EQUIPMENT_CHANGED","BAG_UPDATE_DELAYED","ITEM_DATA_LOAD_RESULT","GET_ITEM_INFO_RECEIVED"}) do pcall(frame.RegisterEvent,frame,event) end
for _,event in ipairs({"COOLDOWN_VIEWER_DATA_LOADED","COOLDOWN_VIEWER_SPELL_OVERRIDE_UPDATED","CHARACTER_POINTS_CHANGED","PLAYER_TALENT_UPDATE","TRAIT_CONFIG_UPDATED","ACTIVE_TALENT_GROUP_CHANGED"}) do pcall(frame.RegisterEvent,frame,event) end
frame:SetScript("OnEvent", function(_, event, unit, castGUID, spellID)
    if event == "ADDON_LOADED" then
        local name, known = safe(unit, "string")
        if known and name == "TEF_State_Lab" then configure() end
    elseif event == "PLAYER_ENTERING_WORLD" then
        if lab.Workspace and lab.Workspace.invalidateCDMCatalog then lab.Workspace.invalidateCDMCatalog() end
        lab.ActionCatalog.dirty=true
        configure(); lab.Auras.reset(); state.world = true; state.event = 0; state.spellEvents = {0,0,0}; state.observations = {}; state.session = state.session % 255 + 1
        if TEF_StateLabDB.visible and refresh() then frame:Show() end
    elseif event == "PLAYER_LEAVING_WORLD" then
        if lab.Workspace and lab.Workspace.invalidateCDMCatalog then lab.Workspace.invalidateCDMCatalog() end
        state.world = false; lab.Auras.reset(); state.event = 0; state.spellEvents = {0,0,0}; state.observations = {}; state.session = state.session % 255 + 1; frame:Hide()
    elseif event=="COOLDOWN_VIEWER_DATA_LOADED" or event=="COOLDOWN_VIEWER_SPELL_OVERRIDE_UPDATED" or event=="CHARACTER_POINTS_CHANGED" or event=="PLAYER_TALENT_UPDATE" or event=="TRAIT_CONFIG_UPDATED" or event=="ACTIVE_TALENT_GROUP_CHANGED" then
        if lab.Workspace and lab.Workspace.invalidateCDMCatalog then lab.Workspace.invalidateCDMCatalog() end
    elseif event=="ITEM_DATA_LOAD_RESULT" or event=="GET_ITEM_INFO_RECEIVED" then
        lab.ActionCatalog.itemDataLoaded(unit,castGUID)
    elseif event == "ACTIONBAR_SLOT_CHANGED" or event == "ACTIONBAR_PAGE_CHANGED" or event == "SPELLS_CHANGED" or event=="UPDATE_BINDINGS" or event=="UPDATE_OVERRIDE_ACTIONBAR" or event=="UPDATE_BONUS_ACTIONBAR" or event=="UPDATE_SHAPESHIFT_FORM" or event=="UPDATE_MACROS" or event=="MODIFIER_STATE_CHANGED" or event=="PLAYER_EQUIPMENT_CHANGED" or event=="BAG_UPDATE_DELAYED" then
        lab.ActionCatalog.dirty=true
        if event=="SPELLS_CHANGED" and lab.Workspace and lab.Workspace.invalidateCDMCatalog then lab.Workspace.invalidateCDMCatalog() end
    elseif event == "UNIT_AURA" then
        local who, known = safe(unit, "string")
        if not known or who == nil or who == "player" then lab.Auras.reset() end
    elseif events[event] then
        if event=="PLAYER_TARGET_CHANGED" then
            lab.ActionCatalog.dirty=true
            local now=read("GetTime","number")
            for _,name in ipairs({"目标存在","目标敌对","目标存活"}) do
                state.observations[name]={quality="UNKNOWN",valueType="number",
                    source="PLAYER_TARGET_CHANGED",updated=now}
            end
            if lab.Cooldowns.invalidateTarget then lab.Cooldowns.invalidateTarget() end
            if lab.Resources.clearTarget then lab.Resources.clearTarget() end
            if lab.Casts then lab.Casts.clear() end
            state.targetRevision=(state.targetRevision+1)%128
            if state.targetRevision==0 then state.session=state.session%255+1 end
        end
        if event:match("^UNIT_") then
            local who, known = safe(unit, "string")
            if not known or who ~= "player" then return end
            local id, valid = safe(spellID, "number")
            state.receiptSequence=state.receiptSequence+1
            if state.receiptSequence>16777215 then state.receiptSequence=1; state.session=state.session%255+1; state.receiptQueue={} end
            state.receiptKind=0; state.receiptSpell=0
            if valid and id and id>=1 and id<=16777215 and id%1==0 then
                state.eventBySpell[id]=events[event]
                state.receiptKind=events[event]; state.receiptSpell=id
            end
            state.receiptQueue[#state.receiptQueue+1]={state.receiptKind,state.receiptSpell}
            if #state.receiptQueue>8 then table.remove(state.receiptQueue,1) end
        end
        state.event = events[event]; state.dirty = true
    end
end)
local elapsed = 0
local arcaneElapsed = 0
local bindingElapsed = 0
frame:SetScript("OnUpdate", function(_, dt)
    bindingElapsed=bindingElapsed+dt
    if bindingElapsed>=5 then bindingElapsed=0; if state.world then lab.ActionCatalog.dirty=true end end
    arcaneElapsed=arcaneElapsed+dt
    if arcaneElapsed>=2 then
        arcaneElapsed=0
        if state.world and type(InCombatLockdown)=="function" then
            local ok,raw=pcall(InCombatLockdown)
            local combat,known
            if ok then combat,known=safe(raw,"boolean") end
            if known and combat then pcall(lab.Auras.probeArcane,true) end
        end
    end
    elapsed = elapsed + dt
    if elapsed >= TEF_StateLabDB.interval then
        elapsed = elapsed % TEF_StateLabDB.interval
        refresh(); state.dirty = false
    end
end)
SLASH_TEFSTATELAB1 = "/tefstatelab"
SlashCmdList.TEFSTATELAB = function(msg)
    configure()
    local cmd, arg, extra = msg:match("^(%S+)%s*(%S*)%s*(%S*)")
    if cmd == "show" then
        TEF_StateLabDB.visible = true; state.session = state.session % 255 + 1
        if state.world and refresh() then frame:Show() end
    elseif cmd == "hide" then TEF_StateLabDB.visible = false; frame:Hide()
    elseif cmd == "live" or cmd == "sim" then
        state.mode = cmd == "live" and 1 or 0; TEF_StateLabDB.mode = state.mode
        state.event = 0; lab.Auras.reset(); state.spellEvents = {0,0,0}; state.observations = {}; state.session = state.session % 255 + 1; if frame:IsShown() then refresh() end
    elseif cmd == "scale" then
        print("TEF 状态实验：固定3×3物理像素，位置为客户区16、128，不再接受手动布局。")
    elseif cmd == "interval" then print("TEF 状态实验：当前刷新间隔固定为 0.05 秒。")
    elseif cmd == "pattern" and tonumber(arg) and tonumber(arg) >= 0 and tonumber(arg) <= 5 and tonumber(arg) % 1 == 0 then
        state.pattern = tonumber(arg) ~= 0 and tonumber(arg) or nil
        state.session = state.session % 255 + 1
        if frame:IsShown() then refresh() end
        print("TEF 状态实验：测试图案", arg, "；0 恢复状态")
    elseif cmd == "spell" then
        local slot, id = tonumber(arg), tonumber(extra)
        if slot and id and slot >= 1 and slot <= 3 and slot % 1 == 0 and id >= 0 and id <= 16777215 and id % 1 == 0 then
            TEF_StateLabDB.spells[slot] = id; state.spellEvents[slot] = 0; state.session = state.session % 255 + 1; print("TEF 状态实验：技能观察已更新")
        else print("用法：/tefstatelab spell 槽位1至3 技能ID；ID为0时清除") end
    elseif cmd == "auras" then lab.Auras.printNames()
    elseif cmd == "ui" then lab.Workspace.toggle(TEF_StateLabDB)
    elseif cmd == "obsui" then
        lab.Workspace.openObservation(TEF_StateLabDB)
    elseif cmd == "obs" then lab.ObservationManager.command(msg:match("^%S+%s*(.*)$") or "",TEF_StateLabDB)
    elseif cmd == "castcal" then
        if arg=="off" then lab.Casts.calibration=nil; lab.Casts.clear(); print("读条校准已关闭")
        else
            local value=tonumber(arg)
            if value and value>=0 and value<=6 then lab.Casts.calibration=value; print("读条校准：",value,"秒；使用 /tefstatelab castcal off 关闭")
            else print("读条校准请输入0～6秒，或使用 castcal off") end
        end
    elseif cmd == "arcaneprobe" then lab.Auras.probeArcane()
    elseif cmd == "bar" then
        lab.ActionCatalog.refresh()
        print("TEF 动作栏目录：技能",#lab.ActionCatalog.rows,"宏未解析",lab.ActionCatalog.macros,"身份未知",lab.ActionCatalog.unknown,"；尚未传输至桌面")
    elseif cmd == "status" then
        print("TEF 状态实验：采集", state.samples, "绘制", state.draws, "调用错误", state.errors, "采集毫秒", state.lastCollectMs or "未知", "绘制毫秒", state.lastDrawMs or "未知")
        print("受限值检测器：", type(issecretvalue) == "function" and "存在" or "缺失", "；光环状态统一在AP矩阵第5行，初始化阶段见 /tefcolors status")
        local r = state.resourceReasons
        if r then print("资源诊断代码 当前生命/生命上限/当前资源/资源上限：", r[1], r[2], r[3], r[4], "（0公开 1缺接口 2失败 3受限 4类型 5无数据 6检测器 7范围）") end
        print("采集或编码异常：", state.encodingError and "是" or "否")
        if type(UpdateAddOnMemoryUsage) == "function" then pcall(UpdateAddOnMemoryUsage) end
        local memory = read("GetAddOnMemoryUsage", "number", "TEF_State_Lab")
        local cpu = read("GetAddOnCPUUsage", "number", "TEF_State_Lab")
        print("插件内存KB：", memory or "未知", "累计CPU毫秒：", cpu or "未知（需客户端开启CPU分析）")
        local scaleOK, scaleRaw = pcall(UIParent.GetEffectiveScale, UIParent)
        local scale = scaleOK and safe(scaleRaw, "number") or nil
        print("UI有效缩放：", scale or "未知", "；CPU统计需确认客户端分析已开启")
    else print("TEF 状态实验：show / hide / sim / live / scale 3（固定） / interval（固定 0.05 秒） / pattern 0-5 / spell 槽位 ID / auras / status") end
end
frame:Hide()
