"""限制 Tactic Echo Console 工作台同时只存在一个进程。

沿用 maintenance_lease 的 Windows 命名互斥体模式：
- 命名互斥体由内核按会话维护，进程退出后自动释放，不依赖磁盘文件。
- 第二个实例 acquire 失败，不创建第二个工作台窗口。
- kernel 可注入，便于在非 Windows 测试主机离线验证。
"""
import ctypes
from ctypes import wintypes

MUTEX_NAME = 'Local\\TEKNextQtWorkbenchV1'
ERROR_ALREADY_EXISTS = 183


class QtInstanceGuard:
    def __init__(self, kernel=None, last_error=None, name=MUTEX_NAME):
        self.kernel = kernel or ctypes.WinDLL('kernel32', use_last_error=True)
        self.last_error = last_error or ctypes.get_last_error
        self.name = name
        self.handle = None
        self.kernel.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
        self.kernel.CreateMutexW.restype = wintypes.HANDLE
        self.kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        self.kernel.CloseHandle.restype = wintypes.BOOL

    def acquire(self):
        if self.handle:
            return True
        if hasattr(ctypes, 'set_last_error'):
            ctypes.set_last_error(0)
        handle = self.kernel.CreateMutexW(None, False, self.name)
        if not handle:
            return False
        if self.last_error() == ERROR_ALREADY_EXISTS:
            self.kernel.CloseHandle(handle)
            return False
        self.handle = handle
        return True

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self):
        if not self.acquire():
            raise RuntimeError('already-running')
        return self

    def __exit__(self, *args):
        self.close()
        return False
