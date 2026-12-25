"""将当前精确观察槽中的公开布尔值映射为只读策略状态。"""
from collections import Counter

def public_skill_state(obs):
    result={'learned':{},'usable':{},'power_ok':{},'in_range':{}}
    spells=getattr(obs,'spells',()); values=getattr(obs,'values',()); details=getattr(obs,'skill_details',()); contexts=getattr(obs,'skill_context',())
    counts=Counter(s for s in spells if type(s) is int and s>0)
    for i,sid in enumerate(spells):
        if type(sid) is not int or sid<=0 or counts[sid]!=1 or len(values)<=14+i or len(details)<=i or len(contexts)<=i: continue
        d=details[i]; context=contexts[i]
        if len(d)<8 or len(context)<4 or d[6]!=1 or d[7]!=0: continue
        for key,value,reason,invert in (('learned',values[14+i],d[5],False),('usable',d[0],d[2],False),('power_ok',context[0],context[1],True),('in_range',context[2],context[3],False)):
            if key!='learned' and (values[14+i]!=1 or d[5]!=0): continue
            if type(value) is int and value in (0,1) and type(reason) is int and reason==0:
                result[key][sid]=not bool(value) if invert else bool(value)
    return result
