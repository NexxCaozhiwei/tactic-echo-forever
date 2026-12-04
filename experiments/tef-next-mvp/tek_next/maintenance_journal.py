"""跨候选程序保留未关联的单次输入身份。"""
import json
import os
from pathlib import Path

class PendingJournal:
    def __init__(self,path=None):
        root=Path(os.environ.get('LOCALAPPDATA',str(Path.home()))) / 'TEKNextLab'
        self.path=Path(path) if path is not None else root/'maintenance-pending-v1.json'
    def exists(self): return self.path.exists()
    def seal(self,decision):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        data={'version':1,'spellID':decision.spell_id,'token':decision.token,
              'session':decision.session,'tick':decision.tick,'observed_at':decision.observed_at}
        try:
            fd=os.open(str(self.path),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        except FileExistsError: return False
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as f:
                json.dump(data,f,ensure_ascii=False,allow_nan=False); f.flush(); os.fsync(f.fileno())
        except Exception:
            # 文件可能已部分落盘，保留以阻断后续输入。
            return False
        return True
    def clear(self):
        try: self.path.unlink()
        except FileNotFoundError: return True
        except OSError: return False
        return True
