"""奥术智慧只读诊断：严格区分公开状态、视觉状态及未知。"""
from binding_codes import binding_from_token
from maintenance_preview import cdm_state

SPELL_ID = 10157

def describe(fields, actions, visual, config, locked, now, phase, reason):
    fields = fields if isinstance(fields, dict) else {}
    skill = fields.get('技能公开状态') or {}
    skill = skill if isinstance(skill, dict) else {}
    def state(key, yes, no):
        values = skill.get(key) or {}
        value = values.get(SPELL_ID) if isinstance(values, dict) else None
        return yes if value is True else no if value is False else '未知'
    rows = config.get('rows', {}) if isinstance(config, dict) else {}
    ordered = sorted(rows.items()) if isinstance(rows, dict) and all(type(k) is int for k in rows) else []
    matching_rows = [r for _,r in ordered if isinstance(r, dict) and r.get('spellID') == SPELL_ID]
    target_index = next((i for i,r in ordered if isinstance(r,dict) and r.get('spellID') == SPELL_ID), None)
    prior = [str(r.get('spellID','未知')) for i,r in ordered if target_index is not None and i < target_index and isinstance(r,dict) and r.get('enabled',True) is True]
    records = fields.get('配置观察') or ()
    records = records if isinstance(records, (list, tuple)) else ()
    hits = [r for r in records if isinstance(r, dict) and r.get('kind') == 'cdm' and r.get('spellID') == SPELL_ID]
    meta = fields.get('配置观察诊断') or {}
    meta = meta if isinstance(meta, dict) else {}
    public = cdm_state(records, now, expected_total=meta.get('total'), public_only=True).get('cdm_buff', {}).get(SPELL_ID)
    public_text = '活动' if public is True else '非活动' if public is False else '未知'
    def identity(r):
        stamp=r.get('observed_at')
        age=round((now-stamp)*1000) if type(stamp) in (int,float) and 0<=now-stamp<1e8 else None
        return '类别 %s / 冷却身份 %s / 来源 %s / 原始值 %s / 年龄 %s 毫秒 / 启用 %s' % (r.get('flags','?'),r.get('cooldownID','?'),r.get('quality','UNKNOWN'),r.get('value'),age if age is not None else '未知',r.get('enabled'))
    identities = '；'.join(identity(r) for r in hits) or '未发现'
    visual_hits = [r for r in (visual or ()) if isinstance(r, dict) and r.get('spellID') == SPELL_ID and r.get('condition') == 'presence']
    visual_text = '未知'
    if len(visual_hits) == 1:
        item = visual_hits[0]; stamp = item.get('observed_at')
        if item.get('quality') == 'NATIVE_VISUAL' and type(stamp) in (int,float) and 0 <= now-stamp <= 0.5:
            visual_text = '存在' if item.get('value') is True else '不存在' if item.get('value') is False else '未知'
    actions = actions if isinstance(actions, list) else []
    matches = [a for a in actions if isinstance(a, dict) and a.get('kind') == 'spell' and a.get('id') == SPELL_ID]
    buttons = '；'.join('动作格 %s / 按键 %s' % (a.get('button','?'), binding_from_token(a.get('key')) or '未知') for a in matches) or '未发现直接技能动作'
    return [
        '奥术智慧 10157：维护总开关 %s；匹配条目 %d；启用条目 %d；前置启用条目 %s' % ('开启' if isinstance(config,dict) and config.get('enabled') is True else '关闭' if isinstance(config,dict) and config.get('enabled') is False else '未知',len(matching_rows),sum(r.get('enabled',True) is True for r in matching_rows),'、'.join(prior) or '无'),
        '公开 CDM：%s；配置页 %s（%s/%s）；身份：%s' % (public_text, fields.get('配置观察质量','未知'),len(records),meta.get('total','未知'),identities),
        '原生视觉光环：%s（仅观察，不参与输入）' % visual_text,
        '公开技能：已学 %s；可用性 %s；资源 %s' % (state('learned','是','否'),state('usable','可用','不可用'),state('power_ok','充足','不足')),
        '动作身份：%s；匹配数 %d' % (buttons,len(matches)),
        '持久锁：%s；实验阶段 %s；当前原因：%s' % ('存在，须人工核查' if locked else '未发现',phase,reason),
    ]
