local _,lab=...
local T={}; lab.UITheme=T
local backdrop={bgFile="Interface\\Buttons\\WHITE8X8",edgeFile="Interface\\Buttons\\WHITE8X8",edgeSize=1}
local colors={
 panel={0.069,0.058,0.047,0.98}, border={0.48,0.42,0.37,1},
 button={0.12,0.105,0.09,1}, hover={0.20,0.17,0.14,1},
 selected={0.30,0.23,0.17,1}, accent={0.86,0.65,0.50,1},
 input={0.055,0.048,0.042,1}, text={0.93,0.91,0.88,1},
}
T.colors=colors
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
