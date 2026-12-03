"""实验施法事件连续性检查；不把技能事件认定为某次派发回执。"""

class SpellEventTracker:
    def __init__(self): self.session=None; self.sequence=None
    def reset(self): self.session=None; self.sequence=None
    def accept(self,session,event,quality):
        if quality!='VALID' or not isinstance(event,tuple) or len(event)!=3:
            self.reset(); return {'status':'UNKNOWN'}
        serial,kind,spell_id=event
        if self.session!=session or self.sequence is None:
            self.session=session; self.sequence=serial; return {'status':'BASELINE','sequence':serial}
        if serial==self.sequence: return {'status':'UNCHANGED','sequence':serial}
        previous=self.sequence; self.sequence=serial
        if serial!=previous+1: return {'status':'GAP','sequence':serial,'previous':previous}
        if not kind or not spell_id: return {'status':'UNKNOWN_EVENT','sequence':serial}
        return {'status':'EVENT','sequence':serial,'kind':kind,'spellID':spell_id}

    def accept_queue(self,session,entries,quality):
        if quality!='VALID' or not isinstance(entries,tuple):
            self.reset(); return [{'status':'UNKNOWN'}]
        if any(not isinstance(item,tuple) or len(item)!=3 or type(item[0]) is not int for item in entries):
            self.reset(); return [{'status':'UNKNOWN'}]
        latest=entries[-1][0] if entries else 0
        if self.session!=session or self.sequence is None:
            self.session=session; self.sequence=latest; return [{'status':'BASELINE','sequence':latest}]
        if latest<self.sequence:
            self.reset(); return [{'status':'UNKNOWN','reason':'事件序号倒退'}]
        new=[entry for entry in entries if entry[0]>self.sequence]
        if not new: return [{'status':'UNCHANGED','sequence':latest}]
        out=[]
        if new[0][0]>self.sequence+1:
            out.append({'status':'GAP','previous':self.sequence,'sequence':new[0][0],'missing':new[0][0]-self.sequence-1})
        for serial,kind,spell_id in new:
            out.append({'status':'EVENT' if kind and spell_id else 'UNKNOWN_EVENT','sequence':serial,'kind':kind,'spellID':spell_id})
        self.sequence=latest
        return out
