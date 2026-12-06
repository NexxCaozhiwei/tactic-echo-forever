"""Qt 原生绘制的观察 HUD；不产生输入。"""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QFont
from PySide6.QtWidgets import QWidget
import time

class ObservationHud(QWidget):
    def __init__(self):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground); self.resize(260,88)
        self.status='等待观察'; self.class_name='未知'; self.drag=None; self.locked=False; self.mini=False; self.scale=1.0; self.action_name=None; self.action_icon=None; self.cooldown=None; self.performance=None
    def update_state(self,status,class_name): self.status=status; self.class_name=class_name or '未知'; self.update()
    def set_action(self,name,icon,cooldown): self.action_name=name; self.action_icon=icon; self.cooldown=cooldown; self.update()
    def _resize(self):
        width,height=(156,60) if self.mini else (260,88)
        self.resize(round(width*self.scale),round(height*self.scale)); self.update()
    def set_mini(self,enabled): self.mini=enabled; self._resize()
    def set_scale(self,value):
        if type(value) not in (int,float) or not 0.5<=value<=2: raise ValueError('HUD 缩放须为 0.5～2')
        self.scale=float(value); self._resize()
    def set_locked(self,enabled):
        self.locked=enabled; was=self.isVisible(); pos=self.pos(); self.setWindowFlag(Qt.WindowType.WindowTransparentForInput,enabled)
        if was: self.show(); self.move(pos)
    def paintEvent(self,event):
        started=time.perf_counter()
        p=QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.scale(self.scale,self.scale)
        width,height=(156,60) if self.mini else (260,88)
        p.setPen(QPen(QColor('#536777'),1)); p.setBrush(QColor(18,28,39,225)); p.drawRoundedRect(QRectF(1,1,width-2,height-2),8,8)
        x=12
        if self.action_icon is not None and not self.action_icon.isNull():
            p.drawPixmap(9,11,36,36,self.action_icon); x=52
        p.setPen(QColor('#d8e7f6')); p.setFont(QFont('Microsoft YaHei UI',9,QFont.Weight.Bold))
        p.drawText(x,23,(self.action_name or 'TEK Next · 观察')[:14]); p.setFont(QFont('Microsoft YaHei UI',8))
        p.drawText(x,43,self.status[:16]);
        if not self.mini:
            cooldown='冷却就绪' if self.cooldown is True else '冷却中' if self.cooldown is False else '冷却未知'
            p.drawText(12,64,'观察动作 · '+cooldown+' · 不派发')
        p.end()
        if self.performance: self.performance.record('TEK HUD绘制毫秒',(time.perf_counter()-started)*1000)
    def mousePressEvent(self,event):
        if not self.locked and event.button()==Qt.MouseButton.LeftButton: self.drag=event.globalPosition().toPoint()-self.frameGeometry().topLeft(); event.accept()
    def mouseMoveEvent(self,event):
        if self.drag is not None and event.buttons()&Qt.MouseButton.LeftButton: self.move(event.globalPosition().toPoint()-self.drag); event.accept()
    def mouseReleaseEvent(self,event): self.drag=None
