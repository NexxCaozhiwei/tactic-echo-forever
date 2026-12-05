"""复用实验资源清单和本地 BLP 转换；文件读取在后台，图标只在主线程创建。"""
from pathlib import Path
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QImageReader, QPainter, QPixmap, QPixmapCache
from asset_manifest import read_manifest
from blp_poc import convert_blp

class _Signals(QObject):
    finished=Signal(str,object)
    failed=Signal(str)

class _Job(QRunnable):
    def __init__(self,kind,fn,args,signals): super().__init__(); self.kind=kind; self.fn=fn; self.args=args; self.signals=signals
    def run(self):
        try: self.signals.finished.emit(self.kind,self.fn(*self.args))
        except Exception as exc: self.signals.failed.emit(str(exc))

class AssetService(QObject):
    changed=Signal()
    failed=Signal(str)
    manifest_loaded=Signal(str)
    def __init__(self,root,parent=None):
        super().__init__(parent); self.cache=Path(root)/'resource-cache'; self.mapping={}; self.generation=0; self.pending=set(); self.missing=set()
        self.pool=QThreadPool(self); self.pool.setMaxThreadCount(1); self.signals=_Signals(self)
        self.signals.finished.connect(self._finished); self.signals.failed.connect(self.failed)
    def load_manifest(self,path): self.pool.start(_Job('manifest',_load_manifest,(path,),self.signals))
    def convert(self,path,file_id): self.pool.start(_Job('convert',convert_blp,(path,self.cache,file_id),self.signals))
    def _finished(self,kind,result):
        if kind=='icon':
            key,image=result; self.pending.discard(key)
            if image.isNull(): self.missing.add(key)
            else: QPixmapCache.insert(key,QPixmap.fromImage(image))
            self.changed.emit(); return
        if kind=='manifest':
            path=None
            if isinstance(result,tuple): path,result=result
            mapping={}
            for entry in result['entries']:
                if entry.get('quality')=='PUBLIC' and entry.get('fileDataID'):
                    key=(entry['category'],entry['objectID'])
                    if key in mapping and mapping[key]!=entry['fileDataID']: mapping[key]=None
                    else: mapping[key]=entry['fileDataID']
            self.mapping=mapping
            if path: self.manifest_loaded.emit(path)
        self.generation+=1; self.missing.clear(); self.changed.emit()
    def icon(self,category,object_id):
        kind='spell' if category=='macro' else category
        file_id=self.mapping.get((kind,object_id)); key=f'tefqt:{self.cache}:{self.generation}:{file_id or 0}'
        pix=QPixmapCache.find(key)
        if pix is None:
            if file_id and key not in self.pending and key not in self.missing:
                self.pending.add(key); self.pool.start(_Job('icon',_read_icon,(self.cache/f'{file_id}.png',key),self.signals))
            placeholder=f'tefqt:placeholder:{self.cache}'; pix=QPixmapCache.find(placeholder)
            if pix is None:
                pix=QPixmap(32,32); pix.fill(QColor('#e5ebf2'))
                painter=QPainter(pix); painter.setPen(QColor('#738398')); painter.drawText(pix.rect(),0x84,'?'); painter.end()
                QPixmapCache.insert(placeholder,pix)
        return QIcon(pix)
    def close(self): return self.pool.waitForDone(3000)

def _load_manifest(path): return str(path),read_manifest(path)

def _read_icon(path,key):
    try:
        reader=QImageReader(str(path)); reader.setAutoTransform(True); size=reader.size()
        if not size.isValid() or size.width()>4096 or size.height()>4096: return key,QImage()
        return key,reader.read()
    except (OSError,ValueError,RuntimeError): return key,QImage()
