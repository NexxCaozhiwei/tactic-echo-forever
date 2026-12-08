"""Qt 原生绘制的工作台 HUD；只显示观察与运行状态，不产生输入。"""
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPainter, QPen, QFont
from PySide6.QtWidgets import QApplication, QWidget
import time


class ObservationHud(QWidget):
    STANDARD_SIZE = (580, 96)
    COMPACT_SIZE = (340, 40)

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.mode = '未知'
        self.run_state = '已停止'
        self.cast = '未知'
        self.dispatch = '未派发'
        self.issue = '无'
        self.standard_lines = ('模式：未知 · 启停：已停止', '当前施法：未知 · 当前派发：未派发', '当前问题：无')
        self.compact_line = '当前派发：未派发'
        self.drag = None
        self.locked = False
        self.mini = False
        self.scale = 1.0
        self.performance = None
        self._resize()

    def set_snapshot(self, mode, run_state, cast, dispatch, issue):
        self.mode = str(mode or '未知')
        self.run_state = str(run_state or '已停止')
        self.cast = str(cast or '未知')
        self.dispatch = str(dispatch or '未派发')
        self.issue = str(issue or '无')
        lines = (
            f'模式：{self.mode} · 启停：{self.run_state}',
            f'当前施法：{self.cast} · 当前派发：{self.dispatch}',
            f'当前问题：{self.issue}',
        )
        compact = f'当前派发：{self.dispatch}'
        tooltip = '\n'.join(lines)
        if lines != self.standard_lines or compact != self.compact_line or tooltip != self.toolTip():
            self.standard_lines = lines
            self.compact_line = compact
            self.setToolTip(tooltip)
            self.update()

    def _resize(self):
        width, height = self.COMPACT_SIZE if self.mini else self.STANDARD_SIZE
        screen = self.screen()
        app = QApplication.instance()
        if screen is None and app is not None:
            screen = app.primaryScreen()
        available = screen.availableGeometry() if screen is not None else None
        actual_width = round(width * self.scale)
        actual_height = round(height * self.scale)
        if available is not None:
            actual_width = min(actual_width, available.width())
            actual_height = min(actual_height, available.height())
        self.resize(actual_width, actual_height)
        if available is not None:
            x = max(available.left(), min(self.x(), available.right() - actual_width + 1))
            y = max(available.top(), min(self.y(), available.bottom() - actual_height + 1))
            self.move(x, y)
        self.update()

    def set_mini(self, enabled):
        enabled = bool(enabled)
        if self.mini == enabled:
            return
        self.mini = enabled
        self._resize()

    def set_scale(self, value):
        if type(value) not in (int, float) or not 0.5 <= value <= 2:
            raise ValueError('HUD 缩放须为 0.5～2')
        self.scale = float(value)
        self._resize()

    def set_locked(self, enabled):
        self.locked = bool(enabled)
        was_visible = self.isVisible()
        position = self.pos()
        self.setWindowFlag(Qt.WindowType.WindowTransparentForInput, self.locked)
        if was_visible:
            self.show()
            self.move(position)

    def _draw_text(self, painter, text, y, width, *, color, point_size=9, bold=False):
        font = QFont('Microsoft YaHei UI', point_size)
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(QColor(color))
        metrics = painter.fontMetrics()
        visible = metrics.elidedText(str(text), Qt.TextElideMode.ElideRight, width)
        painter.drawText(QRectF(12, y - 14, width, 20), Qt.AlignmentFlag.AlignVCenter, visible)

    def paintEvent(self, event):
        started = time.perf_counter()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.scale, self.scale)
        base_width, base_height = self.COMPACT_SIZE if self.mini else self.STANDARD_SIZE
        width = min(base_width, int(self.width() / self.scale))
        height = min(base_height, int(self.height() / self.scale))
        painter.setPen(QPen(QColor('#536777'), 1))
        painter.setBrush(QColor(18, 28, 39, 232))
        painter.drawRoundedRect(QRectF(1, 1, width - 2, height - 2), 8, 8)
        text_width = width - 24
        if self.mini:
            self._draw_text(painter, self.compact_line, 20, text_width,
                            color='#f0f5fa', point_size=10, bold=True)
        else:
            self._draw_text(painter, self.standard_lines[0], 22, text_width,
                            color='#d8e7f6', point_size=9, bold=True)
            self._draw_text(painter, self.standard_lines[1], 48, text_width,
                            color='#f0f5fa', point_size=9)
            issue_color = '#f2c879' if self.issue not in ('', '无', '无阻断') else '#c4d3df'
            self._draw_text(painter, self.standard_lines[2], 74, text_width,
                            color=issue_color, point_size=8)
        painter.end()
        if self.performance:
            self.performance.record('TEK HUD绘制毫秒', (time.perf_counter() - started) * 1000)

    def mousePressEvent(self, event):
        if not self.locked and event.button() == Qt.MouseButton.LeftButton:
            self.drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.drag = None
