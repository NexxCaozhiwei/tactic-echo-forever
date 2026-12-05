local _,lab=...
local M={revision=nil,cdmRevision=nil,reason="资源索引尚未刷新"}; lab.Format10Assets=M
function M.update()
 local actions=lab.ActionCatalog
 if not actions or not actions.available or not lab.AssetCatalog or not lab.CDMCatalog then
  M.reason="动作或 CDM 目录尚未就绪"; return false
 end
 if M.revision==actions.revision and M.cdmRevision==lab.CDMCatalog.revision and not lab.CDMCatalog.dirty then return true end
 local cdm=lab.CDMCatalog.discover()
 local ok,result=lab.AssetCatalog.export(TEF10DB,actions,cdm)
 if not ok then M.reason=result or "资源索引更新失败"; return false end
 M.revision=actions.revision; M.cdmRevision=lab.CDMCatalog.revision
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
