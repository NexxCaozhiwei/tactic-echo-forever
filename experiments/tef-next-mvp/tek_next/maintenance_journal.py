"""跨进程尝试记录；输入调用结果未知时要求人工核查后才能解除。"""
import json
import os
import tempfile
import uuid
from pathlib import Path

TERMINAL={'SUCCEEDED','FAILED','NOT_SENT','NO_START_TIMEOUT','ACTION_ACTIVE','UNCONFIRMED','REVIEWED_UNKNOWN'}
REVIEW_STAGES={'INPUT_CALLING','INPUT_UNKNOWN'}
ACTIVE_STAGES={'PREPARED',*REVIEW_STAGES}
KNOWN_STAGES={*ACTIVE_STAGES,'RESOLVED'}
MAX_HISTORY=512
INPUT_OUTCOMES={
    'INTERFACE_ACCEPTED_GAME_PENDING',
    'INTERFACE_PARTIAL_RESULT_UNKNOWN',
    'INTERFACE_EXCEPTION_RESULT_UNKNOWN',
    'INTERFACE_REJECTED_BEFORE_NATIVE_CALL',
    'INTERFACE_REPORTED_FAILURE_RESULT_UNKNOWN',
}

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
        # 旧版单记录无法说明输入函数是否调用，继续视为待核查。
        if data.get('version')==1:
            active=dict(data,status='PENDING',stage='INPUT_UNKNOWN')
            return {'version':2,'history':[],'active':active}
        if data.get('version')!=2 or not isinstance(data.get('history'),list): return None
        active=data.get('active')
        if active is not None:
            if not isinstance(active,dict) or active.get('status') not in (*TERMINAL,'PENDING'): return None
            if active.get('status')=='PENDING':
                # 旧 v2 记录没有阶段字段，按可能已调用输入器处理。
                active.setdefault('stage','INPUT_UNKNOWN')
                if active.get('stage') not in ACTIVE_STAGES: return None
        if any(not isinstance(item,dict) for item in data['history']): return None
        for record in data['history']+([active] if isinstance(active,dict) else []):
            if record.get('status')=='UNCONFIRMED' and (record.get('stage')!='REVIEW_RECORDED'
                    or type(record.get('spellID')) is not int or record['spellID']<=0
                    or not isinstance(record.get('request_id'),str) or not record['request_id']
                    or record.get('input_outcome')!='INTERFACE_ACCEPTED_GAME_PENDING'):return None
        return data

    def state(self):
        """返回 CLEAR、PREPARED、INPUT_CALLING 或 UNREADABLE。"""
        if not self.path.exists(): return 'CLEAR'
        data=self._read()
        if data is None: return 'UNREADABLE'
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING': return 'CLEAR'
        stage=active.get('stage','INPUT_UNKNOWN')
        return stage if stage in ACTIVE_STAGES else 'UNREADABLE'

    def snapshot(self):
        """读取有限的待核查身份及接口结果，不返回按键或原始输入数据。"""
        if not self.path.exists(): return {'state':'CLEAR'}
        data=self._read()
        if data is None: return {'state':'UNREADABLE'}
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING':
            return {'state':'CLEAR'}
        return {key:active.get(key) for key in
                ('request_id','stage','source','spellID','row_index','session','tick',
                 'input_outcome','input_reason') if key in active} | {'state':active.get('stage')}

    def exists(self):
        """输入调用可能发生、或记录损坏时，必须先人工核查。"""
        state=self.state()
        return state in REVIEW_STAGES or state=='UNREADABLE'

    @staticmethod
    def _record(decision,request_id):
        return {'request_id':request_id,'status':'PENDING','stage':'PREPARED','spellID':decision.spell_id,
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
        # 首次创建使用独占创建；记录异常时保持阻断，不覆盖未知旧记录。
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
        if data is None: return False
        active=data.get('active')
        if isinstance(active,dict) and active.get('status')=='PENDING':
            # PREPARED 阶段保证尚未进入输入调用；其余阶段必须经人工核查。
            if active.get('stage','INPUT_UNKNOWN')=='PREPARED':
                active=dict(active,status='NOT_SENT',stage='RESOLVED',resolution='上次进程在输入调用前结束')
            else:
                return False
        records=list(data.get('history',[]))+([active] if isinstance(active,dict) else [])
        if any(r.get('status')=='UNCONFIRMED' and r.get('spellID')==decision.spell_id for r in records):return False
        history=list(data.get('history',[]))
        if isinstance(active,dict): history.append(active)
        updated={'version':2,'history':self._bounded_history(history),'active':record}
        if not self._replace(updated): return False
        self.last_request_id=identifier; return True

    def mark_input_calling(self,request_id):
        """在调用系统输入器前持久化可能发生外部操作的阶段。"""
        if not isinstance(request_id,str) or not request_id: return False
        data=self._read()
        if data is None or data.get('version')!=2: return False
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING' or active.get('request_id')!=request_id or active.get('stage')!='PREPARED': return False
        updated=dict(active,stage='INPUT_CALLING')
        return self._replace({'version':2,'history':self._bounded_history(data.get('history',[])),'active':updated})

    def mark_input_outcome(self,request_id,outcome,reason):
        """记录接口调用结果；该状态仍等待公开游戏事件，绝不代表施法成功。"""
        if (not isinstance(request_id,str) or not request_id or not isinstance(outcome,str)
                or outcome not in INPUT_OUTCOMES
                or not isinstance(reason,str)):
            return False
        data=self._read()
        if data is None or data.get('version')!=2: return False
        active=data.get('active')
        if (not isinstance(active,dict) or active.get('status')!='PENDING'
                or active.get('request_id')!=request_id or active.get('stage')!='INPUT_CALLING'):
            return False
        updated=dict(active,stage='INPUT_UNKNOWN',input_outcome=outcome,input_reason=reason[:500])
        return self._replace({'version':2,'history':self._bounded_history(data.get('history',[])),'active':updated})

    def resolve_not_called(self,request_id,reason):
        """仅供当前执行栈已确认尚未调用输入器时结清记录。"""
        if not isinstance(request_id,str) or not request_id or not isinstance(reason,str): return False
        data=self._read()
        if data is None or data.get('version')!=2: return False
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING': return False
        if active.get('request_id')!=request_id or active.get('stage') not in ('PREPARED','INPUT_CALLING'):
            return False
        resolved=dict(active,status='NOT_SENT',stage='RESOLVED',resolution=reason[:500],
                      input_outcome='NOT_CALLED')
        history=list(data.get('history',[])); history.append(resolved)
        if not self._replace({'version':2,'history':self._bounded_history(history),'active':None}): return False
        self.last_request_id=request_id
        return True

    def resolve_rejected_before_native(self,request_id,reason):
        """仅结清接口明确声明原生发送前拒绝，保留接口实际调用事实。"""
        data=self._read();active=data.get('active') if isinstance(data,dict) else None
        if (not isinstance(active,dict) or active.get('status')!='PENDING'
                or active.get('stage')!='INPUT_UNKNOWN' or active.get('request_id')!=request_id
                or active.get('input_outcome')!='INTERFACE_REJECTED_BEFORE_NATIVE_CALL'
                or active.get('input_reason')!=reason):return False
        resolved=dict(active,status='NOT_SENT',stage='RESOLVED',resolution='接口明确在原生发送前拒绝',
            receipt={'basis':'INTERFACE_REJECTED_BEFORE_NATIVE_CALL','native_call_started':False})
        return self._replace({'version':2,'history':self._bounded_history(data.get('history',[])),'active':resolved})

    def resolve(self,request_id,status,receipt):
        """结清当前请求的精确施法回执或已核实的无起手超时；保留记录历史。"""
        if not isinstance(request_id,str) or not request_id or status not in {'SUCCEEDED','FAILED','NO_START_TIMEOUT'} or not isinstance(receipt,dict): return False
        data=self._read()
        if data is None or data.get('version')!=2: return False
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING' or active.get('request_id')!=request_id: return False
        updated=dict(active); updated['status']=status; updated['stage']='RESOLVED'; updated['receipt']={k:receipt.get(k) for k in ('status','sequence','spellID','castToken','kind','basis')}
        return self._replace({'version':2,'history':self._bounded_history(data.get('history',[])),'active':updated})

    def resolve_action_active(self,request_id,receipt):
        """仅结清已接受的6603动作状态转换，不伪造施法成功。"""
        if not isinstance(receipt,dict) or receipt.get('request_id')!=request_id:return False
        if (receipt.get('basis')!='PUBLIC_AUTO_ATTACK_TRANSITION' or receipt.get('source')!='PUBLIC'
                or receipt.get('spellID')!=6603 or receipt.get('before') is not False
                or receipt.get('after') is not True or receipt.get('manual_clear') is not True):return False
        data=self._read(); active=data.get('active') if isinstance(data,dict) else None
        if (not isinstance(active,dict) or active.get('status')!='PENDING'
                or active.get('stage')!='INPUT_UNKNOWN' or active.get('request_id')!=request_id
                or active.get('spellID')!=6603 or active.get('source')!='priority'
                or active.get('session')!=receipt.get('session')
                or active.get('input_outcome')!='INTERFACE_ACCEPTED_GAME_PENDING'):return False
        before,after=receipt.get('baseline_tick'),receipt.get('tick')
        if type(before) is not int or type(after) is not int or not 0<=before<=0xffffffff or not 0<=after<=0xffffffff or not 0<(after-before)%0x100000000<0x80000000:return False
        issued_tick=active.get('tick')
        if type(issued_tick) is not int or not 0<=(before-issued_tick)%0x100000000<0x80000000:return False
        updated=dict(active,status='ACTION_ACTIVE',stage='RESOLVED',receipt=dict(receipt))
        return self._replace({'version':2,'history':self._bounded_history(data.get('history',[])),'active':updated})

    def clear(self):
        """仅由用户确认核查后的 UI 操作调用。"""
        data=self._read()
        if isinstance(data,dict):
            active=data.get('active');history=list(data.get('history',[]))
            if any(r.get('status')=='UNCONFIRMED' for r in history+([active] if isinstance(active,dict) else [])):
                if isinstance(active,dict):
                    if active.get('status')=='PENDING':active=dict(active,status='REVIEWED_UNKNOWN',stage='RESOLVED',resolution='用户人工核查当前全局锁；不认定成功')
                    history.append(active)
                return self._replace({'version':2,'history':self._bounded_history(history),'active':None})
        try: self.path.unlink()
        except FileNotFoundError: return True
        except OSError: return False
        return True

    @staticmethod
    def _bounded_history(history):
        # 未确认记录不受普通终态历史轮转影响，不能丢失其身份。
        pending=[r for r in history if r.get('status')=='UNCONFIRMED']
        settled=[r for r in history if r.get('status')!='UNCONFIRMED']
        return pending+settled[-MAX_HISTORY:]

    def unconfirmed(self):
        data=self._read()
        if data is None:raise ValueError('尝试记录不可读取')
        records=list(data.get('history',[]))+([data['active']] if isinstance(data.get('active'),dict) else [])
        return [dict(r) for r in records if r.get('status')=='UNCONFIRMED']

    def unconfirmed_spell_ids(self):
        try:return {r['spellID'] for r in self.unconfirmed()}
        except ValueError:return None

    def defer_unconfirmed(self,request_id,reason,evidence):
        """独立保留未知事实，不写成功／失败，不占用全局在途槽。"""
        data=self._read();active=data.get('active') if isinstance(data,dict) else None
        if (not isinstance(active,dict) or active.get('status')!='PENDING'
                or active.get('stage')!='INPUT_UNKNOWN' or active.get('request_id')!=request_id
                or active.get('input_outcome')!='INTERFACE_ACCEPTED_GAME_PENDING'
                or type(active.get('spellID')) is not int or active['spellID']<=0):return False
        record=dict(active,status='UNCONFIRMED',stage='REVIEW_RECORDED',reason=str(reason)[:800],evidence=evidence)
        return self._replace({'version':2,'history':self._bounded_history(data.get('history',[])),'active':record})

    def acknowledge_unconfirmed(self,request_id):
        """用户独立核查后解除该技能限制；不认定成功，不推进策略。"""
        data=self._read()
        if data is None:return False
        changed=False
        records=list(data.get('history',[]))+([data['active']] if isinstance(data.get('active'),dict) else [])
        for record in records:
            if record.get('request_id')==request_id and record.get('status')=='UNCONFIRMED':
                record.update(status='REVIEWED_UNKNOWN',stage='RESOLVED',resolution='用户核查后允许重新评估；结果仍未知')
                changed=True
        return changed and self._replace(data)
