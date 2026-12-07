"""独立只读Windows Graphics Capture窗口服务，不连接AP解析或输入模块。"""
import threading
import time
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage


class WgcCaptureService(QObject):
    frame_received = Signal(object, float, int, int, int, float)
    capture_closed = Signal()
    capture_error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._capture = None
        self._control = None
        self._lock = threading.Lock()
        self._closed = False

    @property
    def running(self):
        with self._lock:
            return self._control is not None and not self._closed

    def start(self, hwnd):
        if type(hwnd) is not int or hwnd <= 0:
            raise ValueError("窗口身份无效")
        self.stop()
        try:
            from windows_capture import WindowsCapture
        except ImportError as exc:
            raise RuntimeError("未安装Windows Graphics Capture预览依赖") from exc
        capture = WindowsCapture(cursor_capture=False, draw_border=False,
                                minimum_update_interval=100, window_hwnd=hwnd)

        def on_frame_arrived(frame, capture_control):
            try:
                width, height = int(frame.width), int(frame.height)
                if not (1 <= width <= 8192 and 1 <= height <= 8192):
                    raise ValueError("捕获帧尺寸无效")
                # 原生映射帧仅在回调期间有效，因此立即复制后再跨线程发给Qt。
                pixels = frame.frame_buffer[:, :, :3].copy()
                image = QImage(pixels.data, width, height, int(pixels.strides[0]),
                               QImage.Format.Format_BGR888).copy()
                sample = pixels[::32, ::32, :].mean() if pixels.size else 0.0
                self.frame_received.emit(image, time.monotonic(), width, height, int(frame.timespan), float(sample))
            except Exception as exc:
                self.capture_error.emit(type(exc).__name__ + ": " + str(exc))

        def on_closed():
            with self._lock:
                self._closed = True
                self._control = None
            self.capture_closed.emit()

        capture.event(on_frame_arrived)
        capture.event(on_closed)
        with self._lock:
            self._capture = capture
            self._closed = False
            self._control = None
        control = capture.start_free_threaded()
        with self._lock:
            already_closed = self._closed
            if not already_closed:
                self._control = control
        if already_closed:
            control.stop()
            control.wait()

    def stop(self):
        with self._lock:
            control = self._control
            self._control = None
            capture = self._capture
            self._capture = None
            self._closed = True
        if control is not None:
            control.stop()
            control.wait()
        del capture
