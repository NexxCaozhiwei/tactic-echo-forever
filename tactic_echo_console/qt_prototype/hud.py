"""三模式HUD绘制及鼠标命中；不触发求值、文件读取或输入。"""
import time
from PySide6.QtCore import Qt,QRectF,Signal,QTimer
from PySide6.QtGui import QColor,QPainter,QPen,QFont,QIcon,QPainterPath
from PySide6.QtWidgets import QApplication,QWidget
from hud_binding_formatter import format_hud_binding
from hud_visual_state import HudVisualState,COLORS,DOT_COLORS,LAMP_COLORS,hud_dot_state,hud_lamp_state

class ObservationHud(QWidget):
    mode_changed=Signal(str)
    control_requested=Signal(str)
    position_changed=Signal()
    STANDARD_SIZE=(260,108)
    COMPACT_SIZE=(156,60)
    SIZES={'standard':STANDARD_SIZE,'mini':COMPACT_SIZE,'minimal':(44,44)}
    MARGIN=4
    KEYCAP_FONT_SIZE=11
    KEYCAP_FONT_MIN=6
    KEYCAP_FONT_MAX=20
    KEYCAP_HEIGHT=20
    KEYCAP_POSITIONS={
        'top_left':(0.,0.),'top':(.5,0.),'top_right':(1.,0.),
        'left':(0.,.5),'center':(.5,.5),'right':(1.,.5),
        'bottom_left':(0.,1.),'bottom':(.5,1.),'bottom_right':(1.,1.),
    }
    KEYCAP_SHADOW_OFFSET=2
    KEYCAP_SHADOW_ALPHA=235
    def __init__(self,clock=time.monotonic):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground);self.setMouseTracking(True)
        self.display_mode='standard';self.mini=False;self.scale=1.;self.locked=False;self.passthrough=False;self.drag=None
        self.hover=False;self.pressed=False;self._press=None;self._moved=False
        self.performance=None;self.mode='未知';self.run_state='已停止';self.cast='未知';self.dispatch='未派发';self.issue='无'
        self.standard_lines=();self.compact_line='';self.recommendation_icon=QIcon();self.recommendation_name='无推荐';self.recommendation_attack=False;self.recommendation_status=None
        self.previews=[];self.binding='';self.source='';self.preview_enabled=True;self.cast_fraction=None
        self.show_binding=True;self.command_glow=True;self.command_press=True;self.dispatch_glow_allowed=True
        self.keycap_font_size=self.KEYCAP_FONT_SIZE;self.keycap_position='top_left'
        self.visual=HudVisualState(clock);self.game_state='unknown';self.local_active=False
        # 本地三档状态点：红(off)/蓝(standby)/绿(dispatch)，由工作台 hud_lamp 直接驱动。
        # game_state/local_active 保留为只读诊断字段，不再决定点色。
        self.lamp='off'
        self.visual_timer=QTimer(self);self.visual_timer.setTimerType(Qt.TimerType.PreciseTimer);self.visual_timer.setSingleShot(True);self.visual_timer.timeout.connect(self.update)
        # 攻击类推荐在绿灯派发中时，推荐图标边框跑马灯：独立定时器只在需要时启动，
        # 相位按单调时钟推进，paintEvent 只读相位不写状态，避免定时器与绘制耦合。
        self.marquee_timer=QTimer(self);self.marquee_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.marquee_timer.setInterval(40);self.marquee_timer.timeout.connect(self._tick_marquee)
        self._marquee_running=False
        self._resize();self._tooltip()
    def _dot_meaning(self):
        return {'off':'红灯：停止／未启动，一定不会派发','dispatch':'绿灯：派发中',
                'standby':'蓝灯：待命，进入战斗即按当前方案派发（含脱战待机、关门待机）'}[self.lamp]
    def _tooltip(self):
        game={'off':'意图关闭','waiting':'意图开启，门禁等待','open':'意图开启，门禁开放','unknown':'未知／过期'}[self.game_state]
        self.setToolTip('\n'.join((*self.standard_lines,f'推荐：{self.recommendation_name}'+(f'（{self.recommendation_status}）' if self.recommendation_status else ''),f'完整键位：{self.binding or "无"}',
            f'方案：{self.source}',f'状态点：{self._dot_meaning()}；游戏端：{game}',
            '左键：红→蓝（待命）、蓝→绿（开 15 秒开放窗口并立即派发，未进战超时回蓝）、绿保持并立即派发；右键：任意灯→红（硬停止，始终不派发）；Ctrl+左键：红→蓝、蓝／绿→红；Ctrl+右键：唤起工作台至前台。',
            '三档灯完全由本机状态决定，蓝灯=待命进战派发、绿灯=派发中、红灯=不派发；游戏门禁上报仅作诊断，不再影响点色。')))
    def set_snapshot(self,mode,run_state,cast,dispatch,issue):
        values=tuple(str(x or '未知') for x in (mode,run_state,cast,dispatch,issue));old=(self.mode,self.run_state,self.cast,self.dispatch,self.issue)
        self.mode,self.run_state,self.cast,self.dispatch,self.issue=values
        self.standard_lines=(f'模式：{self.mode} · TEK派发：{self.run_state}',f'当前施法：{self.cast} · 当前派发：{self.dispatch}',f'问题：{self.issue}')
        self.compact_line=f'当前派发：{self.dispatch}';self._tooltip()
        if values!=old:self.update()
    def set_control_state(self,game_state,local_active,lamp=None):
        # lamp 是本地三档唯一点色来源；game_state/local_active 仅作只读诊断。
        lamp=lamp if lamp in LAMP_COLORS else hud_dot_state(bool(local_active),game_state)
        state=(game_state,bool(local_active),lamp)
        if state!=(self.game_state,self.local_active,self.lamp):
            self.game_state,self.local_active,self.lamp=state;self._tooltip();self.update()
        self._sync_marquee_timer()
    def set_recommendation(self,icon,name,attack=False):
        # attack=True 标记当前推荐为攻击类技能(6603/5019/75)；跑马灯边框仅在此类
        # 推荐且本地绿灯派发中(lamp=='dispatch')时亮起，由 paintEvent 统一读取。
        attack=bool(attack)
        changed=(self.recommendation_icon.cacheKey()!=icon.cacheKey()
                 or self.recommendation_name!=name or attack!=getattr(self,'recommendation_attack',False))
        if changed:
            self.recommendation_icon=icon;self.recommendation_name=name
            self.recommendation_attack=attack;self._tooltip();self.update()
        self._sync_marquee_timer()
    def set_recommendation_status(self,status):
        """推荐图标的只读显示状态角标（脱战暂停/无候选/冷却中/观察过期/攻击中），不参与派发门禁。"""
        status=str(status)[:12] if status else None
        if status!=self.recommendation_status:
            self.recommendation_status=status;self._tooltip();self.update();self._sync_marquee_timer()
    def set_details(self,*,previews=(),binding='',source='',cast_fraction=None,preview_enabled=True):
        previews=list(previews)[:2];signature=(tuple(icon.cacheKey() for icon in previews),binding,source,cast_fraction,preview_enabled)
        if signature!=getattr(self,'_details_signature',None):
            self._details_signature=signature;self.previews=previews;self.binding=binding;self.source=source
            self.cast_fraction=cast_fraction;self.preview_enabled=preview_enabled;self._tooltip();self.update()
    def dispatch_event(self,event):
        if self.visual.observe(event):self.visual_timer.start(240);self.update()
    def marquee_active(self):
        """跑马灯生效：推荐为攻击类技能且本地处于绿灯派发中。

        '攻击中' 表示开关技能已公开确认开启的持续运行态，绿灯下同样亮跑马灯。
        """
        return bool(getattr(self,'recommendation_attack',False) and self.lamp=='dispatch'
                    and getattr(self,'recommendation_status',None) in (None,'攻击中')
                    and getattr(self,'dispatch_glow_allowed',True))
    def _tick_marquee(self):
        # 相位以一圈 1.6 秒循环（40ms×40 步），更快更醒目；仅推进相位并重绘，
        # 不改任何派发/门禁状态。
        self._marquee_phase=(getattr(self,'_marquee_phase',0.)+self.marquee_timer.interval()/1600.0)%1.0
        self.update()
    def _sync_marquee_timer(self):
        active=self.marquee_active()
        if active and not self._marquee_running:
            self._marquee_phase=0.;self.marquee_timer.start();self._marquee_running=True
        elif not active and self._marquee_running:
            self.marquee_timer.stop();self._marquee_running=False
        # 灯态或推荐变化都经这里同步定时器（在 set_control_state/set_recommendation 调用）
    def set_dispatch_glow_allowed(self,allowed):
        """派发外框显示门禁：仅本机派发运行态且非脱战暂停时允许橙黄外框；只影响绘制。"""
        allowed=bool(allowed)
        if allowed!=self.dispatch_glow_allowed:
            self.dispatch_glow_allowed=allowed;self._sync_marquee_timer();self.update()
    def visual_style(self):
        active=self.visual.active and self.dispatch_glow_allowed
        return {'active':active,'color':COLORS[self.visual.kind] if active and self.command_glow else None,
                'offset':2 if active and self.command_press else 0,'overlay':.22 if self.pressed else .12 if self.hover else .025}
    def diagnostic_state(self):
        return {'完整键位':self.binding,'显示缩写':format_hud_binding(self.binding),'游戏状态点':self.game_state,
                'Qt本地意图':self.local_active,'单点状态':self.lamp,
                '请求脉冲':self.visual.active,'请求类型':self.visual.kind if self.visual.active else None,
                '派发外框允许':self.dispatch_glow_allowed,
                '攻击推荐':getattr(self,'recommendation_attack',False),'推荐状态':getattr(self,'recommendation_status',None),'跑马灯':self.marquee_active(),
                '键位字号':self.keycap_font_size,'键位位置':self.keycap_position}
    def set_visual_options(self,*,binding=None,glow=None,press=None):
        if binding is not None:self.show_binding=bool(binding)
        if glow is not None:self.command_glow=bool(glow)
        if press is not None:self.command_press=bool(press)
        self.update()
    def set_keycap_options(self,*,font_size=None,position=None):
        """设置键位字号(6～20)与主图标内九方向位置；只改绘制，不触碰输入链。"""
        if font_size is not None:
            if type(font_size) is not int or not self.KEYCAP_FONT_MIN<=font_size<=self.KEYCAP_FONT_MAX:
                raise ValueError('键位字号须为6～20号整数')
            self.keycap_font_size=font_size
        if position is not None:
            if position not in self.KEYCAP_POSITIONS: raise ValueError('键位位置无效')
            self.keycap_position=position
        self.update()
    def set_mode(self,mode):
        if mode not in self.SIZES:raise ValueError('HUD模式无效')
        if mode==self.display_mode:return
        self.display_mode=mode;self.mini=mode!='standard';self._resize();self.mode_changed.emit(mode)
    def set_mini(self,enabled):self.set_mode('mini' if enabled else 'standard')
    def set_scale(self,value):
        if type(value) not in (int,float) or not .5<=value<=2:raise ValueError('HUD缩放须为0.5～2')
        self.scale=float(value);self._resize()
    def _resize(self):
        w,h=self.SIZES[self.display_mode];self.resize(round((w+2*self.MARGIN)*self.scale),round((h+2*self.MARGIN)*self.scale))
        screen=self.screen() or QApplication.primaryScreen()
        if screen:
            r=screen.availableGeometry();self.move(max(r.left(),min(self.x(),r.right()-self.width()+1)),max(r.top(),min(self.y(),r.bottom()-self.height()+1)))
        self.update()
    def set_locked(self,enabled):self.locked=bool(enabled)
    def set_mouse_passthrough(self,enabled):
        self.passthrough=bool(enabled);visible=self.isVisible();pos=self.pos()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput,self.passthrough)
        self._press=None;self.pressed=False;self.drag=None
        if visible:self.show();self.move(pos)
    def primary_rect(self):
        return QRectF(0,0,44,44) if self.display_mode=='minimal' else QRectF(6,8 if self.display_mode=='standard' else 6,44,44)
    def mode_rect(self):
        w,_=self.SIZES[self.display_mode];return QRectF(w-10,2,8,8)
    def _point(self,event):return event.position()/self.scale-self._margin_point()
    def _margin_point(self):
        from PySide6.QtCore import QPointF
        return QPointF(self.MARGIN,self.MARGIN)
    def _hit(self,point):return 'mode' if self.mode_rect().contains(point) else 'primary' if self.primary_rect().contains(point) else 'background'
    def _text(self,p,text,rect,size=9,color='#e6f0fa',bold=False):
        font=QFont('Microsoft YaHei UI',size);font.setBold(bold);p.setFont(font);p.setPen(QColor(color))
        p.drawText(rect,Qt.AlignmentFlag.AlignVCenter,p.fontMetrics().elidedText(str(text),Qt.TextElideMode.ElideRight,int(rect.width())))
    def _card(self,p,icon,x,y,size,primary=False,style=None,marquee_phase=None):
        style=style or {};offset=style.get('offset',0) if primary else 0
        path=QPainterPath();path.addRoundedRect(QRectF(x+2,y+2,size-4,size-4),4,4)
        p.save();p.setClipPath(path);icon.paint(p,x+2,y+2+offset,size-4,size-4)
        if primary:p.fillPath(path,QColor(255,255,255,round(style.get('overlay',.025)*255)))
        p.restore();p.setBrush(Qt.BrushStyle.NoBrush)
        color=QColor.fromRgbF(*style['color']) if primary and style.get('color') else QColor('#4dccff' if primary else '#486677')
        p.setPen(QPen(color,1));p.drawRoundedRect(QRectF(x+.5,y+.5,size-1,size-1),5,5)
        # 跑马灯：一段橙色流光沿图标圆角边框循环，颜色与派发脉冲 COLORS['ordinary'] 同源。
        # 只画边框路径的一小段并渐隐尾迹，不进入图标内部，不遮挡图标本体。
        # 粗细介于最初单层(3.2px)与增强版(四层最宽14px)之间：两层流光 + 淡底辉 +
        # 两点亮头，灵巧但醒目，不把边框糊成一整圈粗光带。
        if primary and marquee_phase is not None:
            border=QPainterPath();border.addRoundedRect(QRectF(x+.5,y+.5,size-1,size-1),5,5)
            head=marquee_phase%1.0
            segment=0.30  # 流光段约占边框周长 30%，介于最初 22% 与增强版 38% 之间
            steps=24
            p.save()
            # 极淡整圈暖色底辉：只提示"正在派发"，不形成持续粗亮圈。
            p.setPen(QPen(QColor(255,160,50,30),3));p.drawRoundedRect(QRectF(x+.5,y+.5,size-1,size-1),5,5)
            # 两层流光：外侧光晕 7px + 实心主段 3.4px，均只沿边框，不进图标内部。
            for layer,width,alpha_base,color in (
                    (0,7.0,170,(255,150,38)),    # 外侧光晕
                    (1,3.4,255,(255,212,98))):   # 实心主段
                for i in range(steps):
                    t=(i+1)/steps                      # 0=头 1=尾
                    pct=(head-segment*t)%1.0
                    pt=border.pointAtPercent(pct)
                    nxt=border.pointAtPercent((pct+0.006)%1.0)
                    alpha=round(alpha_base*(1-t)**1.4) if layer==0 else round(alpha_base*(1-0.5*t))
                    glow=QColor(color[0],color[1],color[2],alpha)
                    pen=QPen(glow,width);pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                    p.setPen(pen);p.drawLine(pt,nxt)
            # 流动头部亮点：柔光 + 亮核两点，沿边框前进，方向清晰又不臃肿。
            hp=border.pointAtPercent(head)
            p.setPen(QPen(QColor(255,200,80,160),6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawPoint(hp)
            p.setPen(QPen(QColor(255,250,230,255),2.6,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawPoint(hp)
            p.restore()
    def keycap_font(self):
        font=QFont('Microsoft YaHei UI',self.keycap_font_size);font.setBold(True);return font
    def keycap_height(self):
        return self.keycap_font_size+9
    def keycap(self,p):
        short=format_hud_binding(self.binding)
        if not self.show_binding or not short:return None
        r=self.primary_rect();p.setFont(self.keycap_font())
        height=self.keycap_height()
        # 默认11号字保持原有主图标内宽度上限；更大字号按需放宽，避免横向压扁。
        base_limit=r.width()-(14 if self.display_mode=='minimal' else 4)
        limit=base_limit+max(0,self.keycap_font_size-self.KEYCAP_FONT_SIZE)*8
        width=min(limit,max(20,p.fontMetrics().horizontalAdvance(short)+10))
        ax,ay=self.KEYCAP_POSITIONS.get(self.keycap_position,(0.,0.))
        x=r.left()+2+ax*(r.width()-width-4)
        y=r.top()+2+ay*(r.height()-height-4)
        panel_w,panel_h=self.SIZES[self.display_mode]
        x=max(2.,min(x,panel_w-width-2.))
        y=max(2.,min(y,panel_h-height-2.))
        return short,QRectF(x,y,width,height)
    def paintEvent(self,event):
        started=time.perf_counter();p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.scale,self.scale);p.translate(self.MARGIN,self.MARGIN)
        w,h=self.SIZES[self.display_mode];standard=self.display_mode=='standard';minimal=self.display_mode=='minimal';style=self.visual_style()
        border=QColor.fromRgbF(*style['color']) if style['color'] else QColor('#46708b')
        shell=QRectF(.5,.5,w-1,h-1)
        if style['color']:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for width,alpha in ((6,35),(4,65),(2,160)):
                glow=QColor(border);glow.setAlpha(alpha);p.setPen(QPen(glow,width));p.drawRoundedRect(shell,8,8)
        if not minimal or style['color']:
            p.setPen(QPen(border,1));p.setBrush(QColor(8,15,24,238) if not minimal else Qt.BrushStyle.NoBrush);p.drawRoundedRect(shell,8,8)
            p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QPen(border if style['color'] else QColor('#233b50'),1));p.drawRoundedRect(QRectF(1.5,1.5,w-3,h-3),7,7)
        r=self.primary_rect();marquee_phase=getattr(self,'_marquee_phase',0.) if self.marquee_active() else None
        self._card(p,self.recommendation_icon,int(r.x()),int(r.y()),44,True,style,marquee_phase=marquee_phase)
        status=getattr(self,'recommendation_status',None)
        # '攻击中' 表示开关技能(自动攻击等)已公开确认开启的运行态，保持正常亮度；
        # 其余角标生效时灰化主图标，避免沿用上次推荐被误读为“正在派发”。
        if status and status!='攻击中':
            clip=QPainterPath();clip.addRect(QRectF(r.x()+2,r.y()+2,40,40))
            p.save();p.setClipPath(clip)
            p.fillRect(r,QColor(10,18,28,155));p.restore()
        if not minimal:
            if self.preview_enabled:
                for i,icon in enumerate(self.previews):self._card(p,icon,(178+40*i) if standard else (62+46*i),12 if standard else 10,36)
            p.fillRect(QRectF(6,54,w-12,3),QColor('#233a4b'))
            if isinstance(self.cast_fraction,tuple) and len(self.cast_fraction)==2:
                low,high=self.cast_fraction;p.fillRect(QRectF(6,54,(w-12)*low,3),QColor('#54bfe8'));p.fillRect(QRectF(6+(w-12)*low,54,(w-12)*(high-low),3),QColor('#346479'))
        cap=self.keycap(p)
        if cap:
            # 键位文字不再画矩形框；用灰色偏移文字做阴影，保证任意底色上都清晰。
            text,rect=cap
            metrics=p.fontMetrics();factor=min(1.,(rect.width()-4)/max(1,metrics.horizontalAdvance(text)))
            p.save()
            p.translate(rect.center().x(),rect.center().y()+style['offset']);p.scale(factor,1)
            text_rect=QRectF(-rect.width()/factor/2,-self.keycap_height()/2,rect.width()/factor,self.keycap_height())
            shadow=QColor('#000000');shadow.setAlpha(self.KEYCAP_SHADOW_ALPHA)
            p.setPen(shadow)
            p.drawText(text_rect.adjusted(self.KEYCAP_SHADOW_OFFSET,self.KEYCAP_SHADOW_OFFSET,self.KEYCAP_SHADOW_OFFSET,self.KEYCAP_SHADOW_OFFSET),Qt.AlignmentFlag.AlignCenter,text)
            p.drawText(text_rect.adjusted(1,1,1,1),Qt.AlignmentFlag.AlignCenter,text)
            p.setPen(QColor('#eef8ff'));p.drawText(text_rect,Qt.AlignmentFlag.AlignCenter,text)
            p.restore()
        # 本地三档状态点：红=停止不派发、蓝=待命进战派发、绿=派发中。
        # 点色只由工作台三档状态机驱动，不再依赖游戏门禁读数与新鲜度，蓝灯始终可见。
        dot=LAMP_COLORS[self.lamp];p.setBrush(QColor(dot));p.setPen(QColor('#101b28'));p.drawEllipse(QRectF(r.x()+4,r.y()+34,7,7))
        if standard:
            self._text(p,(status+' · ' if status else '')+self.recommendation_name,QRectF(56,7,116,20),9,bold=True);self._text(p,self.run_state,QRectF(56,30,116,18),8,color=dot)
            self._text(p,self.cast,QRectF(6,58,248,16),8);self._text(p,self.source,QRectF(6,74,248,15),8,color='#b7c9dc');self._text(p,self.issue,QRectF(6,90,248,16),8,color='#efc277')
        p.setPen(QColor('#78b9df'));p.setBrush(QColor('#142939'));p.drawRoundedRect(self.mode_rect(),2,2);p.drawLine(w-8,5,w-4,5);p.drawLine(w-8,7,w-4,7);p.end()
        if self.performance:self.performance.record('TEK HUD绘制毫秒',(time.perf_counter()-started)*1000)
    def mousePressEvent(self,event):
        if self.passthrough or event.button() not in (Qt.MouseButton.LeftButton,Qt.MouseButton.RightButton):return
        self._press=(self._hit(self._point(event)),event.button(),event.globalPosition().toPoint(),self.pos())
        self._moved=False;self.pressed=self._press[0]=='primary';self.drag=self._press;self.update();event.accept()
    def mouseMoveEvent(self,event):
        point=self._point(event);self.hover=self.primary_rect().contains(point)
        if self._press and event.buttons()&self._press[1]:
            region,button,origin,start=self._press;delta=event.globalPosition().toPoint()-origin
            if delta.manhattanLength()>=QApplication.startDragDistance():self._moved=True;self.pressed=False
            if self._moved and button==Qt.MouseButton.LeftButton and not self.locked and region!='mode':self.move(start+delta)
        self.update()
    def mouseReleaseEvent(self,event):
        press=self._press;self._press=None;self.drag=None;self.pressed=False;self.update()
        if press and self.pos()!=press[3]:self.position_changed.emit()
        if not press or self.passthrough or self._moved or event.button()!=press[1]:return
        region=press[0]
        if self._hit(self._point(event))!=region:return
        if region=='mode' and event.button()==Qt.MouseButton.LeftButton:
            self.set_mode({'standard':'mini','mini':'minimal','minimal':'standard'}[self.display_mode])
        elif region=='primary':
            ctrl=bool(event.modifiers()&Qt.KeyboardModifier.ControlModifier)
            if ctrl:
                command='front' if event.button()==Qt.MouseButton.RightButton else 'toggle'
            else:
                command='hard_stop' if event.button()==Qt.MouseButton.RightButton else 'left_advance'
            self.control_requested.emit(command)
    def leaveEvent(self,event):self.hover=False;self.pressed=False;self.update();super().leaveEvent(event)
    def closeEvent(self,event):self.visual_timer.stop();self.marquee_timer.stop();self._marquee_running=False;super().closeEvent(event)
