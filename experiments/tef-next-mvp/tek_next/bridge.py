"""只读 AP 观察及原 TEF_DB 字面量导入。"""
from pathlib import Path
import ctypes
from ctypes import wintypes
import queue
import threading
import time
from asset_manifest import _Parser, MAX_BYTES
from layout import MATRIX_X, MATRIX_Y, MATRIX_CELL
from protocol import decode
from state_store import StateStore
from name_catalog import NameCatalog
import win32api
import win32con
import win32gui
import win32process
from PIL import ImageGrab



WOW_EXECUTABLES = frozenset(('wow.exe','wowb.exe','wowclassic.exe','wowclassicb.exe'))
KEY_CODES={1:'Q',2:'E',3:'R',4:'F',5:'1',6:'2',7:'3',8:'4',9:'5',10:'Z',11:'X',12:'C',13:'V',14:'T',15:'G',16:'F1',17:'F2',18:'F3',19:'F4',20:'`',24:'6',25:'7',26:'8',27:'9',28:'0',29:'-',30:'='}

def key_label(token):
    if type(token) is not int or not 0<=token<256: return None
    base=KEY_CODES.get(token%64)
    return ('','ALT-','CTRL-','SHIFT-')[token//64]+base if base else None

def game_window():
    """查找唯一可见游戏窗口；屏幕采样仍需通过完整校验及心跳确认。"""
    matches=[]
    query=ctypes.windll.kernel32.QueryFullProcessImageNameW
    query.argtypes=(wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD))
    query.restype=wintypes.BOOL
    def visit(hwnd,_):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd): return
        try:
            _,pid=win32process.GetWindowThreadProcessId(hwnd)
            process=win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION,False,pid)
            try:
                buf=ctypes.create_unicode_buffer(32768); length=wintypes.DWORD(len(buf))
                if not query(int(process),0,buf,ctypes.byref(length)) or Path(buf.value).name.lower() not in WOW_EXECUTABLES: return
            finally: process.Close()
            left,top=win32gui.ClientToScreen(hwnd,(0,0)); rect=win32gui.GetClientRect(hwnd)
            if rect[2]>0 and rect[3]>0: matches.append((left,top,left+rect[2],top+rect[3]))
        except Exception: return
    win32gui.EnumWindows(visit,None)
    if len(matches)>1: raise ValueError('发现多个游戏窗口，无法确定观察对象')
    return matches[0] if matches else None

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
    def __init__(self):
        self.events=queue.Queue(maxsize=1); self.stop_event=threading.Event(); self.thread=None
    def post(self,value):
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
        self.stop_event.clear(); self.thread=threading.Thread(target=self.run,daemon=True); self.thread.start()
    def stop(self): self.stop_event.set()
    def run(self):
        store=StateStore()
        names=NameCatalog()
        while not self.stop_event.is_set():
            try:
                rect=game_window()
                if not rect:
                    store.invalidate('DISCONNECTED','未发现可见游戏窗口，或窗口已最小化'); self.post(('DISCONNECTED','未发现可见游戏窗口，或窗口已最小化',None))
                else:
                    x=rect[0]+MATRIX_X; y=rect[1]+MATRIX_Y; s=MATRIX_CELL
                    if x+32*s>rect[2] or y+35*s>rect[3]: raise ValueError('游戏客户区小于实验矩阵')
                    obs=decode(ImageGrab.grab(bbox=(x,y,x+32*s,y+35*s),all_screens=True),s)
                    if not obs.layout_complete:
                        store.invalidate('INVALID','基础帧有效但区域不足'); self.post(('INCOMPLETE','基础帧有效；实验矩阵不足35行，扩展不可用',None))
                    elif obs.mode!=1: store.invalidate('INVALID','模拟帧'); self.post(('SIMULATED','检测到模拟帧，未作为实机连接',None))
                    else:
                        quality=store.accept(obs,time.monotonic())
                        fields={k:f.value for k,f in store.fields.items() if f.quality=='PUBLIC'} if quality=='VALID' else None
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
                store.invalidate('INVALID',type(exc).__name__); self.post(('INVALID','AP 识别失败，可能被遮挡或隐藏：'+str(exc),None))
            self.stop_event.wait(.2)
