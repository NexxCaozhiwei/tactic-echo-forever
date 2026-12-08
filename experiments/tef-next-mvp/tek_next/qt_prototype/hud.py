"""原版三模式图标HUD的Qt显示适配；绘制不触发求值、磁盘读取或输入。"""
import time
from PySide6.QtCore import Qt,QRectF,Signal
from PySide6.QtGui import QColor,QPainter,QPen,QFont,QIcon,QPainterPath
from PySide6.QtWidgets import QApplication,QWidget

class ObservationHud(QWidget):
    mode_changed=Signal(str)
    STANDARD_SIZE=(260,108)
    COMPACT_SIZE=(156,60)
    SIZES={'standard':STANDARD_SIZE,'mini':COMPACT_SIZE,'minimal':(44,44)}
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.display_mode='standard'; self.mini=False; self.scale=1.; self.locked=False; self.drag=None
        self.performance=None; self.mode='未知'; self.run_state='已停止'; self.cast='未知'
        self.dispatch='未派发'; self.issue='无'; self.standard_lines=(); self.compact_line=''
        self.recommendation_icon=QIcon(); self.recommendation_name='无推荐'
        self.previews=[]; self.binding=''; self.source=''; self.preview_enabled=True; self.cast_fraction=None
        self._resize()
    def set_snapshot(self,mode,run_state,cast,dispatch,issue):
        values=tuple(str(x or '未知') for x in (mode,run_state,cast,dispatch,issue))
        old=(self.mode,self.run_state,self.cast,self.dispatch,self.issue)
        self.mode,self.run_state,self.cast,self.dispatch,self.issue=values
        self.standard_lines=(f'TEK派发：{self.run_state}',f'当前施法：{self.cast} · 当前派发：{self.dispatch}',f'问题：{self.issue}')
        self.compact_line=f'当前派发：{self.dispatch}'
        tooltip='\n'.join((*self.standard_lines,f'推荐：{self.recommendation_name}',f'方案：{self.source}','后续图标为只读候选预览，不代表必然执行。'))
        if tooltip!=self.toolTip(): self.setToolTip(tooltip)
        if values!=old: self.update()
    def set_recommendation(self,icon,name):
        if self.recommendation_icon.cacheKey()!=icon.cacheKey() or self.recommendation_name!=name:
            self.recommendation_icon=icon; self.recommendation_name=name; self.update()
    def set_details(self,*,previews=(),binding='',source='',cast_fraction=None,preview_enabled=True):
        previews=list(previews)[:2]
        signature=(tuple(icon.cacheKey() for icon in previews),binding,source,cast_fraction,preview_enabled)
        if signature!=getattr(self,'_details_signature',None):
            self._details_signature=signature; self.previews=previews; self.binding=binding; self.source=source
            self.cast_fraction=cast_fraction
            self.preview_enabled=preview_enabled; self.update()
    def set_mode(self,mode):
        if mode not in self.SIZES: raise ValueError('HUD模式无效')
        if mode==self.display_mode: return
        self.display_mode=mode; self.mini=mode!='standard'; self._resize(); self.mode_changed.emit(mode)
    def set_mini(self,enabled): self.set_mode('mini' if enabled else 'standard')
    def set_scale(self,value):
        if type(value) not in (int,float) or not .5<=value<=2: raise ValueError('HUD 缩放须为 0.5～2')
        self.scale=float(value); self._resize()
    def _resize(self):
        w,h=self.SIZES[self.display_mode]; screen=self.screen() or QApplication.primaryScreen()
        self.resize(round(w*self.scale),round(h*self.scale))
        if screen:
            rect=screen.availableGeometry()
            self.move(max(rect.left(),min(self.x(),rect.right()-self.width()+1)),max(rect.top(),min(self.y(),rect.bottom()-self.height()+1)))
        self.update()
    def set_locked(self,enabled):
        self.locked=bool(enabled); visible=self.isVisible(); pos=self.pos()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput,self.locked)
        if visible: self.show(); self.move(pos)
    def _text(self,p,text,rect,size=9,color='#e6f0fa',bold=False):
        font=QFont('Microsoft YaHei UI',size); font.setBold(bold); p.setFont(font); p.setPen(QColor(color))
        p.drawText(rect,Qt.AlignmentFlag.AlignVCenter,p.fontMetrics().elidedText(str(text),Qt.TextElideMode.ElideRight,int(rect.width())))
    def _card(self,p,icon,x,y,size,primary=False):
        path=QPainterPath(); path.addRoundedRect(QRectF(x+2,y+2,size-4,size-4),4,4)
        p.save(); p.setClipPath(path); icon.paint(p,x+2,y+2,size-4,size-4); p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(QColor('#4dccff' if primary else '#486677'),1))
        p.drawRoundedRect(QRectF(x+.5,y+.5,size-1,size-1),5,5)
    def paintEvent(self,event):
        started=time.perf_counter(); p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(self.scale,self.scale); w,h=self.SIZES[self.display_mode]; standard=self.display_mode=='standard'; minimal=self.display_mode=='minimal'
        if not minimal:
            p.setPen(QPen(QColor('#46708b'),1)); p.setBrush(QColor(8,15,24,238)); p.drawRoundedRect(QRectF(.5,.5,w-1,h-1),8,8)
        x,y=(0,0) if minimal else (6,8 if standard else 6)
        self._card(p,self.recommendation_icon,x,y,44,True)
        if not minimal:
            if self.preview_enabled:
                for i,icon in enumerate(self.previews): self._card(p,icon,(178+40*i) if standard else (62+46*i),12 if standard else 10,36)
            p.fillRect(QRectF(6,54,w-12,3),QColor('#233a4b'))
            if isinstance(self.cast_fraction,tuple) and len(self.cast_fraction)==2:
                low,high=self.cast_fraction
                p.fillRect(QRectF(6,54,(w-12)*low,3),QColor('#54bfe8'))
                p.fillRect(QRectF(6+(w-12)*low,54,(w-12)*(high-low),3),QColor('#346479'))
        if self.binding:
            # 文字阴影代替整块遮罩；三种模式均保留主键位。
            self._text(p,self.binding,QRectF(x+5,y+3,34,16),8,color='#000000',bold=True)
            self._text(p,self.binding,QRectF(x+4,y+2,34,16),8,bold=True)
        danger=any(s in self.run_state+self.issue for s in ('核查','异常锁定'))
        dot='#ed6570' if danger or any(s in self.run_state for s in ('停止','暂停')) else '#32d875' if '运行' in self.run_state else '#399ff3'
        p.setBrush(QColor(dot)); p.setPen(QColor('#101b28')); p.drawEllipse(QRectF(x+4,y+34,7,7))
        if standard:
            self._text(p,self.recommendation_name,QRectF(56,7,116,20),9,bold=True)
            self._text(p,self.run_state,QRectF(56,30,116,18),8,color=dot)
            self._text(p,self.cast,QRectF(6,58,248,16),8)
            self._text(p,self.source,QRectF(6,74,248,15),8,color='#b7c9dc')
            self._text(p,self.issue,QRectF(6,90,248,16),8,color='#efc277' if self.issue not in ('无','无阻断') else '#b7c9dc')
        p.setPen(QColor('#78b9df')); p.setBrush(QColor('#142939')); p.drawRoundedRect(QRectF(w-10,2,8,8),2,2)
        p.drawLine(w-8,5,w-4,5); p.drawLine(w-8,7,w-4,7); p.end()
        if self.performance: self.performance.record('TEK HUD绘制毫秒',(time.perf_counter()-started)*1000)
    def mousePressEvent(self,event):
        if self.locked or event.button()!=Qt.MouseButton.LeftButton: return
        w,_=self.SIZES[self.display_mode]; pos=event.position()/self.scale
        if QRectF(w-10,2,8,8).contains(pos):
            self.set_mode({'standard':'mini','mini':'minimal','minimal':'standard'}[self.display_mode]); event.accept(); return
        self.drag=event.globalPosition().toPoint()-self.frameGeometry().topLeft(); event.accept()
    def mouseMoveEvent(self,event):
        if self.drag is not None and event.buttons()&Qt.MouseButton.LeftButton: self.move(event.globalPosition().toPoint()-self.drag); event.accept()
    def mouseReleaseEvent(self,event): self.drag=None
