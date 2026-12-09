"""公开自动攻击状态确认；不是施法成功回执，不维护技能成功历史。"""
import math

def _frame(fields,now):
    if not isinstance(fields,dict) or type(now) not in (int,float) or not math.isfinite(now): return None
    frame=fields.get('采集帧身份'); stamp=fields.get('观察帧时间')
    if not isinstance(frame,dict) or type(stamp) not in (int,float) or not math.isfinite(stamp) or not 0<=now-stamp<=.5:return None
    session,tick=frame.get('session'),frame.get('tick')
    target=fields.get('目标代次')
    if type(session) is not int or not 1<=session<=0xffffffff or type(tick) is not int or not 0<=tick<=0xffffffff or type(target) is not int:return None
    if fields.get('自动攻击状态来源')!='PUBLIC':return None
    if any(fields.get(key)!=1 for key in ('目标存在','目标敌对','目标存活')):return None
    return session,tick,target

class AttackConfirmation:
    def __init__(self):self.baseline=None
    def arm(self,request_id,fields,now):
        self.baseline=None
        frame=_frame(fields,now)
        if frame is None or fields.get('自动攻击状态') is not False:return False
        self.baseline=(request_id,*frame,now);return True
    def observe(self,request_id,fields,now,manual_clear):
        if not self.baseline or manual_clear is not True:return None
        rid,session,tick,target,issued=self.baseline
        if rid!=request_id or not 0<=now-issued<=.75:return None
        frame=_frame(fields,now)
        if frame is None or frame[0]!=session or frame[2]!=target:return None
        delta=(frame[1]-tick)%0x100000000
        if not 0<delta<0x80000000 or fields.get('自动攻击状态') is not True:return None
        return {'status':'OBSERVED_ACTION_ACTIVE','basis':'PUBLIC_AUTO_ATTACK_TRANSITION',
            'request_id':rid,'spellID':6603,'source':'PUBLIC','session':session,
            'baseline_tick':tick,'tick':frame[1],'target_generation':target,
            'before':False,'after':True,'manual_clear':True}
