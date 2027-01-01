"""后台执行远端同步或插件部署，避免阻塞 Qt 事件循环。"""
from PySide6.QtCore import QThread, Signal


class RemoteTask(QThread):
    succeeded = Signal(object)
    failed = Signal(str)
    progressed = Signal(int, int, str, str)

    def __init__(self, action, *args, progress=False, **kwargs):
        super().__init__()
        self._action = action
        self._args = args
        self._kwargs = kwargs
        self._progress = progress

    def run(self):
        try:
            kwargs = dict(self._kwargs)
            if self._progress:
                kwargs['progress'] = self.progressed.emit
            self.succeeded.emit(self._action(*self._args, **kwargs))
        except Exception as exc:
            self.failed.emit(f'{type(exc).__name__}：{exc}')
