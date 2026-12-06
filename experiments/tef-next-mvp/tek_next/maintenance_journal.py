"""跨进程尝试记录：保留历史记录，不以旧的未确认尝试阻止新派发。"""
import json
import os
import tempfile
import uuid
from pathlib import Path

TERMINAL={'SUCCEEDED','FAILED'}
MAX_HISTORY=512

class PendingJournal:
    def __init__(self,path=None):
        root=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'TEKNextLab'
        self.path=Path(path) if path is not None else root/'maintenance-pending-v1.json'
        self.last_request_id=None

    def _read(self):
        if not self.path.exists(): return {'version':2,'history':[],'active':None}
        try: data=json.loads(self.path.read_text(encoding='utf-8'))
        except Exception: return None
        if not isinstance(data,dict): return None
        # 旧版单记录无终态，继续视为待核查，不能由格式升级自动放行。
        if data.get('version')==1:
            return {'version':1,'history':[],'active':dict(data,status='PENDING')}
        if data.get('version')!=2 or not isinstance(data.get('history'),list): return None
        active=data.get('active')
        if active is not None and (not isinstance(active,dict) or active.get('status') not in (*TERMINAL,'PENDING')): return None
        if any(not isinstance(item,dict) for item in data['history']): return None
        return data

    def exists(self):
        """仅报告有效的历史待确认记录；它不再是派发门禁。"""
        data=self._read()
        if data is None: return False
        active=data.get('active')
        return isinstance(active,dict) and active.get('status')=='PENDING'

    @staticmethod
    def _record(decision,request_id):
        return {'request_id':request_id,'status':'PENDING','spellID':decision.spell_id,
                'row_index':decision.row_index,
                'token':decision.token,'session':decision.session,'tick':decision.tick,
                'observed_at':decision.observed_at,'control_revision':decision.control_revision,
                'source':getattr(decision,'source','maintenance'),
                'event_baseline':getattr(decision,'event_baseline',None)}

    def _replace(self,data):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,name=tempfile.mkstemp(prefix=self.path.name+'.',suffix='.tmp',dir=str(self.path.parent))
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as stream:
                json.dump(data,stream,ensure_ascii=False,allow_nan=False,separators=(',',':'))
                stream.flush(); os.fsync(stream.fileno())
            os.replace(name,self.path)
            return True
        except Exception:
            try: os.unlink(name)
            except OSError: pass
            return False

    def seal(self,decision,request_id=None):
        identifier=request_id if isinstance(request_id,str) and request_id else uuid.uuid4().hex
        record=self._record(decision,identifier)
        # 首次创建使用独占创建；若中途写入失败，后续调用会把损坏记录归档为未知并继续。
        if not self.path.exists():
            self.path.parent.mkdir(parents=True,exist_ok=True)
            try: fd=os.open(str(self.path),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            except FileExistsError: return False
            try:
                with os.fdopen(fd,'w',encoding='utf-8') as stream:
                    json.dump({'version':2,'history':[],'active':record},stream,ensure_ascii=False,allow_nan=False,separators=(',',':'))
                    stream.flush(); os.fsync(stream.fileno())
            except Exception: return False
            self.last_request_id=identifier; return True
        data=self._read()
        # 损坏的旧记录不应成为新的派发锁；新记录继续写入独立历史格式。
        history=list(data.get('history',[])) if data is not None else []
        # 未获得回执的旧尝试保留在历史中，但不再阻止下一次派发。
        if data is None:
            history.append({'status':'UNREADABLE_PREVIOUS_RECORD','source':'journal_recovery'})
        elif isinstance(data.get('active'),dict):
            history.append(data['active'])
        updated={'version':2,'history':history[-MAX_HISTORY:],'active':record}
        if not self._replace(updated): return False
        self.last_request_id=identifier; return True

    def resolve(self,request_id,status,receipt):
        """只接受成功或失败终态；不删除日志，也不结清歧义／超时尝试。"""
        if not isinstance(request_id,str) or not request_id or status not in TERMINAL or not isinstance(receipt,dict): return False
        data=self._read()
        if data is None or data.get('version')!=2: return False
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING' or active.get('request_id')!=request_id: return False
        updated=dict(active); updated['status']=status; updated['receipt']={k:receipt.get(k) for k in ('status','sequence','spellID','castToken','kind')}
        return self._replace({'version':2,'history':list(data.get('history',[]))[-MAX_HISTORY:],'active':updated})

    def clear(self):
        """仅由用户确认核查后的 UI 操作调用。"""
        try: self.path.unlink()
        except FileNotFoundError: return True
        except OSError: return False
        return True
