local _, lab = ...
local ids = {10157,10220,22783,460939,10937,14818,400670,400589,12536,400573}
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
