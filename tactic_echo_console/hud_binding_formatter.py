"""仅缩写HUD显示键位；原始绑定、编码及协议保持不变。"""
import re

def format_hud_binding(binding):
    if not isinstance(binding,str):return ''
    value=binding.strip().upper()
    if value in ('','—','未解析','UNKNOWN','NONE'):return ''
    parts=[]
    while True:
        match=re.match(r'^(CTRL|SHIFT|ALT)[+-]',value)
        if not match:break
        parts.append({'CTRL':'C','SHIFT':'S','ALT':'A'}[match[1]])
        value=value[match.end():]
    value={'MOUSEWHEELUP':'MwU','MOUSEWHEELDOWN':'MwD','BUTTON3':'M3','BUTTON4':'M4','BUTTON5':'M5'}.get(value,value)
    return '-'.join(parts+[value]) if value else ''
