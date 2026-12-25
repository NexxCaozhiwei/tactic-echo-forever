import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'tactic_echo_console'),str(root/'tek_lab')]
from format10_observer import Format10Observer
from format10_wire import encode_frame, CELLS
from format10_palette import VISUAL, CDM_VISUAL

def test_simulation_recognised_but_never_authorises_input():
    obs=Format10Observer()
    a=encode_frame(bytes(CELLS),1,1,1,mode=0,size=1)
    b=encode_frame(bytes(CELLS),1,2,1,mode=0,size=1)
    assert obs.read(a,1,1)[0]=='WAITING'
    state,reason,fields=obs.read(b,1,1.1)
    assert state=='SIMULATED' and fields is None and 'Format 10' in reason

def test_unfinished_live_requires_public_layout_marker():
    obs=Format10Observer()
    obs.read(encode_frame(bytes(CELLS),1,1,1,mode=1,size=1),1,1)
    state,reason,fields=obs.read(encode_frame(bytes(CELLS),1,2,1,mode=1,size=1),1,1.1)
    assert state=='INVALID' and fields is None

def test_live_public_state_is_read_only_and_unknown_omitted():
    obs=Format10Observer(); payload=bytearray(CELLS)
    payload[18:27]=bytes((8,60,1,0,0,0,255,255,0)); payload[27]=161
    obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,reason,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['职业']==8 and fields['目标存在']==0
    assert fields['观察帧时间']==1.1
    assert '目标敌对' not in fields and '采集帧身份' not in fields and '输入保护门禁' in reason

def test_enabled_aura_slot_decodes_identity_presence_and_frame_time():
    payload=bytearray(CELLS)
    payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[28]=1
    offset=960
    payload[offset]=1; payload[offset+1]=1; payload[offset+4]=9
    payload[offset+5:offset+8]=(10157).to_bytes(3,'big')
    payload[offset+11]=0
    visual={offset+15:VISUAL['unmatched']}
    obs=Format10Observer()
    assert obs.read(encode_frame(payload,1,1,1,mode=1,size=1,visual=visual),1,1)[0]=='WAITING'
    for sequence in (2,3):
        state,_,fields=obs.read(encode_frame(payload,1,sequence,1,mode=1,size=1,visual=visual),1,1+sequence*0.1)
        assert state=='OBSERVING' and fields['光环观察'][0]['value'] is None
        assert fields['光环观察'][0]['quality']=='UNKNOWN'
    state,_,fields=obs.read(encode_frame(payload,1,4,1,mode=1,size=1,visual=visual),1,1.4)
    assert state=='OBSERVING'
    record=fields['光环观察'][0]
    assert (record['spellID'],record['threshold'],record['condition'],record['unit'],record['filter'])==(10157,0,'presence','player','HELPFUL')
    assert record['value'] is False and record['source']=='NATIVE_VISUAL'
    assert record['quality']=='OBSERVATION_ONLY' and record['observed_at']==1.4

def test_target_generation_marker_is_decoded_and_old_frames_remain_unknown():
    payload=bytearray(CELLS)
    payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[1990:1995]=bytes((236,0,0,1,7))
    obs=Format10Observer()
    obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['目标代次']==263
    payload[1990:1995]=bytes((0,0,0,0,0))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['目标代次'] is None

def test_game_dispatch_control_segment_is_decoded_and_version_checked():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[64:74]=bytes((235,2,1,1,4,0,1,1,9,5))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING'
    assert fields['游戏派发控制']=={'quality':'VALID','permission':True,'signal':True,
        'mode':'semi','auto_start':False,'intent':True,'gate':1,'revision':9,'semi_key':'E',
        'shortcut_state':'UNCONFIGURED'}
    payload[65]=3
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,reason,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['游戏派发控制']['quality']=='INVALID'

def test_game_dispatch_controls_reject_conflicting_permission_intent_and_gate():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[64:74]=bytes((235,2,0,1,2,0,1,1,9,0))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['游戏派发控制']=={'quality':'INVALID','reason':'游戏端许可、意图与门禁状态冲突'}

def test_legacy_control_segment_without_semi_key_remains_decodable_but_cannot_enable_semi():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[64:73]=bytes((235,1,1,1,4,0,1,1,9))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['游戏派发控制']['quality']=='VALID'
    assert fields['游戏派发控制']['semi_key'] is None
    payload[65]=2; payload[73]=49
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['游戏派发控制']=={'quality':'INVALID','reason':'半自动触发键编码无效'}

def test_invalid_frame_clears_freshness():
    obs=Format10Observer(); a=encode_frame(bytes(CELLS),1,1,1,mode=0,size=1)
    obs.read(a,1,1); broken=a.copy(); broken.putpixel((30,0),(255,0,0))
    assert obs.read(broken,1,1.1)[0]=='INVALID'
    assert obs.read(encode_frame(bytes(CELLS),1,2,1,mode=0,size=1),1,1.2)[0]=='WAITING'

def test_live_action_catalog_keeps_identity_kind_and_binding():
    payload=bytearray(CELLS)
    payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[160:164]=bytes((0xad,0x27,0,17))  # 10157，F2
    payload[168:172]=bytes((0xff,0x58,0,18))  # 22783，F3
    payload[176:180]=bytes((0x34,0x12,0,5))
    payload[928]=2; payload[940]=4
    payload[952:955]=bytes((184,7,1))
    payload[2100]=1; payload[2124]=1
    obs=Format10Observer()
    obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING'
    assert [(a['id'],a['key'],a['kind']) for a in fields['动作目录']]==[(10157,17,'spell'),(22783,18,'macro'),(4660,5,'item')]
    assert fields['动作目录代次']==7 and '采集帧身份' not in fields
    assert fields['动作目录'][0]['learned'] is True and fields['动作目录'][1]['learned'] is None

def test_public_action_qualification_and_capture_identity_are_decoded():
    payload=bytearray(CELLS)
    payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[160:164]=bytes((0xad,0x27,0,17))
    payload[952:955]=bytes((184,7,1)); payload[2100]=1; payload[2124]=1
    payload[2126]=85  # 可用、资源足够、范围内、冷却就绪
    payload[2222:2225]=bytes((217,1,1))
    obs=Format10Observer(); bounds=(100,200,580,248)
    obs.read(encode_frame(payload,0x1234,0x10000,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,0x1234,0x10001,1,mode=1,size=1),1,1.05,bounds)
    assert state=='OBSERVING'
    assert fields['采集帧身份']=={'session':0x1234,'tick':0x10001,'observed_at':1.05,'bounds':bounds}
    assert fields['当前精确技能资格'][10157] is True
    assert fields['动作目录'][0]['public_state']=={'usable':True,'power_ok':True,'in_range':True,'cooldown_ready':True}

def test_format10_cdm_page_is_adapted_for_maintenance_with_unknown_slots_preserved():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[29:31]=bytes((1,9)); payload[1216:1227]=bytes((2,1,1,0,0,0,39,173,0,0,123))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['配置观察质量']=='VALID'
    assert fields['配置观察诊断']=={'revision':9,'total':16,'reason':'Format 10 CDM 公开分页'}
    assert len(fields['配置观察'])==16 and fields['配置观察'][0]['quality']=='PUBLIC'
    assert fields['配置观察'][1]['kind']=='unused' and fields['配置观察'][1]['quality']=='UNKNOWN'

def test_conflicting_action_types_rejects_frame():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[160]=1; payload[928]=1; payload[940]=1; payload[952:955]=bytes((184,1,1))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    assert obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)[0]=='INVALID'

def test_native_aura_visual_is_observation_only_and_unknown_on_bad_color():
    from format10_palette import VISUAL
    payload=bytearray(CELLS); payload[18:29]=bytes((8,60,1,0,0,0,255,255,0,161,1))
    payload[960:968]=bytes((1,1,0,0,9,0,0x27,0xad))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    for sequence in (2,3):
        _,_,fields=obs.read(encode_frame(payload,1,sequence,1,mode=1,size=1,visual={975:VISUAL['matched']}),1,1+sequence*0.1)
        assert fields['光环观察'][0]['value'] is None and fields['光环观察'][0]['quality']=='UNKNOWN'
    state,_,fields=obs.read(encode_frame(payload,1,4,1,mode=1,size=1,visual={975:VISUAL['matched']}),1,1.4)
    assert state=='OBSERVING' and fields['光环观察'][0]['spellID']==10157
    assert fields['光环观察'][0]['value'] is True and fields['光环观察'][0]['source']=='NATIVE_VISUAL'
    state,_,fields=obs.read(encode_frame(payload,1,5,1,mode=1,size=1,visual={975:(1,2,3)}),1,1.5)
    assert fields['光环观察'][0]['value'] is None and fields['光环观察'][0]['quality']=='UNKNOWN'

def test_aura_presence_discards_stability_on_config_change_bad_color_and_expiry():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[28]=1; payload[30]=3
    payload[960:968]=bytes((1,1,0,0,9,0,0x27,0xad))
    obs=Format10Observer()
    def read(sequence,revision,now,color=VISUAL['matched']):
        payload[30]=revision
        return obs.read(encode_frame(payload,1,sequence,1,mode=1,size=1,visual={975:color}),1,now)
    assert read(1,3,1)[0]=='WAITING'
    assert read(2,3,1.1)[2]['光环观察'][0]['value'] is None
    assert read(3,3,1.2)[2]['光环观察'][0]['value'] is None
    assert read(4,3,1.3)[2]['光环观察'][0]['value'] is True
    assert read(5,4,1.4)[2]['光环观察'][0]['value'] is None
    assert read(6,4,1.5)[2]['光环观察'][0]['value'] is None
    assert read(7,4,1.6)[2]['光环观察'][0]['value'] is True
    assert read(8,4,1.7,(1,2,3))[2]['光环观察'][0]['quality']=='UNKNOWN'
    assert read(9,4,1.8)[2]['光环观察'][0]['value'] is None
    state,_,fields=read(9,4,3.5)
    assert state=='STALE' and fields is None

def test_cdm_public_and_native_visual_are_distinct():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161)); payload[29:31]=bytes((1,3))
    payload[1216:1227]=bytes((2,1,1,0,0,0,39,173,0,0,123))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert state=='OBSERVING' and fields['CDM观察'][0]['source']=='PUBLIC'
    assert fields['CDM观察'][0]['value'] is True and fields['CDM观察'][0]['quality']=='PUBLIC'
    payload[1218]=0; payload[1220]=8
    for sequence in (3,4):
        _,_,fields=obs.read(encode_frame(payload,1,sequence,1,mode=1,size=1,visual={1231:CDM_VISUAL['unmatched']}),1,1+sequence*0.1)
        assert fields['CDM观察'][0]['value'] is None and fields['CDM观察'][0]['quality']=='UNKNOWN'
    _,_,fields=obs.read(encode_frame(payload,1,5,1,mode=1,size=1,visual={1231:CDM_VISUAL['unmatched']}),1,1.5)
    assert fields['CDM观察'][0]['source']=='NATIVE_VISUAL' and fields['CDM观察'][0]['value'] is False
    assert fields['CDM观察'][0]['quality']=='OBSERVATION_ONLY'

def test_cdm_native_visual_resets_on_configuration_change_and_stale_frames():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[29:31]=bytes((1,3)); payload[1216:1227]=bytes((2,1,0,2,8,0,0x27,0xad,0,0,123))
    obs=Format10Observer()
    def read(sequence,revision,now,color=CDM_VISUAL['matched']):
        payload[30]=revision
        image=encode_frame(payload,1,sequence,1,mode=1,size=1,visual={1231:color})
        return obs.read(image,1,now)
    assert read(1,3,1)[0]=='WAITING'
    assert read(2,3,1.1)[2]['CDM观察'][0]['quality']=='UNKNOWN'
    assert read(3,3,1.2)[2]['CDM观察'][0]['quality']=='UNKNOWN'
    assert read(4,3,1.3)[2]['CDM观察'][0]['value'] is True
    # 配置代次变化后不能沿用之前已经稳定的颜色。
    assert read(5,4,1.4)[2]['CDM观察'][0]['value'] is None
    assert read(6,4,1.5)[2]['CDM观察'][0]['value'] is None
    assert read(7,4,1.6)[2]['CDM观察'][0]['value'] is True
    # 重复截图不增加确认数；旧帧超过超时后观测完全失效。
    stale_state,_,stale_fields=read(7,4,3.2)
    assert stale_state=='STALE' and stale_fields is None

def test_cdm_visual_reason_and_disabled_state_must_be_consistent():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[29:31]=bytes((1,3)); payload[1216:1227]=bytes((2,0,0,2,8,0,0x27,0xad,0,0,123))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,reason,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1,visual={1231:CDM_VISUAL['matched']}),1,1.1)
    assert state=='INVALID' and fields is None and '状态、原因和启用字段冲突' in reason

def test_environment_and_resource_visual_are_observation_only():
    from format10_palette import RESOURCE_BANDS
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    for i in range(15): payload[32+2*i:34+2*i]=(4095).to_bytes(2,'big')
    payload[32:34]=(2).to_bytes(2,'big'); payload[62]=226
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1,visual={1791:RESOURCE_BANDS[10][3]}),1,1.1)
    assert state=='OBSERVING' and '可攻击' in fields['环境观察']
    assert fields['生命和资源观察']['目标生命']['区间']==(30,40)
    assert fields['生命和资源观察']['自身生命']['区间'] is None

def test_self_health_resource_and_mana_decode_ten_percent_bands():
    from format10_palette import RESOURCE_BANDS
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    visual={1771:RESOURCE_BANDS[10][6],1772:RESOURCE_BANDS[10][4],
            1773:RESOURCE_BANDS[10][1],1791:RESOURCE_BANDS[10][9]}
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    state,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1,visual=visual),1,1.1)
    assert state=='OBSERVING'
    assert fields['生命和资源观察']['自身生命']['区间']==(60,70)
    assert fields['生命和资源观察']['当前资源']['区间']==(40,50)
    assert fields['生命和资源观察']['法力']['区间']==(10,20)
    assert fields['生命和资源观察']['目标生命']['区间']==(90,100)
    assert all(item['质量']=='OBSERVATION_ONLY' for item in fields['生命和资源观察'].values())

def test_cast_time_thresholds_reject_ambiguous_or_inconsistent_colors():
    from format10_palette import VISUAL
    from format10_observer import time_range
    pixels={i:VISUAL['unmatched'] for i in range(1603,1633)}
    pixels[1603]=pixels[1604]=VISUAL['matched']
    assert time_range(pixels,1603,tuple((i+1)*0.2 for i in range(30)))==(0.4,0.6000000000000001)
    pixels[1605]=VISUAL['unknown']
    assert time_range(pixels,1603,tuple((i+1)*0.2 for i in range(30))) is None
    pixels[1605]=VISUAL['unmatched']; pixels[1606]=VISUAL['matched']
    assert time_range(pixels,1603,tuple((i+1)*0.2 for i in range(30))) is None

def test_resource_palette_is_unique_under_supported_display_models():
    from format10_palette import RESOURCE_BANDS, display_color
    from format10_observer import resource_band
    for count in (5,10):
        for index in range(count):
            for gamma in (1.0,1.2):
                assert resource_band(display_color(RESOURCE_BANDS[count][index],gamma),count)==index

def test_fragmented_action_names_are_bound_to_identity():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[160:164]=bytes((0xad,0x27,0,17)); payload[952:955]=bytes((184,1,1))
    name='奥术智慧等级一'.encode('utf-8')
    payload[2080:2086]=bytes((201,0,0x27,0xad,0,len(name))); payload[2086:2098]=name[:12]
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    _,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert fields['动作目录'][0]['name'] is None
    payload[2084]=1; payload[2086:2098]=name[12:].ljust(12,b'\0')
    _,_,fields=obs.read(encode_frame(payload,1,3,1,mode=1,size=1),1,1.2)
    assert fields['动作目录'][0]['name']=='奥术智慧等级一'

def test_cast_events_are_observed_not_dispatch_receipts():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[1920:1942]=bytes((214,0,0,0,2,2,
                              3,0,0x27,0xad,0,0,0,5,
                              8,0,0x27,0xad,0,0,0,5))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    status,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    events=fields['施法事件观察']['事件']
    assert status=='OBSERVING' and [event['类型'] for event in events]==[3,8]
    assert [event['技能ID'] for event in events]==[10157,10157]
    assert fields['施法事件观察']['身份版本']==2
    assert [event['施法身份'] for event in events]==[5,5]
    assert '仍须匹配在途请求' in fields['施法事件观察']['说明']

def test_legacy_cast_events_remain_visible_without_a_linkable_identity():
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[1920:1930]=bytes((213,0,0,0,1,1,8,0,0x27,0xad))
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    status,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    event=fields['施法事件观察']['事件'][0]
    assert status=='OBSERVING' and fields['施法事件观察']['身份版本']==1
    assert event['技能ID']==10157 and event['施法身份'] is None

def test_auto_attack_v2_decodes_shoot_and_auto_shot_states():
    """标记218版本2：6603/5019/75 三者公开状态都解码；版本1仅 6603。"""
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    # 零基：2225=218(标记) 2226=版本 2227=6603 2228=5019 2229=75
    payload[2225:2230]=bytes((218,2,1,2,1))  # 6603开、5019关、75开
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    _,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert fields['自动攻击状态'] is True
    assert fields['射击状态'] is False
    assert fields['自动射击状态'] is True

def test_auto_attack_v1_keeps_shoot_states_unknown():
    """旧版本1帧：只有 6603，射击/自动射击保持 UNKNOWN，不误判为关。"""
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[2225:2228]=bytes((218,1,2))  # 6603关
    obs=Format10Observer(); obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    _,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert fields['自动攻击状态'] is False
    assert fields['射击状态'] is None and fields['自动射击状态'] is None


def test_arcane_four_cells_require_three_stable_frames_and_report_quality():
    """四格按三帧稳定去抖；未稳定时质量 UNKNOWN，且不伪造 0 层。"""
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    obs=Format10Observer()
    assert obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)[0]=='WAITING'
    gray={1787+i:VISUAL['unknown'] for i in range(4)}
    two={1787:VISUAL['matched'],1788:VISUAL['matched'],
         1789:VISUAL['unmatched'],1790:VISUAL['unmatched']}
    three={1787:VISUAL['matched'],1788:VISUAL['matched'],
           1789:VISUAL['matched'],1790:VISUAL['unmatched']}
    _,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1,visual=gray),1,1.1)
    assert fields['奥冲观察']['CDM层数阈值']==[None]*4
    assert fields['奥冲观察']['质量']=='UNKNOWN'
    for seq,t in ((3,1.2),(4,1.3)):
        _,_,fields=obs.read(encode_frame(payload,1,seq,1,mode=1,size=1,visual=two),1,t)
        assert fields['奥冲观察']['CDM层数阈值']==[None]*4
        assert fields['奥冲观察']['质量']=='UNKNOWN'
    _,_,fields=obs.read(encode_frame(payload,1,5,1,mode=1,size=1,visual=two),1,1.4)
    assert fields['奥冲观察']['CDM层数阈值']==[True,True,False,False]
    assert fields['奥冲观察']['质量']=='OBSERVATION_ONLY'
    # 单帧丢失立即回落为 UNKNOWN，不沿用伪造的观察质量
    _,_,fields=obs.read(encode_frame(payload,1,6,1,mode=1,size=1,visual=gray),1,1.5)
    assert fields['奥冲观察']['CDM层数阈值']==[None]*4
    assert fields['奥冲观察']['质量']=='UNKNOWN'
    for seq,t in ((7,1.6),(8,1.7)):
        _,_,fields=obs.read(encode_frame(payload,1,seq,1,mode=1,size=1,visual=three),1,t)
        assert fields['奥冲观察']['质量']=='UNKNOWN'
    _,_,fields=obs.read(encode_frame(payload,1,9,1,mode=1,size=1,visual=three),1,1.8)
    assert fields['奥冲观察']['CDM层数阈值']==[True,True,True,False]
    assert fields['奥冲观察']['质量']=='OBSERVATION_ONLY'


def test_arcane_helpful_cells_are_diagnostic_only_not_zero_layers():
    """HELPFUL 阈值格稳定也不能替代 CDM 四格；否则全底色会被误读成已确认 0 层。"""
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    obs=Format10Observer()
    obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    helpful={1777:VISUAL['matched'],1778:VISUAL['matched'],
             1779:VISUAL['unmatched'],1780:VISUAL['unmatched']}
    gray={1787+i:VISUAL['unknown'] for i in range(4)}
    visual={**gray,**helpful}
    for seq,t in ((2,1.1),(3,1.2),(4,1.3)):
        _,_,fields=obs.read(encode_frame(payload,1,seq,1,mode=1,size=1,visual=visual),1,t)
    assert fields['奥冲观察']['有益阈值']==[True,True,False,False,None]
    assert fields['奥冲观察']['CDM层数阈值']==[None]*4
    assert fields['奥冲观察']['来源通道']=='UNKNOWN'
    assert fields['奥冲观察']['质量']=='UNKNOWN'


def test_arcane_unknown_quality_keeps_existing_window_null_semantics():
    """质量 UNKNOWN 时窗口仍按 12-20 裁定：起步按 0、战斗中沿用，不改放行策略。"""
    from arcane_stack_window import ArcaneStackWindow
    from strategy_preview import public_state
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,1,0,0,255,255,0,161))
    obs=Format10Observer()
    obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    two={1787:VISUAL['matched'],1788:VISUAL['matched'],
         1789:VISUAL['unmatched'],1790:VISUAL['unmatched']}
    for seq,t in ((2,1.1),(3,1.2),(4,1.3)):
        _,_,fields=obs.read(encode_frame(payload,1,seq,1,mode=1,size=1,visual=two),1,t)
    window=ArcaneStackWindow()
    window.observe(fields)
    assert window.value()==2
    gray={1787+i:VISUAL['unknown'] for i in range(4)}
    _,_,fields=obs.read(encode_frame(payload,1,5,1,mode=1,size=1,visual=gray),1,1.4)
    assert fields['奥冲观察']['质量']=='UNKNOWN'
    window.observe(fields)
    assert window.value()==2  # 战斗中 NULL 沿用
    assert public_state(fields,1.4,mode='priority',
                        arcane_stack_window=window)['aura_stacks'][400573]['value']==2


def test_arcane_diagnostic_code_and_native_button_count_are_decoded_from_public_bytes():
    """零基 2231 的奥冲诊断码与零基 2232 的原生按钮数在观察字段中可读。"""
    payload=bytearray(CELLS); payload[18:28]=bytes((8,60,1,0,0,0,255,255,0,161))
    payload[2231]=8  # NO_400573
    payload[2232]=10  # 已创建 10 个原生阈值按钮
    obs=Format10Observer()
    obs.read(encode_frame(payload,1,1,1,mode=1,size=1),1,1)
    _,_,fields=obs.read(encode_frame(payload,1,2,1,mode=1,size=1),1,1.1)
    assert fields['奥冲观察']['诊断码']==8
    assert fields['奥冲观察']['诊断']=='NO_400573'
    assert fields['奥冲观察']['按钮数']==10
    payload[2231]=0
    _,_,fields=obs.read(encode_frame(payload,1,3,1,mode=1,size=1),1,1.2)
    assert fields['奥冲观察']['诊断']=='OK'
    payload[2231]=11
    _,_,fields=obs.read(encode_frame(payload,1,4,1,mode=1,size=1),1,1.3)
    assert fields['奥冲观察']['诊断']=='SETVALUE_FAILED'
    payload[2231]=255
    _,_,fields=obs.read(encode_frame(payload,1,5,1,mode=1,size=1),1,1.4)
    assert fields['奥冲观察']['诊断'] is None
