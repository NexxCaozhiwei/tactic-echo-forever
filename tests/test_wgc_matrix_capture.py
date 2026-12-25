import sys
import time
from pathlib import Path

import pytest
np = pytest.importorskip("numpy", reason="WGC像素测试依赖独立构建环境中的NumPy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tactic_echo_console"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from wgc_matrix_capture import WgcCaptureError, WgcFrameTimeout, WgcMatrixCapture
from layout import FORMAT10_X, FORMAT10_Y, FORMAT10_CELL


class FakeControl:
    def __init__(self): self.stopped = False; self.waited = False
    def stop(self): self.stopped = True
    def wait(self): self.waited = True


class FakeCapture:
    def __init__(self, frame, **kwargs): self.frame = frame; self.handlers = {}; self.control = FakeControl()
    def event(self, callback):
        if callback.__name__ not in ("on_frame_arrived", "on_closed"):
            raise ValueError("Invalid Event Handler Use on_frame_arrived Or on_closed")
        self.handlers[callback.__name__] = callback
    def start_free_threaded(self):
        self.handlers["on_frame_arrived"](self.frame, self.control)
        return self.control


class FakeFrame:
    def __init__(self, width, height):
        self.width = width; self.height = height; self.timespan = 1
        self.frame_buffer = np.zeros((height, width, 4), dtype=np.uint8)
        self.frame_buffer[:, :, :] = (10, 20, 30, 255)  # BGRA


def test_wgc_crops_exact_window_client_coordinates_and_converts_bgra_to_rgb():
    frame = FakeFrame(20, 10)
    native = FakeCapture(frame)
    capture = WgcMatrixCapture(capture_factory=lambda **kwargs: native)
    capture.set_target(123)
    sample = capture.capture((13, 24, 16, 26), (12, 23, 28, 29), (10, 20, 30, 30))
    assert sample.image.size == (3, 2)
    assert sample.image.getpixel((0, 0)) == (30, 20, 10)
    assert sample.serial == 1 and sample.frame_size == (20, 10)
    capture.close()
    assert native.control.stopped and native.control.waited


def test_wgc_does_not_return_a_repeated_frame_after_capture_stalls():
    native = FakeCapture(FakeFrame(20, 10))
    capture = WgcMatrixCapture(capture_factory=lambda **kwargs: native)
    capture.set_target(123)
    args = ((12, 23, 15, 26), (12, 23, 28, 29), (10, 20, 30, 30))
    capture.capture(*args)
    with pytest.raises(WgcFrameTimeout):
        capture.capture(*args, timeout_seconds=0.01)
    capture.close()


def test_wgc_accepts_dwm_extended_frame_bounds_and_crops_client_origin():
    native = FakeCapture(FakeFrame(20, 10))
    capture = WgcMatrixCapture(capture_factory=lambda **kwargs: native)
    capture.set_target(123)
    # 扩展帧 (10,20)-(30,30) 为 20×10；客户区 (12,23)-(28,29) 相对偏移 (2,3)。
    sample = capture.capture((13, 24, 16, 26), (12, 23, 28, 29), (8, 18, 32, 32),
                             extended_bounds=(10, 20, 30, 30))
    assert sample.image.size == (3, 2)
    assert sample.image.getpixel((0, 0)) == (30, 20, 10)
    assert sample.frame_size == (20, 10)
    capture.close()


def test_wgc_rejects_frame_geometry_that_does_not_match_window_or_client():
    native = FakeCapture(FakeFrame(22, 12))
    capture = WgcMatrixCapture(capture_factory=lambda **kwargs: native)
    capture.set_target(123)
    with pytest.raises(WgcCaptureError, match="均不匹配"):
        capture.capture((12, 23, 15, 26), (12, 23, 28, 29), (10, 20, 30, 30))
    capture.close()


def test_format10_observer_passes_wgc_window_frames_to_the_existing_decoder(monkeypatch):
    import bridge

    class StopAfterOneFrame:
        def __init__(self): self.stopped = False
        def is_set(self): return self.stopped
        def wait(self, _): self.stopped = True

    class FakeCapture:
        def __init__(self): self.target_hwnd = None; self.called = None; self.closed = False
        def set_target(self, hwnd): self.target_hwnd = hwnd
        def capture(self, *args, **kwargs):
            self.called = (args, kwargs)
            return type("Sample", (), {"image": object(), "captured_at": time.monotonic()})()
        def close(self): self.closed = True

    class FakeReader:
        def read(self, image, size, now, rect):
            assert image is not None and size == FORMAT10_CELL and rect == (0, 0, 600, 200)
            assert type(now) in (int, float)
            return "OBSERVING", "WGC帧", {"采集帧身份": {"session": 1, "tick": 2}}
        def reset(self): pass

    capture = FakeCapture()
    window = {"hwnd": 77, "client_bounds": (0, 0, 600, 200),
              "window_bounds": (0, 0, 600, 200), "minimized": False,
              "pid": 88, "process_path": r"C:\\Forever\\Wow.exe",
              "window_title": "魔兽世界", "window_class": "waApplication Window"}
    monkeypatch.setattr(bridge, "WgcMatrixCapture", lambda: capture)
    monkeypatch.setattr(bridge, "game_window", lambda **kwargs: window if kwargs.get("details") else None)
    monkeypatch.setattr(bridge, "Format10Observer", FakeReader)
    class MemoryLog:
        def __init__(self): self.events=[]
        def write(self,event,**values): self.events.append((event,values))
    observer = bridge.Observer(protocol=10, capture_backend="wgc")
    observer.log=MemoryLog()
    observer.stop_event = StopAfterOneFrame()
    observer.run_format10()
    assert capture.target_hwnd == 77
    assert capture.called[0][0] == (FORMAT10_X, FORMAT10_Y, FORMAT10_X + 160*FORMAT10_CELL, FORMAT10_Y + 16*FORMAT10_CELL)
    assert capture.closed
    target=next(values for event,values in observer.log.events if event=='capture_target')
    assert target['target']['hwnd']==77 and target['target']['pid']==88
    assert target['target']['window_class']=='waApplication Window'


def test_format10_log_signature_ignores_per_frame_identity_and_timestamp():
    import bridge

    first = {"职业": 8, "生命": 70, "观察帧时间": 10.0,
             "采集帧身份": {"session": 7, "tick": 100},
             "光环观察": [{"spellID": 10157, "value": True, "observed_at": 10.0}]}
    next_frame = {"职业": 8, "生命": 70, "观察帧时间": 10.1,
                  "采集帧身份": {"session": 7, "tick": 101},
                  "光环观察": [{"spellID": 10157, "value": True, "observed_at": 10.1}]}
    assert bridge.format10_log_signature(first) == bridge.format10_log_signature(next_frame)
    changed_state = {**next_frame, "光环观察": [{"spellID": 10157, "value": False, "observed_at": 10.2}]}
    assert bridge.format10_log_signature(next_frame) != bridge.format10_log_signature(changed_state)


def test_wgc_vendor_keeps_windows_capture_package_layout(tmp_path):
    """精简供应目录必须保持 windows_capture/ 包结构，不能把 pyd 放平到根目录。

    放平后 PyInstaller 会把它收集为顶层 windows_capture 扩展模块，遮蔽包
    __init__.py 中的 WindowsCapture 类，导致 onefile 运行时 WgcCaptureError。
    """
    import importlib.util
    import prepare_wgc_vendor

    spec = importlib.util.find_spec('windows_capture')
    assert spec is not None and spec.origin
    target = tmp_path / 'wgc-vendor'
    prepare_wgc_vendor.prepare(Path(spec.origin).parent, target)
    assert (target / 'windows_capture' / '__init__.py').is_file()
    assert (target / 'windows_capture' / 'windows_capture.pyd').is_file()
    assert not (target / '__init__.py').exists()
    assert not (target / 'windows_capture.pyd').exists()
    init_text = (target / 'windows_capture' / '__init__.py').read_text(encoding='utf-8')
    assert '\nimport cv2\n' not in init_text.replace('\r\n', '\n')
    assert 'from .windows_capture import' in init_text
