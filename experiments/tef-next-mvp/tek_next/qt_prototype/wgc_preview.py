"""独立WGC游戏窗口只读预览；不读取AP、不连接策略或输入。"""
import ctypes
from ctypes import wintypes
import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QPixmap
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QPushButton, QVBoxLayout, QWidget)
import win32api
import win32con
import win32gui
import win32process

from wgc_capture_service import WgcCaptureService

WOW_EXECUTABLES = frozenset(("wow.exe", "wowb.exe", "wowclassic.exe", "wowclassicb.exe", "world of warcraft.exe"))


def _process_image(pid):
    process = win32api.OpenProcess(win32con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    try:
        query = ctypes.windll.kernel32.QueryFullProcessImageNameW
        query.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
        query.restype = wintypes.BOOL
        buffer = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(buffer))
        if not query(int(process), 0, buffer, ctypes.byref(length)):
            return None
        return buffer.value
    finally:
        process.Close()


def game_windows():
    found = []
    def visit(hwnd, _):
        if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
            return
        title = win32gui.GetWindowText(hwnd).strip()
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            image = _process_image(pid)
            process = Path(image).name.lower() if image else ""
            if process not in WOW_EXECUTABLES:
                return
            rect = tuple(int(value) for value in win32gui.GetWindowRect(hwnd))
            found.append({"hwnd": int(hwnd), "title": title or "（无标题）", "process": process,
                          "minimized": bool(win32gui.IsIconic(hwnd)), "rect": rect})
        except Exception:
            return
    win32gui.EnumWindows(visit, None)
    return sorted(found, key=lambda item: (item["process"], item["title"], item["hwnd"]))


class WgcPreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TEK Next · WGC只读窗口预览")
        self.resize(980, 680)
        self.service = WgcCaptureService(self)
        self.last_frame_at = None
        self.last_brightness = None
        self.frame_count = 0
        self.fps = 0.0
        self.fps_started = time.monotonic()
        self._build()
        self.service.frame_received.connect(self.on_frame)
        self.service.capture_closed.connect(self.on_closed)
        self.service.capture_error.connect(self.on_error)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_status)
        self.timer.start(250)
        self.refresh_windows()

    def _build(self):
        central = QWidget(self)
        layout = QVBoxLayout(central)
        controls = QHBoxLayout()
        self.window_box = QComboBox()
        self.refresh_button = QPushButton("刷新游戏窗口")
        self.start_button = QPushButton("开始只读预览")
        self.stop_button = QPushButton("停止预览")
        self.stop_button.setEnabled(False)
        self.refresh_button.clicked.connect(self.refresh_windows)
        self.start_button.clicked.connect(self.start_capture)
        self.stop_button.clicked.connect(self.stop_capture)
        controls.addWidget(QLabel("捕获目标"))
        controls.addWidget(self.window_box, 1)
        controls.addWidget(self.refresh_button)
        controls.addWidget(self.start_button)
        controls.addWidget(self.stop_button)
        layout.addLayout(controls)
        self.preview = QLabel("选择游戏窗口后开始预览。此窗口不抢夺目标窗口焦点。")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(640, 420)
        self.preview.setStyleSheet("background:#20252c;color:#e4e8ed;border:1px solid #6b7684;")
        layout.addWidget(self.preview, 1)
        self.status = QLabel("WGC只读预览已停止")
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.status)
        disclaimer = QLabel("仅显示Windows Graphics Capture返回的画面；不保存截图、不解析AP、不连接策略、派发或输入链。最小化、黑屏、冻结及受保护窗口需实机逐项确认。")
        disclaimer.setWordWrap(True)
        layout.addWidget(disclaimer)
        self.setCentralWidget(central)

    def refresh_windows(self):
        try:
            windows = game_windows()
        except Exception as exc:
            windows = []
            self.status.setText("读取游戏窗口列表失败：" + type(exc).__name__)
        current = self.window_box.currentData()
        self.window_box.clear()
        for row in windows:
            rect = row["rect"]
            minimized = " · 已最小化" if row["minimized"] else ""
            label = f'{row["title"]} · {row["process"]} · HWND {row["hwnd"]} · {rect[2]-rect[0]}×{rect[3]-rect[1]}{minimized}'
            self.window_box.addItem(label, row["hwnd"])
        if current is not None:
            index = self.window_box.findData(current)
            if index >= 0: self.window_box.setCurrentIndex(index)
        if windows:
            self.status.setText(f"发现 {len(windows)} 个游戏窗口；请选定目标后开始只读预览。")
        else:
            self.status.setText("未发现可见的魔兽窗口；运行游戏后点击“刷新游戏窗口”。")

    def start_capture(self):
        hwnd = self.window_box.currentData()
        if type(hwnd) is not int:
            QMessageBox.information(self, "没有捕获目标", "请先刷新并选择一个游戏窗口。")
            return
        try:
            self.last_frame_at = None
            self.last_brightness = None
            self.frame_count = 0
            self.fps = 0.0
            self.service.start(hwnd)
            self.start_button.setEnabled(False)
            self.stop_button.setEnabled(True)
            self.status.setText("正在启动 Windows Graphics Capture；目标窗口保持原有前后台状态。")
        except Exception as exc:
            self.start_button.setEnabled(True)
            self.stop_button.setEnabled(False)
            QMessageBox.warning(self, "WGC启动失败", type(exc).__name__ + "：" + str(exc))

    def stop_capture(self):
        try:
            self.service.stop()
        except Exception as exc:
            self.status.setText("停止捕获时出现异常：" + type(exc).__name__)
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.status.setText("WGC只读预览已停止；未向目标窗口发送输入。")

    def on_frame(self, image, stamp, width, height, timespan, brightness):
        self.last_frame_at = stamp
        self.last_brightness = brightness
        self.frame_count += 1
        elapsed = stamp - self.fps_started
        if elapsed >= 1.0:
            self.fps = self.frame_count / elapsed
            self.frame_count = 0
            self.fps_started = stamp
        pixmap = QPixmap.fromImage(image)
        self.preview.setPixmap(pixmap.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation))
        self.preview.setToolTip(f"WGC帧 {width}×{height} · 时间戳 {timespan}")

    def update_status(self):
        if not self.service.running:
            return
        if self.last_frame_at is None:
            self.status.setText("WGC会话已启动，等待首帧；捕获期间不会切换目标窗口焦点。")
            return
        age = max(0.0, time.monotonic() - self.last_frame_at)
        if age > 2.0:
            quality = "超过2秒未收到新帧；静止画面与捕获冻结在此原型中不可单独区分。"
        elif self.last_brightness is not None and self.last_brightness < 2.0:
            quality = "收到帧，但画面近全黑；需实机确认是否为客户端保护或黑屏。"
        else:
            quality = "最近收到新帧。"
        self.status.setText(f"后端：Windows Graphics Capture · 目标窗口保持原状态 · 最近帧 {age:.2f} 秒前 · 更新约 {self.fps:.1f} 帧/秒 · {quality}")

    def on_closed(self):
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        self.status.setText("捕获目标窗口已关闭或被系统终止；预览已停止。")

    def on_error(self, reason):
        self.status.setText("WGC帧转换异常：" + reason)

    def resizeEvent(self, event):
        pixmap = self.preview.pixmap()
        if pixmap is not None:
            self.preview.setPixmap(pixmap.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation))
        super().resizeEvent(event)

    def closeEvent(self, event: QCloseEvent):
        self.timer.stop()
        self.service.stop()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("TEK Next WGC只读预览")
    window = WgcPreviewWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
