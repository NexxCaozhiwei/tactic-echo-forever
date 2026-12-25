"""法术书属性匹配及有限诊断；不跨产品、Build 或职业借用属性。"""
KEYS=('spellID','source','passive','minRange','maxRange','harmful','helpful','selfBuff','hasRange','targetProfile','targetProfileQuality','targetProfileSource')

def attribute_catalog(identity,class_token,catalogs):
    report={'status':'NO_CATALOG','reason':'没有已加载法术书目录','skills':{},'expected':identity}
    if not isinstance(identity,(list,tuple)) or len(identity)!=2:
        report.update(status='CLIENT_UNKNOWN',reason='本地产品或 Build 未确认'); return {},report
    snapshots=[e for e in catalogs if isinstance(e,dict) and isinstance(e.get('snapshot'),dict)] if isinstance(catalogs,list) else []
    if not snapshots: return {},report
    product,build=str(identity[0]).lower(),str(identity[1])
    report['available']=[{'class':e['snapshot'].get('class'),'client':e['snapshot'].get('client')} for e in snapshots[:8]]
    def client(s): return s.get('client') if isinstance(s.get('client'),dict) else {}
    for code,reason,predicate in (
        ('CLASS_MISMATCH','目录职业不匹配',lambda s:s.get('class')==class_token),
        ('PRODUCT_MISMATCH','目录产品不匹配',lambda s:str(client(s).get('product','')).lower()==product),
        ('BUILD_MISMATCH','目录 Build 不匹配；请重载后同步法术书',lambda s:str(client(s).get('build',''))==build),
        ('CATALOG_UNKNOWN','目录扫描状态未知或不支持',lambda s:s.get('status') in ('PUBLIC','PARTIAL'))):
        snapshots=[e for e in snapshots if predicate(e['snapshot'])]
        if not snapshots:
            report.update(status=code,reason=reason); return {},report
    newest=max(e.get('modified',0) for e in snapshots)
    selected=[e for e in snapshots if e.get('modified',0)==newest]
    grouped={}; conflicts=set()
    for entry in selected:
        for row in entry['snapshot'].get('rows',[]):
            sid=row.get('spellID') if isinstance(row,dict) else None
            if type(sid) is not int or sid<=0: continue
            if row.get('source')!='C_SpellBook': conflicts.add(sid); continue
            value={key:row[key] for key in KEYS if key in row}
            if sid in grouped and grouped[sid]!=value: conflicts.add(sid)
            else: grouped[sid]=value
    result={sid:value for sid,value in grouped.items() if sid not in conflicts}
    report.update(status='MATCHED' if grouped else 'EMPTY_CATALOG',reason='目录身份匹配' if grouped else '匹配目录为空')
    report['skills']={sid:('IDENTITY_CONFLICT' if sid in conflicts else 'KNOWN' if type(value.get('passive')) is bool else 'ATTRIBUTE_UNKNOWN') for sid,value in grouped.items()}
    for sid in conflicts: report['skills'][sid]='IDENTITY_CONFLICT'
    return result,report

def skill_attribute_status(report,spell_id):
    status=report.get('status','NO_CATALOG') if isinstance(report,dict) else 'NO_CATALOG'
    if status!='MATCHED': return status
    return report.get('skills',{}).get(spell_id,'SPELL_NOT_CATALOGUED')


STATUS_NAMES={'NO_CATALOG':'没有目录','CLIENT_UNKNOWN':'客户端身份未知','CLASS_MISMATCH':'职业不匹配',
'PRODUCT_MISMATCH':'产品不匹配','BUILD_MISMATCH':'Build不匹配','CATALOG_UNKNOWN':'目录状态未知',
'EMPTY_CATALOG':'目录为空','SPELL_NOT_CATALOGUED':'技能未收录','ATTRIBUTE_UNKNOWN':'属性未知',
'IDENTITY_CONFLICT':'身份冲突','KNOWN':'属性已确认'}
