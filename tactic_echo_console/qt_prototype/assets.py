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
from .casc_resources import (CascResourceService, cache_png_path, read_resource_index_report,
    inherit_hashes_from_sibling_builds, inherit_icon_mappings_from_sibling_builds, read_icon_mappings)

# 攻击类技能(6603 自动攻击 / 5019 魔杖射击 / 75 自动射击)的实验自带默认图标。
# 固定显示，不随实时武器或清单映射变化；三者视觉语言一致但主体不同。
DEFAULT_ATTACK_ICON_REL='assets/attack_6603_default.png'
DEFAULT_ATTACK_ICONS={
    6603:'assets/attack_6603_default.png',
    5019:'assets/shoot_5019_default.png',
    75:'assets/auto_shot_75_default.png',
}
# 随构建内置的图标包（build 子目录集合），程序启动时作为跨 build 继承源。
BUNDLED_RESOURCE_CACHE_REL='bundled-resource-cache'

def bundled_resource_cache_dir():
    """返回内置图标包根目录；源码与 PyInstaller 冻结两种布局都能定位。"""
    try:
        from app_resources import resource_path
        path=resource_path(BUNDLED_RESOURCE_CACHE_REL)
        return path if path.is_dir() else None
    except (ImportError,OSError,TypeError,ValueError):
        return None

# wowdev 公共名称表：interface/glues/charactercreate/ui-charactercreate-classes.blp。
CLASS_ATLAS_ID=131146
CLASS_ICON_CELLS={'WARRIOR':(0,0),'MAGE':(1,0),'ROGUE':(2,0),'DRUID':(3,0),
    'HUNTER':(0,1),'SHAMAN':(1,1),'PRIEST':(2,1),'WARLOCK':(3,1),
    'PALADIN':(0,2),'DEATHKNIGHT':(1,2),'MONK':(2,2),'DEMONHUNTER':(3,2),'EVOKER':(0,3)}

def build_mapping(entries):
    """把图标映射条目构建成运行时 (kind,objectID)->fileDataID 字典。

    _apply_manifest_result 与 _apply_identity 共用，确保从游戏清单应用和从本地缓存
    恢复得到完全一致的映射；同一键出现冲突 fileDataID 时置 None，与既有语义一致。
    """
    mapping={}
    for entry in entries:
        data_id=entry.get('fileDataID');category=entry.get('category');object_id=entry.get('objectID')
        if entry.get('quality')!='PUBLIC' or not data_id or not category or object_id is None: continue
        key=('cdm',entry.get('cdmCategory'),object_id,entry.get('spellID')) if category=='cdm' else (category,object_id)
        if key in mapping and mapping[key]!=data_id: mapping[key]=None
        else: mapping[key]=data_id
    return mapping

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
            if getattr(sys,'frozen',False):
                repository=next((p.parent for p in Path(sys.executable).parents if p.name=='dist'),None)
            else:
                try:
                    from app_resources import repository_root
                    repository=repository_root()
                except ImportError:
                    repository=Path(__file__).resolve().parents[2]
            if repository and (repository/'experiments').is_dir():
                shared=repository/'local-data/resource-cache'
                if not shared.exists() and self.base_cache.exists(): shutil.copytree(self.base_cache,shared)
                self.base_cache=shared
        self.cache=self.base_cache/'unverified'; self.mapping={}; self.live_icon_mapping={}; self.generation=0; self.pending=set(); self.missing=set()
        self.resource_index_status='missing'; self._index_warned=False; self._health_signature=None
        self.live_icon_ids=[]  # 实时上报但缓存缺失的图标（如主手武器），供下次同步一并提取
        self.cross_build_icon_ids=[]  # 仅图标来源：产品相同但 build 不同的旧清单 fileDataID，不参与资格判断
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
        # 图标映射继承独立于哈希继承：本 build 索引可能已由旧版本继承过（只有哈希、
        # 没有映射），此时 status 已是 ok 但映射表为空，图标一律显示 ?。只要当前 build
        # 有可用 PNG、且尚无映射文件，就从兄弟 build（含内置包）补继承一次；只保留
        # fileDataID 已有真实 PNG 的 PUBLIC 条目，client 重写为当前 build，绝不覆盖已有映射。
        if (identity and identity[0]=='wowf' and identity[1] and self.file_hashes
                and not (self.cache/'icon-mappings.json').is_file()):
            bundled=bundled_resource_cache_dir()
            extras=[bundled/'wowf'] if bundled and (bundled/'wowf').is_dir() else []
            inherited_mappings=inherit_icon_mappings_from_sibling_builds(self.cache,identity,self.file_hashes,extras)
            if inherited_mappings:
                self.resource_audit.write('resource_mappings_inherited',client=list(identity),entries=len(inherited_mappings))
        # 运行时映射字典必须在任何身份路径下都可用：磁盘上的 icon-mappings.json 是本 build
        # 累积的权威图标目录，但此前只有 _apply_manifest_result 会填充 self.mapping。当客户端
        # build 与游戏内清单不一致（走 cross_build 分支）时那条路径不执行，导致所有列表和 HUD
        # 图标长期显示 ?。这里从当前 build 的本地映射文件恢复一份基线；随后若有精确清单，
        # _apply_manifest_result 会用清单映射覆盖它，保持精确清单优先。
        local_entries=read_icon_mappings(self.cache,identity)
        if local_entries:
            self.mapping=build_mapping(local_entries)
        if self.resource_index_status=='ok': self._index_warned=False
        elif self.resource_index_status!='missing':
            # 索引存在但读不出（版本不符或内容损坏）时不静默：这是整批图标变成 ? 的根因。
            self.resource_audit.write('resource_index_unusable',status=self.resource_index_status,cache=str(self.cache))
        self.live_icon_mapping={}
        self.generation+=1; self.pending.clear(); self.missing.clear()
        self._audit_icon_health()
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
        # 产品相同但 build 不同的旧清单：仅把图标 FileDataID 纳入同步请求，
        # 不写 mapping、不用于资格判断。客户端升级后游戏内清单未重导时靠它补齐图标。
        for old_id in self.cross_build_icon_ids:
            if type(old_id) is int and old_id>=1 and old_id not in self.file_hashes:
                entries.append({'quality':'PUBLIC','category':'cross_build_icon','objectID':old_id,'fileDataID':old_id})
        self.resource_audit.write('resource_sync_started',client=list(self.local_identity),entries=len(entries),file_ids=len({e.get('fileDataID') for e in entries if isinstance(e,dict)}),live_icons=list(self.live_icon_ids),cross_build_icons=len(self.cross_build_icon_ids))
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
        same_product=[]  # 产品相同但 build 不同：仅作图标 FileDataID 来源，不充当当前 build 的权威清单
        for candidate in candidates:
            manifest=candidate.get('manifest') if isinstance(candidate,dict) else None
            identity=self._client_identity_of(manifest)
            if not identity or not self.local_identity: continue
            if identity==self.local_identity: compatible.append(candidate)
            elif identity[0]==self.local_identity[0]: same_product.append(candidate)
        if compatible:
            compatible.sort(key=lambda item:item.get('modified',0) if isinstance(item.get('modified'),(int,float)) else 0,reverse=True)
            chosen=compatible[0]
            self.cross_build_icon_ids=[]
            return bool(self._apply_manifest_result(chosen.get('path'),chosen.get('manifest')))
        # 精确 build 清单不存在时，允许用同产品旧清单的图标 FileDataID 继续同步。
        # 图标 FileDataID 跨 build 稳定；这些条目只进同步请求，不写 icon-mappings.json、
        # 不参与任何技能资格判断，也不把旧清单 client 伪装成当前 build。
        if same_product:
            same_product.sort(key=lambda item:item.get('modified',0) if isinstance(item.get('modified'),(int,float)) else 0,reverse=True)
            chosen=same_product[0]
            manifest=chosen.get('manifest')
            ids=[]
            for entry in (manifest.get('entries') or []) if isinstance(manifest,dict) else []:
                if not isinstance(entry,dict) or entry.get('quality')!='PUBLIC': continue
                file_id=entry.get('fileDataID')
                if type(file_id) is int and file_id>=1: ids.append(file_id)
            self.cross_build_icon_ids=sorted(set(ids))
            self.resource_audit.write('resource_manifest_cross_build_icons',
                manifest_client=list(self._client_identity_of(manifest) or ()),
                client=list(self.local_identity),file_ids=len(self.cross_build_icon_ids))
            return True
        if candidates and self.local_identity and any(isinstance(item,dict) and item.get('manifest') for item in candidates):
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
        mapping=build_mapping(self.manifest_entries)
        self.mapping=mapping
        # 有映射却读不出哈希索引（版本不符或内容损坏）时图标文件名无法定位，
        # 界面只会长期显示 ?；这里给一次审计诊断，但不弹错误——全新缓存本来就没有索引。
        if mapping and not self.file_hashes and self.resource_index_status in ('corrupt','mismatch') and not self._index_warned:
            self._index_warned=True
            self.resource_audit.write('resource_index_missing_for_mapping',status=self.resource_index_status,entries=len(mapping))
        if path: self.manifest_loaded.emit(path)
        self.generation+=1; self.missing.clear(); self._audit_icon_health(); self.changed.emit()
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
        if self.cross_build_icon_ids:
            self.cross_build_icon_ids=[file_id for file_id in self.cross_build_icon_ids if file_id not in self.file_hashes]
        self.generation+=1; self.missing.clear(); self._audit_icon_health(); self.changed.emit(); self.sync_finished.emit(result)
    def note_live_icon(self,file_id):
        """登记实时上报的图标 ID（如主手武器），下次同步时一并提取其资源。

        只登记正整数且当前缓存尚无哈希的 ID，避免重复堆积；已在缓存中的无需再取。
        """
        if type(file_id) is int and file_id>=1 and file_id not in self.file_hashes and file_id not in self.live_icon_ids:
            self.live_icon_ids.append(file_id)
    def apply_live_icons(self,entries):
        """应用实时动作图标页：仅公开正整数 fileDataID，不写入 icon-mappings.json。
        输入为当前帧完整目录，全量替换覆盖层，避免过期图标滞留；只影响图标显示。
        """
        if not isinstance(entries,list): return False
        mapping={}; ids=[]
        for entry in entries:
            if not isinstance(entry,dict) or entry.get('quality')!='PUBLIC': continue
            kind=entry.get('kind'); object_id=entry.get('objectID'); file_id=entry.get('fileDataID')
            if kind not in ('spell','item') or type(object_id) is not int or object_id<1: continue
            if type(file_id) is not int or not 1<=file_id<=2147483647: continue
            mapping[(kind,object_id)]=file_id
            ids.append(file_id)
        changed=mapping!=self.live_icon_mapping
        self.live_icon_mapping=mapping
        for file_id in ids: self.note_live_icon(file_id)
        if changed:
            self.generation+=1; self.missing.clear(); self._audit_icon_health(); self.changed.emit()
        return changed
    def has_icon(self,file_id):
        """缓存里是否已有该 FileDataID 的图标（哈希索引命中或旧式单文件存在）。"""
        if type(file_id) is not int or file_id<1: return False
        return file_id in self.file_hashes or (self.cache/(str(file_id)+'.png')).is_file()
    def _icon_status(self,file_id):
        """单张图标能否找到可读 PNG，以及缺失属于哪一类（供自检汇总）。"""
        if type(file_id) is not int or not 1<=file_id<=2147483647: return 'no_mapping'
        path=cache_png_path(self.cache,file_id,self.file_hashes)
        if path.is_file(): return 'ready'
        return 'missing_png' if file_id in self.file_hashes else 'missing_index'
    def icon_health(self):
        """图标覆盖自检：按来源统计映射中可直接显示的图标及缺失原因。

        mapping=清单/本地映射，live=游戏实时动作图标目录。缺失分为：
        no_mapping（映射值为空/冲突）、missing_index（无 PNG 哈希索引）、
        missing_png（有哈希但缓存里没有该 PNG）。诊断与启动检查共用此口径。
        """
        report={}
        for source,mapping in (('mapping',self.mapping),('live',self.live_icon_mapping)):
            counts={'total':len(mapping),'ready':0,'no_mapping':0,'missing_index':0,'missing_png':0}
            samples=[]
            for key,file_id in mapping.items():
                status=self._icon_status(file_id)
                counts[status]=counts.get(status,0)+1
                if status!='ready' and len(samples)<20:
                    samples.append({'key':[str(part) for part in key] if isinstance(key,tuple) else str(key),
                                    'fileDataID':file_id if type(file_id) is int else None,'reason':status})
            counts['missing']=counts['total']-counts['ready']; counts['samples']=samples
            report[source]=counts
        return report
    def _audit_icon_health(self):
        """覆盖情况变化时落一条审计；签名不变不重复写，避免每帧刷日志。"""
        report=self.icon_health()
        signature=tuple((source,part['total'],part['ready'],part['no_mapping'],part['missing_index'],part['missing_png'])
                        for source,part in sorted(report.items()))
        if signature==self._health_signature: return report
        self._health_signature=signature
        mapping=report['mapping']; live=report['live']
        self.resource_audit.write('resource_icon_health',
            mapping=mapping['total'],mapping_ready=mapping['ready'],missing_index=mapping['missing_index'],
            missing_png=mapping['missing_png'],no_mapping=mapping['no_mapping'],
            live=live['total'],live_ready=live['ready'],live_missing=live['missing'])
        return report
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
                from app_resources import resource_path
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
        return self.icon_file(self.live_icon_mapping.get(map_key) or self.mapping.get(map_key))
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
