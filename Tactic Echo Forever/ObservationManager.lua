local _, lab = ...
-- 观察配置读取入口；其余增删改由 CharacterProfile 与 ObservationValidator 直接完成。
local M={}; lab.ObservationManager=M
function M.read(db,class) return lab.ProfileManager.read(db,class) end
