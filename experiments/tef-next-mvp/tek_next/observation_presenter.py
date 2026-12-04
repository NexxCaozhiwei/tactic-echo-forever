"""公开观察诊断的纯格式化服务；不做输入或策略决定。"""
REASONS={1:'已禁用',2:'尚不支持',3:'查询未知或受限',4:'接口或条目不可用',5:'隐藏或状态未知',6:'身份或状态冲突',7:'配置不可读取',8:'CDM 原生布尔染色',9:'配置光环原生染色','STALE':'已过期'}

def observation_summary(status,fields,labels):
    fields=fields if status=='VALID' and isinstance(fields,dict) else {}
    records=fields.get('配置观察',[]); meta=fields.get('配置观察诊断',{}); quality=fields.get('配置观察质量','UNKNOWN')
    lines=[]
    for item in records:
        val=item.get('value'); state='活动／存在' if val is True else '不活动／不存在' if val is False else '未知'
        lines.append(f"{'光环' if item.get('kind')=='aura' else 'CDM'} 技能ID {item.get('spellID') or '未知'} 冷却ID {item.get('cooldownID') or '—'}：{state}（{item.get('quality')}，{REASONS.get(item.get('reason'),item.get('reason'))}）")
    empty='配置读取失败或容量超限' if meta.get('reason')==7 else ('无已配置条目' if meta.get('total')==0 and meta.get('revision') else '等待完整配置分页')
    config=f"配置观察：代次 {meta.get('revision') or '未知'}，共 {meta.get('total','未知')} 项，质量 {quality}；"+('；'.join(lines) if lines else empty)
    infos=fields.get('字段质量诊断',{}); counts={}
    for item in infos.values():
        q=item.get('quality','UNKNOWN'); counts[q]=counts.get(q,0)+1
    sources=sorted({str(item.get('source')) for item in infos.values() if item.get('source')})
    summary='协议：'+('Format 9 有效' if status=='VALID' else labels.get(status,status))+'；字段质量：'+(str(counts) if counts else '未知')+'；来源：'+('、'.join(sources) if sources else '未知')+f"；配置页：{len(records)}/{meta.get('total','未知')}；动作目录：{len(fields.get('动作目录',[])) if fields else '未知'} 项"
    return config,summary

def current_actions(status,fields):
    """失效帧不能继续充当当前动作目录。"""
    if status!='VALID' or not isinstance(fields,dict): return []
    actions=fields.get('动作目录',[])
    return actions if isinstance(actions,list) else []
