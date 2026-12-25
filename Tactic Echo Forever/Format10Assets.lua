local _,lab=...
local M={revision=nil,cdmRevision=nil,spellbookRevision=nil,planRevision=nil,autoAttackRevision=nil,reason="资源索引尚未刷新"}; lab.Format10Assets=M
function M.update()
 local actions=lab.ActionCatalog
 if not lab.AssetCatalog or not lab.CDMCatalog then M.reason="资源或 CDM 模块尚未就绪"; return false end
 local spellbook=lab.SpellbookCatalog
 local plan=lab.ActiveObservationPlan and lab.ActiveObservationPlan.current(TEF10DB)
 local planRevision=lab.ActiveObservationPlan and lab.ActiveObservationPlan.revision
 local autoRevision=lab.Format10AutoAttack and lab.Format10AutoAttack.revision
 if M.revision==(actions and actions.revision) and M.cdmRevision==lab.CDMCatalog.revision
   and M.spellbookRevision==(spellbook and spellbook.revision) and M.planRevision==planRevision
   and M.autoAttackRevision==autoRevision
   and not lab.CDMCatalog.dirty then return true end
 local cdm=lab.CDMCatalog.discover()
 local config=nil
 if lab.ConfigCatalog then config=lab.ConfigCatalog.collect(TEF_DB) end
 local ok,result=lab.AssetCatalog.export(TEF10DB,actions,cdm,spellbook,plan,config)
 if not ok then M.reason=result or "资源索引更新失败"; return false end
 M.revision=actions and actions.revision; M.cdmRevision=lab.CDMCatalog.revision
 M.spellbookRevision=spellbook and spellbook.revision; M.planRevision=planRevision
 M.autoAttackRevision=autoRevision
 M.reason=result.partial and "索引已更新；部分身份或图标仍未知" or "索引已更新"
 return true
end
function M.snapshot()
 local root=type(TEF10DB)=="table" and TEF10DB or nil
 local manifest=root and root.assetManifest
 local partial=true
 if type(manifest)=="table" then partial=manifest.partial==true end
 return {reason=M.reason,revision=M.revision,cdmRevision=M.cdmRevision,
  count=type(manifest)=="table" and type(manifest.entries)=="table" and #manifest.entries or 0,
  partial=partial,
  client=type(manifest)=="table" and manifest.client or nil}
end
