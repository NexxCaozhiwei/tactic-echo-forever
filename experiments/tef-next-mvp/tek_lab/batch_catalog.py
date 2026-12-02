"""轮询动作栏目录，区分身份、名称片段与逐技能状态时效。"""
from dataclasses import dataclass

def describe_bindings(raw):
    if not raw or raw=='?': return '未知（未确认有效绑定）'
    try:
        items=raw.split(';'); partial=items[-1]=='*'
        if partial: items.pop()
        result=[]
        for item in items:
            slot,encoded=item.split(':',1)
            number=int(slot)
            if not 1<=number<=180 or not encoded or len(encoded)>64: return '未知（数据无效）'
            key=bytes.fromhex(encoded).decode('utf-8')
            if not key: return '未知（数据无效）'
            result.append(f'{key}（槽{number}）')
        return '、'.join(result)+('（仅列出前三项）' if partial else '') if result else '未知'
    except (ValueError, UnicodeError): return '未知（数据无效）'

@dataclass
class BatchRow:
    index: int
    spell_id: int
    name: str | None
    obs: object
    slot: int
    observed_at: float
    bindings: str | None = None

class BatchCatalog:
    def __init__(self):
        self.clear()

    def clear(self):
        self.identity=None
        self.total=0
        self.macros=0
        self.unknown=0
        self.rows={}
        self.parts={}
        self.live={}
        self.last_tick=None
        self.last_group=None
        self.last_frame_at=None
        self.target_revision=None

    def accept(self,obs,now):
        if not obs.batch:
            self.clear(); return
        revision,total,start,which,part,length,payload,macros,unknown,group=obs.batch
        identity=(obs.session,revision,total)
        if identity!=self.identity:
            self.clear(); self.identity=identity; self.total=total
        if self.target_revision is not None and self.target_revision!=obs.target_revision:
            self.live={index:((state[0],state[1],state[2],None),observed)
                       for index,(state,observed) in self.live.items()}
            # 禁止从旧目标的更新组推断新目标的范围。
            self.last_tick=self.last_group=self.last_frame_at=None
        self.target_revision=obs.target_revision
        self.macros,self.unknown=macros,unknown
        if self.last_tick!=obs.tick:
            updates={group:now}
            groups=max(1,(total+29)//30)
            if self.last_tick is not None:
                delta=(obs.tick-self.last_tick)%256
                expected=(self.last_group-1+delta)%groups+1
                if delta and group==expected:
                    # 中间组确实走过，但更新时间只能保守追溯到前一次截图。
                    for step in range(1,min(delta,groups)+1):
                        passed=(self.last_group-1+step)%groups+1
                        if passed!=group: updates[passed]=self.last_frame_at
            for updated,observed_at in updates.items():
                first=(updated-1)*30
                for index in range(first,min(first+30,total)):
                    self.live[index+1]=(obs.fixed_skills[index],observed_at)
            self.last_tick,self.last_group,self.last_frame_at=obs.tick,group,now
        for slot,id_ in enumerate(obs.spells):
            if not id_: continue
            index=start+slot
            old=self.rows.get(index)
            if old and old.spell_id!=id_:
                # 同一目录代次不得复用槽位；丢弃整份目录等待新代次。
                self.clear(); return
            self.rows[index]=BatchRow(index,id_,old.name if old else None,obs,slot,now,old.bindings if old else None)
        if which:
            index=start+which-1
            row=self.rows.get(index)
            is_binding=part>=128
            part=part%128
            key=(index,row.spell_id,length,is_binding) if row else None
            if key:
                parts=self.parts.setdefault(key,{})
                parts[part]=payload[:min(12,length-part*12)]
                count=(length+11)//12
                if all(n in parts for n in range(count)):
                    try: text=b"".join(parts[n] for n in range(count)).decode("utf-8")
                    except UnicodeDecodeError: text=None
                    if is_binding: row.bindings=text
                    else: row.name=text

    def ordered(self):
        return tuple(self.rows[i] for i in sorted(self.rows))

    def signals(self,index,now):
        data=self.live.get(index)
        return data[0] if data and now-data[1]<1.5 else (None,None,None,None)
