"""Windows Graphics Capture矩阵采集；只提供最新游戏窗口图像，不解析AP。"""
from dataclasses import dataclass
import threading
import time

from PIL import Image


class WgcCaptureError(RuntimeError):
    pass


class WgcFrameTimeout(WgcCaptureError):
    def __init__(self, age):
        self.age = age
        detail = "尚未收到首帧" if age is None else f"最近一帧已过期 {age:.3f} 秒"
        super().__init__("WGC未产生新帧；" + detail)


@dataclass(frozen=True)
class WgcSample:
    image: Image.Image
    captured_at: float
    serial: int
    frame_size: tuple


class WgcMatrixCapture:
    """指定 HWND 的异步捕获器；无新帧时不返回旧图像。"""

    def __init__(self, *, capture_factory=None, clock=time.monotonic):
        self._capture_factory = capture_factory
        self._clock = clock
        self._condition = threading.Condition()
        self._generation = 0
        self._capture = None
        self._control = None
        self._target_hwnd = None
        self._closed = True
        self._error = None
        self._retry_after = 0.0
        self._pixels = None
        self._captured_at = None
        self._serial = 0
        self._delivered = 0
        self._frame_size = None

    @property
    def target_hwnd(self):
        with self._condition:
            return self._target_hwnd

    def set_target(self, hwnd):
        if hwnd is not None and (type(hwnd) is not int or hwnd <= 0):
            raise ValueError("WGC窗口句柄无效")
        with self._condition:
            if hwnd == self._target_hwnd and not self._closed and self._control is not None:
                return
            if hwnd == self._target_hwnd and self._closed and self._clock() < self._retry_after:
                raise WgcCaptureError(self._error or "WGC窗口会话尚未恢复")
        self._stop_target()
        if hwnd is None:
            return

        try:
            factory = self._capture_factory
            if factory is None:
                from windows_capture import WindowsCapture
                factory = WindowsCapture
            capture = factory(cursor_capture=False, draw_border=False,
                              minimum_update_interval=50, window_hwnd=hwnd)
            with self._condition:
                generation = self._generation
                self._target_hwnd = hwnd
                self._closed = False
                self._error = None
                self._pixels = None
                self._captured_at = None
                self._serial = 0
                self._delivered = 0
                self._frame_size = None
                self._capture = capture
            def on_frame_arrived(frame, control):
                self._on_frame(generation, frame)

            def on_closed():
                self._on_closed(generation)

            capture.event(on_frame_arrived)
            capture.event(on_closed)
            control = capture.start_free_threaded()
            with self._condition:
                if generation != self._generation or self._closed:
                    stop = True
                else:
                    self._control = control
                    stop = False
            if stop:
                control.stop()
                control.wait()
        except Exception as exc:
            with self._condition:
                self._closed = True
                self._error = type(exc).__name__ + ": " + str(exc)
                self._retry_after = self._clock() + 2.0
                self._condition.notify_all()
            raise WgcCaptureError(self._error) from exc

    def _on_frame(self, generation, frame):
        try:
            width, height = int(frame.width), int(frame.height)
            raw = frame.frame_buffer
            shape = getattr(raw, "shape", ())
            if (not 1 <= width <= 16384 or not 1 <= height <= 16384 or len(shape) != 3
                    or shape[0] != height or shape[1] != width or shape[2] < 3):
                raise ValueError("WGC帧尺寸或像素格式无效")
            # WindowsCapture映射BGRA；在回调结束前翻转为独立RGB副本。
            pixels = raw[:, :, :3][:, :, ::-1].copy()
            stamp = self._clock()
        except Exception as exc:
            with self._condition:
                if generation == self._generation:
                    self._error = type(exc).__name__ + ": " + str(exc)
                    self._closed = True
                    self._retry_after = self._clock() + 2.0
                    self._condition.notify_all()
            return
        with self._condition:
            if generation != self._generation or self._closed:
                return
            self._pixels = pixels
            self._captured_at = stamp
            self._serial += 1
            self._frame_size = (width, height)
            self._condition.notify_all()

    def _on_closed(self, generation):
        with self._condition:
            if generation != self._generation:
                return
            self._closed = True
            self._control = None
            self._error = self._error or "WGC捕获窗口已关闭"
            self._retry_after = self._clock() + 2.0
            self._condition.notify_all()

    def capture(self, matrix_bounds, client_bounds, window_bounds, *, extended_bounds=None, timeout_seconds=0.30):
        if type(timeout_seconds) not in (int, float) or timeout_seconds <= 0:
            raise ValueError("WGC等待时限无效")
        deadline = self._clock() + timeout_seconds
        with self._condition:
            while self._serial <= self._delivered and not self._closed and self._error is None:
                remaining = deadline - self._clock()
                if remaining <= 0:
                    age = None if self._captured_at is None else max(0.0, self._clock() - self._captured_at)
                    raise WgcFrameTimeout(age)
                self._condition.wait(remaining)
            if self._error is not None:
                raise WgcCaptureError(self._error)
            if self._closed or self._pixels is None:
                raise WgcCaptureError("WGC捕获窗口未运行")
            pixels = self._pixels
            captured_at = self._captured_at
            serial = self._serial
            frame_size = self._frame_size
            self._delivered = serial

        client_left, client_top, client_right, client_bottom = client_bounds
        window_left, window_top, window_right, window_bottom = window_bounds
        matrix_left, matrix_top, matrix_right, matrix_bottom = matrix_bounds
        client_size = (client_right - client_left, client_bottom - client_top)
        window_size = (window_right - window_left, window_bottom - window_top)
        extended_size = None if extended_bounds is None else (
            extended_bounds[2] - extended_bounds[0], extended_bounds[3] - extended_bounds[1])
        if frame_size == client_size:
            client_origin = (0, 0)
        elif frame_size == window_size:
            client_origin = (client_left - window_left, client_top - window_top)
        elif extended_size is not None and frame_size == extended_size:
            # WGC 捕获的是 DWM 扩展帧边界（含标题栏与边框），而非 Win32 GetWindowRect。
            client_origin = (client_left - extended_bounds[0], client_top - extended_bounds[1])
        else:
            raise WgcCaptureError(
                f"WGC帧 {frame_size[0]}×{frame_size[1]} 与客户区 {client_size[0]}×{client_size[1]} "
                f"、窗口 {window_size[0]}×{window_size[1]} "
                + (f"及扩展帧 {extended_size[0]}×{extended_size[1]} " if extended_size else "")
                + "均不匹配"
            )
        x0 = client_origin[0] + matrix_left - client_left
        y0 = client_origin[1] + matrix_top - client_top
        x1 = x0 + matrix_right - matrix_left
        y1 = y0 + matrix_bottom - matrix_top
        if (x0 < 0 or y0 < 0 or x1 > frame_size[0] or y1 > frame_size[1]
                or x1 <= x0 or y1 <= y0):
            raise WgcCaptureError("AP矩阵位置超出WGC帧范围")
        crop = pixels[y0:y1, x0:x1, :]
        if crop.shape[1] != matrix_right - matrix_left or crop.shape[0] != matrix_bottom - matrix_top:
            raise WgcCaptureError("WGC矩阵裁切尺寸异常")
        return WgcSample(Image.fromarray(crop, mode="RGB"), captured_at, serial, frame_size)

    def _stop_target(self):
        with self._condition:
            self._generation += 1
            control = self._control
            self._control = None
            self._capture = None
            self._target_hwnd = None
            self._closed = True
            self._error = None
            self._pixels = None
            self._captured_at = None
            self._serial = 0
            self._delivered = 0
            self._frame_size = None
            self._condition.notify_all()
        if control is not None:
            control.stop()
            control.wait()

    def close(self):
        self._stop_target()
