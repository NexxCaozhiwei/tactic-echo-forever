"""Format 10 只读字段识别；不能授权输入。"""
from format10_wire import decode_frame
from format10_freshness import FrameFreshness
from format10_palette import VISUAL, CDM_VISUAL, GAMMAS, display_color, TOLERANCE, RESOURCE_BANDS
from environment_state import EnvironmentState

# 零基 2231（Lua 一基 2232）：Format10Arcane 通道失败原因公开码。
_COMBO_REASONS={0:'PUBLIC',1:'CLASS_UNSUPPORTED',2:'POWER_TYPE_UNKNOWN',
                3:'API_UNAVAILABLE',4:'SECRET_OR_UNKNOWN',5:'INVALID_VALUE'}
_ARCANE_DIAG={0:'OK',1:'NO_HOST',2:'PREPARE_NO_LOADER',3:'PREPARE_NO_CONTAINER',
              4:'PREPARE_NO_REFRESH',5:'PREPARE_OTHER',6:'NO_VIEWER',7:'NO_CHILDREN',
              8:'NO_400573',9:'UNKNOWN_APPLICATIONS',10:'WAIT_RETRY',11:'SETVALUE_FAILED',
              12:'NO_AURA_CACHE',13:'FORBIDDEN_AURA_CACHE',14:'CACHE_NOT_ACCESSIBLE',15:'OTHER',
              16:'PUB_NIL',17:'PUB_ERR',18:'PUB_APPLICATIONS_UNKNOWN',19:'PUB_SETVALUE_FAILED'}
_DISPEL_REASONS={0:'OK',1:'UNCONFIGURED',2:'CLASS_UNKNOWN',3:'NO_DISPELL_SPELL',
                 4:'NO_CONTAINER',5:'IN_COMBAT',6:'CONFIG_FAILED',7:'TARGET_INVALID'}

def visual_state(pixel):
    matches={name for name in ('matched','unmatched') for gamma in GAMMAS
             if max(abs(a-b) for a,b in zip(pixel,display_color(VISUAL[name],gamma)))<=TOLERANCE}
    return (next(iter(matches))=='matched') if len(matches)==1 else None

def visual_label(pixel):
    matches={name for name in ('matched','unmatched','channel') for gamma in GAMMAS
             if max(abs(a-b) for a,b in zip(pixel,display_color(VISUAL[name],gamma)))<=TOLERANCE}
    return next(iter(matches)) if len(matches)==1 else None

def cdm_visual_state(pixel):
    """CDM C_CurveUtil 绿／红编码；与光环及其他绿／黄状态分开解码。"""
    matches={name for name in ('matched','unmatched') for gamma in GAMMAS
             if max(abs(a-b) for a,b in zip(pixel,display_color(CDM_VISUAL[name],gamma)))<=TOLERANCE}
    return (next(iter(matches))=='matched') if len(matches)==1 else None

def time_range(visual,start,thresholds):
    bits=[visual_state(visual[start+i]) for i in range(len(thresholds))]
    if any(value is None for value in bits): return None
    count=sum(bits)
    if bits!=[True]*count+[False]*(len(bits)-count): return None
    return (thresholds[count-1] if count else 0, thresholds[count] if count<len(thresholds) else None)

def resource_band(pixel,count):
    colors=RESOURCE_BANDS.get(count)
    if colors is None: return None
    matches={i for i in range(count) for gamma in GAMMAS
             if max(abs(a-b) for a,b in zip(pixel,display_color(colors[i],gamma)))<=TOLERANCE}
    return next(iter(matches)) if len(matches)==1 else None

def runtime_controls(payload):
    """解析游戏端显式控制区；缺失和损坏都不授权派发。"""
    if len(payload)<73 or payload[64]!=235:
        return {'quality':'UNKNOWN','reason':'游戏端控制区未接入'}
    version=payload[65]
    if version not in (1,2) or (version==2 and len(payload)<74):
        return {'quality':'INVALID','reason':'游戏端控制区版本不支持'}
    if any(payload[index] not in (0,1) for index in (66,67,69,70)):
        return {'quality':'INVALID','reason':'游戏端布尔控制字段无效'}
    modes={1:'auto',2:'manual',3:'stop',4:'semi'}
    mode=modes.get(payload[68])
    if mode is None or payload[71] not in (0,1,2) or not 1<=payload[72]<=255:
        return {'quality':'INVALID','reason':'游戏端模式、门禁或代次无效'}
    permission=bool(payload[66]); signal=bool(payload[67]); intent=bool(payload[70]); gate=payload[71]
    if (gate!=0 and not intent) or (not permission and (intent or gate!=0)) or (not signal and gate!=0) or (mode=='stop' and intent):
        return {'quality':'INVALID','reason':'游戏端许可、意图与门禁状态冲突'}
    semi_key=None
    if version==2:
        codes={**{i:chr(64+i) for i in range(1,27)},
               **{27+i:str(i) for i in range(10)},
               **{36+i:'F%d'%i for i in range(1,13)}}
        code=payload[73]
        if type(code) is not int or code not in (0,*codes):
            return {'quality':'INVALID','reason':'半自动触发键编码无效'}
        semi_key=codes.get(code)
    return {'quality':'VALID','permission':permission,'signal':signal,
            'mode':mode,'auto_start':bool(payload[69]),'intent':intent,
            'gate':gate,'revision':payload[72],
            'semi_key':semi_key,
            'shortcut_state':'UNCONFIGURED'}

class Format10Observer:
    def __init__(self):
        self.freshness=FrameFreshness(); self.names={}; self.parts={}; self.name_identity=None
        self.native_candidates={}; self.native_context=None
        self.action_icon_pages={}; self.action_icon_identity=None
    def reset(self):
        self.freshness.reset(); self.parts.clear(); self.name_identity=None
        self.native_candidates.clear(); self.native_context=None
        self.action_icon_pages.clear(); self.action_icon_identity=None
    def _stable_native(self,key,value,sequence,seen):
        seen.add(key)
        if type(value) is not bool:
            self.native_candidates.pop(key,None); return None
        previous=self.native_candidates.get(key)
        if previous is None or previous[0]!=value or sequence<previous[1]: count=1
        elif sequence==previous[1]: count=previous[2]
        else: count=previous[2]+1
        self.native_candidates[key]=(value,sequence,count)
        return value if count>=3 else None
    def read(self,image,size,now,source_bounds=None):
        try: frame=decode_frame(image,size)
        except (ValueError,TypeError,IndexError) as exc:
            self.reset(); return 'INVALID','Format 10 读取失败：'+str(exc),None
        quality=self.freshness.accept(frame,now)
        description='Format 10 · 会话 %s · 序号 %s · 代次 %s · %s' % (frame.session,frame.sequence,frame.revision,quality)
        if quality!='VALID': self.native_candidates.clear(); return quality,description,None
        # 同一 AP 序号重复截图不会延长字段有效期。
        now=self.freshness.advanced if self.freshness.advanced is not None else now
        if frame.mode==0: self.native_candidates.clear(); return 'SIMULATED',description+' · 模拟帧，仅观察',None
        # 单帧只构建一次视觉索引字典，后续各观察分支共享；它只读不改。
        visual=dict(frame.visual)
        p=frame.public
        context=(frame.session,frame.revision,p[30])
        if self.native_context!=context:
            self.native_candidates.clear(); self.native_context=context
        if p[27]!=161 or p[18] not in (*range(1,14),255) or p[19]==0 or any(p[i] not in (0,1,255) for i in range(20,26)) or p[26] not in (0,1,2,255):
            self.reset(); return 'INVALID',description+' · 公开状态字段无效',None
        names=('职业','等级','玩家存活','战斗','移动','目标存在','目标敌对','目标存活','施法')
        fields={name:p[18+i] for i,name in enumerate(names) if p[18+i]!=255}
        seen_native=set()
        fields['观察帧时间']=now
        fields['游戏派发控制']=runtime_controls(p)
        if isinstance(source_bounds,tuple) and len(source_bounds)==4 and all(type(v) is int for v in source_bounds) and source_bounds[2]>source_bounds[0] and source_bounds[3]>source_bounds[1]:
            fields['采集帧身份']={'session':frame.session,'tick':frame.sequence,'observed_at':now,'bounds':source_bounds}
        if p[62]==226:
            pages={i:int.from_bytes(p[32+i*2:34+i*2],'big') for i in range(15)}
            if any(value>4095 for value in pages.values()):
                self.reset(); return 'INVALID',description+' · 环境字段无效',None
            environment=EnvironmentState(); environment.pages={i:(value,now) for i,value in pages.items()}
            fields['环境观察']=environment.describe(now)
            fields['环境观察原始页']={i:value for i,value in pages.items() if value!=4095}
        if p[952]==184 and p[954]==1:
            actions=[]; action_visual=visual
            for i in range(96):
                offset=160+i*8
                identity=p[offset]+256*p[offset+1]+65536*p[offset+2]
                macro=bool(p[928+i//8] & (1 << (i%8)))
                item=bool(p[940+i//8] & (1 << (i%8)))
                if macro and item:
                    self.reset(); return 'INVALID',description+' · 动作类型冲突',None
                if identity:
                    states=[visual_state(action_visual[offset+4+j]) for j in range(4)]
                    actions.append({'button':i+1,'id':identity,'key':p[offset+3],
                                    'kind':'item' if item else 'macro' if macro else 'spell','name':None,
                                    'visual':dict(zip(('冷却已就绪','可用','资源足够','范围内'),states)),
                                    'visual_source':'NATIVE_VISUAL_OBSERVATION_ONLY'})
                    if p[2124]==1 and not item:
                        learned=(p[2100+i//4]//(4**(i%4)))%4
                        if learned==3:
                            self.reset(); return 'INVALID',description+' · 已学状态无效',None
                        actions[-1]['learned']={0:None,1:True,2:False}[learned]
            identity=(frame.session,p[953])
            if self.name_identity!=identity: self.parts.clear(); self.name_identity=identity
            marker=p[2080]; name_id=int.from_bytes(p[2081:2084],'big'); part=p[2084]; length=p[2085]
            item=marker==202
            if marker in (201,202) and 0<length<=240 and part*12<length and any(a['id']==name_id and (a['kind']=='item')==item for a in actions):
                if len(self.parts)>=128: self.parts.clear()
                key=(item,name_id,length); pieces=self.parts.setdefault(key,{})
                pieces[part]=p[2086:2098][:min(12,length-part*12)]
                if all(i in pieces for i in range((length+11)//12)):
                    try: name=b''.join(pieces[i] for i in range((length+11)//12)).decode('utf-8')
                    except UnicodeDecodeError: name=''
                    if name and not any(ord(ch)<32 or ord(ch)==127 for ch in name): self.names[(item,name_id)]=name
                    self.parts.pop(key,None)
            for action in actions: action['name']=self.names.get((action['kind']=='item',action['id']))
            fields['动作目录']=actions
            fields['动作目录代次']=p[953]
        if p[2222]==217:
            if p[2223]!=1 or p[2224] not in (0,1) or bool(p[2224])!=(p[954]==1):
                self.reset(); return 'INVALID',description+' · 动作资格扩展头无效',None
            action_states=[]; action_by_button={a['button']:a for a in fields.get('动作目录',[])}
            for i in range(96):
                packed=p[2126+i]
                values=((packed>>0)&3,(packed>>2)&3,(packed>>4)&3,(packed>>6)&3)
                if any(value==3 for value in values):
                    self.reset(); return 'INVALID',description+' · 动作资格状态码无效',None
                button=i+1
                state=dict(zip(('usable','power_ok','in_range','cooldown_ready'),
                               tuple(None if value==0 else value==1 for value in values)))
                action=action_by_button.get(button)
                if action is None and any(value for value in values):
                    self.reset(); return 'INVALID',description+' · 空动作槽携带资格状态',None
                if action is not None:
                    action['public_state']=state
                    action['qualification_sources']={key:'PUBLIC' if value is not None else 'UNKNOWN' for key,value in state.items()}
                    visual_ready=(action.get('visual') or {}).get('冷却已就绪')
                    if state['cooldown_ready'] is None and type(visual_ready) is bool:
                        state['cooldown_ready']=visual_ready
                        action['qualification_sources']['cooldown_ready']='NATIVE_VISUAL'
                action_states.append({'button':button,**state})
            fields['动作公开资格']=action_states
            fields['动作公开资格质量']='VALID' if p[2224]==1 else 'UNAVAILABLE'
            direct={}
            for action in fields.get('动作目录',[]):
                if action.get('kind')=='spell' and type(action.get('id')) is int:
                    direct.setdefault(action['id'],[]).append(action)
            qualifications={}
            for sid,matches in direct.items():
                if len(matches)!=1:
                    qualifications[sid]=None; continue
                action=matches[0]; state=action.get('public_state') or {}
                if action.get('learned') is False or any(state.get(k) is False for k in ('usable','power_ok','cooldown_ready')):
                    qualifications[sid]=False
                elif action.get('learned') is True and all(state.get(k) is True for k in ('usable','power_ok','cooldown_ready')):
                    qualifications[sid]=True
                else: qualifications[sid]=None
            fields['当前精确技能资格']=qualifications
        if p[2225]==218 and p[2226] in (1,2):
            # 零基索引：2226=版本(1旧/2新)，2227=6603，2228=5019，2229=75。
            # 版本1只有 6603；版本2 追加射击(5019)/自动射击(75)的公开自动重复状态。
            _auto_code={1:True,2:False}
            fields['自动攻击状态']=_auto_code.get(p[2227])
            fields['自动攻击状态来源']='PUBLIC' if type(fields['自动攻击状态']) is bool else 'UNKNOWN'
            if p[2226]==2:
                fields['射击状态']=_auto_code.get(p[2228])
                fields['自动射击状态']=_auto_code.get(p[2229])
            else:
                fields['射击状态']=None; fields['自动射击状态']=None
        # 生命周期页：停止宏唯一绑定 + 当前施法精确起止。标记 239，零基 p[1472..1495]。
        if p[1472]==239:
            # 布局：p[1472]=239, p[1473]=有效标志, p[1474]=token,
            #       p[1475:1479]=slot(u32), p[1479:1483]=macroID(u32),
            #       p[1483]=施法类型, p[1484:1488]=spellID(u32),
            #       p[1488:1492]=startMS(u32), p[1492:1496]=endMS(u32)
            valid=p[1473] in (0,1)
            token=p[1474]
            slot=int.from_bytes(p[1475:1479],'big')
            macro_id=int.from_bytes(p[1479:1483],'big')
            cast_kind=p[1483]
            spell_id=int.from_bytes(p[1484:1488],'big')
            start_ms=int.from_bytes(p[1488:1492],'big')
            end_ms=int.from_bytes(p[1492:1496],'big')
            quality='UNKNOWN'
            stop_macro=None
            if valid and cast_kind in (0,1,2,255):
                quality='PUBLIC'
                if p[1473]==1 and 0<token<256 and 1<=slot<=180 and macro_id>=1:
                    stop_macro={'token':token,'slot':slot,'macroID':macro_id,'source':'PUBLIC','quality':'PUBLIC'}
                if cast_kind in (1,2):
                    if 1<=spell_id<=16777215 and end_ms>start_ms>=0:
                        cast={'kind':'cast' if cast_kind==1 else 'channel','spellID':spell_id,
                              'startMS':start_ms,'endMS':end_ms,'source':'PUBLIC','quality':'PUBLIC'}
                    else:
                        cast=None; quality='INVALID'
                elif cast_kind==0:
                    cast={'kind':'idle','spellID':None,'startMS':None,'endMS':None,
                          'source':'PUBLIC','quality':'PUBLIC'}
                else:
                    cast={'kind':'unknown','spellID':None,'startMS':None,'endMS':None,
                          'source':'UNKNOWN','quality':'UNKNOWN'}
            else:
                cast=None
            fields['生命周期观察']={'质量':quality,'停止宏':stop_macro,'当前施法':cast,
                                 '说明':'停止宏身份由游戏内公开宏名与生效绑定校验；施法起止为公开 API 数值，未知或冲突不授权输入'}
        # 自动攻击图标页：标记 240，零基 p[1496..1505]。自动攻击按钮显示当前主手武器图标，
        # 由游戏内公开 GetInventoryItemID + GetItemIconByID 实时取得，未知不回退猜测图标。
        if p[1496]==240:
            item_id=int.from_bytes(p[1498:1502],'big')
            file_id=int.from_bytes(p[1502:1506],'big')
            icon_quality='PUBLIC' if p[1497]==1 and file_id>=1 else 'UNKNOWN'
            fields['自动攻击图标']={
                '质量':icon_quality,
                '物品ID':item_id if 1<=item_id<=16777215 else None,
                '图标ID':file_id if 1<=file_id<=2147483647 else None,
                '来源':'PUBLIC',
                '说明':'游戏内自动攻击按钮显示当前主手武器图标；由公开物品与图标接口实时取得，未知不使用固定图标猜测'}
        # 连击点公开观察页：标记 242，零基 p[1506..1512]。按原版 1.1.11／1.1.12 读取潜行者公开数值。
        if len(p)>1512 and p[1506]==242:
            valid=p[1508]
            value=p[1509]; maximum=p[1510]; reason_code=p[1511]; class_id=p[1512]
            if p[1507]!=1 or valid not in (0,1) or reason_code not in _COMBO_REASONS:
                self.reset(); return 'INVALID',description+' · 连击点观察头无效',None
            if (value!=255 and value not in range(11)) or (maximum!=255 and maximum not in range(11)):
                self.reset(); return 'INVALID',description+' · 连击点数值无效',None
            if class_id not in (255,*range(1,14)):
                self.reset(); return 'INVALID',description+' · 连击点职业码无效',None
            if valid==1:
                if reason_code!=0 or value==255 or class_id!=4 or (maximum!=255 and maximum<value):
                    self.reset(); return 'INVALID',description+' · 连击点公开状态与原因冲突',None
            elif value!=255 or reason_code==0:
                self.reset(); return 'INVALID',description+' · 连击点未知状态与原因冲突',None
            fields['连击点观察']={
                '质量':'PUBLIC' if valid==1 else 'UNKNOWN',
                '数值':value if valid==1 else None,
                '最大值':maximum if valid==1 and maximum!=255 else None,
                '职业码':class_id if 1<=class_id<=13 else None,
                '来源':'PUBLIC',
                '原因码':reason_code,
                '原因':_COMBO_REASONS[reason_code],
                '说明':'潜行者 UnitPower(ComboPoints) 公开整数；Secret、缺失、非整数、越界或非潜行者保持 UNKNOWN。'}
        # 动作实时图标页：标记 241，零基 p[2496..2559]。7 页×15 槽覆盖 96 个动作槽，
        # 每页携带动作目录代次 p[953]，防止跨目录混拼；凑齐 7 页才发布完整目录。
        if p[2496]==241:
            icon_page=p[2497]; icon_valid=p[2498]; icon_revision=p[2499]
            if icon_page not in range(7) or icon_valid not in (0,1) or icon_revision!=p[953]:
                self.action_icon_pages.clear(); self.action_icon_identity=None
                fields['动作图标目录质量']='INVALID'
            elif icon_valid==0:
                self.action_icon_pages.clear(); self.action_icon_identity=None
                fields['动作图标目录质量']='UNKNOWN'
            else:
                identity=(frame.session,p[953])
                if identity!=self.action_icon_identity:
                    self.action_icon_pages.clear(); self.action_icon_identity=identity
                self.action_icon_pages[icon_page]=[
                    int.from_bytes(p[2500+4*j:2504+4*j],'big') for j in range(15)]
                fields['动作图标目录质量']='VALID' if len(self.action_icon_pages)<7 else 'COMPLETE'
                if len(self.action_icon_pages)==7:
                    actions=fields.get('动作目录',[])
                    # 动作目录只包含有动作的按钮（按钮号可能稀疏，如跳过 9 号），
                    # 必须按按钮号建表，不能按列表下标对齐，否则第 9 个起全部错位。
                    by_button={a.get('button'):a for a in actions
                               if isinstance(a,dict) and a.get('button') is not None}
                    catalog=[]
                    for button in range(1,97):
                        action=by_button.get(button)
                        if not action: continue
                        file_id=self.action_icon_pages[(button-1)//15][(button-1)%15]
                        if 1<=file_id<=2147483647:
                            catalog.append({'button':button,
                                            'kind':'spell' if action.get('kind')=='macro' else action.get('kind'),
                                            'objectID':action['id'],'fileDataID':file_id,
                                            'quality':'PUBLIC','source':'PUBLIC'})
                    fields['动作图标目录']=catalog
                    fields['动作图标代次']=p[953]
        if p[28]==1:
            auras=[]
            for i in range(16):
                offset=960+16*i
                if p[offset]!=1: continue
                enabled=p[offset+1]; flags=p[offset+3]; reason=p[offset+4]
                if enabled not in (0,1) or flags not in (0,2,4,6) or reason not in (1,2,4,9):
                    self.reset(); return 'INVALID',description+' · 光环槽字段无效',None
                if (reason==1 and enabled!=0) or (reason in (2,4,9) and enabled!=1):
                    self.reset(); return 'INVALID',description+' · 光环槽状态与启用标志冲突',None
                identity=p[offset+5]*65536+p[offset+6]*256+p[offset+7]
                if not identity: continue
                threshold=p[offset+11]
                threshold_mode=bool(flags&4)
                if (threshold_mode and not 1<=threshold<=255) or (not threshold_mode and threshold!=0):
                    self.reset(); return 'INVALID',description+' · 光环阈值字段无效',None
                value=visual_state(visual[offset+15]) if enabled==1 and reason==9 else None
                if enabled==1 and reason==9:
                    key=('aura',i+1,identity,flags,threshold)
                    value=self._stable_native(key,value,frame.sequence,seen_native)
                auras.append({'slot':i+1,'spellID':identity,'threshold':threshold,
                              'condition':'threshold' if threshold_mode else 'presence',
                              'unit':'player' if reason==9 else None,
                              'filter':'HARMFUL' if flags&2 else 'HELPFUL',
                              'enabled':enabled==1,'reason_code':reason,
                              'value':value,'source':'NATIVE_VISUAL' if reason==9 else 'UNKNOWN',
                              'quality':'OBSERVATION_ONLY' if value is not None else 'UNKNOWN',
                              'observed_at':now})
            fields['光环观察']=auras
        if p[29]==1:
            records=[]
            for i in range(16):
                offset=1216+16*i
                if p[offset]!=2: continue
                enabled=p[offset+1]; status=p[offset+2]; reason=p[offset+4]
                spell=int.from_bytes(p[offset+5:offset+8],'big')
                cooldown=int.from_bytes(p[offset+8:offset+11],'big')
                if enabled not in (0,1) or status not in (0,1,2) or not cooldown or p[offset+3]>3 or reason not in range(9):
                    self.reset(); return 'INVALID',description+' · CDM 槽字段无效',None
                valid_public=enabled==1 and status in (1,2) and reason==0
                valid_native=enabled==1 and status==0 and reason==8
                valid_disabled=enabled==0 and status==0 and reason==1
                valid_unknown=enabled==1 and status==0 and reason in (2,3,4,5,6,7)
                if not (valid_public or valid_native or valid_disabled or valid_unknown):
                    self.reset(); return 'INVALID',description+' · CDM 状态、原因和启用字段冲突',None
                source='PUBLIC' if valid_public else 'NATIVE_VISUAL' if valid_native else 'UNKNOWN'
                value=(status==1) if valid_public else cdm_visual_state(visual[offset+15]) if valid_native else None
                if enabled==1 and status==0 and reason==8:
                    key=('cdm',i+1,p[offset+3],cooldown,spell or None)
                    value=self._stable_native(key,value,frame.sequence,seen_native)
                records.append({'slot':i+1,'enabled':bool(enabled),'category':p[offset+3],
                                'spellID':spell or None,'cooldownID':cooldown,'value':value,
                                'source':source,'reason':reason,
                                'quality':('OBSERVATION_ONLY' if source=='NATIVE_VISUAL' else 'PUBLIC') if value is not None else 'UNKNOWN'})
            fields['CDM观察']=records; fields['CDM观察代次']=p[30]
            by_slot={record['slot']:record for record in records}
            fields['配置观察']=[
                ({'index':slot,'revision':p[30],'kind':'cdm','enabled':by_slot[slot]['enabled'],
                  'value':by_slot[slot]['value'],'quality':by_slot[slot]['quality'],'reason':by_slot[slot]['reason'],
                  'spellID':by_slot[slot]['spellID'],'cooldownID':by_slot[slot]['cooldownID'],'flags':by_slot[slot]['category'],
                  'observed_at':now} if slot in by_slot else
                 {'index':slot,'revision':p[30],'kind':'unused','enabled':False,'value':None,
                  'quality':'UNKNOWN','spellID':None,'cooldownID':None,'flags':None,'observed_at':now})
                for slot in range(1,17)]
            fields['配置观察质量']='VALID'
            fields['配置观察诊断']={'revision':p[30],'total':16,'reason':'Format 10 CDM 公开分页'}
        bands={}
        for name,index,count in (('自身生命',1771,10),('当前资源',1772,10),('法力',1773,10),('目标生命',1791,10)):
            value=resource_band(visual[index],count)
            bands[name]={'区间':None if value is None else (value*100//count,(value+1)*100//count),
                         '来源':'NATIVE_VISUAL','质量':'OBSERVATION_ONLY' if value is not None else 'UNKNOWN'}
        fields['生命和资源观察']=bands
        labels={'matched':'施法','unmatched':'空闲','channel':'引导'}
        thresholds=(0.1,0.2,0.3,0.5,1,1.5,2,2.5,3,4,4.0001)
        total=tuple((i+1)*0.2 for i in range(30))
        fields['施法观察']={'自身状态':labels.get(visual_label(visual[1600]),'未知'),
                           '目标状态':labels.get(visual_label(visual[1601]),'未知'),
                           '目标可打断':visual_state(visual[1602]),
                           '自身总时长':time_range(visual,1603,total),'自身剩余':time_range(visual,1633,thresholds),
                           '目标总时长':time_range(visual,1645,total),'目标剩余':time_range(visual,1675,thresholds),
                           '来源':'NATIVE_VISUAL','质量':'OBSERVATION_ONLY'}
        # 四格做三帧稳定，避免 Lua 0.2 秒刷新瞬态直接变成 NULL；未稳定时
        # 质量标 UNKNOWN，供诊断区分通道不可用与真实 0 层。
        # 层数真值仍取 CDM 四格（1787-1790），1777-1786 的原生 AuraContainer
        # 阈值格与零基 2232 的原生按钮数仅作诊断记录，不参与放行；
        # 原生阈值格不得当作“已确认 0 层”，待实机确认点亮后再切换来源。
        cdm_bits=[self._stable_native(('arcane',i-1786),visual_state(visual[i]),
                                      frame.sequence,seen_native)
                  for i in range(1787,1791)]
        if all(type(v) is bool for v in cdm_bits):
            arcane_bits,channel=cdm_bits,'CDM_VIEWER'
        else:
            arcane_bits,channel=cdm_bits,'UNKNOWN'
        fields['奥冲观察']={'有益阈值':[visual_state(visual[i]) for i in range(1777,1782)],
                         '有害阈值':[visual_state(visual[i]) for i in range(1782,1787)],
                         '按钮数':p[2232] if len(p)>2232 else None,
                         'CDM层数阈值':arcane_bits,
                         '来源通道':channel,
                         '来源':'NATIVE_VISUAL',
                         '质量':'OBSERVATION_ONLY' if all(type(v) is bool for v in arcane_bits) else 'UNKNOWN',
                         '诊断码':p[2231],
                         '诊断':_ARCANE_DIAG.get(p[2231])}
        # 自身／目标可驱散二态原生视觉格：零基 1792/2240 为数据格，1807/2255 为视觉格。
        dispel=[]
        for unit,offset,mark,flags in (('self',1792,217,5),('target',2240,218,6)):
            if p[offset]!=mark: continue
            enabled=p[offset+1]; status=p[offset+2]; actual_flags=p[offset+3]; why=p[offset+4]
            if enabled not in (0,1) or status not in (0,1) or actual_flags!=flags or why not in range(8):
                self.reset(); return 'INVALID',description+' · 可驱散槽字段无效',None
            if (why==0 and (enabled!=1 or status!=1)) or (why!=0 and (enabled!=0 or status!=0)):
                self.reset(); return 'INVALID',description+' · 可驱散槽状态与原因冲突',None
            value=None; reason=''
            if enabled==1 and why==0:
                gen=int.from_bytes(p[offset+8:offset+12],'big')
                same_target=True
                if unit=='target' and p[1990]==236:
                    same_target=gen==int.from_bytes(p[1991:1995],'big')
                if not same_target: reason='目标代次变化'
                else: value=self._stable_native(('dispel',unit),visual_state(visual[offset+15]),
                                                frame.sequence,seen_native)
            dispel.append({'unit':unit,'value':value,'source':'NATIVE_VISUAL',
                           'quality':'OBSERVATION_ONLY' if value is not None else 'UNKNOWN',
                           'reason':reason or _DISPEL_REASONS.get(why,'未知'),
                           'typeMask':int.from_bytes(p[offset+5:offset+8],'big'),
                           'targetGeneration':int.from_bytes(p[offset+8:offset+12],'big'),
                           'observed_at':now})
        fields['可驱散观察']=dispel
        if p[1920] in (213,214):
            event_version=1 if p[1920]==213 else 2
            sequence=int.from_bytes(p[1921:1925],'big'); count=p[1925]
            if count>8 or sequence<count:
                self.reset(); return 'INVALID',description+' · 施法事件队列无效',None
            entries=[]
            for i in range(count):
                at=1926+i*(8 if event_version==2 else 4); kind=p[at]; spell=int.from_bytes(p[at+1:at+4],'big')
                cast_token=int.from_bytes(p[at+4:at+8],'big') if event_version==2 else None
                if kind not in (0,3,4,5,6,7,8,9,10,11) or (kind==0)!=(spell==0) or (kind==0 and cast_token not in (None,0)):
                    self.reset(); return 'INVALID',description+' · 施法事件字段无效',None
                entries.append({'序号':sequence-count+i+1,'类型':kind,'技能ID':spell or None,
                                '施法身份':cast_token if cast_token else None})
            fields['施法事件观察']={'序号':sequence,'事件':entries,'来源':'PUBLIC','身份版本':event_version,
                                  '说明':'公开起手和终止事件可按同一 castGUID 身份令牌关联；仍须匹配在途请求'}
        target_marker=p[1990] if len(p)>1995 else None
        if target_marker==236:
            target_generation=int.from_bytes(p[1991:1995],'big')
            fields['目标代次']=target_generation
        else:
            fields['目标代次']=None
        self.native_candidates={key:value for key,value in self.native_candidates.items() if key in seen_native}
        return 'OBSERVING',description+' · 公开观察有效；输入仍须通过技能资格和输入保护门禁',fields
