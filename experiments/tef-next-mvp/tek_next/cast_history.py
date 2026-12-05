"""公开成功事件的短期技能历史；人工施放与自动施放共用精确技能身份。"""
import math

EVENT_RING_SIZE=8
MAX_CAST_IDENTITIES=16
MAX_TRACKED_SPELLS=128

class CastHistory:
    def __init__(self): self.reset()

    def reset(self):
        self.session=None; self.sequence=None; self.tokens={}; self.last_success={}
        self.unknown_since=None; self.saturated=False; self.last_reason='等待 Format 10 施法历史'
        self.active_cast=None; self.active_cast_known=False

    def _unknown(self,now,reason):
        if self.unknown_since is None or now>self.unknown_since: self.unknown_since=now
        self.last_reason=reason

    def observe(self,fields,now):
        if type(now) not in (int,float) or not math.isfinite(now): return False
        frame=fields.get('采集帧身份') if isinstance(fields,dict) else None
        events=fields.get('施法事件观察') if isinstance(fields,dict) else None
        if not isinstance(frame,dict) or not isinstance(events,dict) or events.get('身份版本')!=2:
            self._unknown(now,'施法事件身份或采集帧未知'); return False
        session=frame.get('session'); sequence=events.get('序号'); entries=events.get('事件')
        if type(session) is not int or not 1<=session<=0xffffffff or type(sequence) is not int or not 0<=sequence<=0xffffffff or not isinstance(entries,(list,tuple)) or len(entries)>EVENT_RING_SIZE:
            self._unknown(now,'施法历史字段无效'); return False
        changed=self.session!=session
        if changed:
            self.session=session; self.sequence=None; self.tokens={}; self.last_success={}; self.unknown_since=now; self.saturated=False
            self.active_cast=None; self.active_cast_known=False
            self.last_reason='AP 会话刚建立；先等待一个完整人工内置 CD 窗口'
        previous=self.sequence
        fresh=[]; ring=[]
        for event in entries:
            if not isinstance(event,dict): self._unknown(now,'施法事件记录无效'); return False
            serial=event.get('序号'); kind=event.get('类型'); spell=event.get('技能ID'); token=event.get('施法身份')
            if type(serial) is not int or not 1<=serial<=0xffffffff or type(kind) is not int or kind not in (0,3,4,5,6,7,8,9,10,11):
                self._unknown(now,'施法事件序号或类型无效'); return False
            if kind==0:
                item=(serial,kind,None,None)
                if previous is None or serial>previous: self._unknown(now,'出现技能身份不可公开的施法事件')
            else:
                if type(spell) is not int or spell<=0 or (token is not None and (type(token) is not int or token<=0)):
                    self._unknown(now,'施法事件缺少公开身份'); continue
                item=(serial,kind,spell,token)
            ring.append(item)
            if previous is None or serial>previous: fresh.append(item)
        fresh.sort(key=lambda item:item[0])
        ring_complete=(len(ring)==len(entries) and bool(ring)
                       and ring[0][0]==sequence-len(entries)+1
                       and ring[-1][0]==sequence
                       and all(b[0]==a[0]+1 for a,b in zip(ring,ring[1:])))
        continuity=True
        if previous is None:
            # 首次连接时最多八条历史的发生时间未知，以本帧时间记账，宁可多等一个内置 CD。
            if entries: fresh=[item for item in fresh if item[0]>sequence-len(entries)]
        elif sequence<previous:
            self._unknown(now,'施法事件序号倒退'); fresh=[]
            continuity=False
        elif sequence>previous:
            expected=previous+1
            if not fresh or fresh[0][0]!=expected or fresh[-1][0]!=sequence or any(b[0]!=a[0]+1 for a,b in zip(fresh,fresh[1:])):
                self._unknown(now,'施法事件环丢失记录；内置 CD 暂按未就绪处理')
                continuity=False
        if not continuity or not ring_complete:
            self.active_cast=None; self.active_cast_known=False
            # 丢失跨帧记录后，只从当前完整的环形历史重建；环中没有起手或终态时保持未知。
            replay=ring if ring_complete else []
        elif previous is None:
            replay=ring
        else:
            replay=fresh
        for serial,kind,spell,token in replay:
            self._apply_active_event(serial,kind,spell,token)
        # Format 10 只保留最近 8 条事件；令牌去重只需覆盖这段重复可见窗口。
        cutoff=sequence-EVENT_RING_SIZE
        for old_token,(_,old_serial) in tuple(self.tokens.items()):
            if old_serial<=cutoff: self.tokens.pop(old_token,None)
        for serial,kind,spell,token in fresh:
            if kind!=8: continue
            if token is None:
                self._unknown(now,'成功事件缺少 castGUID 令牌'); continue
            prior=self.tokens.get(token)
            if prior is not None:
                if prior[0]!=spell: self._unknown(now,'castGUID 令牌对应技能冲突')
                continue
            if len(self.tokens)>=MAX_CAST_IDENTITIES:
                self.saturated=True; self._unknown(now,'成功事件去重容量已耗尽'); continue
            if spell not in self.last_success and len(self.last_success)>=MAX_TRACKED_SPELLS:
                self.saturated=True; self._unknown(now,'技能成功历史容量已耗尽'); continue
            self.tokens[token]=(spell,serial); self.last_success[spell]=now
        self.sequence=sequence
        if not self.saturated and self.unknown_since is None:
            self.last_reason='施法历史连续'
        elif self.unknown_since is not None and now-self.unknown_since>=86400:
            # 本地时间跨度超过所有允许的人工 CD 上限后，历史缺口不再阻断资格。
            self.unknown_since=None; self.last_reason='未知历史已超过最大 CD 窗口'
        return True

    def _apply_active_event(self,serial,kind,spell,token):
        if kind==0:
            self.active_cast=None; self.active_cast_known=False
        elif kind in (4,6):
            if type(spell) is int and spell>0 and type(token) is int and token>0:
                self.active_cast={'spellID':spell,'castToken':token,'kind':kind,'sequence':serial}
                self.active_cast_known=True
            else:
                self.active_cast=None; self.active_cast_known=False
        elif kind in (5,7,8,9,10,11):
            if self.active_cast is None:
                # 一条公开终态足以证明该时点没有未结束的单人施法。
                self.active_cast_known=True
            elif (self.active_cast.get('spellID')==spell
                  and self.active_cast.get('castToken')==token):
                self.active_cast=None; self.active_cast_known=True

    def current_cast_state(self):
        return {'known':self.active_cast_known,
                'active':dict(self.active_cast) if self.active_cast is not None else None}

    def ready(self,spell_id,seconds,now):
        if type(spell_id) is not int or spell_id<=0 or type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<=0 or type(now) not in (int,float) or not math.isfinite(now): return None
        if self.saturated: return None
        if self.unknown_since is not None:
            if now<self.unknown_since: return None
            if now-self.unknown_since<seconds: return False
        last=self.last_success.get(spell_id)
        if last is None: return None if self.session is None else True
        if now<last: return None
        return now-last>=seconds

    def state_for_rows(self,rows,now):
        checks=set(); spell_ids=set()
        def visit(row):
            if not isinstance(row,dict): return
            sid=row.get('spellID')
            if type(sid) is int and sid>0: spell_ids.add(sid)
            strategies=row.get('strategies')
            if isinstance(strategies,dict):
                for strategy in strategies.values():
                    conditions=strategy.get('conditions') if isinstance(strategy,dict) else None
                    if isinstance(conditions,dict):
                        for condition in conditions.values():
                            if not isinstance(condition,dict): continue
                            if condition.get('kind')=='internalCooldown' and type(condition.get('threshold')) in (int,float):
                                target=condition.get('spellID') or sid
                                if type(target) is int and target>0:
                                    checks.add((target,condition['threshold'])); spell_ids.add(target)
            group=row.get('group')
            if isinstance(group,dict) and isinstance(group.get('steps'),dict):
                for step in group['steps'].values(): visit(step)
        if isinstance(rows,dict):
            for row in rows.values(): visit(row)
        readiness={(sid,seconds):self.ready(sid,seconds,now) for sid,seconds in checks}
        # 只肯定本进程公开观察到的成功；没有事件不能被解释成“未曾成功”。
        succeeded={sid:True for sid in spell_ids if sid in self.last_success}
        return {'internal_cooldown_ready':readiness,'succeeded':succeeded,
                'current_cast':self.current_cast_state()}
