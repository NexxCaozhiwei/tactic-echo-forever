"""复用实验资源清单和本地 BLP 转换；文件读取在后台，图标只在主线程创建。"""
from pathlib import Path
import ctypes
import re
import sys
import json
import shutil
import os
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPixmap, QPixmapCache
from asset_manifest import discover_probe_data, discover_probe_manifests, discover_spellbook_snapshots, read_manifest
from blp_poc import convert_blp
from diagnostics import SessionLog
from .casc_resources import CascResourceService, cache_png_path, read_resource_index

# wowdev 公共名称表：interface/glues/charactercreate/ui-charactercreate-classes.blp。
CLASS_ATLAS_ID=131146
CLASS_ICON_CELLS={'WARRIOR':(0,0),'MAGE':(1,0),'ROGUE':(2,0),'DRUID':(3,0),
    'HUNTER':(0,1),'SHAMAN':(1,1),'PRIEST':(2,1),'WARLOCK':(3,1),
    'PALADIN':(0,2),'DEATHKNIGHT':(1,2),'MONK':(2,2),'DEMONHUNTER':(3,2),'EVOKER':(0,3)}

class _Signals(QObject):
    finished=Signal(str,object)
    failed=Signal(str,str)

class _Job(QRunnable):
    def __init__(self,kind,fn,args,signals): super().__init__(); self.kind=kind; self.fn=fn; self.args=args; self.signals=signals
    def run(self):
        try: self.signals.finished.emit(self.kind,self.fn(*self.args))
        except Exception as exc: self.signals.failed.emit(self.kind,str(exc))

class AssetService(QObject):
    changed=Signal()
    failed=Signal(str)
    manifest_loaded=Signal(str)
    spellbooks_ready=Signal(object)
    performance_ready=Signal(object)
    sync_progress=Signal(str,int,int,str)
    sync_finished=Signal(object)
    sync_failed=Signal(str)
    def __init__(self,root,parent=None):
        super().__init__(parent)
        self.resource_audit=SessionLog(Path(root)/'resource-audit',max_bytes=2*1024*1024)
        self._manifest_loads=0;self._queued_sync_tool=None
        self.base_cache=Path(root)/'resource-cache'
        if Path(root).name=='TEKNextQtWorkspace':
            repository=next((p.parent for p in Path(sys.executable).parents if p.name=='dist'),None) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[4]
            if repository and (repository/'experiments').is_dir():
                shared=repository/'local-data/resource-cache'
                if not shared.exists() and self.base_cache.exists(): shutil.copytree(self.base_cache,shared)
                self.base_cache=shared
        self.cache=self.base_cache/'unverified'; self.mapping={}; self.generation=0; self.pending=set(); self.missing=set()
        self.game_root=None; self.local_identity=None; self.manifest_identity=None; self.manifest=None; self.manifest_entries=[]; self.file_hashes={}; self.spellbook_catalogs=[]; self.performance_snapshots=[]
        self.pool=QThreadPool(self); self.pool.setMaxThreadCount(1); self.signals=_Signals(self)
        self.signals.finished.connect(self._finished); self.signals.failed.connect(self._job_failed)
        self.casc=CascResourceService(self.pool,self); self.casc.progress.connect(self.sync_progress); self.casc.finished.connect(self._sync_finished); self.casc.failed.connect(self._sync_failed)
    def load_manifest(self,path):
        self._manifest_loads+=1;self.pool.start(_Job('manifest',_load_manifest,(path,),self.signals))
    def convert(self,path,file_id): self.pool.start(_Job('convert',convert_blp,(path,self.cache,file_id),self.signals))
    @staticmethod
    def _read_client_identity(root):
        root=Path(root) if root else None
        if not root: return None
        directories=(root,root/'_forever_',root.parent,root.parent.parent)
        for directory in directories:
            flavor=directory/'.flavor.info'
            if not flavor.is_file(): continue
            try:
                lines=flavor.read_text(encoding='utf-8-sig').splitlines()
                names=[field.split('!',1)[0] for field in lines[0].split('|')] if lines else []
                values=lines[1].split('|') if len(lines)>1 else []
                product=dict(zip(names,values)).get('Product Flavor','').strip().lower()
                if not re.fullmatch(r'[a-z0-9._-]{1,32}',product): continue
                build=AssetService._read_executable_build(directory/'Wow.exe')
                if build is None:
                    build=AssetService._read_build_info(directory,product)
                return product,build
            except (OSError,UnicodeError,ValueError,TypeError):
                continue
        for directory in directories:
            info=directory/'.build.info'
            if not info.is_file(): continue
            try:
                lines=info.read_text(encoding='utf-8-sig').splitlines()
                if len(lines)<2: continue
                names=[field.split('!',1)[0] for field in lines[0].split('|')]
                product_column=names.index('Product'); version_column=names.index('Version')
                for line in lines[1:]:
                    values=line.split('|')
                    if max(product_column,version_column)>=len(values): continue
                    product=values[product_column].strip().lower(); version=values[version_column].strip()
                    if not re.fullmatch(r'[a-z0-9._-]{1,32}',product) or not re.fullmatch(r'[A-Za-z0-9._+-]{1,64}',version): continue
                    build=re.search(r'(\d+)$',version)
                    return product,build.group(1) if build else version
            except (OSError,UnicodeError,ValueError,TypeError):
                continue
        return None
    @staticmethod
    def _read_build_info(directory,expected_product):
        info=Path(directory)/'.build.info'
        if not info.is_file(): return None
        try:
            lines=info.read_text(encoding='utf-8-sig').splitlines()
            names=[field.split('!',1)[0] for field in lines[0].split('|')] if lines else []
            product_column=names.index('Product'); version_column=names.index('Version')
            for line in lines[1:]:
                values=line.split('|')
                if max(product_column,version_column)>=len(values): continue
                product=values[product_column].strip().lower(); version=values[version_column].strip()
                if product!=expected_product: continue
                match=re.search(r'(\d+)$',version)
                return match.group(1) if match else version
        except (OSError,UnicodeError,ValueError,TypeError):
            return None
        return None
    @staticmethod
    def _read_executable_build(path):
        path=Path(path)
        if sys.platform!='win32' or not path.is_file(): return None
        try:
            version=ctypes.WinDLL('version',use_last_error=True)
            size_call=version.GetFileVersionInfoSizeW
            size_call.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_uint32)]
            size_call.restype=ctypes.c_uint32
            handle=ctypes.c_uint32()
            size=size_call(str(path),ctypes.byref(handle))
            if not size or size>4*1024*1024: return None
            data=ctypes.create_string_buffer(size)
            read_call=version.GetFileVersionInfoW
            read_call.argtypes=[ctypes.c_wchar_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_void_p]
            read_call.restype=ctypes.c_int
            if not read_call(str(path),0,size,ctypes.cast(data,ctypes.c_void_p)): return None
            query_call=version.VerQueryValueW
            query_call.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(ctypes.c_uint32)]
            query_call.restype=ctypes.c_int
            pointer=ctypes.c_void_p(); length=ctypes.c_uint32()
            data_pointer=ctypes.cast(data,ctypes.c_void_p)
            if not query_call(data_pointer,'\\VarFileInfo\\Translation',ctypes.byref(pointer),ctypes.byref(length)) or length.value<4: return None
            translation=ctypes.cast(pointer,ctypes.POINTER(ctypes.c_uint16*2)).contents
            key='\\StringFileInfo\\%04x%04x\\FileVersion' % (translation[0],translation[1])
            if not query_call(data_pointer,key,ctypes.byref(pointer),ctypes.byref(length)) or not pointer.value: return None
            raw=ctypes.wstring_at(pointer.value)
            numbers=re.findall(r'\d+',raw)
            if len(numbers)<2 or any(len(part)>10 for part in numbers): return None
            return str(int(numbers[-1]))
        except (AttributeError,OSError,TypeError,ValueError,ctypes.ArgumentError):
            return None
    def _apply_identity(self,identity):
        self.cache=self.base_cache/(identity[0]+'/'+identity[1] if identity and identity[1] else identity[0]+'/unverified' if identity else 'unverified')
        self.cache.mkdir(parents=True,exist_ok=True)
        self.file_hashes=read_resource_index(self.cache,identity)
        self.generation+=1; self.pending.clear(); self.missing.clear()
        self.changed.emit()
    def set_game_root(self,root):
        self.game_root=Path(root) if root else None
        self.local_identity=self._read_client_identity(self.game_root)
        if self.manifest_identity and self.local_identity and self.manifest_identity!=self.local_identity:
            self.mapping={}; self.manifest=None; self.manifest_entries=[]; self.manifest_identity=None
            self._apply_identity(self.local_identity)
            self.failed.emit('资源清单版本与所选游戏目录不一致，已停止使用该清单。')
        else: self._apply_identity(self.manifest_identity or self.local_identity)
        return bool(self.local_identity)
    def load_probe_data(self):
        if not self.game_root: return False
        self._manifest_loads+=1
        self.pool.start(_Job('probe_data',discover_probe_data,(self.game_root,),self.signals)); return True
    def load_spellbook_snapshots(self):
        if not self.game_root: self.spellbooks_ready.emit([]); return False
        self.pool.start(_Job('spellbooks',discover_spellbook_snapshots,(self.game_root,),self.signals)); return True
    def load_probe_manifest_from_game(self):
        if not self.game_root: return False
        self._manifest_loads+=1
        self.pool.start(_Job('probe_manifests',discover_probe_manifests,(self.game_root,),self.signals)); return True
    def _manifest_load_finished(self,success):
        self._manifest_loads=max(0,self._manifest_loads-1)
        if not success and self._queued_sync_tool:
            self._queued_sync_tool=None;self._sync_failed('资源目录加载失败，未使用旧清单进行同步');return
        if self._manifest_loads==0 and self._queued_sync_tool:
            tool=self._queued_sync_tool;self._queued_sync_tool=None
            try:self._start_resource_sync(tool)
            except (ValueError,OSError,RuntimeError) as exc:self._sync_failed(str(exc))
    def _job_failed(self,kind,reason):
        self.resource_audit.write('resource_load_error',kind=kind,reason=reason)
        if kind in ('manifest','probe_manifests','probe_data'):self._manifest_load_finished(False)
        self.failed.emit(reason)
    def _sync_failed(self,reason):
        self.resource_audit.write('resource_sync_error',reason=reason)
        self.failed.emit(reason);self.sync_failed.emit(reason)
    def sync_resources(self,tool):
        if not self.game_root or not self.local_identity or self.local_identity[0]!='wowf' or not self.local_identity[1]:
            raise ValueError('请先设置并验证 Forever 游戏目录及 Build。')
        if self.casc.job is not None:raise RuntimeError('已有资源同步任务正在运行')
        self._queued_sync_tool=str(tool)
        if not self._manifest_loads:self.load_probe_data()
        self.resource_audit.write('resource_sync_waiting_manifest',pending_loads=self._manifest_loads)
        self.sync_progress.emit('等待目录',0,0,'刷新本插件资源目录后自动同步缺失图标')
    def _start_resource_sync(self,tool):
        if not self.game_root or not self.local_identity or self.local_identity[0]!='wowf' or not self.local_identity[1]:
            raise ValueError('请先设置并验证 Forever 游戏目录及 Build。')
        selected=Path(self.game_root)
        storage=selected if (selected/'_forever_'/'.flavor.info').is_file() else selected.parent if selected.name.lower()=='_forever_' else selected
        entries=list(self.manifest_entries)+[{'quality':'PUBLIC','fileDataID':CLASS_ATLAS_ID}]
        self.resource_audit.write('resource_sync_started',client=list(self.local_identity),entries=len(entries),file_ids=len({e.get('fileDataID') for e in entries if isinstance(e,dict)}))
        self.casc.start(tool,storage,self.local_identity,self.cache,entries,self.file_hashes)
    def cancel_sync(self):
        queued=self._queued_sync_tool is not None
        self._queued_sync_tool=None;self.casc.cancel()
        if queued and self.casc.job is None:
            self._sync_finished({'identity':list(self.local_identity or ()),'cache':str(self.cache.resolve()),'cancelled':True,'requested':0,'converted':0,'failed':{},'fileHashes':dict(self.file_hashes)})
        return queued
    def _finished(self,kind,result):
        try:self._apply_finished(kind,result)
        except (OSError,ValueError,TypeError,RuntimeError) as exc:self._job_failed(kind,str(exc))
    def _apply_finished(self,kind,result):
        if kind=='probe_data':
            candidates=result if isinstance(result,list) else []
            self.spellbook_catalogs=[{"snapshot":item["snapshot"],"modified":item.get("modified",0)}
                for item in candidates if isinstance(item,dict) and isinstance(item.get("snapshot"),dict)]
            self.spellbooks_ready.emit(self.spellbook_catalogs)
            self._apply_probe_candidates(candidates)
            self._manifest_load_finished(self.manifest is not None)
            return
        if kind=='spellbooks':
            self.spellbook_catalogs=result if isinstance(result,list) else []
            self.spellbooks_ready.emit(self.spellbook_catalogs); return
        if kind=='probe_manifests':
            candidates=result if isinstance(result,list) else []
            self._apply_probe_candidates(candidates)
            self._manifest_load_finished(self.manifest is not None)
            return
        if kind=='icon':
            key,image=result; self.pending.discard(key)
            if image.isNull(): self.missing.add(key)
            else: QPixmapCache.insert(key,QPixmap.fromImage(image))
            self.changed.emit(); return
        if kind=='manifest':
            path=None
            if isinstance(result,tuple): path,result=result
            self._apply_manifest_result(path,result)
            self._manifest_load_finished(self.manifest is not None); return
    def _apply_probe_candidates(self,candidates):
        self.performance_snapshots=[{"modified":entry.get("modified",0),"path":entry.get("path"),"snapshot":entry.get("performance")}
            for entry in candidates if isinstance(entry,dict) and isinstance(entry.get("performance"),dict)]
        self.performance_ready.emit(self.performance_snapshots)
        compatible=[]
        for candidate in candidates:
            manifest=candidate.get('manifest') if isinstance(candidate,dict) else None
            client=manifest.get('client') if isinstance(manifest,dict) else None
            identity=(str(client['product']).lower(),str(client['build'])) if isinstance(client,dict) else None
            if identity and self.local_identity and identity==self.local_identity: compatible.append(candidate)
        if compatible:
            compatible.sort(key=lambda item:item.get('modified',0),reverse=True)
            chosen=compatible[0]; self._apply_manifest_result(chosen['path'],chosen['manifest'])
        elif candidates and self.local_identity and any(item.get('manifest') for item in candidates):
            self.failed.emit('已找到本插件资源清单，但产品或 Build 与当前 Forever 客户端不一致。')
    def _apply_manifest_result(self,path,result):
        identity=result.get('client') if isinstance(result,dict) else None
        manifest_identity=(str(identity['product']).lower(),str(identity['build'])) if isinstance(identity,dict) else None
        if manifest_identity and self.local_identity and manifest_identity!=self.local_identity:
            self.mapping={}; self.manifest=None; self.manifest_entries=[]; self.manifest_identity=manifest_identity
            self._apply_identity(self.local_identity)
            self.failed.emit('资源清单版本与所选游戏目录不一致，已停止使用该清单。')
            return
        self.manifest_identity=manifest_identity
        self._apply_identity(self.manifest_identity or self.local_identity)
        mapping={}; self.manifest=result; self.manifest_entries=list(result.get('entries',[])) if isinstance(result,dict) else []
        # 图标身份随职业累积，与PNG内容缓存一起持久保存，当前公开清单更新同一身份。
        catalog_path=self.cache/'icon-mappings.json'
        previous=[]
        try:
            data=json.loads(catalog_path.read_text(encoding='utf8'))
            if data.get('client')==list(manifest_identity or self.local_identity or ()):
                previous=data.get('entries',[])
        except (OSError,ValueError,TypeError): pass
        def entry_key(entry): return (entry.get('category'),entry.get('objectID'),entry.get('cdmCategory'),entry.get('spellID'))
        merged={entry_key(e):e for e in previous if isinstance(e,dict) and e.get('quality')=='PUBLIC' and type(e.get('fileDataID')) is int}
        current_keys={entry_key(entry) for entry in self.manifest_entries}
        self.manifest_entries=[entry for key,entry in merged.items() if key not in current_keys]+self.manifest_entries
        temporary=catalog_path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'client':list(manifest_identity or self.local_identity or ()), 'entries':self.manifest_entries},ensure_ascii=False),encoding='utf8')
        os.replace(temporary,catalog_path)
        for entry in self.manifest_entries:
            if entry.get('quality')=='PUBLIC' and entry.get('fileDataID'):
                if entry.get('category')=='cdm':
                    key=('cdm',entry.get('cdmCategory'),entry['objectID'],entry.get('spellID'))
                else: key=(entry['category'],entry['objectID'])
                if key in mapping and mapping[key]!=entry['fileDataID']: mapping[key]=None
                else: mapping[key]=entry['fileDataID']
        self.mapping=mapping
        if path: self.manifest_loaded.emit(path)
        self.generation+=1; self.missing.clear(); self.changed.emit()
    def _sync_finished(self,result):
        if (not isinstance(result,dict) or result.get('identity')!=list(self.local_identity or ())
                or result.get('cache')!=str(self.cache.resolve())):
            self.resource_audit.write('resource_sync_stale',reason='同步完成时产品、Build或缓存已变化，不应用旧任务结果')
            self.sync_finished.emit(dict(result,stale=True) if isinstance(result,dict) else {'stale':True});return
        self.resource_audit.write('resource_sync_finished',client=result.get('identity'),requested=result.get('requested'),cached=result.get('cached'),converted=result.get('converted'),cancelled=result.get('cancelled'),failed={str(k):v for k,v in list(result.get('failed',{}).items())[:32]})
        if isinstance(result,dict) and isinstance(result.get('fileHashes'),dict):
            self.file_hashes={int(key):value for key,value in result['fileHashes'].items() if type(key) is int and isinstance(value,str)}
        self.generation+=1; self.missing.clear(); self.changed.emit(); self.sync_finished.emit(result)
    def icon(self,category,object_id,cdm_category=None,spell_id=None):
        kind='spell' if category=='macro' else category
        map_key=('cdm',cdm_category,object_id,spell_id) if kind=='cdm' else (kind,object_id)
        file_id=self.mapping.get(map_key); file_hash=self.file_hashes.get(file_id) if file_id else None
        image_path=cache_png_path(self.cache,file_id,self.file_hashes) if file_id else self.cache/'missing.png'
        key=f'tefqt:{self.cache}:{self.generation}:{file_id or 0}:{file_hash or ""}'
        pix=QPixmapCache.find(key)
        if pix is None:
            if file_id and key not in self.pending and key not in self.missing:
                self.pending.add(key); self.pool.start(_Job('icon',_read_icon,(image_path,key),self.signals))
            placeholder=f'tefqt:placeholder:{self.cache}'; pix=QPixmapCache.find(placeholder)
            if pix is None:
                pix=QPixmap(32,32); pix.fill(QColor('#e5ebf2'))
                painter=QPainter(pix); painter.setPen(QColor('#738398')); painter.drawText(pix.rect(),0x84,'?'); painter.end()
                QPixmapCache.insert(placeholder,pix)
        return QIcon(pix)
    def class_icon(self,class_token):
        cell=CLASS_ICON_CELLS.get(class_token)
        if cell is None: return self.icon('placeholder',0)
        self.mapping[('classAtlas',CLASS_ATLAS_ID)]=CLASS_ATLAS_ID
        # 复用异步资源读取与按产品／Build隔离的缓存，不在HUD心跳中读文件。
        self.icon('classAtlas',CLASS_ATLAS_ID)
        digest=self.file_hashes.get(CLASS_ATLAS_ID)
        key=f'tefqt:{self.cache}:{self.generation}:{CLASS_ATLAS_ID}:{digest or ""}'
        atlas=QPixmapCache.find(key)
        if atlas is None or atlas.isNull(): return self.icon('placeholder',0)
        x,y=cell
        return QIcon(atlas.copy(round(x*atlas.width()/4),round(y*atlas.height()/4),
                                round(atlas.width()/4),round(atlas.height()/4)))

    def close(self):
        self._queued_sync_tool=None
        if self.casc.job: self.casc.cancel()
        return self.pool.waitForDone(3000)

def _load_manifest(path): return str(path),read_manifest(path)

def _read_icon(path,key):
    try:
        reader=QImageReader(str(path)); reader.setAutoTransform(True); size=reader.size()
        if not size.isValid() or size.width()>4096 or size.height()>4096: return key,QImage()
        return key,reader.read()
    except (OSError,ValueError,RuntimeError): return key,QImage()
