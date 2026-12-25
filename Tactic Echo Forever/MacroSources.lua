local _,lab=...
-- 实验目录仿照正式 ActionSources，只确认公开的宏代表技能，不授权输入。
local M={}; lab.MacroSources=M
local function public(v,kind)
    if type(issecretvalue)~="function" then return nil end
    local ok,secret=pcall(issecretvalue,v)
    if not ok or secret~=false or type(v)~=kind then return nil end
    return v
end
local function id(v)
    v=public(v,"number")
    if v and v>=1 and v<=16777215 and v%1==0 then return v end
end
local function count(v)
    v=public(v,"number")
    if v and v>=0 and v<=256 and v%1==0 then return v end
end
local function spellName(spell)
    if type(C_Spell)~="table" or type(C_Spell.GetSpellInfo)~="function" then return nil end
    local ok,raw=pcall(C_Spell.GetSpellInfo,spell)
    local info=ok and public(raw,"table")
    if not info then return nil end
    local success,name,identity=pcall(function() return info.name,info.spellID end)
    if success and id(identity)==spell then return public(name,"string") end
end
local function trim(s) return s:match("^%s*(.-)%s*$") end
local function references(body,spell)
    local name=spellName(spell)
    for line in body:gmatch("[^\r\n]+") do
        local command,args=line:match("^%s*/(%a+)%s*(.*)$")
        command=command and command:lower()
        if command=="startattack" and spell==6603 then return true end
        if command=="cast" or command=="use" or command=="castsequence" or command=="castrandom" then
            args=args:gsub("%b[]",""):gsub("reset=[^%s]+%s*","")
            for raw in args:gmatch("[^;,]+") do
                local token=trim(raw)
                local item=command=="use" and (token:match("^%d+$") or token:match("^item:"))
                if not item and (token==tostring(spell) or token=="spell:"..spell or (name and token==name)) then return true end
                local base=token:match("^(.-)%s*%([^()]+%)$")
                if name and base and trim(base)==name then return true end
            end
        end
    end
    return false
end
function M:begin()
    self.rows={}; self.catalog=nil; self.layout=nil
    if type(GetNumMacros)~="function" then return end
    local ok,a,c=pcall(GetNumMacros)
    a=ok and count(a); c=ok and count(c)
    local raw=MAX_ACCOUNT_MACROS
    local checked,secret=pcall(issecretvalue,raw)
    local limit=checked and secret==false and (raw==nil and 120 or count(raw))
    if a and c and limit and limit>=a and a+c<=256 and limit+c<=256 then self.layout={account=a,character=c,limit=limit} end
end
function M:index(index)
    local l=self.layout
    return index and l and (index<=l.account or (index>l.limit and index<=l.limit+l.character))
end
function M:read(index)
    if not self:index(index) or type(GetMacroInfo)~="function" or type(GetMacroSpell)~="function" then return nil end
    if self.rows[index]~=nil then return self.rows[index] or nil end
    local ok,n,_,b=pcall(GetMacroInfo,index)
    local name=ok and public(n,"string"); local body=ok and public(b,"string")
    local got,one,__,three=pcall(GetMacroSpell,index)
    local first=got and id(one); local third=got and id(three)
    local spell=first or third
    local result
    if name and #name>0 and #name<=128 and body and #body>0 and #body<=4096 and spell and not (first and third and first~=third) and references(body,spell) then
        result={id=spell,macroID=index,name=name,body=body}
    end
    self.rows[index]=result or false
    return result
end
function M:resolve(slot,rawID)
    local action=id(rawID); if not action or not self.layout then return nil end
    local label
    if type(GetActionText)=="function" then local ok,v=pcall(GetActionText,slot); label=ok and public(v,"string") end
    if self:index(action) then
        local row=self:read(action)
        if row and (type(GetActionText)~="function" or (label and label==row.name)) then return row end
    end
    if not label or #label==0 or #label>128 then return nil end
    if not self.catalog then
        self.catalog={}
        for i=1,self.layout.account do local row=self:read(i); if row then self.catalog[#self.catalog+1]=row end end
        for i=self.layout.limit+1,self.layout.limit+self.layout.character do local row=self:read(i); if row then self.catalog[#self.catalog+1]=row end end
    end
    local named=false
    for _,row in ipairs(self.catalog) do if row.name==label then named=true; break end end
    local display=spellName(action); local selected
    for _,row in ipairs(self.catalog) do
        if row.id==action and ((named and row.name==label) or (not named and label==display)) then
            if selected then return nil end
            selected=row
        end
    end
    return selected
end
