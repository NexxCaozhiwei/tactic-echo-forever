"""独立诊断问题收集；不改变运行意图、输入记录或策略结果。"""
import copy
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import uuid

AUDIT_DIRS=('priority-audit','list-audit','maintenance-audit')
# 在线问题库有界滚动；超出上限的条目转存独立归档，不因容量上限停止记录新问题。
MAX_ISSUES=1000
MAX_SEEN=50000

# 观察失效分层：只有持续异常／系统故障才进问题库；正常等待与暂时不可用只更新状态。
# 参考原版 tek/src/runner.py 的 waiting 分支与 status_mapper.py 的状态分层：
# 前台等待／帧过期属于进程显示状态，不作为软件故障记账。
OBS_STATE_CLASS_WAITING='WAITING'
OBS_STATE_CLASS_TRANSIENT='TRANSIENT'
OBS_STATE_CLASS_PERSISTENT='PERSISTENT'
OBS_STATE_CLASS_FAULT='FAULT'
OBS_PERSISTENT_SECONDS=10.0  # 连续失效超过该秒数才升级为 PERSISTENT 问题

_AGE_RE=re.compile(r'(\d+(?:\.\d+)?)\s*秒')

def normalize_observation_reason(reason):
    """剥离 reason 中的动态数值，让同一次失效按固定原因合并为一条。"""
    text=str(reason or '').strip()
    return _AGE_RE.sub('<N> 秒',text)

def classify_observation_state(status,reason='',*,elapsed=0.0,has_stack=False):
    """把观察状态映射为四层之一；纯函数，不触碰任何运行状态。

    status 取 Format10Observer 的公开状态；elapsed 为本次连续失效的秒数；
    has_stack 仅当底层异常带堆栈（真正的解码器／采集后端故障）时为真。
    """
    if has_stack:return OBS_STATE_CLASS_FAULT
    if status in ('VALID','OBSERVING','REPLAY','SIMULATED','DISCONNECTED','CONNECTING'):
        return OBS_STATE_CLASS_WAITING
    if status in ('STALE','INVALID'):
        return OBS_STATE_CLASS_PERSISTENT if elapsed>=OBS_PERSISTENT_SECONDS else OBS_STATE_CLASS_TRANSIENT
    return OBS_STATE_CLASS_WAITING

def observation_ingestable(state_class):
    """只有持续异常与系统故障才允许写入诊断问题库。"""
    return state_class in (OBS_STATE_CLASS_PERSISTENT,OBS_STATE_CLASS_FAULT)

def utc():return datetime.now(timezone.utc).isoformat(timespec='milliseconds')

def classify_event(event):
    name=event.get('event',''); reason=str(event.get('reason') or event.get('error') or '')
    outcome=event.get('input_outcome') or event.get('outcome')
    if name.endswith('_input_outcome'):
        if outcome=='INTERFACE_REJECTED_BEFORE_NATIVE_CALL':return 'CONFIGURATION','WARNING',reason or event.get('input_reason','原生发送前拒绝')
        if outcome in ('INTERFACE_PARTIAL_RESULT_UNKNOWN','INTERFACE_EXCEPTION_RESULT_UNKNOWN','INTERFACE_REPORTED_FAILURE_RESULT_UNKNOWN'):
            return 'INPUT_SYSTEM','ERROR',str(event.get('input_reason') or outcome)
    if any(text in reason for text in ('物理输入监控异常','按键释放异常','连续输入异常已锁定')):return 'INPUT_SYSTEM','ERROR',reason
    if name=='pending_journal_unreadable':return 'PERSISTENCE','ERROR','待处理输入记录不可读取；需保留核查保护'
    if name.endswith('_attempt_unconfirmed'):return 'RECEIPT_UNKNOWN','WARNING',reason
    if name.endswith('_attempt_no_start_timeout'):return 'CONFIRMED_NO_START','INFO','符合既有无起手重评条件'
    if name.endswith('_attempt_rejected_not_sent'):return 'CONFIGURATION','WARNING',reason
    if name.endswith('_attempt_resolved') and outcome=='FAILED':return 'GAME_FAILURE','INFO','公开游戏失败；不计成功或系统失败预算'
    if any(x in name for x in ('persistence_error','journal_error','receipt_state_error','not_sent_record_locked')):
        return 'PERSISTENCE','ERROR',reason or name
    if any(x in name for x in ('trigger_state_error','progress_error')):return 'LIFECYCLE','ERROR',reason or name
    if name.endswith('_start_failed'):return 'START_BLOCKED','INFO',reason
    if name.endswith('_attempt_not_sent'):return 'CONFIRMED_NOT_SENT','INFO',reason
    if name.endswith('_error'):
        return ('UNCLASSIFIED','WARNING',reason or name) if event.get('error') in ('ValueError','TypeError') else ('INTERNAL','ERROR',reason or name)
    if name=='observation_invalid':
        # 正常等待／暂时不可用不进问题库；归一时剥离动态秒数避免按文本拆条。
        state_class=event.get('observation_state_class')
        if state_class and not observation_ingestable(state_class):return None
        normalized=normalize_observation_reason(reason)
        if state_class==OBS_STATE_CLASS_FAULT:return 'OBSERVATION','ERROR',normalized
        return 'OBSERVATION','WARNING',normalized
    if name=='dispatch_gate_stall':
        # S5 只读诊断副本：公开战斗已确认但游戏端门禁持续未放行的停滞观察；
        # 仅作诊断，不影响运行意图与门禁状态。
        return 'OBSERVATION','WARNING',reason
    # 普通资格不满足、策略不满足、前台／门禁等待不视为程序故障。
    return None

class IssueCollector:
    """只做诊断副本：任何内部异常都在本层拦下，不外逸到运行链路。"""
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock();self.error=None
        self.faults=0
        # 滚动出在线库的问题完整追加到这个独立归档，权威运行记录不受影响。
        self.archive_path=self.path.with_name(self.path.name+'.archive.jsonl')
        self.archive_error=None
        self.data={'version':1,'resolution_basis_version':1,'issues':{},'seen':[],'resolved_requests':[],'truncated':False}
        if self.path.exists():
            try:
                raw=json.loads(self.path.read_text(encoding='utf-8'))
                if (not isinstance(raw,dict) or raw.get('version')!=1 or not isinstance(raw.get('issues'),dict)
                        or not isinstance(raw.get('seen'),list) or not all(isinstance(v,str) for v in raw['seen'])
                        or not isinstance(raw.get('resolved_requests'),list) or not all(isinstance(v,str) for v in raw['resolved_requests'])):
                    raise ValueError('结构无效')
                for item in raw['issues'].values():
                    if (not isinstance(item,dict) or type(item.get('occurrence_count')) is not int or item['occurrence_count']<0
                            or not isinstance(item.get('request_ids'),list) or not all(isinstance(v,str) for v in item['request_ids'])
                            or not isinstance(item.get('log_refs'),list) or not all(isinstance(v,str) for v in item['log_refs'])
                            or type(item.get('archived')) is not bool or type(item.get('resolved')) is not bool
                            or not all(isinstance(item.get(k),str) for k in ('issue_id','category','severity','reason','first_seen','last_seen'))):raise ValueError('问题记录无效')
                for item in raw['issues'].values():
                    if 'log_record_count' not in item:
                        item['log_record_count']=item['occurrence_count']
                        if item['request_ids']:item['occurrence_count']=len(set(item['request_ids']))
                if raw.get('resolution_basis_version')!=1:
                    raw['resolved_requests']=[];raw['resolution_basis_version']=1
                    for item in raw['issues'].values():item['resolved']=False
                self.data=raw
            except (OSError,ValueError,TypeError):self.error='问题库不可读取；原文件保留，本次仅作内存诊断'
        self.seen=set(self.data['seen']);self.resolved=set(self.data['resolved_requests']);self.requests={}

    def _flush(self):
        if self.error:return False
        temporary=self.path.with_name(self.path.name+'.'+uuid.uuid4().hex+'.tmp')
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with temporary.open('x',encoding='utf-8') as stream:
                json.dump(self.data,stream,ensure_ascii=False,separators=(',',':'));stream.flush();os.fsync(stream.fileno())
            os.replace(temporary,self.path);return True
        except (OSError,TypeError,ValueError,UnicodeError):
            self.error='问题库写入失败；真实输入记录未修改'
            try:temporary.unlink(missing_ok=True)
            except OSError:pass
            return False

    def _append_archive(self,item):
        try:
            self.archive_path.parent.mkdir(parents=True,exist_ok=True)
            with self.archive_path.open('a',encoding='utf-8') as stream:
                stream.write(json.dumps(item,ensure_ascii=False,separators=(',',':')))
                stream.write('\n')
                stream.flush();os.fsync(stream.fileno())
        except (OSError,TypeError,ValueError,UnicodeError):
            self.archive_error='问题归档写入失败；未丢弃任何诊断记录'
            return False
        self.archive_error=None
        return True

    def _roll_out_one(self):
        """容量满时把最旧的问题转存归档让位；优先滚出用户已归档的条目。

        归档写失败则不腾位，退回"拒绝新记录"的保守行为，绝不静默丢数据。
        """
        items=self.data['issues']
        if not items:return False
        victim=min(items.values(),key=lambda i:(not i['archived'],i['last_seen'],i['issue_id']))
        if not self._append_archive(victim):return False
        items.pop(victim['issue_id'],None)
        self.data['rolled_out']=self.data.get('rolled_out',0)+1
        self.data['truncated']=True
        return True

    def capacity(self):
        """展示有界滚动状态，便于用户判断是否仍有新问题被记录。"""
        try:
            with self.lock:
                return {'issues':len(self.data['issues']),'issues_limit':MAX_ISSUES,
                        'event_identities':len(self.seen),'event_identities_limit':MAX_SEEN,
                        'rolled_out':self.data.get('rolled_out',0),
                        'trimmed_events':self.data.get('trimmed_events',0),
                        'archived_file':str(self.archive_path),'archive_error':self.archive_error,
                        'rolled':self.data.get('truncated',False)}
        except Exception:
            self.faults+=1;return {}

    def ingest(self,event,context=None,log_ref=None,persist=True):
        try:return self._ingest(event,context,log_ref,persist)
        except Exception:
            self.faults+=1;return False

    def _ingest(self,event,context=None,log_ref=None,persist=True):
        if not isinstance(event,dict):return False
        context=context or event.get('issue_context') or {}
        with self.lock:
            request=event.get('request_id')
            if request:
                previous=self.requests.setdefault(request,{})
                if len(self.requests)>8192:self.requests.pop(next(iter(self.requests)))
                for key in ('spellID','ap_session','ap_tick'):
                    if event.get(key) is not None:previous[key]=event[key]
                event={**previous,**event}
            classification=classify_event(event)
            if classification is None:return False
            category,severity,reason=classification;reason=reason[:800]
            event_key=event.get('issue_event_id') or hashlib.sha256(json.dumps(
                [event.get('session_id'),event.get('time_utc'),event.get('event'),request,reason],ensure_ascii=False).encode()).hexdigest()
            if event_key in self.seen:return False
            if len(self.seen)>=MAX_SEEN:
                # 事件身份按加入顺序滚动：最旧的身份让位给新事件，避免长期运行后停止收数。
                drop=len(self.seen)-MAX_SEEN+1
                stale=self.data['seen'][:drop]
                if stale:
                    self.data['seen']=self.data['seen'][drop:]
                    for value in stale:self.seen.discard(value)
                    self.data['trimmed_events']=self.data.get('trimmed_events',0)+len(stale)
            key=hashlib.sha256(json.dumps([category,event.get('spellID'),reason],ensure_ascii=False).encode()).hexdigest()[:24]
            if key not in self.data['issues'] and len(self.data['issues'])>=MAX_ISSUES:
                # 问题分类同样滚动：最旧（优先用户已归档）的一条转存独立归档，为新问题让位。
                if not self._roll_out_one():self.data['truncated']=True;return False
            stamp=event.get('time_utc') or utc()
            item=self.data['issues'].setdefault(key,{'issue_id':key,'category':category,'severity':severity,
                'reason':reason,'spellID':event.get('spellID'),'class':context.get('class'),'plan':context.get('plan'),
                'request_id':request,'AP_session':event.get('ap_session',event.get('session')),
                'AP_tick':event.get('ap_tick',event.get('tick')),'receipt_state':event.get('state',event.get('receipt')),
                'first_seen':stamp,'last_seen':stamp,'occurrence_count':0,'log_record_count':0,'resolved':False,'archived':False,
                'request_ids':[],'log_refs':[],'evidence':{}})
            if request and request not in item['request_ids']:item['archived']=False
            item['first_seen']=min(item['first_seen'],stamp);item['last_seen']=max(item['last_seen'],stamp);item['occurrence_count']+=int(not request or request not in item['request_ids']);item['log_record_count']+=1
            item['request_id']=request or item.get('request_id')
            item['class']=context.get('class') or item.get('class');item['plan']=context.get('plan') or item.get('plan')
            known_context={key:context.get(key) for key in ('class','plan')}
            contexts=item.setdefault('contexts',[])
            if any(known_context.values()) and known_context not in contexts and len(contexts)<64:contexts.append(known_context)
            for key_name,event_name in [('AP_session','ap_session'),('AP_tick','ap_tick'),('receipt_state','state')]:
                if event.get(event_name) is not None:item[key_name]=event[event_name]
            if request and request not in item['request_ids']:item['request_ids'].append(request)
            if log_ref and log_ref not in item['log_refs']:item['log_refs']=(item['log_refs']+[log_ref])[-8:]
            item['evidence']={key:event[key] for key in ('receipt_failure_code','receipt_event_baseline','receipt_event_last_sequence',
                'receipt_start_cast_token','receipt_observed_events','input_outcome','input_call_started','native_call_started','diagnostic') if key in event}
            item['resolved']=item['category'] in ('RECEIPT_UNKNOWN','GAME_FAILURE','CONFIRMED_NOT_SENT','CONFIRMED_NO_START') and bool(item['request_ids']) and all(r in self.resolved for r in item['request_ids'])
            self.seen.add(event_key);self.data['seen'].append(event_key)
            if persist:self._flush()
            return True

    def mark_resolved(self,request_id):
        """由实际日志及输入记录结清成功后的协调层通知；日志本身不证明提交成功。"""
        try:self._mark_resolved(request_id)
        except Exception:self.faults+=1

    def _mark_resolved(self,request_id):
        with self.lock:
            linked=[i for i in self.data['issues'].values() if request_id in i['request_ids']]
            if not linked:return
            if request_id not in self.resolved:
                self.resolved.add(request_id);self.data['resolved_requests'].append(request_id)
            for item in linked:
                item['input_result_settled']=all(r in self.resolved for r in item['request_ids'])
                item['resolved']=item['category'] in ('RECEIPT_UNKNOWN','GAME_FAILURE','CONFIRMED_NOT_SENT','CONFIRMED_NO_START') and item['input_result_settled']
            self._flush()

    def snapshot(self):
        try:
            with self.lock:
                issues=copy.deepcopy(list(self.data['issues'].values()))
                return {'version':1,'issues':sorted(issues,key=lambda i:i['last_seen'],reverse=True),
                        'storage_error':self.error,'truncated':self.data.get('truncated',False),
                        'capacity':self.capacity(),
                        'history_import':copy.deepcopy(self.data.get('history_import',{})),
                        'scope':'仅诊断归档，不修改或结清待处理输入记录'}
        except Exception:
            self.faults+=1
            return {'version':1,'issues':[],'storage_error':'问题库快照失败；本次仅作内存诊断',
                    'truncated':False,'history_import':{},
                    'scope':'仅诊断归档，不修改或结清待处理输入记录'}

    def counts(self):
        try:
            with self.lock:
                items=[i for i in self.data['issues'].values() if not i['archived'] and i['severity']!='INFO']
                return len(items),sum(i['occurrence_count'] for i in items)
        except Exception:
            self.faults+=1;return 0,0

    def archive(self,issue_id):
        try:return self._archive(issue_id)
        except Exception:
            self.faults+=1;return False

    def _archive(self,issue_id):
        with self.lock:
            item=self.data['issues'].get(issue_id)
            if not item:return False
            previous=item['archived'];item['archived']=True
            if self._flush():return True
            item['archived']=previous;return False

    def import_logs(self,root):
        root=Path(root);summary={'started_at':utc(),'files_read':0,'invalid_lines':0,'unreadable_files':0}
        for directory in AUDIT_DIRS:
            for path in sorted((root/directory).glob('*.jsonl')):
                if path.is_symlink():continue
                try:
                    with path.open(encoding='utf-8') as stream:
                        summary['files_read']+=1
                        context={}
                        for line in stream:
                            try:
                                event=json.loads(line)
                                if event.get('class_token'):context={'class':event['class_token'],'plan':event.get('scene')}
                                self.ingest(event,context=event.get('issue_context') or context,log_ref=directory+'/'+path.name,persist=False)
                            except (ValueError,TypeError,AttributeError):summary['invalid_lines']+=1
                except (OSError,UnicodeError):summary['unreadable_files']+=1
        summary['finished_at']=utc()
        with self.lock:
            self.data['history_import']=summary;self._flush()

class IssueLog:
    def __init__(self,log,collector,context,root):self.log=log;self.collector=collector;self.context=context;self.root=Path(root)
    def __getattr__(self,name):return getattr(self.log,name)
    def write(self,event,**details):
        context=self.context();record={'event':event,**details,'issue_context':context}
        if classify_event(record):record['issue_event_id']=uuid.uuid4().hex
        result=self.log.write(event,**{key:value for key,value in record.items() if key!='event'})
        if not result:
            self.collector.ingest({'event':'audit_persistence_error','reason':str(self.log.error or '审计写入失败'),
                'request_id':details.get('request_id'),'spellID':details.get('spellID'),'time_utc':utc()},context)
        else:
            reference=self.log.path.relative_to(self.root).as_posix() if self.log.path else None
            self.collector.ingest(record,context,reference)
        return result


CATEGORY_NAMES={'CONFIGURATION':'配置问题','RECEIPT_UNKNOWN':'回执结果未知','CONFIRMED_NO_START':'确认未起手',
'GAME_FAILURE':'普通游戏失败','INPUT_SYSTEM':'输入系统异常','PERSISTENCE':'持久记录异常',
'INTERNAL':'内部异常','OBSERVATION':'观察异常','UNCLASSIFIED':'待分类异常',
'LIFECYCLE':'生命周期不一致','START_BLOCKED':'启动阻断','CONFIRMED_NOT_SENT':'确认未发送'}
SEVERITY_NAMES={'INFO':'信息','WARNING':'警告','ERROR':'错误'}
