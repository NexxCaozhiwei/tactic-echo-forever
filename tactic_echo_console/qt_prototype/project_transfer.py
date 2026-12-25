"""Qt 工作台方案文件、导入导出与分享码交互。"""
import copy
from pathlib import Path
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox, QDialog, QVBoxLayout, QLabel, QPlainTextEdit, QDialogButtonBox, QProgressDialog
from workspace_context import discover_configs, game_roots
from plan_exchange import dumps as export_pack, loads as import_pack, bundle_from_db, apply_bundle, MAX_BYTES
from plan_model import sequence
from tef_share import dumps as dump_code, loads as load_code, validate_plan, validate_policy, validate_bundle

class ProjectTransferActions:
    def import_workspace(self):
        if not self.guard(): return
        path,_=QFileDialog.getOpenFileName(self,'只读导入 Tk 工作区','','工作区 (*.json)')
        if path:
            try: self.workspace.import_workspace(path); self.history.clear(); self.future.clear(); self.refresh_plans()
            except (ValueError,OSError,TypeError) as e: QMessageBox.warning(self,'导入失败',str(e))
    def import_tef(self):
        if not self.guard(): return
        path,_=QFileDialog.getOpenFileName(self,'只读导入原版配置','','配置 (*.lua)')
        if path: self._import_tef_path(path)
    def choose_game_root(self):
        path=QFileDialog.getExistingDirectory(self,'选择《魔兽世界》游戏目录',self.game_root or str(Path.home()))
        if path:
            self.game_root=path; self.settings.setValue('game/root',path); valid=self.assets.set_game_root(path)
            self.assets.load_probe_data()
            self.statusBar().showMessage('游戏目录已保存并验证 Forever 客户端。' if valid else '游戏目录已保存；产品或 Build 尚不能确认。',6000)
    def import_original(self):
        if not self.guard(): return
        try: candidates=discover_configs(game_roots(self.game_root or None))
        except (OSError,ValueError,TypeError) as exc:
            QMessageBox.warning(self,'查找配置失败',str(exc)); return
        if len(candidates)==1: path=str(candidates[0])
        else:
            if candidates: QMessageBox.information(self,'发现多个账户','找到 '+str(len(candidates))+' 个原版配置，请选择要导入的账户。')
            initial=str(candidates[0].parent) if candidates else ''
            path,_=QFileDialog.getOpenFileName(self,'选择原版 TEF_DB 文件',initial,'原版配置 (*.lua)')
        if path: self._import_tef_path(path)
        elif not candidates: self.statusBar().showMessage('未自动发现 TEF_DB；可手动选择配置或设置游戏目录。',6000)
    def _import_tef_path(self,path):
        try: self.workspace.import_tef(path); self.history.clear(); self.future.clear(); self.refresh_plans(); self.statusBar().showMessage('已只读导入原版 TEF_DB；请另存为 Qt 独立工作区。',7000)
        except (ValueError,OSError,TypeError) as e: QMessageBox.warning(self,'导入失败',str(e))
    def save(self):
        prepare=getattr(self,'prepare_workspace_save',None)
        finish=getattr(self,'finish_workspace_save',None)
        transition=prepare() if callable(prepare) else None
        saved=False
        try:
            # 保存按钮可能在 QDoubleSpinBox 通过箭头步进后直接触发；
            # 先收尾人工内置 CD 编辑，避免控件值尚未进入工作区草稿。
            commit_cd=getattr(self,'commit_cd',None)
            if callable(commit_cd): commit_cd()
            self.workspace.save(); saved=True; self.refresh_rows()
            self.statusBar().showMessage('已保存 Qt 独立工作区',5000)
        except (ValueError,OSError,TypeError) as e: QMessageBox.warning(self,'保存失败',str(e))
        finally:
            if callable(finish): finish(transition,saved)
    def load_assets(self):
        path,_=QFileDialog.getOpenFileName(self,'选择实验资源清单','','Lua 配置 (*.lua)')
        if path: self.assets.load_manifest(path); self.statusBar().showMessage('正在后台读取资源清单…')
    def convert_asset(self):
        file_id,ok=QInputDialog.getInt(self,'本地资源转换','输入公开 FileDataID：',1,1,2147483647)
        if not ok: return
        path,_=QFileDialog.getOpenFileName(self,'选择已提取的 BLP 文件','','BLP 图片 (*.blp)')
        if path: self.assets.convert(path,file_id); self.statusBar().showMessage('正在后台转换本地图标…')
    def sync_spellbook_snapshot(self):
        if not self.game_root:
            QMessageBox.information(self,'尚未设置游戏目录','请先在“文件”菜单选择 Forever 游戏目录。'); return
        self.assets.load_probe_data(); self.statusBar().showMessage('正在查找本插件法术书快照与公开资源目录…',6000)
    def choose_casc_tool(self):
        current=self.settings.value('assets/cascTool','')
        path,_=QFileDialog.getOpenFileName(self,'选择本地 CASCConsole 1.0.240',current,'CASCConsole (CASCConsole.exe)')
        if path:
            self.settings.setValue('assets/cascTool',path); self.settings.sync(); self.statusBar().showMessage('已保存本地 CASCConsole 路径。',5000)
    def sync_missing_resources(self):
        if self.resource_progress is not None:
            self.resource_progress.show();self.resource_progress.raise_();return
        tool=self.settings.value('assets/cascTool','')
        bundled=Path(__import__('sys').executable).resolve().parent/'tools'/'CASCConsole'/'CASCConsole.exe'
        if (not tool or not Path(tool).is_file()) and bundled.is_file(): tool=str(bundled)
        if not tool or not Path(tool).is_file():
            QMessageBox.information(self,'需要 CASCConsole','请选择已验证的 CASCConsole 1.0.240。'); self.choose_casc_tool()
            tool=self.settings.value('assets/cascTool','')
        if not tool or not Path(tool).is_file(): return
        from PySide6.QtCore import Qt
        # 进度窗口必须先于 sync_resources 建立：sync_resources 会同步发出
        # “等待目录”进度，窗口晚建会让首个进度被丢弃、进度条停在 0%。
        progress=QProgressDialog('正在准备资源清单…','取消',0,100,self)
        progress.setWindowTitle('本地资源同步')
        progress.setWindowModality(Qt.WindowModality.NonModal)
        progress.setAutoClose(False); progress.setAutoReset(False)
        progress.canceled.connect(self.cancel_resource_sync)
        self.resource_progress=progress
        try:
            self.assets.sync_resources(tool)
            progress.show()
        except (ValueError,OSError,RuntimeError) as exc:
            self.resource_progress=None; progress.deleteLater()
            QMessageBox.warning(self,'无法同步资源',str(exc))
    def cancel_resource_sync(self):
        queued=self.assets.cancel_sync(); self.statusBar().showMessage('排队的资源同步已取消。' if queued else '正在取消资源同步…',5000)
    def export_pack(self):
        if self.workspace.data is None: return
        try:
            content=export_pack('all',bundle_from_db(self.workspace.data)); path,_=QFileDialog.getSaveFileName(self,'导出方案包','','方案包 (*.json)')
            if path: Path(path).write_text(content,encoding='utf8')
        except (ValueError,OSError,TypeError) as e: QMessageBox.warning(self,'导出失败',str(e))
    def export_one(self):
        if not self.selected: return
        try:
            kind,cls,scene,rows=self.selected
            content=export_pack('plan',rows,{'source':kind,'class':cls,'scene':scene})
            path,_=QFileDialog.getSaveFileName(self,'导出当前方案','','方案包 (*.json)')
            if path: Path(path).write_text(content,encoding='utf8')
        except (ValueError,OSError,TypeError) as e: QMessageBox.warning(self,'导出失败',str(e))
    def import_pack(self):
        if self.workspace.data is None: QMessageBox.warning(self,'无法导入','请先导入已有工作区作为目标。'); return
        path,_=QFileDialog.getOpenFileName(self,'导入方案包','','方案包 (*.json)')
        if not path: return
        try:
            source=Path(path)
            if source.stat().st_size>MAX_BYTES: raise ValueError('方案包过大')
            kind,metadata,data=import_pack(source.read_text(encoding='utf-8-sig'))
            if kind=='all':
                merged=apply_bundle(self.workspace.data,data)
                self.checkpoint(); self.workspace.data=merged; self.refresh_plans()
            else:
                if not self.selected: raise ValueError('请选择目标方案')
                source_name,cls,scene,rows=self.selected
                if metadata.get('source')!=source_name or metadata.get('class')!=cls: raise ValueError('方案类型或职业不匹配')
                sequence(data,16); self.checkpoint(); rows.clear(); rows.update(copy.deepcopy(data)); self.refresh_rows()
        except (ValueError,OSError,TypeError) as e: QMessageBox.warning(self,'导入失败',str(e))
    def share_dialog(self,title,code='',editable=False):
        dialog=QDialog(self); dialog.setWindowTitle(title); dialog.resize(700,420); layout=QVBoxLayout(dialog)
        layout.addWidget(QLabel('分享码使用原版格式；未知字段不能无损转换时请使用 JSON 整包。'))
        text=QPlainTextEdit(); text.setPlainText(code); text.setReadOnly(not editable); layout.addWidget(text)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
        return text.toPlainText() if dialog.exec()==QDialog.DialogCode.Accepted else None
    def export_share_plan(self):
        if not self.selected: return
        try:
            kind,cls,scene,rows=self.selected
            if kind not in ('列表循环','优先级推荐'): raise ValueError('当前类型不支持单方案分享码')
            source='manual' if kind=='列表循环' else 'apl'
            names=(self.workspace.data.get('planNames') or {}).get(cls.split(':')[0],{}).get(source,{})
            name=names.get(scene) or {'single':'方案一','multi':'方案二','third':'方案三'}.get(scene,'方案')
            value={'schema':1,'class':cls.split(':')[0],'source':source,'name':name,'rows':copy.deepcopy(rows)}
            self.share_dialog('方案分享码',dump_code('TEFPLAN',validate_plan(value)))
        except (ValueError,TypeError,KeyError,RecursionError) as exc: QMessageBox.warning(self,'分享码不可用',str(exc))
    def export_share_policy(self):
        path,row=self.selected_row()
        if not self.selected or not row: return
        try:
            value={'schema':1,'class':self.selected[1].split(':')[0],'strategies':copy.deepcopy(row.get('strategies') or {})}
            self.share_dialog('策略分享码',dump_code('TEFPOLICY',validate_policy(value)))
        except (ValueError,TypeError,KeyError,RecursionError) as exc: QMessageBox.warning(self,'分享码不可用',str(exc))
    def make_bundle(self,cls):
        name=cls.split(':')[0]; db=self.workspace.data
        manual=(db.get('classProfiles') or {}).get(name+':base') or {}
        apl=((db.get('apl') or {}).get('custom') or {}).get(name) or {}
        if not isinstance(manual,dict) or not isinstance(apl,dict): raise ValueError('方案结构未知')
        names=(db.get('planNames') or {}).get(name,{})
        if not isinstance(names,dict): raise ValueError('方案名称结构未知')
        result={'schema':1,'class':name,'plans':{'manual':{},'apl':{}}}
        for source,group in (('manual',manual),('apl',apl)):
            source_names=names.get(source,{})
            if not isinstance(source_names,dict): raise ValueError('方案名称结构未知')
            for scene in ('single','multi','third'):
                result['plans'][source][scene]={'schema':1,'class':name,'source':source,
                    'name':source_names.get(scene) or {'single':'方案一','multi':'方案二','third':'方案三'}[scene],
                    'rows':copy.deepcopy(group.get(scene,{}) or {})}
        maintenance=(db.get('maintenance') or {}).get(name)
        if maintenance is not None:
            if not isinstance(maintenance,dict) or not isinstance(maintenance.get('rows'),dict): raise ValueError('增益与紧急格式未知')
            result['schema']=2; result['maintenance']={'rows':copy.deepcopy(maintenance['rows'])}
        return validate_bundle(result)
    def export_share_bundle(self):
        if not self.selected: return
        try: self.share_dialog('职业分享码',dump_code('TEFBUNDLE',self.make_bundle(self.selected[1])))
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError) as exc: QMessageBox.warning(self,'分享码不可用',str(exc))
    def import_share(self):
        if not self.selected: return
        code=self.share_dialog('导入分享码',editable=True)
        if code is None: return
        try:
            tag,value=load_code(code); kind,cls,scene,rows=self.selected
            if value.get('class')!=cls.split(':')[0]: raise ValueError('分享码职业与目标不一致')
            if tag=='TEFPLAN':
                validate_plan(value); source='manual' if kind=='列表循环' else 'apl' if kind=='优先级推荐' else None
                if value['source']!=source: raise ValueError('分享码类型与目标不一致')
                names_root=self.workspace.data.get('planNames',{})
                if not isinstance(names_root,dict) or not isinstance(names_root.get(cls.split(':')[0],{}),dict) or not isinstance(names_root.get(cls.split(':')[0],{}).get(source,{}),dict): raise ValueError('方案名称配置格式未知')
                self.checkpoint(); rows.clear(); rows.update(copy.deepcopy(value['rows']))
                names=self.workspace.data.setdefault('planNames',{}).setdefault(cls.split(':')[0],{}).setdefault(source,{})
                names[scene]=value['name']; self.refresh_rows()
            elif tag=='TEFPOLICY':
                validate_policy(value); self.save_strategies(copy.deepcopy(value['strategies']))
            elif tag=='TEFBUNDLE':
                validate_bundle(value); name=cls.split(':')[0]; db=copy.deepcopy(self.workspace.data)
                manual=db.setdefault('classProfiles',{}).setdefault(name+':base',{})
                apl=db.setdefault('apl',{}).setdefault('custom',{}).setdefault(name,{})
                names=db.setdefault('planNames',{}).setdefault(name,{})
                if not all(isinstance(v,dict) for v in (manual,apl,names)): raise ValueError('目标方案结构未知')
                for source,target in (('manual',manual),('apl',apl)):
                    named=names.setdefault(source,{})
                    if not isinstance(named,dict): raise ValueError('目标方案名称结构未知')
                    for slot,plan in value['plans'][source].items(): target[slot]=copy.deepcopy(plan['rows']); named[slot]=plan['name']
                if value['schema']==2:
                    maintenance=db.setdefault('maintenance',{}).setdefault(name,{})
                    if not isinstance(maintenance,dict): raise ValueError('目标增益配置结构未知')
                    maintenance['rows']=copy.deepcopy(value['maintenance']['rows'])
                self.checkpoint(); self.workspace.data=db; self.refresh_plans()
            else: raise ValueError('分享码类型未知')
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError) as exc: QMessageBox.warning(self,'导入失败',str(exc))
