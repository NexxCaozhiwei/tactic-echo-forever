"""只读 AP 观察及原 TEF_DB 字面量导入。"""
from pathlib import Path
import ctypes
from ctypes import wintypes
import queue
import threading
import time
from asset_manifest import _Parser, MAX_BYTES
from layout import MATRIX_X, MATRIX_Y, MATRIX_CELL, FORMAT10_CELL, FORMAT10_X, FORMAT10_Y
from protocol import decode
from state_store import StateStore
from configured_observations import ConfiguredObservations, IndependentVisuals, attach_native
from name_catalog import NameCatalog
from diagnostics import SessionLog
from spell_event import SpellEventTracker
from matrix_capture import GDIMatrixCapture
from wgc_matrix_capture import WgcMatrixCapture, WgcFrameTimeout, WgcCaptureError
import win32api
import win32con
import win32gui
import win32process
from PIL import ImageGrab



WOW_EXECUTABLES = frozenset(('wow.exe','wowb.exe','wowclassic.exe','wowclassicb.exe','world of warcraft.exe'))
SAMPLE_INTERVAL_SECONDS=0.020
from binding_codes import KEY_CODES, binding_from_token
from public_skill_state import public_skill_state
from format10_observer import Format10Observer

def key_label(token):
    if type(token) is not int or not 0<=token<256: return None
    base=KEY_CODES.get(token%64)
    return ('','ALT-','CTRL-','SHIFT-')[token//64]+base if base else None


def format10_log_signature(fields):
    """递归忽略逐帧变化的时间戳与身份，避免把同一状态重复写入日志。"""
    if isinstance(fields,dict):
        return {key:format10_log_signature(value) for key,value in fields.items()
                if key not in ('采集帧身份','观察帧时间','observed_at','动作图标目录')}
    if isinstance(fields,list): return [format10_log_signature(value) for value in fields]
    return fields

def game_window(include_minimized=False, details=False):
    """查找唯一游戏窗口；普通桌面截图排除最小化窗口，WGC可保留其句柄。"""
    matches=[]
    query=ctypes.windll.kernel32.QueryFullProcessImageNameW
    query.argtypes=(wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD))
    query.restype=wintypes.BOOL
    def visit(hwnd,_):
        if not win32gui.IsWindowVisible(hwnd) or (not include_minimized and win32gui.IsIconic(hwnd)): return
        try:
            _,pid=win32process.GetWindowThreadProcessId(hwnd)
            process=win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION,False,pid)
            try:
                buf=ctypes.create_unicode_buffer(32768); length=wintypes.DWORD(len(buf))
                if not query(int(process),0,buf,ctypes.byref(length)) or Path(buf.value).name.lower() not in WOW_EXECUTABLES: return
                process_path=buf.value
            finally: process.Close()
            left,top=win32gui.ClientToScreen(hwnd,(0,0)); rect=win32gui.GetClientRect(hwnd)
            window_rect=tuple(int(v) for v in win32gui.GetWindowRect(hwnd))
            extended_rect=None
            try:
                bounds=wintypes.RECT()
                if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd,9,ctypes.byref(bounds),ctypes.sizeof(bounds))==0:
                    extended_rect=(int(bounds.left),int(bounds.top),int(bounds.right),int(bounds.bottom))
            except (AttributeError,OSError): pass
            if rect[2]>0 and rect[3]>0:
                matches.append({'hwnd':int(hwnd),'pid':int(pid),'process_path':process_path,
                                'window_title':win32gui.GetWindowText(hwnd),'window_class':win32gui.GetClassName(hwnd),
                                'client_bounds':(left,top,left+rect[2],top+rect[3]),
                                'window_bounds':window_rect,'extended_frame_bounds':extended_rect,
                                'minimized':bool(win32gui.IsIconic(hwnd))})
        except Exception: return
    win32gui.EnumWindows(visit,None)
    if len(matches)>1: raise ValueError('发现多个游戏窗口，无法确定观察对象')
    record=matches[0] if matches else None
    return record if details else (record['client_bounds'] if record else None)

def read_tef_db(path):
    path=Path(path)
    if path.stat().st_size > MAX_BYTES: raise ValueError('配置文件超出大小限制')
    parser=_Parser(path.read_text(encoding='utf-8-sig'))
    if parser.take()!=('name','TEF_DB'): raise ValueError('不是 TEF_DB 配置文件')
    parser.take('='); data=parser.value()
    if parser.peek() or not isinstance(data,dict): raise ValueError('配置含额外内容或格式无效')
    return data


def encode(value):
    if isinstance(value,dict): return {'__table__': [[k,encode(v)] for k,v in value.items()]}
    if isinstance(value,list): return {'__list__': [encode(x) for x in value]}
    return value


def decode_saved(value):
    if isinstance(value,dict) and set(value)=={'__table__'}:
        return {k:decode_saved(v) for k,v in value['__table__']}
    if isinstance(value,dict) and set(value)=={'__list__'}: return [decode_saved(v) for v in value['__list__']]
    return value


def collections(db):
    plans=[]
    for key,group in (db.get('classProfiles') or {}).items():
        if isinstance(key,str) and isinstance(group,dict):
            for scene in ('single','multi','third'):
                rows=group.get(scene,{})
                if isinstance(rows,dict): plans.append(('列表循环',key,scene,rows))
    custom=(db.get('apl') or {}).get('custom',{})
    for key,group in custom.items() if isinstance(custom,dict) else []:
        if isinstance(key,str) and isinstance(group,dict):
            for scene in ('single','multi','third'):
                rows=group.get(scene,{})
                if isinstance(rows,dict): plans.append(('优先级推荐',key+':base',scene,rows))
    maintenance=db.get('maintenance') or {}
    for key,config in maintenance.items() if isinstance(maintenance,dict) else []:
        if isinstance(key,str) and isinstance(config,dict) and isinstance(config.get('rows'),dict):
            plans.append(('增益与紧急',key+':base','maintenance',config['rows']))
    classes=set()
    for _,cls,_,_ in plans:
        if isinstance(cls,str) and cls.endswith(':base'): classes.add(cls[:-5])
    existing={cls[:-5] for kind,cls,_,_ in plans if kind=='增益与紧急' and cls.endswith(':base')}
    for cls in sorted(classes-existing):
        if cls not in maintenance: plans.append(('增益与紧急',cls+':base','maintenance',{}))
    return plans


def library(plans):
    result={}
    def scan(row):
        if not isinstance(row,dict): return
        sid=row.get('spellID'); name=row.get('name')
        if type(sid) is int and sid>0:
            result[(sid,str(name or '名称未知'))]={'spellID':sid,'name':str(name or '名称未知')}
        group=row.get('group')
        if isinstance(group,dict):
            for step in (group.get('steps') or {}).values(): scan(step)
    for _,_,_,rows in plans:
        for row in rows.values(): scan(row)
    return sorted(result.values(),key=lambda r:(r['name'],r['spellID']))


class Observer:
    def __init__(self,log_directory=None,protocol=9,performance=None,*,capture_backend='gdi',log_max_bytes=2*1024*1024,log_retention_days=30):
        self.protocol=protocol
        self.events=queue.Queue(maxsize=1); self.stop_event=threading.Event(); self.thread=None; self.visual_observations=(); self.latest=None; self.log_directory=log_directory; self.log=None
        self.performance=performance
        self.capture_backend=capture_backend if capture_backend in ('gdi','pillow','wgc') else 'gdi'
        self.log_max_bytes=max(1,min(int(log_max_bytes),10*1024*1024))
        self.log_retention_days=max(1,min(int(log_retention_days),365))
    def post(self,value):
        self.latest=value
        try: self.events.get_nowait()
        except queue.Empty: pass
        try: self.events.put_nowait(value)
        except queue.Full: pass
    def start(self):
        if self.thread and self.thread.is_alive():
            if not self.stop_event.is_set(): return
            self.thread.join(timeout=1)
            if self.thread.is_alive(): return
        while not self.events.empty():
            try: self.events.get_nowait()
            except queue.Empty: break
        self.log=SessionLog(self.log_directory,max_bytes=self.log_max_bytes,retention_days=self.log_retention_days) if self.log_directory else None
        self.latest=None
        self.stop_event.clear(); self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start()
    def stop(self): self.stop_event.set(); self.visual_observations=(); self.latest=None
    def run(self):
        return self.run_format10() if self.protocol==10 else self.run_format9_archived()
    def run_format10(self):
        reader=Format10Observer(); previous=None; previous_fields=None; previous_target=Ellipsis; heartbeat_at=None
        if self.capture_backend=='wgc': capture=WgcMatrixCapture(); backend='wgc'
        elif self.capture_backend=='pillow': capture=None; backend='pillow'
        else:
            try: capture=GDIMatrixCapture(); backend='gdi'
            except Exception: capture=None; backend='pillow'
        if self.performance: self.performance.set_environment(**{"截图后端":backend})
        if self.log:
            self.log.write('observe_start',note='Format 10 观察；模拟帧不授权输入',target_interval_ms=20,protocol=10)
            self.log.write('capture_backend',backend=backend,reason=None if backend!='pillow' or self.capture_backend=='pillow' else 'GDI初始化失败')
        previous_loop_started=None
        try:
            while not self.stop_event.is_set():
                bounds=None
                loop_started=time.perf_counter()
                if self.performance and previous_loop_started is not None:
                    self.performance.record('TEK桌面观察间隔毫秒',(loop_started-previous_loop_started)*1000)
                previous_loop_started=loop_started
                try:
                    window=game_window(include_minimized=True,details=True) if backend=='wgc' else None
                    rect=window['client_bounds'] if window else (None if backend=='wgc' else game_window())
                    if backend=='wgc':
                        target_signature=None if window is None else tuple(window.get(key) for key in
                            ('hwnd','pid','process_path','window_title','window_class','client_bounds','window_bounds','extended_frame_bounds','minimized'))
                        if target_signature!=previous_target:
                            if self.log:
                                self.log.write('capture_target',target=window)
                            previous_target=target_signature
                    if not rect:
                        if backend=='wgc': capture.set_target(None)
                        reader.reset(); result=('DISCONNECTED','未发现可见游戏窗口',None)
                    else:
                        if backend=='wgc':
                            if capture.target_hwnd!=window['hwnd']:
                                capture.set_target(window['hwnd']); reader.reset()
                        x=rect[0]+FORMAT10_X; y=rect[1]+FORMAT10_Y; s=FORMAT10_CELL
                        if x+160*s>rect[2] or y+16*s>rect[3]: raise ValueError('游戏客户区小于 Format 10 矩阵')
                        bounds=(x,y,x+160*s,y+16*s)
                        capture_started=time.perf_counter()
                        if backend=='wgc':
                            try:
                                sample=capture.capture(bounds,rect,window['window_bounds'],
                                                       extended_bounds=window.get('extended_frame_bounds'),
                                                       timeout_seconds=0.30)
                                image=sample.image; captured=sample.captured_at
                            except WgcFrameTimeout as exc:
                                reader.reset(); image=None; result=('STALE',str(exc),None)
                        elif capture is not None:
                            try: image=capture.capture(bounds)
                            except Exception:
                                capture=None; backend='pillow'; image=ImageGrab.grab(bbox=bounds,all_screens=True)
                                if self.performance: self.performance.set_environment(**{"截图后端":backend})
                        else: image=ImageGrab.grab(bbox=bounds,all_screens=True)
                        if backend!='wgc': captured=time.monotonic()
                        capture_finished=time.perf_counter()
                        if self.performance:
                            self.performance.record('TEK屏幕采集毫秒',(capture_finished-capture_started)*1000)
                            if image is not None: self.performance.count('桌面截图次数')
                        if image is not None:
                            parse_started=time.perf_counter()
                            # 观察帧身份保存完整游戏客户区；bounds 只是矩阵截图裁切区域。
                            result=reader.read(image,s,captured if backend=='wgc' else time.monotonic(),rect)
                            parsed=time.perf_counter()
                            if self.performance: self.performance.record('Format10解析毫秒',(parsed-parse_started)*1000)
                    self.visual_observations=(); self.post(result)
                    fields=result[2] if isinstance(result,tuple) and len(result)>2 and isinstance(result[2],dict) else {}
                    frame=fields.get('采集帧身份',{}) if isinstance(fields,dict) else {}
                    if self.performance:
                        self.performance.observe_frame(result[0],frame.get('session'),frame.get('tick'),time.monotonic())
                        self.performance.record('TEK观察单轮处理毫秒',(time.perf_counter()-loop_started)*1000)
                    if self.log and result[0]=='OBSERVING' and isinstance(result[2],dict):
                        log_fields=dict(result[2])
                        signature=format10_log_signature(log_fields)
                        if signature!=previous_fields:
                            previous_fields=signature
                            self.log.write('format10_public_state',fields=log_fields)
                        heartbeat_now=time.monotonic()
                        if heartbeat_at is None or heartbeat_now-heartbeat_at>=5.0:
                            frame=log_fields.get('采集帧身份',{})
                            self.log.write('format10_heartbeat',backend=backend,frame=frame,
                                           field_count=len(log_fields))
                            heartbeat_at=heartbeat_now
                    elif result[0]!='OBSERVING': previous_fields=None
                    signature=result[0]
                    if self.log and signature!=previous:
                        self.log.write('format10_quality',status=signature,reason=result[1],backend=backend)
                        if signature=='INVALID' and bounds is not None:
                            self.log.write('format10_geometry_hint',cell_size=FORMAT10_CELL,
                                           bounds=bounds,
                                           hint='Format 10 格宽为1物理像素；格距不符请重载游戏端插件并检查UI缩放，桌面端不自动跟随')
                        previous=signature
                except Exception as exc:
                    reader.reset(); self.visual_observations=(); self.post(('INVALID','Format 10 读取失败：'+type(exc).__name__+'：'+str(exc),None))
                    if self.performance:
                        self.performance.observe_frame('INVALID',None,None,time.monotonic())
                        self.performance.count('观察异常')
                    if self.log and previous!='INVALID': self.log.write('format10_quality',status='INVALID',reason=type(exc).__name__); previous='INVALID'
                self.stop_event.wait(SAMPLE_INTERVAL_SECONDS)
        finally:
            if capture is not None and hasattr(capture,'close'): capture.close()
            if self.log: self.log.write('observe_stop',protocol=10)
    def run_format9_archived(self):
        store=StateStore()
        configured=ConfiguredObservations(); independent_visuals=IndependentVisuals()
        names=NameCatalog()
        tracker=SpellEventTracker(); configured_logged={}; independent_logged={}; previous_status=None; previous_extension=None; previous_reason=None; previous_queue=None
        sample_last=None; sample_count=0; sample_sum=0.0; sample_max=0.0; sample_report=time.monotonic()
        heartbeat_identity=None; heartbeat_time=None; heartbeat_repeat=0; heartbeat_changes=0; heartbeat_sum=0.0; heartbeat_max=0.0; heartbeat_sessions=0
        capture_count=0; capture_sum=0.0; decode_sum=0.0; capture_mode='gdi'; capture_failure=None
        try: capture=GDIMatrixCapture()
        except Exception as exc: capture=None; capture_mode='pillow'; capture_failure=type(exc).__name__
        if self.log: self.log.write('observe_start',note='事件仅为观察记录，不代表派发回执',target_interval_ms=20)
        if self.log: self.log.write('capture_backend',backend=capture_mode,reason=capture_failure)
        while not self.stop_event.is_set():
            sample_now=time.monotonic()
            if sample_last is not None:
                elapsed=sample_now-sample_last
                if elapsed>=0: sample_count+=1; sample_sum+=elapsed; sample_max=max(sample_max,elapsed)
            sample_last=sample_now
            frame_status='INVALID'; ext_quality=None; observation=None; frame_reason=None; queue_quality=None
            try:
                rect=game_window()
                if not rect:
                    frame_status='DISCONNECTED'
                    frame_reason='未发现可见游戏窗口，或窗口已最小化'
                    self.visual_observations=(); configured.reset()
                    store.invalidate('DISCONNECTED','未发现可见游戏窗口，或窗口已最小化'); self.post(('DISCONNECTED','未发现可见游戏窗口，或窗口已最小化',None))
                else:
                    x=rect[0]+MATRIX_X; y=rect[1]+MATRIX_Y; s=MATRIX_CELL
                    if x+32*s>rect[2] or y+54*s>rect[3]: raise ValueError('游戏客户区小于实验矩阵')
                    bounds=(x,y,x+32*s,y+54*s); capture_start=time.monotonic()
                    if capture is not None:
                        try: image=capture.capture(bounds)
                        except Exception as exc:
                            capture=None; capture_mode='pillow'
                            if self.log: self.log.write('capture_backend',backend=capture_mode,reason=type(exc).__name__)
                            image=ImageGrab.grab(bbox=bounds,all_screens=True)
                    else: image=ImageGrab.grab(bbox=bounds,all_screens=True)
                    captured=time.monotonic(); obs=decode(image,s); decoded=time.monotonic()
                    capture_count+=1; capture_sum+=captured-capture_start; decode_sum+=decoded-captured
                    if not obs.layout_complete:
                        frame_status='INCOMPLETE'
                        frame_reason='实验矩阵区域不足'
                        self.visual_observations=()
                        store.invalidate('INVALID','基础帧有效但区域不足'); self.post(('INCOMPLETE','基础帧有效；实验矩阵不足35行，扩展不可用',None))
                    elif obs.mode!=1: frame_status='SIMULATED'; self.visual_observations=(); store.invalidate('INVALID','模拟帧'); self.post(('SIMULATED','检测到模拟帧，未作为实机连接',None))
                    else:
                        quality=store.accept(obs,time.monotonic())
                        frame_status=quality; observation=obs; ext_quality=getattr(obs,'spell_event_quality','UNKNOWN')
                        queue_quality=getattr(obs,'spell_queue_quality',None)
                        frame_reason=store.last_error
                        fields={k:f.value for k,f in store.fields.items() if f.quality=='PUBLIC'} if quality=='VALID' else None
                        if fields is not None:
                            fields['字段质量诊断']={k:{'quality':f.quality,'source':getattr(f,'source',None),'reason':getattr(f,'reason',None),'observed_at':getattr(f,'observed_at',None)} for k,f in store.fields.items()}
                        if fields is not None and hasattr(obs,'spells') and hasattr(obs,'skill_details'):
                            fields['技能公开状态']=public_skill_state(obs)
                            fields['当前精确技能资格']={sid:True for i,sid in enumerate(obs.spells)
                                if type(sid) is int and sid>0 and obs.values[14+i]==1
                                and obs.skill_details[i][6]==1 and obs.skill_details[i][7]==0
                                and obs.skill_details[i][0]==1 and obs.skill_details[i][2]==0 and obs.skill_details[i][5]==0
                                and len(obs.skill_context)>i and obs.skill_context[i][0]==0 and obs.skill_context[i][1]==0}
                            q=getattr(obs,'arcane_qualification',())
                            fields['当前精确技能资格'].pop(10157,None)
                            if len(q)==8:
                                skill=fields['技能公开状态']
                                for key,value,reason,invert in (('learned',q[0],q[1],False),('usable',q[4],q[5],False),('power_ok',q[6],q[7],True)):
                                    skill[key].pop(10157,None)
                                    if value in (0,1) and reason==0: skill[key][10157]=not bool(value) if invert else bool(value)
                                if q==(1,0,1,0,1,0,0,0): fields['当前精确技能资格'][10157]=True
                        if fields is not None and hasattr(obs,'session') and hasattr(obs,'tick'):
                            fields['采集帧身份']={'session':obs.session,'tick':obs.tick,'observed_at':captured,'bounds':rect}
                        if fields is not None and getattr(obs,'spell_event_quality',None)=='VALID':
                            sequence,kind,spell_id=obs.spell_event
                            fields['施法事件扩展']={'session':obs.session,'sequence':sequence,'kind':kind,'spellID':spell_id}
                        if fields is not None and hasattr(obs,'configured_quality'):
                            configured.accept(obs,time.monotonic())
                            fields['配置观察']=attach_native(configured.snapshot(time.monotonic()),getattr(store,'native_conditions',{}))
                            fields['配置观察质量']=getattr(obs,'configured_quality','UNKNOWN')
                            fields['配置观察诊断']={'revision':configured.revision,'total':configured.total,'reason':configured.reason}
                            independent=getattr(obs,'independent_slots',())
                            if getattr(obs,'independent_quality',None)=='VALID':
                                live=[(slot,row) for slot,row in enumerate(independent) if row.get('kind') in (1,2)]
                                if len(live)==configured.total:
                                    visual=independent_visuals.update(obs)
                                    fields['配置观察']=[dict(index=i+1,slot=slot+1,revision=configured.revision,kind='aura' if row['kind']==1 else 'cdm',enabled=row['enabled'],value=True if row['status']==1 else False if row['status']==2 else (visual.get(slot)=='MATCHED' if slot in visual else None),quality='PUBLIC' if row['status'] in (1,2) else 'NATIVE_VISUAL' if slot in visual else 'UNKNOWN',reason=row['reason'],spellID=row['spellID'] or None,cooldownID=row['cooldownID'] or None,flags=row['flags'],threshold=row['threshold'] or None,observed_at=captured) for i,(slot,row) in enumerate(live)]
                                else: fields['配置观察质量']='INVALID'; fields['配置观察诊断']['reason']='独立槽数量不匹配'
                            else: fields['配置观察质量']='INVALID'; fields['配置观察诊断']['reason']='独立槽扩展无效'
                        else: configured.reset()
                        if fields is not None and hasattr(obs,'spell_queue_quality'):
                            fields['施法事件队列质量']=obs.spell_queue_quality
                        self.visual_observations=tuple({'spellID':sid,'condition':kind,'minimum':minimum,'value':entry.value,'quality':entry.quality,'observed_at':entry.observed_at}
                            for (sid,kind,minimum),entry in getattr(store,'native_conditions',{}).items()) if fields is not None else ()
                        if fields is not None and getattr(obs,'action_quality',None)=='VALID':
                            names.accept(obs)
                            fields['动作目录']=[{'button':i+1,'id':row[0],'key':row[1],
                                'kind':'item' if row[4] else 'macro' if row[3] else 'spell',
                                'name':names.get(row[4],row[0])} for i,row in enumerate(obs.action_buttons) if row[0]]
                        reason=store.last_error or ''
                        if quality=='VALID':
                            states={'VALID':'有效','TRUNCATED':'区域不足','SIMULATED':'模拟','NOT_CONFIGURED':'未配置','INVALID':'校验失败或不可识别','EMPTY':'无名称片段','BLOCKED':'等待动作扩展','UNKNOWN':'未知'}
                            reason='基础帧有效；动作扩展：'+states.get(getattr(obs,'action_quality','UNKNOWN'),'未知')+'；名称：'+states.get(getattr(obs,'name_quality','UNKNOWN'),'未知')+'；环境：'+states.get(getattr(obs,'environment_quality','UNKNOWN'),'未知')
                        self.post((quality,reason,fields))
            except Exception as exc:
                frame_reason=type(exc).__name__+': '+str(exc)
                self.visual_observations=(); configured.reset()
                store.invalidate('INVALID',type(exc).__name__); self.post(('INVALID','AP 识别失败，可能被遮挡或隐藏：'+str(exc),None))
            if frame_status!='VALID':
                configured.reset(); configured_logged.clear(); heartbeat_identity=None; heartbeat_time=None
            if self.log and frame_status=='VALID' and observation is not None:
                identity=(getattr(observation,'session',None),getattr(observation,'tick',None))
                if all(type(v) is int for v in identity):
                    if identity==heartbeat_identity: heartbeat_repeat+=1
                    elif heartbeat_identity is not None and identity[0]==heartbeat_identity[0] and heartbeat_time is not None:
                        delta=sample_now-heartbeat_time
                        if delta>=0: heartbeat_changes+=1; heartbeat_sum+=delta; heartbeat_max=max(heartbeat_max,delta)
                        heartbeat_time=sample_now
                    else:
                        heartbeat_sessions+=1; heartbeat_time=sample_now
                    heartbeat_identity=identity
                page=getattr(observation,'configured_observation',())
                independent_fields=fields if isinstance(fields,dict) else {}
                independent_rows=independent_fields.get('配置观察',()) if independent_fields.get('配置观察质量')=='VALID' else ()
                if getattr(observation,'independent_quality',None)=='VALID':
                    for row in independent_rows:
                        if not isinstance(row,dict) or 'slot' not in row: continue
                        slot=row['slot']; signature=tuple(row.get(k) for k in ('revision','kind','enabled','spellID','cooldownID','flags','threshold','quality','value','reason'))
                        if independent_logged.get(slot)!=signature:
                            independent_logged[slot]=signature
                            self.log.write('independent_slot',ap_session=observation.session,ap_tick=observation.tick,**{k:v for k,v in row.items() if k!='observed_at'})
                else: independent_logged.clear()
                page_quality=getattr(observation,'configured_quality','UNKNOWN')
                if page_quality=='VALID' and page and page[1] and page[3] in (1,2):
                    revision,index,total,kind,enabled,value,why,spell,cooldown,flags,threshold=page
                    row=next((r for r in configured.snapshot(time.monotonic()) if r['index']==index),None)
                    signature=(revision,index,total,enabled,value,why,spell,cooldown,flags,getattr(observation,'configured_visual','UNKNOWN'),row.get('quality') if row else None,row.get('value') if row else None)
                    if configured_logged.get(index)!=signature:
                        configured_logged[index]=signature
                        self.log.write('configured_aura' if kind==1 else 'configured_cdm',ap_session=observation.session,ap_tick=observation.tick,
                            revision=revision,index=index,total=total,enabled=bool(enabled),category=flags if kind==2 else None,flags=flags,threshold=threshold or None,
                            cooldownID=cooldown or None,spellID=spell or None,raw_status=value,reason=why,
                            visual=getattr(observation,'configured_visual','UNKNOWN'),
                            quality=row.get('quality') if row else 'UNKNOWN',value=row.get('value') if row else None)
                elif page_quality!='VALID': configured_logged.clear()
            if self.log:
                if frame_status!=previous_status or ext_quality!=previous_extension or frame_reason!=previous_reason or queue_quality!=previous_queue:
                    self.log.write('frame_quality',status=frame_status,spell_event_quality=ext_quality,spell_queue_quality=queue_quality,reason=frame_reason)
                    previous_status,previous_extension,previous_reason,previous_queue=frame_status,ext_quality,frame_reason,queue_quality
                if frame_status=='VALID' and observation is not None:
                    if hasattr(observation,'spell_queue_quality'):
                        results=tracker.accept_queue(observation.session,observation.spell_event_queue,observation.spell_queue_quality)
                    else: results=[tracker.accept(observation.session,getattr(observation,'spell_event',()),ext_quality)]
                    for result in results:
                        if result['status'] not in ('UNCHANGED','UNKNOWN'):
                            self.log.write('spell_event',ap_session=observation.session,ap_tick=observation.tick,**result)
                else: tracker.reset()
                if sample_now-sample_report>=5 and sample_count:
                    self.log.write('sampling_stats',samples=sample_count,mean_interval_ms=round(sample_sum*1000/sample_count,1),max_interval_ms=round(sample_max*1000,1),backend=capture_mode,capture_samples=capture_count,mean_capture_ms=round(capture_sum*1000/capture_count,1) if capture_count else None,mean_decode_ms=round(decode_sum*1000/capture_count,1) if capture_count else None)
                    pages=configured.snapshot(sample_now)
                    self.log.write('observation_stats',repeated_heartbeats=heartbeat_repeat,heartbeat_changes=heartbeat_changes,session_starts=heartbeat_sessions,mean_heartbeat_ms=round(heartbeat_sum*1000/heartbeat_changes,1) if heartbeat_changes else None,max_heartbeat_ms=round(heartbeat_max*1000,1) if heartbeat_changes else None,configuration_revision=configured.revision,configuration_total=configured.total,configuration_received=len(pages),configuration_stale=sum(1 for p in pages if p.get('reason')=='STALE'),configuration_unknown=sum(1 for p in pages if p.get('quality')=='UNKNOWN'))
                    heartbeat_repeat=heartbeat_changes=heartbeat_sessions=0; heartbeat_sum=heartbeat_max=0.0
                    sample_count=0; sample_sum=0.0; sample_max=0.0; sample_report=sample_now; capture_count=0; capture_sum=0.0; decode_sum=0.0
                self.log.maintain()
            self.stop_event.wait(max(0.0,SAMPLE_INTERVAL_SECONDS-(time.monotonic()-sample_now)))
        if self.log: self.log.write('observe_stop')
