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
from .casc_resources import CascResourceService, cache_png_path, read_resource_index_report, inherit_hashes_from_sibling_builds

# 攻击类技能(6603 自动攻击 / 5019 魔杖射击 / 75 自动射击)的实验自带默认图标。
# 固定显示，不随实时武器或清单映射变化；三者视觉语言一致但主体不同。
DEFAULT_ATTACK_ICON_REL='experiments/tef-next-mvp/assets/attack_6603_default.png'
DEFAULT_ATTACK_ICONS={
    6603:'experiments/tef-next-mvp/assets/attack_6603_default.png',
    5019:'experiments/tef-next-mvp/assets/shoot_5019_default.png',
    75:'experiments/tef-next-mvp/assets/auto_shot_75_default.png',
}
# 随构建内置的图标包（build 子目录集合），程序启动时作为跨 build 继承源。
BUNDLED_RESOURCE_CACHE_REL='bundled-resource-cache'

def bundled_resource_cache_dir():
    """返回内置图标包根目录；源码与 PyInstaller 冻结两种布局都能定位。"""
    try:
        from tek.app.app_paths import resource_path
        path=resource_path(BUNDLED_RESOURCE_CACHE_REL)
        return path if path.is_dir() else None
    except (ImportError,OSError,TypeError,ValueError):
        return None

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
        self._manifest_loads=0;self._queued_sync_tool=None;self._sync_active=False
        self.base_cache=Path(root)/'resource-cache'
        if Path(root).name=='TEKNextQtWorkspace':
            repository=next((p.parent for p in Path(sys.executable).parents if p.name=='dist'),None) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[4]
            if repository and (repository/'experiments').is_dir():
                shared=repository/'local-data/resource-cache'
                if not shared.exists() and self.base_cache.exists(): shutil.copytree(self.base_cache,shared)
                self.base_cache=shared
        self.cache=self.base_cache/'unverified'; self.mapping={}; self.generation=0; self.pending=set(); self.missing=set()
        self.resource_index_status='missing'; self._index_warned=False
        self.live_icon_ids=[]  # 实时上报但缓存缺失的图标（如主手武器），供下次同步一并提取
        self.game_root=None; self.local_identity=None; self.manifest_identity=None; self.manifest=None; self.manifest_entries=[]; self.file_hashes={}; self.spellbook_catalogs=[]; self.performance_snapshots=[]
        self.pool=QThreadPool(self); self.pool.setMaxThreadCount(1); self.signals=_Signals(self)
        self.signals.finished.connect(self._finished); self.signals.failed.connect(self._job_failed)
        self.casc=CascResourceService(self.pool,self); self.casc.progress.connect(self.sync_progress); self.casc.finished.connect(self._sync_finished); self.casc.failed.connect(self._sync_failed)
    def _start_job(self,kind,fn,args):
        """线程池启动失败也必须走统一失败路径，否则加载计数会永久粘住。"""
        try:self.pool.start(_Job(kind,fn,args,self.signals));return True
        except (RuntimeError,TypeError,ValueError,OSError) as exc:
            self._job_failed(kind,str(exc));return False
    def load_manifest(self,path):
        self._manifest_loads+=1;self._start_job('manifest',_load_manifest,(path,))
    def convert(self,path,file_id): self._start_job('convert',convert_blp,(path,self.cache,file_id))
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
        self.file_hashes,self.resource_index_status=read_resource_index_report(self.cache,identity)
        # 新 build 首次使用时，从同产品其他 build 复用内容相同的 PNG，避免每次升级全量重提取。
        # 继承只复制真实存在的 PNG 并写入当前 build 索引；已有索引或索引损坏时不介入。
        if self.resource_index_status=='missing' and identity and identity[0]=='wowf' and identity[1]:
            bundled=bundled_resource_cache_dir()
            extras=[bundled/'wowf'] if bundled and (bundled/'wowf').is_dir() else []
            inherited=inherit_hashes_from_sibling_builds(self.cache,identity,extras)
            if inherited:
                self.file_hashes.update(inherited)
                self.resource_index_status='ok'
                self.resource_audit.write('resource_index_inherited',client=list(identity),entries=len(inherited))
        if self.resource_index_status=='ok': self._index_warned=False
        elif self.resource_index_status!='missing':
            # 索引存在但读不出（版本不符或内容损坏）时不静默：这是整批图标变成 ? 的根因。
            self.resource_audit.write('resource_index_unusable',status=self.resource_index_status,cache=str(self.cache))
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
        self._start_job('probe_data',discover_probe_data,(self.game_root,)); return True
    def load_spellbook_snapshots(self):
        if not self.game_root: self.spellbooks_ready.emit([]); return False
        self._start_job('spellbooks',discover_spellbook_snapshots,(self.game_root,)); return True
    def load_probe_manifest_from_game(self):
        if not self.game_root: return False
        self._manifest_loads+=1
        self._start_job('probe_manifests',discover_probe_manifests,(self.game_root,)); return True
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
        self._sync_active=False
        self.resource_audit.write('resource_sync_error',reason=reason)
        self.failed.emit(reason);self.sync_failed.emit(reason)
    def sync_resources(self,tool):
        if not self.game_root or not self.local_identity or self.local_identity[0]!='wowf' or not self.local_identity[1]:
            raise ValueError('请先设置并验证 Forever 游戏目录及 Build。')
        if self.casc.job is not None:raise RuntimeError('已有资源同步任务正在运行')
        self._queued_sync_tool=str(tool);self._sync_active=True
        if not self._manifest_loads:self.load_probe_data()
        self.resource_audit.write('resource_sync_waiting_manifest',pending_loads=self._manifest_loads)
        self.sync_progress.emit('等待目录',0,0,'刷新本插件资源目录后自动同步缺失图标')
    def _start_resource_sync(self,tool):
        if not self.game_root or not self.local_identity or self.local_identity[0]!='wowf' or not self.local_identity[1]:
            raise ValueError('请先设置并验证 Forever 游戏目录及 Build。')
        selected=Path(self.game_root)
        storage=selected if (selected/'_forever_'/'.flavor.info').is_file() else selected.parent if selected.name.lower()=='_forever_' else selected
        entries=list(self.manifest_entries)+[{'quality':'PUBLIC','fileDataID':CLASS_ATLAS_ID}]
        # 游戏实时上报的主手武器图标可能不在游戏内清单里（清单采集时刻尚未命中实时值），
        # 这类图标此前从未被同步提取，HUD 按实时 ID 取图只会长期显示 ?。一并纳入同步。
        for live_id in self.live_icon_ids:
            if type(live_id) is int and live_id not in self.file_hashes:
                entries.append({'quality':'PUBLIC','category':'live','objectID':live_id,'fileDataID':live_id})
        self.resource_audit.write('resource_sync_started',client=list(self.local_identity),entries=len(entries),file_ids=len({e.get('fileDataID') for e in entries if isinstance(e,dict)}),live_icons=list(self.live_icon_ids))
        self.casc.start(tool,storage,self.local_identity,self.cache,entries,self.file_hashes)
    def cancel_sync(self):
        queued=self._queued_sync_tool is not None
        active=self._sync_active
        self._queued_sync_tool=None;self.casc.cancel()
        # 排队阶段或任务占位已释放但未给出终结结果时，这里补一个终止结果，
        # 否则进度窗口会一直停在“正在同步”且无法再次发起同步。
        if (queued or active) and self.casc.job is None:
            self._sync_finished({'identity':list(self.local_identity or ()),'cache':str(self.cache.resolve()),'cancelled':True,'requested':0,'converted':0,'failed':{},'fileHashes':dict(self.file_hashes)})
        return queued or active
    def _finished(self,kind,result):
        try:self._apply_finished(kind,result)
        except Exception as exc:self._job_failed(kind,str(exc) or type(exc).__name__)
    def _apply_finished(self,kind,result):
        if kind=='probe_data':
            candidates=result if isinstance(result,list) else []
            self.spellbook_catalogs=[{"snapshot":item["snapshot"],"modified":item.get("modified",0)}
                for item in candidates if isinstance(item,dict) and isinstance(item.get("snapshot"),dict)]
            self.spellbooks_ready.emit(self.spellbook_catalogs)
            self._manifest_load_finished(self._apply_probe_candidates(candidates))
            return
        if kind=='spellbooks':
            self.spellbook_catalogs=result if isinstance(result,list) else []
            self.spellbooks_ready.emit(self.spellbook_catalogs); return
        if kind=='probe_manifests':
            candidates=result if isinstance(result,list) else []
            self._manifest_load_finished(self._apply_probe_candidates(candidates))
            return
        if kind=='icon':
            key,image=result; self.pending.discard(key)
            # 缓存目录或世代在任务执行期间已切换时，旧结果不再写入缓存、也不触发重绘。
            # 图标结果本身不变；这里只隔离“迟到结果”，避免把它应用到当前界面。
            prefix=f'tefqt:{self.cache}:{self.generation}:'
            if not isinstance(key,str) or not key.startswith(prefix):
                self.resource_audit.write('resource_icon_stale',key=str(key)[:120])
                return
            if image.isNull(): self.missing.add(key)
            else: QPixmapCache.insert(key,QPixmap.fromImage(image))
            self.changed.emit(); return
        if kind=='manifest':
            path=None
            if isinstance(result,tuple): path,result=result
            self._manifest_load_finished(self._apply_manifest_result(path,result)); return
        if kind=='convert':
            # 本地单张 BLP 转换只写入缓存，成功后必须刷新一次世代，否则界面不会重新取图。
            self.resource_audit.write('resource_convert_finished',result=str(result)[:200])
            self.generation+=1; self.changed.emit(); return
    def _apply_probe_candidates(self,candidates):
        """返回是否真的应用了与当前客户端一致的清单，空结果不算成功。"""
        self.performance_snapshots=[{"modified":entry.get("modified",0),"path":entry.get("path"),"snapshot":entry.get("performance")}
            for entry in candidates if isinstance(entry,dict) and isinstance(entry.get("performance"),dict)]
        self.performance_ready.emit(self.performance_snapshots)
        compatible=[]
        for candidate in candidates:
            manifest=candidate.get('manifest') if isinstance(candidate,dict) else None
            identity=self._client_identity_of(manifest)
            if identity and self.local_identity and identity==self.local_identity: compatible.append(candidate)
        if compatible:
            compatible.sort(key=lambda item:item.get('modified',0) if isinstance(item.get('modified'),(int,float)) else 0,reverse=True)
            chosen=compatible[0]
            return bool(self._apply_manifest_result(chosen.get('path'),chosen.get('manifest')))
        elif candidates and self.local_identity and any(isinstance(item,dict) and item.get('manifest') for item in candidates):
            self.failed.emit('已找到本插件资源清单，但产品或 Build 与当前 Forever 客户端不一致。')
        return False
    @staticmethod
    def _client_identity_of(manifest):
        """清单 client 字段缺 build/product 时按无身份处理，不让 KeyError 打断加载计数。"""
        client=manifest.get('client') if isinstance(manifest,dict) else None
        if not isinstance(client,dict): return None
        product,build=client.get('product'),client.get('build')
        if product is None or build is None: return None
        return str(product).lower(),str(build)
    def _apply_manifest_result(self,path,result):
        """返回是否应用了清单；身份不符或结果为空都返回 False。"""
        if not isinstance(result,dict):
            self.failed.emit('资源清单内容无效，已停止使用该清单。');return False
        identity=self._client_identity_of(result)
        manifest_identity=identity
        if manifest_identity and self.local_identity and manifest_identity!=self.local_identity:
            self.mapping={}; self.manifest=None; self.manifest_entries=[]; self.manifest_identity=manifest_identity
            self._apply_identity(self.local_identity)
            self.failed.emit('资源清单版本与所选游戏目录不一致，已停止使用该清单。')
            return False
        entries=[entry for entry in result.get('entries') or [] if isinstance(entry,dict)]
        self.manifest_identity=manifest_identity
        self._apply_identity(self.manifest_identity or self.local_identity)
        mapping={}; self.manifest=result; self.manifest_entries=entries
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
        # 历史映射按 client 身份累积；但客户端 Build 升级后旧 fileDataID 在新资源索引里
        # 没有哈希，界面按这些失效 ID 找图会长期显示 ?。仅剔除“当前索引确实可用”且
        # “该 ID 无哈希、且已被当前清单同名条目覆盖或根本不在当前清单”的历史条目；
        # 索引缺失（首次同步前）时不删，避免误伤尚未提取的有效映射。
        if self.resource_index_status=='ok' and self.file_hashes:
            hashes=self.file_hashes
            current_ids={e.get('fileDataID') for e in self.manifest_entries if isinstance(e.get('fileDataID'),int)}
            def still_valid(entry):
                fid=entry.get('fileDataID')
                return fid in hashes or fid in current_ids
            merged={key:entry for key,entry in merged.items() if still_valid(entry)}
        self.manifest_entries=[entry for key,entry in merged.items() if key not in current_keys]+self.manifest_entries
        temporary=catalog_path.with_suffix('.tmp')
        temporary.write_text(json.dumps({'client':list(manifest_identity or self.local_identity or ()), 'entries':self.manifest_entries},ensure_ascii=False),encoding='utf8')
        os.replace(temporary,catalog_path)
        for entry in self.manifest_entries:
            data_id=entry.get('fileDataID');category=entry.get('category');object_id=entry.get('objectID')
            if entry.get('quality')!='PUBLIC' or not data_id or not category or object_id is None: continue
            key=('cdm',entry.get('cdmCategory'),object_id,entry.get('spellID')) if category=='cdm' else (category,object_id)
            if key in mapping and mapping[key]!=data_id: mapping[key]=None
            else: mapping[key]=data_id
        self.mapping=mapping
        # 有映射却读不出哈希索引（版本不符或内容损坏）时图标文件名无法定位，
        # 界面只会长期显示 ?；这里给一次审计诊断，但不弹错误——全新缓存本来就没有索引。
        if mapping and not self.file_hashes and self.resource_index_status in ('corrupt','mismatch') and not self._index_warned:
            self._index_warned=True
            self.resource_audit.write('resource_index_missing_for_mapping',status=self.resource_index_status,entries=len(mapping))
        if path: self.manifest_loaded.emit(path)
        self.generation+=1; self.missing.clear(); self.changed.emit()
        return True
    def _sync_finished(self,result):
        self._sync_active=False
        if (not isinstance(result,dict) or result.get('identity')!=list(self.local_identity or ())
                or result.get('cache')!=str(self.cache.resolve())):
            self.resource_audit.write('resource_sync_stale',reason='同步完成时产品、Build或缓存已变化，不应用旧任务结果')
            self.sync_finished.emit(dict(result,stale=True) if isinstance(result,dict) else {'stale':True});return
        self.resource_audit.write('resource_sync_finished',client=result.get('identity'),requested=result.get('requested'),cached=result.get('cached'),converted=result.get('converted'),cancelled=result.get('cancelled'),failed={str(k):v for k,v in list(result.get('failed',{}).items())[:32]})
        if isinstance(result,dict) and isinstance(result.get('fileHashes'),dict):
            self.file_hashes={int(key):value for key,value in result['fileHashes'].items() if type(key) is int and isinstance(value,str)}
        # 已成功缓存的实时图标不再需要保留在待同步登记里，避免每帧触发重复同步请求。
        if self.live_icon_ids:
            self.live_icon_ids=[file_id for file_id in self.live_icon_ids if file_id not in self.file_hashes]
        self.generation+=1; self.missing.clear(); self.changed.emit(); self.sync_finished.emit(result)
    def note_live_icon(self,file_id):
        """登记实时上报的图标 ID（如主手武器），下次同步时一并提取其资源。

        只登记正整数且当前缓存尚无哈希的 ID，避免重复堆积；已在缓存中的无需再取。
        """
        if type(file_id) is int and file_id>=1 and file_id not in self.file_hashes and file_id not in self.live_icon_ids:
            self.live_icon_ids.append(file_id)
    def has_icon(self,file_id):
        """缓存里是否已有该 FileDataID 的图标（哈希索引命中或旧式单文件存在）。"""
        if type(file_id) is not int or file_id<1: return False
        return file_id in self.file_hashes or (self.cache/(str(file_id)+'.png')).is_file()
    def icon_file(self,file_id):
        """按 fileDataID 直接取图标；用于游戏实时报告的主手武器图标，不经清单映射。"""
        file_id=file_id if type(file_id) is int and file_id>=1 else None
        file_hash=self.file_hashes.get(file_id) if file_id else None
        image_path=cache_png_path(self.cache,file_id,self.file_hashes) if file_id else self.cache/'missing.png'
        key=f'tefqt:{self.cache}:{self.generation}:{file_id or 0}:{file_hash or ""}'
        pix=QPixmapCache.find(key)
        if pix is None:
            if file_id and key not in self.pending and key not in self.missing:
                self.pending.add(key)
                if not self._start_job('icon',_read_icon,(image_path,key)): self.pending.discard(key)
            placeholder=f'tefqt:placeholder:{self.cache}'; pix=QPixmapCache.find(placeholder)
            if pix is None:
                pix=QPixmap(32,32); pix.fill(QColor('#e5ebf2'))
                painter=QPainter(pix); painter.setPen(QColor('#738398')); painter.drawText(pix.rect(),0x84,'?'); painter.end()
                QPixmapCache.insert(placeholder,pix)
        return QIcon(pix)
    def default_attack_icon(self):
        """实验自带的 6603 默认图标；保留既有签名，供旧调用与测试替身兼容。"""
        return self.attack_icon(6603)
    def attack_icon(self,spell_id):
        """按攻击类技能 ID 取实验自带默认图标；未知 ID 回落到 6603。"""
        rel=DEFAULT_ATTACK_ICONS.get(spell_id,DEFAULT_ATTACK_ICON_REL)
        key='tefqt:default_attack:'+rel
        pix=QPixmapCache.find(key)
        if pix is None:
            try:
                from tek.app.app_paths import resource_path
                path=resource_path(rel)
                pix=QPixmap(str(path)) if path.is_file() else QPixmap()
            except (ImportError,OSError,TypeError,ValueError):
                pix=QPixmap()
            if pix.isNull():
                pix=QPixmap(32,32); pix.fill(QColor('#e5ebf2'))
                painter=QPainter(pix); painter.setPen(QColor('#738398')); painter.drawText(pix.rect(),0x84,'?'); painter.end()
            QPixmapCache.insert(key,pix)
        return QIcon(pix)
    def icon(self,category,object_id,cdm_category=None,spell_id=None):
        kind='spell' if category=='macro' else category
        # 攻击类技能固定显示实验自带默认图标；HUD 与各列表统一走这里，
        # 不再使用游戏实时武器图标或清单映射。
        if kind=='spell' and object_id in DEFAULT_ATTACK_ICONS:
            return self.attack_icon(object_id)
        map_key=('cdm',cdm_category,object_id,spell_id) if kind=='cdm' else (kind,object_id)
        return self.icon_file(self.mapping.get(map_key))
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
        queued=self._queued_sync_tool is not None
        active=self._sync_active
        self._queued_sync_tool=None
        # 关闭时取消同步也必须留下审计：否则用户只看到窗口关不掉，原因无从追溯。
        if queued or active:
            self._sync_active=False
            self.resource_audit.write('resource_sync_cancel_on_close',queued=queued,active=active)
        if self.casc.job: self.casc.cancel()
        return self.pool.waitForDone(3000)

def _load_manifest(path): return str(path),read_manifest(path)

def _read_icon(path,key):
    try:
        reader=QImageReader(str(path)); reader.setAutoTransform(True); size=reader.size()
        if not size.isValid() or size.width()>4096 or size.height()>4096: return key,QImage()
        return key,reader.read()
    except (OSError,ValueError,RuntimeError): return key,QImage()
