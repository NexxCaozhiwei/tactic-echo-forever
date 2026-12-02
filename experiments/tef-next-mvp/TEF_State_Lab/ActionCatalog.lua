local _, lab = ...
-- 仅构建独立只读目录；动作栏宏和不明身份不猜测。
local C={rows={},dirty=true,complete=false,unknown=0,macros=0,available=false,revision=0}; lab.ActionCatalog=C
local function public(value,kind)
    if type(issecretvalue)~="function" then return nil,false end
    local ok,secret=pcall(issecretvalue,value)
    if not ok or type(secret)~="boolean" or secret then return nil,false end
    if value==nil then return nil,true end
    if type(value)~=kind then return nil,false end
    return value,true
end
function C.refresh()
    local get=type(C_ActionBar)=="table" and C_ActionBar.GetActionInfo or GetActionInfo
    if type(get)~="function" then C.rows={}; C.complete=false; C.unknown=180; C.macros=0; C.available=false; C.dirty=false; return false end
    local rows,seen,unknown,macros={}, {}, 0, 0
    for slot=1,180 do
        local ok,rawKind,rawID=pcall(get,slot)
        local kind,known=public(rawKind,"string")
        if not ok or not known then unknown=unknown+1
        elseif kind=="macro" then macros=macros+1
        elseif kind=="spell" then
            local id,idOK=public(rawID,"number")
            if not idOK or not id or id<1 or id>16777215 or id%1~=0 then unknown=unknown+1
            elseif not seen[id] then
                seen[id]=true
                local name,learned
                if type(C_Spell)=="table" and type(C_Spell.GetSpellInfo)=="function" then
                    local infoOK,raw=pcall(C_Spell.GetSpellInfo,id)
                    local info,valid=public(raw,"table")
                    if infoOK and valid and info then
                        local fieldOK,rawName,rawID=pcall(function() return info.name,info.spellID end)
                        local identity,identityOK=public(rawID,"number")
                        if fieldOK and identityOK and identity==id then name=public(rawName,"string") end
                    end
                end
                if type(IsPlayerSpell)=="function" then
                    local knownOK,raw=pcall(IsPlayerSpell,id)
                    if knownOK then learned=public(raw,"boolean") end
                end
                rows[#rows+1]={id=id,name=name,learned=learned,slot=slot}
            end
        end
    end
    local changed=not C.available or #rows~=#C.rows or unknown~=C.unknown or macros~=C.macros
    if not changed then
        for i,row in ipairs(rows) do
            local old=C.rows[i]
            if row.id~=old.id or row.name~=old.name or row.learned~=old.learned or row.slot~=old.slot then changed=true; break end
        end
    end
    C.rows,C.unknown,C.macros,C.complete,C.dirty,C.available=rows,unknown,macros,unknown==0,false,true
    if changed then C.revision=C.revision%255+1 end
    return changed
end
