local _, lab = ...
-- 所有结果只描述公开信息；nil始终表示未知。
local E={}; lab.Environment=E
local function public(value,kind)
    if type(issecretvalue)~="function" then return nil end
    local ok,secret=pcall(issecretvalue,value)
    if not ok or secret~=false or type(value)~=kind then return nil end
    return value
end
local function call(fn,kind,...)
    if type(fn)~="function" then return nil end
    local ok,value=pcall(fn,...)
    if not ok then return nil end
    return public(value,kind)
end
function E.control()
    local api=C_LossOfControl
    if type(api)~="table" then return nil,nil,nil end
    local count=call(api.GetActiveLossOfControlDataCount,"number")
    if not count or count<0 or count>16 or count%1~=0 then return nil,nil,nil end
    local found={stun=false,confuse=false,fear=false}; local complete=true
    for i=1,count do
        local record=call(api.GetActiveLossOfControlData,"table",i)
        local ok,raw=pcall(function() return record.locType end)
        local kind=ok and public(raw,"string")
        if not kind or not kind:match("^[A-Z_]+$") then complete=false
        elseif kind=="STUN" or kind=="STUN_MECHANIC" then found.stun=true
        elseif kind=="CONFUSE" then found.confuse=true
        elseif kind=="FEAR" or kind=="FEAR_MECHANIC" then found.fear=true end
    end
    local function result(value) if value then return true elseif complete then return false end; return nil end
    return result(found.stun),result(found.confuse),result(found.fear)
end
function E.target()
    local exists=call(UnitExists,"boolean","target")
    if exists==false then return "none" end
    if exists~=true then return nil end
    local selfTarget=call(UnitIsUnit,"boolean","target","player")
    if selfTarget==true then return "self" end
    if selfTarget~=false then return nil end
    local enemy=call(UnitCanAttack,"boolean","player","target")
    local friendly=call(UnitCanAssist,"boolean","player","target")
    if enemy==true and friendly==false then return "enemy" end
    if friendly==true and enemy==false then return "friendly" end
    if enemy==false and friendly==false then return "neutral" end
    return nil
end
local probes={{5,8149,136605,63427},{10,32321,17626,10699},{20,10645,21519},{25,13289,24268,41509,31463},{30,17202,835,7734,34191},{35,18904,24269},{40,4945,8348,28767,18640,18662}}
local prepared=false
local function prepare()
    if prepared then return end
    prepared=true
    local fn=C_Item and C_Item.RequestLoadItemDataByID
    if type(fn)=="function" then for _,row in ipairs(probes) do for i=2,#row do pcall(fn,row[i]) end end end
end
local function rangeValue(id,unit)
    local fn=C_Item and C_Item.IsItemInRange or IsItemInRange
    if type(fn)~="function" then return nil end
    local ok,raw=pcall(fn,id,unit)
    if not ok then return nil end
    local boolean=public(raw,"boolean")
    if boolean~=nil then return boolean end
    local number=public(raw,"number")
    if number==1 then return true elseif number==0 then return false end
    return nil
end
function E.distance(unit,radius)
    if call(UnitExists,"boolean",unit)~=true then return nil,nil end
    if unit=="target" and type(UnitDistanceSquared)=="function" then
        local ok,raw,checked=pcall(UnitDistanceSquared,unit)
        local squared=ok and public(raw,"number")
        local valid=ok and public(checked,"boolean")
        if valid==true and squared and squared>=0 and squared<math.huge then
            local distance=math.sqrt(squared)
            if distance>40 then return 40,62 end
            return math.floor(distance),math.ceil(distance)
        end
    end
    if call(UnitIsUnit,"boolean",unit,"player")~=false or call(UnitIsDeadOrGhost,"boolean",unit)~=false then return nil,nil end
    if call(UnitCanAttack,"boolean","player",unit)~=true then return nil,nil end
    prepare()
    local low,high,known=0,nil,false
    for _,row in ipairs(probes) do if not radius or row[1]==radius then
        for i=2,#row do
            local value=rangeValue(row[i],unit)
            if value==true then high=math.min(high or row[1],row[1]); known=true
            elseif value==false then low=math.max(low,row[1]); known=true end
        end
    end end
    if not known or (high and low>=high) then return nil,nil end
    return low,high or 62
end
function E.count(radius)
    local fn=C_NamePlate and C_NamePlate.GetNamePlates
    local plates=call(fn,"table")
    if not plates then return nil,nil end
    local ok,rawSize=pcall(function() return #plates end)
    local size=ok and public(rawSize,"number")
    if not size or size<0 or size>40 or size%1~=0 then return nil,nil end
    local lower,upper,seen=0,0,{}
    for i=1,size do
        local got,raw=pcall(function() return plates[i] end)
        local plate=got and public(raw,"table")
        local tokens={}; local bad=false
        local function accept(value)
            if type(issecretvalue)~="function" then bad=true; return end
            local ok,secret=pcall(issecretvalue,value)
            if not ok or secret~=false then bad=true; return end
            if value==nil then return end
            local s=public(value,"string")
            if s then tokens[s]=true else bad=true end
        end
        if plate then
            for _,field in ipairs({"namePlateUnitToken","unitToken"}) do
                local success,rawValue=pcall(function() return plate[field] end)
                if success then accept(rawValue) else bad=true end
            end
            local okFrame,frame=pcall(function() return plate.UnitFrame end)
            frame=okFrame and public(frame,"table")
            if frame then local success,rawValue=pcall(function() return frame.unit end); if success then accept(rawValue) end end
            local okMethod,rawMethod=pcall(function() return plate.GetUnit end)
            local method=okMethod and public(rawMethod,"function")
            if method then local success,rawValue=pcall(method,plate); if success then accept(rawValue) else bad=true end end
        end
        local token,conflict
        for value in pairs(tokens) do if token and token~=value then conflict=true else token=value end end
        if conflict or bad then token=nil end
        if token and C_NamePlate and type(C_NamePlate.GetNamePlateForUnit)=="function" then
            local match=call(C_NamePlate.GetNamePlateForUnit,"table",token)
            if not match or match~=plate then token=nil end
        end
        local uncertain=not token or not token:match("^nameplate%d+$") or seen[token]
        if not uncertain then
            seen[token]=true
            local visible
            local okMethod,rawMethod=pcall(function() return plate.IsVisible end)
            local method=okMethod and public(rawMethod,"function")
            if method then visible=call(method,"boolean",plate) end
            if visible==nil then uncertain=true
            elseif visible then
                local exists=call(UnitExists,"boolean",token)
                local attack=call(UnitCanAttack,"boolean","player",token)
                local dead=call(UnitIsDeadOrGhost,"boolean",token)
                if exists==nil or attack==nil or dead==nil then uncertain=true
                elseif exists and attack and not dead then
                    if not radius then lower=lower+1; upper=upper+1
                    else
                        local low,high=E.distance(token,radius)
                        if high and high~=62 and high<=radius then lower=lower+1; upper=upper+1
                        elseif not low or low<radius then uncertain=true end
                    end
                end
            end
        end
        if uncertain then upper=upper+1 end
    end
    return lower,upper
end
local kinds={["野兽"]=1,["龙类"]=2,["恶魔"]=3,["元素生物"]=4,["巨人"]=5,["亡灵"]=6,["人型生物"]=7,["小动物"]=8,["机械"]=9,["未指定"]=10,["图腾"]=11,["非战斗宠物"]=12,["气体云雾"]=13,["可畏之物"]=14}
local ranks={normal=0,rare=1,elite=2,rareelite=3,worldboss=4,minus=5,trivial=6}
local function tri(value) if value==true then return 1 elseif value==false then return 0 else return 2 end end
function E.targetDetails()
    if call(UnitExists,"boolean","target")~=true then return 4095 end
    local rank=call(UnitClassification,"string","target")
    local kind=call(UnitCreatureType,"string","target")
    local player=tri(call(UnitIsPlayer,"boolean","target"))
    local dead=tri(call(UnitIsDeadOrGhost,"boolean","target"))
    return (ranks[rank] or 15)*256+(kinds[kind] or 15)*16+player*4+dead
end
function E.currentAction()
    if type(UnitCastingInfo)~="function" or type(UnitChannelInfo)~="function" then return 4095 end
    local a={pcall(UnitCastingInfo,"player")}; local b={pcall(UnitChannelInfo,"player")}
    if not a[1] or not b[1] then return 4095 end
    local id=public(a[10],"number") or public(b[9],"number")
    if id and id>=1 and id<=16777215 and id%1==0 then
        local catalog=lab.ActionCatalog
        if not catalog or not catalog.available then return 4095 end
        for i,row in ipairs(catalog.rows) do if row.id==id then return i end end
        return 254
    end
    local function publiclyAbsent(v)
        if type(issecretvalue)~="function" then return false end
        local ok,secret=pcall(issecretvalue,v)
        return ok and secret==false and v==nil
    end
    if publiclyAbsent(a[2]) and publiclyAbsent(b[2]) then return 0 end
    return 4095
end
local function bounds(a,b)
    if a==nil or b==nil or a<0 or a>63 or b<0 or b>63 then return 4095 end
    return a*64+b
end
local function tricode(value) if value==true then return 1 elseif value==false then return 0 else return 2 end end
function E.page(page)
    if page==0 then return ({none=0,self=1,enemy=2,friendly=3,neutral=4})[E.target()] or 4095 end
    if page==1 then return E.targetDetails() end
    if page==2 then return bounds(E.distance("target")) end
    if page==3 then return bounds(E.count()) end
    if page>=4 and page<=9 then return bounds(E.count(({5,10,20,25,30,35})[page-3])) end
    if page==10 then local a,b,c=E.control(); return tricode(a)*16+tricode(b)*4+tricode(c) end
    if page==11 then
        if call(UnitExists,"boolean","target")~=true then return 4095 end
        local level=call(UnitLevel,"number","target")
        if level==-1 then return 255 end
        if level and level>=1 and level<=254 and level%1==0 then return level end
        return 4095
    end
    if page==12 then
        if call(UnitExists,"boolean","target")~=true then return 4095 end
        local reaction=call(UnitReaction,"number","target","player")
        if not reaction or reaction<1 or reaction>8 or reaction%1~=0 then reaction=15 end
        return reaction*64+tri(call(UnitPlayerControlled,"boolean","target"))*16+tri(call(UnitIsPVP,"boolean","target"))*4+tri(call(UnitIsTapDenied,"boolean","target"))
    end
    if page==13 then
        if call(UnitExists,"boolean","target")~=true then return 4095 end
        local classID
        if type(UnitClass)=="function" then
            local ok,_,_,raw=pcall(UnitClass,"target")
            if ok then classID=public(raw,"number") end
        end
        if not classID or classID<1 or classID>13 or classID%1~=0 then classID=63 end
        return classID*16+tri(call(UnitIsOtherPlayersPet,"boolean","target"))*4+tri(call(UnitIsWildBattlePet,"boolean","target"))
    end
    if page==14 then return E.currentAction() end
    return 4095
end
