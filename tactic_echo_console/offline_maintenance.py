"""原版增益候选和重新武装的离线模型；无输入与自动执行。"""
from plan_model import sequence

class OfflineMaintenance:
    def __init__(self): self.done=set()
    def succeeded(self,spell_id,*,exact=False):
        if exact is True and type(spell_id) is int and spell_id>0: self.done.add(spell_id)
    def select(self,rows,results,buff_eligible,*,enabled,combat,manual,locked=False):
        if enabled is not True or type(combat) is not bool or (combat is False and manual is not True): return None,[]
        try: sequence(rows,16)
        except ValueError: return None,[]
        trace=[]; candidate=None
        for emergency in (True,False):
            for index in sorted(rows):
                row=rows[index]
                if not isinstance(row,dict): continue
                behavior=row.get('behavior'); is_emergency=isinstance(behavior,dict) and behavior.get('emergency') is True
                if is_emergency!=emergency: continue
                sid=row.get('spellID'); allowed=results.get(index) if isinstance(results,dict) else None
                allowed=allowed if type(allowed) is bool else None
                if allowed is False and sid in self.done: self.done.remove(sid)
                trace.append((index,allowed,'MAINTENANCE_WAIT_REARM' if allowed is True and sid in self.done else None))
                if allowed is True and sid not in self.done and candidate is None and isinstance(buff_eligible,dict) and buff_eligible.get(sid) is True:
                    candidate={'index':index,'spellID':sid}
        return (candidate if locked is False else None),trace
