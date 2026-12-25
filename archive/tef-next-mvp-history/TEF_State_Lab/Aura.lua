local _, lab = ...
local ids = {}
local frozen=lab.Config.frozenSlots()
for i=1,10 do ids[i]=frozen[i].id end
local A = { ids = ids, values = {}, cursor = 1 }
lab.Auras = A
local function checked(value, kind)
    if type(issecretvalue) ~= "function" then return nil, 6 end
    local ok, secret = pcall(issecretvalue, value)
    if not ok or type(secret) ~= "boolean" then return nil, 6 end
    if secret then return nil, 3 end
    local valid, result, why = pcall(function()
        if value == nil then return nil, 5 end
        if type(value) ~= kind then return nil, 4 end
        return value, 0
    end)
    if not valid then return nil, 4 end
    return result, why
end
function A.reset(reason)
    for i = 1, #ids do A.values[i] = {255, reason or 8} end
end
local function sample(id)
    if type(C_UnitAuras) ~= "table" or type(C_UnitAuras.GetPlayerAuraBySpellID) ~= "function" then return 255, 1 end
    local ok, raw = pcall(C_UnitAuras.GetPlayerAuraBySpellID, id)
    if not ok then return 255, 2 end
    local record, reason = checked(raw, "table")
    if not record then return 255, reason end
    local fieldOK, field = pcall(function() return record.spellId end)
    if not fieldOK then return 255, 2 end
    local exact, why = checked(field, "number")
    if not exact then return 255, why end
    if exact ~= id then return 255, 7 end
    return 1, 0
end
function A.update()
    for _ = 1, 2 do
        local index = A.cursor
        local value, reason = sample(ids[index])
        if reason == 6 then A.reset(6); return end
        A.values[index] = {value, reason}
        A.cursor = index % #ids + 1
    end
end
-- 手动快照只保存公开分类，不保存光环实例或受限返回值。
function A.probeArcane(automatic)
    local result = { spell=400573, lookup="未知", instance="未知", thresholds={} }
    result.cdm="未找到"
    local viewer=_G.BuffIconCooldownViewer
    local getInfo=C_CooldownViewer and C_CooldownViewer.GetCooldownViewerCooldownInfo
    if viewer and type(viewer.GetChildren)=="function" and type(getInfo)=="function" then
        local ok,children=pcall(function() return {viewer:GetChildren()} end)
        if ok then
            for i=1,math.min(#children,200) do
                local child=children[i]
                local success,cooldown=pcall(function() return child.cooldownID end)
                local id=success and checked(cooldown,"number")
                if id then
                    local got,rawInfo=pcall(getInfo,id)
                    local info=got and checked(rawInfo,"table")
                    if info then
                        local fieldOK,rawSpell=pcall(function() return info.spellID end)
                        local spell=fieldOK and checked(rawSpell,"number")
                        if spell==400574 then
                            result.cdm="条目匹配"
                            local cachedOK,rawAura=pcall(function() return child.auraDataCached end)
                            local cached,why
                            if cachedOK then cached,why=checked(rawAura,"table") end
                            if cached then
                                local instOK,rawInst=pcall(function() return cached.auraInstanceID end)
                                local inst,reason
                                if instOK then inst,reason=checked(rawInst,"number") end
                                result.cdm=inst and "实例公开" or ((reason==3) and "实例受限" or "实例未知")
                            elseif why==3 then result.cdm="光环记录受限"
                            else result.cdm="光环记录未知" end
                            break
                        end
                    end
                end
            end
        else result.cdm="枚举失败" end
    else result.cdm="面板或接口缺失" end
    if type(C_UnitAuras)~="table" or type(C_UnitAuras.GetPlayerAuraBySpellID)~="function" then
        result.lookup="接口缺失"
    else
        local ok, raw=pcall(C_UnitAuras.GetPlayerAuraBySpellID,400573)
        if not ok then result.lookup="调用失败"
        else
            local aura,why=checked(raw,"table")
            if not aura then result.lookup=({[3]="受限",[4]="类型异常",[5]="无数据",[6]="检测器不可用"})[why] or "未知"
            else
                result.lookup="公开记录"
                local fieldOK,rawID=pcall(function() return aura.auraInstanceID end)
                local instance,reason
                if fieldOK then instance,reason=checked(rawID,"number") end
                if not fieldOK then result.instance="读取失败"
                elseif not instance then result.instance=({[3]="受限",[4]="类型异常",[5]="无数据",[6]="检测器不可用"})[reason] or "未知"
                else
                    result.instance="公开"
                    local fn=C_UnitAuras.GetAuraApplicationDisplayCount
                    for threshold=1,4 do
                        local label="接口缺失"
                        if type(fn)=="function" then
                            local success,value=pcall(fn,"player",instance,threshold)
                            if not success then label="调用失败"
                            else
                                local text,why=checked(value,"string")
                                if text then label="公开文本"
                                else label=({[3]="受限",[4]="类型异常",[5]="无返回",[6]="检测器不可用"})[why] or "未知" end
                            end
                        end
                        result.thresholds[threshold]=label
                    end
                end
            end
        end
    end
    result.time=type(date)=="function" and date("%Y-%m-%d %H:%M:%S") or "未知"
    if type(InCombatLockdown)=="function" then
        local ok,value=pcall(InCombatLockdown)
        local combat=ok and checked(value,"boolean")
        result.combat=combat==true and "是" or (combat==false and "否" or "未知")
    else result.combat="未知" end
    local history=TEF_StateLabDB.arcaneProbe
    if type(history)~="table" then history={}; TEF_StateLabDB.arcaneProbe=history end
    if #history>=80 then table.remove(history,1) end
    history[#history+1]=result
    if automatic then return end
    print("奥冲诊断：查询",result.lookup,"实例",result.instance,"战斗",result.combat)
    for i=1,4 do print("奥冲诊断 阈值",i,result.thresholds[i] or "未检查") end
    print("记录已保存，执行 /reload 落盘。")
end
function A.printNames()
    for i, id in ipairs(ids) do
        local name
        if type(C_Spell) == "table" and type(C_Spell.GetSpellInfo) == "function" then
            local ok, raw = pcall(C_Spell.GetSpellInfo, id)
            local record = ok and checked(raw, "table") or nil
            if record then
                local fieldOK, nameRaw, idRaw = pcall(function() return record.name, record.spellID end)
                if fieldOK then
                    local n, actual = checked(nameRaw, "string"), checked(idRaw, "number")
                    if actual == id and n and #n > 0 and #n <= 128 then name = n end
                end
            end
        end
        local value = A.values[i]
        print("光环", id, name or "名称未知", value[1] == 1 and "公开命中" or "未知", "原因码", value[2])
    end
end
A.reset()
