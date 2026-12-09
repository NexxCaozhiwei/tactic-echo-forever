"""HUD 独立只读消费：复制生命周期，复用现有策略解释器。"""
import copy
from priority_preview import preview_priority

class HudRecommendation:
    def __init__(self):
        self.key=None
        self.report=None
        self.time=None

    def refresh(self,fields,now,context,rows,runtime,policy,namespace,runner=None):
        stamp=fields.get('观察帧时间') if isinstance(fields,dict) else None
        if type(stamp) not in (int,float) or not 0<=now-stamp<=0.5:
            self.key=None; self.report=None; self.time=None
            return {'status':'UNKNOWN','reason':'HUD 观察过期或无效','candidate':None,'rows':[]}
        # 含完整观察和生命周期修订；新字典但内容相同不会失去推荐。
        key=(repr(context),repr(fields),repr(rows),repr(runtime),repr(getattr(policy,'__dict__',None)),repr(getattr(runner,'__dict__',None)))
        if key==self.key and self.time is not None and 0<=now-self.time<0.05:
            return self.report
        runtime=copy.deepcopy(runtime)
        if runner is None:
            report=preview_priority(rows,fields,now,runtime_state=runtime,
                trigger_policy=copy.deepcopy(policy),trigger_namespace=namespace,observe_triggers=False)
        else:
            cloned=copy.deepcopy(runner)
            if cloned.phase=='PAUSED' and not cloned.session_review_required: cloned.phase='ARMED'
            report=cloned.prepare(fields,fields.get('动作目录',[]),now,runtime)
        self.key=key; self.time=now; self.report=report
        return report
