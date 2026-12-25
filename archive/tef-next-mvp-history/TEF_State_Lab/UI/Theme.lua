local _,lab=...
local T={}; lab.UITheme=T
local backdrop={bgFile="Interface\\Buttons\\WHITE8X8",edgeFile="Interface\\Buttons\\WHITE8X8",edgeSize=1}
-- 配色对齐原版 TEF Studio（UIComponents.lua 的 theme 表）：深蓝黑面板、冷白蓝文字、
-- 青绿焦点；仅为呈现层 token，不改变任何状态判定、Secret 规范化或门禁语义。
local colors={
 panel={0.055,0.075,0.105,0.98}, border={0.24,0.30,0.39,1},
 button={0.10,0.15,0.22,1}, hover={0.14,0.20,0.28,1},
 selected={0.18,0.34,0.42,1}, accent={0.25,0.90,0.80,1},
 input={0.025,0.035,0.055,1}, text={0.94,0.96,1.00,1},
}
T.colors=colors
-- 状态语义色沿用原版 statusColors：就绪绿/未知琥珀/阻断红/禁用灰。
-- 形状与文字仍是主编码，颜色只作辅助通道。
colors.status={ready={0.35,0.82,0.55,1},unknown={0.96,0.76,0.36,1},
 blocked={0.94,0.40,0.42,1},disabled={0.70,0.76,0.84,1},visual={0.86,0.65,0.50,1}}
-- 字体层级与原版一致：正文14/辅助12/小节16/页标题18/窗口标题20，控件高28、间距8/24。
T.font={body=14,hint=12,section=16,page=18,title=20,controlHeight=28,spaceInline=8,spaceSection=24}
function T.panel(frame)
 frame:SetBackdrop(backdrop)
 frame:SetBackdropColor(unpack(colors.panel))
 frame:SetBackdropBorderColor(unpack(colors.border))
end
local function paint(button,hover)
 local color=button._selected and colors.selected or (hover and colors.hover or colors.button)
 button:SetBackdropColor(unpack(color))
 local edge=button._selected and colors.accent or colors.border
 button:SetBackdropBorderColor(unpack(edge))
end
function T.button(parent,text,x,y,width,fn)
 local b=CreateFrame("Button",nil,parent,"BackdropTemplate")
 b:SetSize(width,28); b:SetPoint("TOPLEFT",x,y)
 b:SetBackdrop(backdrop)
 local title=b:CreateFontString(nil,"OVERLAY","GameFontHighlight")
 title:SetAllPoints(b); title:SetJustifyH("CENTER"); title:SetJustifyV("MIDDLE")
 title:SetWordWrap(false)
 title:SetTextColor(unpack(colors.text)); b:SetFontString(title); b:SetText(text)
 b:SetScript("OnEnter",function(self) paint(self,true) end)
 b:SetScript("OnLeave",function(self) paint(self,false) end)
 b:SetScript("OnClick",fn); paint(b,false)
 return b
end
function T.select(button,selected)
 button._selected=selected==true; paint(button,false)
end
function T.input(parent,x,y,width)
 local e=CreateFrame("EditBox",nil,parent,"BackdropTemplate")
 e:SetSize(width,28); e:SetPoint("TOPLEFT",x,y); e:SetBackdrop(backdrop)
 e:SetBackdropColor(unpack(colors.input)); e:SetBackdropBorderColor(unpack(colors.border))
 if GameFontHighlight then e:SetFontObject(GameFontHighlight) end
 e:SetTextInsets(8,8,0,0); e:SetAutoFocus(false)
 e:SetScript("OnEditFocusGained",function(self) self:SetBackdropBorderColor(unpack(colors.accent)) end)
 e:SetScript("OnEditFocusLost",function(self) self:SetBackdropBorderColor(unpack(colors.border)) end)
 return e
end
