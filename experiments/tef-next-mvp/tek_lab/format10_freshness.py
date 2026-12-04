"""格式10帧新鲜度独立模型；不授权输入。"""
import math

class FrameFreshness:
    def __init__(self,timeout=1.5):
        if type(timeout) not in (int,float) or not math.isfinite(timeout) or timeout<=0: raise ValueError('超时时间无效')
        self.timeout=timeout; self.reset()
    def reset(self): self.session=None; self.sequence=None; self.revision=None; self.advanced=None
    def accept(self,frame,now):
        if type(now) not in (int,float) or not math.isfinite(now): self.reset(); return 'INVALID'
        s=getattr(frame,'session',None); seq=getattr(frame,'sequence',None); rev=getattr(frame,'revision',None)
        if any(type(x) is not int for x in (s,seq,rev)) or not 1<=s<=0xffffffff or not 0<=seq<=0xffffffff or not 1<=rev<=65535:
            self.reset(); return 'INVALID'
        if self.session!=s or self.revision!=rev:
            self.session=s; self.sequence=seq; self.revision=rev; self.advanced=None; return 'WAITING'
        if seq<self.sequence: self.reset(); return 'REPLAY'
        if seq==self.sequence:
            return 'VALID' if self.advanced is not None and 0<=now-self.advanced<=self.timeout else 'STALE'
        if self.advanced is not None and now<self.advanced: self.reset(); return 'INVALID'
        if self.advanced is not None and now-self.advanced>self.timeout:
            self.sequence=seq; self.advanced=None; return 'WAITING'
        self.sequence=seq; self.advanced=now; return 'VALID'
