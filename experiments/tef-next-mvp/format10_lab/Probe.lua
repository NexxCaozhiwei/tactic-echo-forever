-- 独立模拟帧；不得与现有实验信号源同时显示。
local _,lab=...
local frame=CreateFrame("Frame",nil,UIParent)
frame:SetFrameStrata("TOOLTIP"); frame:EnableMouse(false); frame:Hide()
local cells,previous={},{}
local session=math.random(1,2147483647)
local sequence,elapsed=0,0
local function geometry()
 if type(issecretvalue)~="function" or not PixelUtil or type(PixelUtil.GetPixelToUIUnitFactor)~="function" then return nil end
 local ok,factor=pcall(PixelUtil.GetPixelToUIUnitFactor)
 local good,scale=pcall(UIParent.GetEffectiveScale,UIParent)
 if not ok or not good then return nil end
 local a,sa=pcall(issecretvalue,factor); local b,sb=pcall(issecretvalue,scale)
 if not a or not b or sa~=false or sb~=false or type(factor)~="number" or type(scale)~="number" or factor<=0 or scale<=0 then return nil end
 return factor/scale
end
local function legacyLoaded()
 local fn=C_AddOns and C_AddOns.IsAddOnLoaded or IsAddOnLoaded
 if type(fn)~="function" then return nil end
 local ok,value=pcall(fn,"TEF_State_Lab")
 if not ok or type(issecretvalue)~="function" then return nil end
 local checked,secret=pcall(issecretvalue,value)
 if not checked or secret~=false or type(value)~="boolean" then return nil end
 return value
end
local function stop(message)
 frame:Hide(); frame:SetScript("OnUpdate",nil)
 if message then print("TEF Format 10："..message) end
end
local function start()
 if legacyLoaded()~=false then stop("旧实验插件仍加载或状态未知；请先关闭旧实验插件并重载。") return end
 local units=geometry()
 if not units then stop("无法确认像素缩放。") return end
 local cell=3*units
 frame:ClearAllPoints(); frame:SetPoint("TOPLEFT",UIParent,"TOPLEFT",16*units,-128*units)
 frame:SetSize(160*cell,16*cell)
 for i=0,2559 do
  local t=cells[i+1] or frame:CreateTexture(nil,"ARTWORK"); cells[i+1]=t
  t:ClearAllPoints(); t:SetPoint("TOPLEFT",frame,"TOPLEFT",(i%160)*cell,-math.floor(i/160)*cell); t:SetSize(cell,cell)
 end
 local payload={}; for i=1,2560 do payload[i]=(i-1)%256 end
 frame:SetScript("OnUpdate",function(_,dt)
  if legacyLoaded()~=false then stop("检测到旧实验插件，已停止。") return end
  elapsed=elapsed+dt; if elapsed<0.05 then return end; elapsed=0
  sequence=sequence+1
  if sequence>4294967295 then stop("序号耗尽，请重新开始。") return end
  local bytes=lab.Format10Codec.encode(payload,session,sequence,1,0,3)
  if not bytes then stop("模拟帧编码失败。") return end
  for i=1,2560 do
   local value=bytes[i]
   if previous[i]~=value then
    local r,g,b
    if lab.Format10Codec.visual[i-1] then r,g,b=121,147,119 else r,g,b=lab.Format10Codec.color(value) end
    cells[i]:SetColorTexture(r/255,g/255,b/255,1); previous[i]=value
   end
  end
 end)
 frame:Show(); print("TEF Format 10：模拟帧已显示，不包含真实状态或输入。")
end
SLASH_TEFFORMAT10PROBE1="/tef10probe"
SlashCmdList.TEFFORMAT10PROBE=function(message)
 if message=="start" then start() elseif message=="stop" then stop("已关闭。") else print("TEF Format 10：/tef10probe start 或 stop；仅模拟帧。") end
end
frame:RegisterEvent("PLAYER_LOGIN")
frame:SetScript("OnEvent",function(_,event) if event=="PLAYER_LOGIN" then start() end end)
