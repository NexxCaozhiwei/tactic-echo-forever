"""配置观察分页缓存；每条记录独立过期，不提升原生视觉为公开值。"""
class ConfiguredObservations:
    def __init__(self,ttl=0.5):
        self.ttl=ttl; self.reset()
    def reset(self):
        self.session=None; self.revision=None; self.identity=None; self.entries={}; self.total=0; self.reason=None; self.visual_candidates={}; self.last_page=None
    def accept(self,obs,now):
        if getattr(obs,'configured_quality',None)!='VALID': self.reset(); return
        data=obs.configured_observation
        if not data: self.reset(); return
        revision,index,total,kind,enabled,value,reason,spell,cooldown,flags,threshold=data
        if self.session!=obs.session or self.revision!=revision:
            self.reset(); self.session=obs.session; self.revision=revision
        if self.identity==(obs.session,obs.tick): return
        self.identity=(obs.session,obs.tick); self.total=total; self.reason=reason if not index else None
        if not index:
            self.entries.clear(); return
        old=self.entries.get(index)
        if self.last_page!=index: self.visual_candidates.pop(index,None)
        self.last_page=index
        visual=getattr(obs,'configured_visual','UNKNOWN') if value==0 and ((kind==2 and reason==8) or (kind==1 and reason==9)) else 'UNKNOWN'
        if visual in ('MATCHED','UNMATCHED'):
            identity=(kind,enabled,spell,cooldown,flags,threshold)
            previous=self.visual_candidates.get(index)
            count=previous[2]+1 if previous and previous[:2]==(identity,visual) else 1
            self.visual_candidates[index]=(identity,visual,count)
            if count>=3: value=1 if visual=='MATCHED' else 2
        else:
            self.visual_candidates.pop(index,None)
        if reason in (8,9) and value==0 and visual in ('MATCHED','UNMATCHED') and old:
            old_color='MATCHED' if old.get('value') is True else 'UNMATCHED' if old.get('value') is False else None
            if (old.get('quality')=='NATIVE_VISUAL' and old_color==visual and old.get('spellID')==(spell or None)
                and old.get('cooldownID')==(cooldown or None) and old.get('flags')==flags and old.get('enabled')==bool(enabled)
                and old.get('kind')==('aura' if kind==1 else 'cdm') and old.get('threshold')==(threshold or None)):
                return
        self.entries[index]=dict(index=index,kind='aura' if kind==1 else 'cdm',enabled=bool(enabled),
            value=True if value==1 else False if value==2 else None,reason=reason,spellID=spell or None,
            cooldownID=cooldown or None,flags=flags,threshold=threshold or None,observed_at=now,
            quality=('NATIVE_VISUAL' if reason in (8,9) and value else 'PUBLIC' if value else 'UNKNOWN'),revision=revision)
    def snapshot(self,now):
        out=[]
        for i in sorted(self.entries):
            row=dict(self.entries[i])
            limit=max(self.ttl,min(2.0,self.total*0.075+0.15))
            if now<row['observed_at'] or now-row['observed_at']>limit:
                row.update(value=None,quality='UNKNOWN',reason='STALE')
            out.append(row)
        return out


class IndependentVisuals:
    """只读原生颜色需同身份连续三个不同心跳；不提升为公开值。"""
    def __init__(self): self.session=None; self.revision=None; self.tick=None; self.entries={}
    def update(self,obs):
        if getattr(obs,'independent_quality',None)!='VALID' or len(getattr(obs,'independent_visual',()))!=32:
            self.__init__(); return {}
        revision=obs.configured_observation[0]
        if (self.session,self.revision)!=(obs.session,revision): self.__init__(); self.session=obs.session; self.revision=revision
        if self.tick==obs.tick: return {i:v[2] for i,v in self.entries.items() if v[3]>=3}
        self.tick=obs.tick
        for i,(row,color) in enumerate(zip(obs.independent_slots,obs.independent_visual)):
            identity=(row['kind'],row['enabled'],row['spellID'],row['cooldownID'],row['flags'],row['threshold'],row['reason'])
            if not row['enabled'] or row['reason'] not in (8,9) or color not in ('MATCHED','UNMATCHED'):
                self.entries.pop(i,None); continue
            previous=self.entries.get(i); count=previous[3]+1 if previous and previous[:3]==(identity,revision,color) else 1
            self.entries[i]=(identity,revision,color,count)
        return {i:v[2] for i,v in self.entries.items() if v[3]>=3}


def attach_native(rows,native):
    """只连接固定目录中身份、单位、过滤和阈值完全一致的原生视觉结果。"""
    ids={10157,10220,22783,460939,10937,14818,400670,400589,12536,400573}
    for row in rows:
        if row.get('kind')!='aura' or not row.get('enabled') or row.get('reason') in ('STALE',9): continue
        flags=row.get('flags',0); sid=row.get('spellID'); threshold=row.get('threshold')
        if sid in ids and flags==(2 if sid==400573 else 0) and threshold is None:
            key=(sid,'presence',None)
        elif sid==400625 and flags==4 and threshold==3:
            key=(sid,'applications_at_least',3)
        else: continue
        field=native.get(key)
        if field is not None and field.quality=='NATIVE_VISUAL' and type(field.value) is bool:
            row.update(value=field.value,quality='NATIVE_VISUAL',reason='原生视觉固定槽')
    return rows
