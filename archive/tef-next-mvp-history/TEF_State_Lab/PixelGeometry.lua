local _, lab = ...
local geometry = {}
lab.PixelGeometry = geometry
geometry.Layout = {matrixX=16, matrixY=128, matrixCell=3, colorX=16, colorY=140, colorCell=3}
geometry.Layout.colorColumns = 11

local function positive(value)
    if type(issecretvalue) ~= "function" then return nil end
    local ok, secret = pcall(issecretvalue, value)
    if not ok or secret ~= false then return nil end
    if type(value) ~= "number" or value ~= value or value <= 0 or value == math.huge then return nil end
    return value
end

-- 原生 PixelUtil 使用768/物理高度，而非仅按 GetEffectiveScale 相除。
-- 依据：Blizzard_SharedXML/PixelUtil.lua 的 GetPixelToUIUnitFactor。
function geometry.UIUnitsPerPixel()
    local ok, factor
    if PixelUtil and type(PixelUtil.GetPixelToUIUnitFactor) == "function" then
        ok, factor = pcall(PixelUtil.GetPixelToUIUnitFactor)
        factor = ok and positive(factor) or nil
    elseif type(GetPhysicalScreenSize) == "function" then
        local width, height
        ok, width, height = pcall(GetPhysicalScreenSize)
        height = ok and positive(height) or nil
        factor = height and 768 / height or nil
    end
    if not factor then return nil end
    local scale
    ok, scale = pcall(UIParent.GetEffectiveScale, UIParent)
    scale = ok and positive(scale) or nil
    if not scale then return nil end
    return factor / scale
end
