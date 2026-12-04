"""Format 10 模拟帧识别；真实字段尚未验收，不能授权输入。"""
from format10_wire import decode_frame
from format10_freshness import FrameFreshness

class Format10Observer:
    def __init__(self): self.freshness=FrameFreshness()
    def reset(self): self.freshness.reset()
    def read(self,image,size,now):
        try: frame=decode_frame(image,size)
        except (ValueError,TypeError,IndexError):
            self.reset(); return 'INVALID','Format 10 校验失败或区域不匹配',None
        quality=self.freshness.accept(frame,now)
        description='Format 10 · 会话 %s · 序号 %s · 代次 %s · %s' % (frame.session,frame.sequence,frame.revision,quality)
        if quality!='VALID': return quality,description,None
        if frame.mode==0: return 'SIMULATED',description+' · 模拟帧，仅观察',None
        return 'UNSUPPORTED',description+' · 真实状态尚未接入，禁止输入',None
