local _, lab = ...
-- 仅构建独立只读目录；动作栏宏和不明身份不猜测。
local C={rows={},dirty=true,complete=false,unknown=0,macros=0,available=false,revision=0,itemNames={},itemPending={}}; lab.ActionCatalog=C
local function public(value,kind)
    if type(issecretvalue)~="function" then return nil,false end
    local ok,secret=pcall(issecretvalue,value)
    if not ok or type(secret)~="boolean" or secret then return nil,false end
    if value==nil then return nil,true end
    if type(value)~=kind then return nil,false end
    return value,true
end
local buttonNames={"ActionButton","MultiBarBottomLeftButton","MultiBarBottomRightButton","MultiBarRightButton","MultiBarLeftButton","MultiBar5Button","MultiBar6Button","MultiBar7Button"}
local commands={"ACTIONBUTTON","MULTIACTIONBAR1BUTTON","MULTIACTIONBAR2BUTTON","MULTIACTIONBAR3BUTTON","MULTIACTIONBAR4BUTTON","MULTIACTIONBAR5BUTTON","MULTIACTIONBAR6BUTTON","MULTIACTIONBAR7BUTTON"}
local function itemName(id)
    if C.itemNames[id] then return C.itemNames[id] end
    local fn=type(C_Item)=="table" and (C_Item.GetItemNameByID or C_Item.GetItemInfo) or GetItemInfo
    if type(fn)=="function" then
        local ok,raw=pcall(fn,id); local name=ok and public(raw,"string")
        if name and #name>0 and #name<=240 and not name:find("[%c]") then C.itemNames[id]=name; C.itemPending[id]=nil; return name end
    end
    local request=type(C_Item)=="table" and C_Item.RequestLoadItemDataByID
    if not C.itemPending[id] and type(request)=="function" then
        local ok=pcall(request,id); if ok then C.itemPending[id]=true end
    end
end
function C.itemDataLoaded(raw,result)
    local id=public(raw,"number")
    if id and id>=1 and id<=16777215 and id%1==0 and C.itemPending[id]==true then
        local success,known=public(result,"boolean")
        if known and success==false then C.itemPending[id]="failed" else C.itemPending[id]=nil; C.dirty=true end
    end
end
local keyCodes={Q=1,E=2,R=3,F=4,["1"]=5,["2"]=6,["3"]=7,["4"]=8,["5"]=9,Z=10,X=11,C=12,V=13,T=14,G=15,F1=16,F2=17,F3=18,F4=19,["`"]=20,["6"]=24,["7"]=25,["8"]=26,["9"]=27,["0"]=28,["-"]=29,["="]=30}
keyCodes.MOUSEWHEELUP=21; keyCodes.MOUSEWHEELDOWN=22; keyCodes.BUTTON3=23
local function keyToken(key)
    local modifier=0
    local prefix,base=key:match("^(%u+)%-(.+)$")
    if prefix then modifier=({ALT=1,CTRL=2,SHIFT=3})[prefix]; if not modifier then return nil end; key=base end
    local code=keyCodes[key]
    return code and code+modifier*64 or nil
end
local function collectBindings(get,resolved)
    local byID,bySlot,buttons={},{},{}
    for bar,name in ipairs(buttonNames) do for n=1,12 do
        local button=_G[name..n]
        if button then
            local ok,raw=pcall(function() return button:GetAttribute("action") end)
            local slot=ok and public(raw,"number")
            if not slot then local good,value=pcall(function() return button.action end); slot=good and public(value,"number") end
            if slot and slot>=1 and slot<=180 and slot%1==0 then
                local good,rawKind,rawID=pcall(get,slot)
                local kind=good and public(rawKind,"string"); local id=good and public(rawID,"number")
                local macro=kind=="macro" and resolved[slot]
                if macro then id=macro.id; kind="spell" end
                local item=kind=="item"
                if (kind~="spell" and not item) or not id or id<1 or id>16777215 or id%1~=0 then id=nil end
                local record={slot=slot,id=id,token=0,macro=macro,item=item and id~=nil}; buttons[(bar-1)*12+n]=record
                do
                    local command=commands[bar]..n
                    local got,k1,k2=false,nil,nil
                    if type(GetBindingKey)=="function" and type(GetBindingAction)=="function" then got,k1,k2=pcall(GetBindingKey,command) end
                    if got then for index=1,2 do
                        local rawKey
                        if index==1 then rawKey=k1 else rawKey=k2 end
                        local key=public(rawKey,"string")
                        if key and #key>0 and #key<=32 then
                            local checked,rawAction=pcall(GetBindingAction,key,true)
                            local action=checked and public(rawAction,"string")
                            if action==command then
                                local token=keyToken(key)
                                if token and not bySlot[slot] then bySlot[slot]=token end
                                if token and record.token==0 then record.token=token end
                                if kind=="spell" and id and id>=1 and id<=16777215 and id%1==0 then
                                    local encoded=key:gsub(".",function(ch) return string.format("%02X",string.byte(ch)) end)
                                    local text=tostring(slot)..":"..encoded
                                    byID[id]=byID[id] or {}
                                    if #byID[id]<3 then byID[id][#byID[id]+1]=text else byID[id].partial=true end
                                end
                            end
                        end
                    end end
                end
            end
        end
    end end
    -- 鼠标常绑定到系统“攻击目标”命令，或动作按钮的CLICK命令，
    -- 不一定绑定到ACTIONBUTTON。只接受当前实际生效且身份精确的命令。
    if type(GetBindingKey)=="function" and type(GetBindingAction)=="function" then
        for index,record in pairs(buttons) do
            if record.id and record.token==0 then
                local bar=math.floor((index-1)/12)+1; local n=(index-1)%12+1
                local candidates={"CLICK "..buttonNames[bar]..n..":LeftButton"}
                if record.id==6603 then candidates[#candidates+1]="ATTACK" end
                for _,command in ipairs(candidates) do
                    local ok,a,b=pcall(GetBindingKey,command)
                    if ok then for k=1,2 do
                        local key=public(k==1 and a or b,"string")
                        if key then
                            local checked,value=pcall(GetBindingAction,key,true)
                            if checked and public(value,"string")==command then
                                local token=keyToken(key)
                                if token and record.token==0 then record.token=token; bySlot[record.slot]=token end
                            end
                        end
                    end end
                end
            end
        end
    end
    return byID,bySlot,buttons
end
function C.refresh()
    if lab.Performance then lab.Performance.count("动作栏目录扫描",1); lab.Performance.count("动作槽扫描",180) end
    local get=type(C_ActionBar)=="table" and C_ActionBar.GetActionInfo or GetActionInfo
    if type(get)~="function" then C.rows={}; C.complete=false; C.unknown=180; C.macros=0; C.available=false; C.dirty=false; return false end
    local rows,seen,unknown,macros,resolved={}, {}, 0, 0, {}
    if lab.MacroSources then lab.MacroSources:begin() end
    for slot=1,180 do
        local ok,rawKind,rawID=pcall(get,slot)
        local kind,known=public(rawKind,"string")
        local macro=kind=="macro" and lab.MacroSources and lab.MacroSources:resolve(slot,rawID)
        if macro then resolved[slot]=macro end
        if not ok or not known then unknown=unknown+1
        elseif kind=="macro" and not macro then macros=macros+1
        elseif kind=="spell" or macro then
            local id,idOK
            if macro then id,idOK=macro.id,true else id,idOK=public(rawID,"number") end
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
    local bindings,slotTokens,buttons=collectBindings(get,resolved)
    local names,knownNames={},{}
    for _,row in ipairs(rows) do knownNames[row.id]=row.name end
    local included={}
    for i=1,96 do
        local button=buttons[i]
        if button and button.id then
            local key=(button.item and "item:" or "spell:")..button.id
            if not included[key] then
                included[key]=true
                local name
                if button.item then name=itemName(button.id) else name=knownNames[button.id] end
                if name and #name>0 and #name<=240 and not name:find("[%c]") then names[#names+1]={id=button.id,item=button.item,name=name} end
            end
        end
    end
    C.nameRows=names
    for _,row in ipairs(rows) do
        local found=bindings[row.id]
        row.bindings=found and (table.concat(found,";")..(found.partial and ";*" or "")) or "?"
    end
    local changed=not C.available or #rows~=#C.rows or unknown~=C.unknown or macros~=C.macros
    if not changed then for slot=1,180 do if (C.slotTokens or {})[slot]~=slotTokens[slot] then changed=true; break end end end
    if not changed then for i=1,96 do
        local old=(C.buttons or {})[i] or {}; local new=buttons[i] or {}
        local om,nm=old.macro,new.macro
        if old.slot~=new.slot or old.id~=new.id or old.token~=new.token or old.item~=new.item or (om and om.macroID)~=(nm and nm.macroID) or (om and om.name)~=(nm and nm.name) or (om and om.body)~=(nm and nm.body) then changed=true; break end
    end end
    if not changed then
        for i,row in ipairs(rows) do
            local old=C.rows[i]
            if row.id~=old.id or row.name~=old.name or row.learned~=old.learned or row.slot~=old.slot or row.bindings~=old.bindings then changed=true; break end
        end
    end
    C.rows,C.unknown,C.macros,C.complete,C.dirty,C.available,C.slotTokens,C.buttons=rows,unknown,macros,unknown==0,false,true,slotTokens,buttons
    if changed then C.revision=C.revision%255+1 end
    return changed
end
