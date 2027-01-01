"""跨进程尝试记录；输入调用结果未知时要求人工核查后才能解除。"""
import copy
import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from app_resources import data_root

TERMINAL={'SUCCEEDED','FAILED','NOT_SENT','NO_START_TIMEOUT','ACTION_ACTIVE','UNCONFIRMED','REVIEWED_UNKNOWN'}
REVIEW_STAGES={'INPUT_CALLING','INPUT_UNKNOWN'}
ACTIVE_STAGES={'PREPARED',*REVIEW_STAGES}
KNOWN_STAGES={*ACTIVE_STAGES,'RESOLVED'}
MAX_HISTORY=512
# 未确认记录不受普通终态轮转影响，但全部留在在线账本里会让每次写入序列化整份历史。
# 在线只保留最近这么多条，更早的完整追加到独立归档文件，绝不删除。
MAX_LIVE_REVIEWS=64
# 缓存只用于省掉重复读盘；即使文件元数据未变，也按此间隔重新解析一次，
# 避免外部写入恰好落在同一时间戳刻度、相同大小且文件索引被复用时被长期漏看。
CACHE_MAX_AGE=1.0
INPUT_OUTCOMES={
    'INTERFACE_ACCEPTED_GAME_PENDING',
    'INTERFACE_PARTIAL_RESULT_UNKNOWN',
    'INTERFACE_EXCEPTION_RESULT_UNKNOWN',
    'INTERFACE_REJECTED_BEFORE_NATIVE_CALL',
    'INTERFACE_REPORTED_FAILURE_RESULT_UNKNOWN',
}

class PendingJournal:
    def __init__(self,path=None):
        root=data_root('TacticEchoLab', 'TEKNextLab')
        self.path=Path(path) if path is not None else root/'maintenance-pending-v1.json'
        self.last_request_id=None
        # 未确认记录独立归档：在线账本只保留最近若干条，其余完整追加到这里。
        self.archive_path=self.path.with_name(self.path.name+'.reviews.jsonl')
        self.archive_error=None
        self._archive_key=None
        self._archive_count=0
        # 高频轮询只允许一次读盘：按 (mtime, 大小, 文件索引) 复用上次解析结果。
        self._cache_key=None
        self._cache_data=None
        self._cache_unreadable=False
        self._cache_at=0.0

    def _forget(self):
        self._cache_key=None
        self._cache_data=None
        self._cache_unreadable=False
        self._cache_at=0.0

    def _remember(self,data):
        """本进程写入后直接记住新内容，避免下一轮轮询重新解析。"""
        try: stat=self.path.stat()
        except OSError: self._forget(); return
        self._cache_key=(stat.st_mtime_ns,stat.st_size,stat.st_ino)
        self._cache_data=copy.deepcopy(data)
        self._cache_unreadable=False
        self._cache_at=time.monotonic()

    def _parse(self):
        try: text=self.path.read_text(encoding='utf-8')
        except FileNotFoundError: return {'version':2,'history':[],'active':None}
        except OSError: return None
        try: data=json.loads(text)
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
            if record.get('status')!='UNCONFIRMED': continue
            if (record.get('stage')!='REVIEW_RECORDED'
                    or type(record.get('spellID')) is not int or record['spellID']<=0
                    or not isinstance(record.get('request_id'),str) or not record['request_id']):return None
            # 常规留证来自 INPUT_UNKNOWN，必带 INTERFACE_ACCEPTED_GAME_PENDING。
            # 非运行态 INPUT_CALLING 残留（接口结果未落盘）由 defer_unconfirmed 留证，
            # 无 input_outcome，靠 evidence.basis 标记；两者都必须被识别为合法账本，
            # 否则 _parse 返回 None → state()=UNREADABLE → 全局锁再次卡死。
            if record.get('input_outcome')=='INTERFACE_ACCEPTED_GAME_PENDING': continue
            basis=(record.get('evidence') or {}).get('basis') if isinstance(record.get('evidence'),dict) else None
            if basis=='AUTO_DEFER_NONRUNNING': continue
            return None
        return data

    def _data(self):
        """只读视图：文件未变时复用缓存，调用方不得修改返回值。"""
        try: stat=self.path.stat()
        except OSError:
            self._forget()
            return {'version':2,'history':[],'active':None}
        key=(stat.st_mtime_ns,stat.st_size,stat.st_ino)
        if key==self._cache_key and time.monotonic()-self._cache_at<CACHE_MAX_AGE:
            return None if self._cache_unreadable else self._cache_data
        data=self._parse()
        self._cache_key=key
        self._cache_unreadable=data is None
        self._cache_data=data
        self._cache_at=time.monotonic()
        return data

    def _read(self):
        """需要修改或据此写盘的调用方使用：返回可安全修改的副本。"""
        data=self._data()
        return None if data is None else copy.deepcopy(data)

    def state(self):
        """返回 CLEAR、PREPARED、INPUT_CALLING 或 UNREADABLE。"""
        data=self._data()
        if data is None: return 'UNREADABLE'
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING': return 'CLEAR'
        stage=active.get('stage','INPUT_UNKNOWN')
        return stage if stage in ACTIVE_STAGES else 'UNREADABLE'

    def snapshot(self):
        """读取有限的待核查身份及接口结果，不返回按键或原始输入数据。"""
        data=self._data()
        if data is None: return {'state':'UNREADABLE'}
        active=data.get('active')
        if not isinstance(active,dict) or active.get('status')!='PENDING':
            return {'state':'CLEAR'}
        return {key:active.get(key) for key in
                ('request_id','stage','source','spellID','action_kind','row_index','session','tick',
                 'input_outcome','input_reason') if key in active} | {'state':active.get('stage')}

    def exists(self):
        """输入调用可能发生、或记录损坏时，必须先人工核查。"""
        state=self.state()
        return state in REVIEW_STAGES or state=='UNREADABLE'

    @staticmethod
    def _record(decision,request_id):
        return {'request_id':request_id,'status':'PENDING','stage':'PREPARED','spellID':decision.spell_id,
                'action_kind':getattr(decision,'action_kind','spell'),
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
            self._remember(data)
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
            fresh={'version':2,'history':[],'active':record}
            try:
                with os.fdopen(fd,'w',encoding='utf-8') as stream:
                    json.dump(fresh,stream,ensure_ascii=False,allow_nan=False,separators=(',',':'))
                    stream.flush(); os.fsync(stream.fileno())
            except Exception: return False
            self._remember(fresh)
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
        history=list(data.get('history',[]))
        if isinstance(active,dict): history.append(active)
        updated={'version':2,'history':self._bounded_history(history),'active':record}
        if not self._replace(updated): return False
        self.last_request_id=identifier; return True

    def transfer_in(self,source,request_id):
        """把预派发账本的在途记录接管到主账本；源记录同步结清，避免双活。"""
        if source is None or not isinstance(request_id,str) or not request_id: return False
        reader=getattr(source,'_read',None)
        replacer=getattr(source,'_replace',None)
        if not callable(reader) or not callable(replacer): return False
        source_data=reader()
        if not isinstance(source_data,dict) or source_data.get('version')!=2: return False
        active=source_data.get('active')
        if (not isinstance(active,dict) or active.get('status')!='PENDING'
                or active.get('request_id')!=request_id): return False
        data=self._read()
        if data is None or data.get('version')!=2: return False
        if isinstance(data.get('active'),dict) and data['active'].get('status')=='PENDING': return False
        record=copy.deepcopy(active)
        history=list(data.get('history',[]))
        if not self._replace({'version':2,'history':self._bounded_history(history),'active':record}): return False
        transferred=dict(active,status='NOT_SENT',stage='RESOLVED',
                         resolution='预派发尝试已提升为主在途尝试',request_id=request_id+':transferred')
        source_history=list(source_data.get('history',[]))+[transferred]
        return replacer({'version':2,
                         'history':self._bounded_history(source_history) if hasattr(self,'_bounded_history') else source_history[-MAX_HISTORY:],
                         'active':None})

    def resolve_transferred(self,request_id):
        """调用方已把在途记录接管到另一本账本；本账本不再持有活动记录。"""
        data=self._read()
        active=data.get('active') if isinstance(data,dict) else None
        if (not isinstance(active,dict) or active.get('status')!='PENDING'
                or active.get('request_id')!=request_id): return False
        resolved=dict(active,status='NOT_SENT',stage='RESOLVED',
                      resolution='预派发尝试已由调用方接管到主尝试账本')
        return self._replace({'version':2,
                              'history':self._bounded_history(list(data.get('history',[]))+[resolved]),
                              'active':None})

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
        except FileNotFoundError: self._forget(); return True
        except OSError: return False
        self._forget()
        return True

    @staticmethod
    def _is_review(record):
        return isinstance(record,dict) and record.get('status')=='UNCONFIRMED'

    def _bounded_history(self,history):
        """普通终态按 MAX_HISTORY 轮转；未确认记录在线只留最近 MAX_LIVE_REVIEWS 条。

        更早的未确认记录不删除，而是完整追加到独立归档文件；归档写失败时把记录
        留在在线账本内，宁可多写磁盘也不丢未确认事实。
        """
        history=[r for r in history if isinstance(r,dict)]
        reviews=[r for r in history if self._is_review(r)]
        settled=[r for r in history if not self._is_review(r)]
        if len(reviews)>MAX_LIVE_REVIEWS:
            overflow=reviews[:-MAX_LIVE_REVIEWS]
            if self._spill_reviews(overflow):
                reviews=reviews[-MAX_LIVE_REVIEWS:]
        return reviews+settled[-MAX_HISTORY:]

    def _spill_reviews(self,records):
        if not records:return True
        try:
            self.archive_path.parent.mkdir(parents=True,exist_ok=True)
            with self.archive_path.open('a',encoding='utf-8') as stream:
                for record in records:
                    stream.write(json.dumps(record,ensure_ascii=False,allow_nan=False,separators=(',',':')))
                    stream.write('\n')
                stream.flush();os.fsync(stream.fileno())
        except (OSError,TypeError,ValueError) as exc:
            self.archive_error=f'未确认记录归档写入失败：{type(exc).__name__}'
            return False
        self.archive_error=None
        self._archive_key=None
        return True

    def archived_reviews(self):
        """完整读回独立归档的未确认记录；仅供诊断展示，不参与任何资格。"""
        records=[]
        try:
            if self.archive_path.exists():
                for line in self.archive_path.read_text(encoding='utf-8').splitlines():
                    if not line.strip():continue
                    record=json.loads(line)
                    if (not self._is_review(record) or type(record.get('spellID')) is not int
                            or record['spellID']<=0 or not isinstance(record.get('request_id'),str)
                            or not record['request_id']):
                        continue
                    records.append(record)
        except (OSError,ValueError,TypeError):
            self.archive_error='未确认记录归档不可读取'
        return records

    def _archived_count(self):
        try:
            stat=self.archive_path.stat()
        except FileNotFoundError:
            self._archive_key=None;self._archive_count=0;return 0
        except OSError:
            return self._archive_count
        key=(stat.st_mtime_ns,stat.st_size)
        if key!=self._archive_key:
            try:self._archive_count=sum(1 for line in self.archive_path.read_text(encoding='utf-8').splitlines() if line.strip())
            except OSError:self.archive_error='未确认记录归档不可读取'
            self._archive_key=key
        return self._archive_count

    def capacity(self):
        """展示记录容量状态；调用方据此说明在线轮转与归档情况。"""
        data=self._data()
        live=settled=0
        if isinstance(data,dict):
            records=list(data.get('history',[]))+([data['active']] if isinstance(data.get('active'),dict) else [])
            live=sum(1 for r in records if self._is_review(r))
            settled=sum(1 for r in data.get('history',[]) if isinstance(r,dict) and not self._is_review(r))
        return {'state':self.state(),'live_reviews':live,'live_reviews_limit':MAX_LIVE_REVIEWS,
                'settled_history':settled,'settled_history_limit':MAX_HISTORY,
                'archived_reviews':self._archived_count(),'archive_path':str(self.archive_path),
                'archive_error':self.archive_error}

    def unconfirmed(self):
        data=self._data()
        if data is None:raise ValueError('尝试记录不可读取')
        records=list(data.get('history',[]))+([data['active']] if isinstance(data.get('active'),dict) else [])
        live=[dict(r) for r in records if self._is_review(r)]
        seen={r.get('request_id') for r in live}
        archived=[r for r in self.archived_reviews() if r.get('request_id') not in seen]
        return live+archived

    def unconfirmed_spell_ids(self):
        try:return {r['spellID'] for r in self.unconfirmed()}
        except ValueError:return None

    def defer_unconfirmed(self,request_id,reason,evidence):
        """独立保留未知事实，不写成功／失败，不占用全局在途槽。

        接受两类非运行态残留：
        - INPUT_UNKNOWN + INTERFACE_ACCEPTED_GAME_PENDING：接口已接受、游戏回执未知；
        - INPUT_CALLING 且无 input_outcome：进程在“输入函数可能已调用”之后、接口结果
          落盘之前中断（崩溃/强关）。此时同样既不能认定成功、也不能当作未发送，
          必须与 INPUT_UNKNOWN 一样独立留证释放，否则非运行态每帧自动留证都会
          被这里拒绝，全局锁永久卡住“等待输入回执”。
        """
        data=self._read();active=data.get('active') if isinstance(data,dict) else None
        if (not isinstance(active,dict) or active.get('status')!='PENDING'
                or active.get('request_id')!=request_id
                or type(active.get('spellID')) is not int or active['spellID']<=0):return False
        stage=active.get('stage')
        if stage=='INPUT_UNKNOWN':
            if active.get('input_outcome')!='INTERFACE_ACCEPTED_GAME_PENDING':return False
        elif stage=='INPUT_CALLING':
            # 仅接受接口结果尚未落盘的残留；已带 outcome 的 INPUT_CALLING 不合规，
            # 不应由留证路径吞掉，避免掩盖 mark_input_outcome 的异常。
            if 'input_outcome' in active:return False
        else:
            return False
        record=dict(active,status='UNCONFIRMED',stage='REVIEW_RECORDED',reason=str(reason)[:800],evidence=evidence)
        return self._replace({'version':2,'history':self._bounded_history(data.get('history',[])),'active':record})

    def resolve_deferred(self,request_id,status,receipt):
        """按已观察到的公开终态回填此前独立留证的记录，不需要人工核查。

        只接受与精确施法回执同等级的结清依据；不能把审计日志本身当成成功证明。
        """
        if (not isinstance(request_id,str) or not request_id
                or status not in {'SUCCEEDED','FAILED','NO_START_TIMEOUT'}
                or not isinstance(receipt,dict)):
            return False
        data=self._read()
        if data is None or data.get('version')!=2:return False
        history=list(data.get('history',[]))
        active=data.get('active')
        records=list(history)+([active] if isinstance(active,dict) else [])
        target=None
        for record in records:
            if (record.get('request_id')==request_id and record.get('status')=='UNCONFIRMED'
                    and record.get('stage')=='REVIEW_RECORDED'):
                target=record;break
        if target is None:return False
        resolved=dict(target)
        resolved.update(status=status,stage='RESOLVED',receipt={k:receipt.get(k) for k in
            ('status','sequence','spellID','castToken','kind','basis')},
            resolution='已按公开回执自动结清；无需人工核查',
            auto_resolved=True)
        if isinstance(active,dict) and active is target:
            updated_active=resolved
        else:
            updated_active=active
            history=[resolved if r is target else r for r in history]
        if not self._replace({'version':2,'history':self._bounded_history(history),'active':updated_active}):
            return False
        self.last_request_id=request_id
        return True

    def has_deferred(self,request_id):
        """只读判断某请求是否已有独立留证记录。"""
        try:return any(r.get('request_id')==request_id for r in self.unconfirmed())
        except ValueError:return False

    def acknowledge_unconfirmed(self,request_id):
        """用户标注已核查；仅整理记录，不改变资格或认定成功。"""
        data=self._read()
        if data is None:return False
        changed=False
        records=list(data.get('history',[]))+([data['active']] if isinstance(data.get('active'),dict) else [])
        for record in records:
            if record.get('request_id')==request_id and record.get('status')=='UNCONFIRMED':
                record.update(status='REVIEWED_UNKNOWN',stage='RESOLVED',resolution='用户核查后允许重新评估；结果仍未知')
                changed=True
        if changed:return self._replace(data)
        return self._acknowledge_archived(request_id)

    def _acknowledge_archived(self,request_id):
        """已轮转到归档的未确认记录同样可以标注已核查。"""
        records=self.archived_reviews()
        changed=False
        for record in records:
            if record.get('request_id')==request_id and record.get('status')=='UNCONFIRMED':
                record.update(status='REVIEWED_UNKNOWN',stage='RESOLVED',resolution='用户核查后允许重新评估；结果仍未知')
                changed=True
        if not changed:return False
        temporary=None
        try:
            temporary=self.archive_path.with_name(self.archive_path.name+'.'+uuid.uuid4().hex+'.tmp')
            with temporary.open('x',encoding='utf-8') as stream:
                for record in records:
                    stream.write(json.dumps(record,ensure_ascii=False,allow_nan=False,separators=(',',':')))
                    stream.write('\n')
                stream.flush();os.fsync(stream.fileno())
            os.replace(temporary,self.archive_path)
        except (OSError,TypeError,ValueError):
            self.archive_error='未确认记录归档写入失败'
            if temporary is not None:
                try:temporary.unlink(missing_ok=True)
                except OSError:pass
            return False
        self._archive_key=None
        return True
