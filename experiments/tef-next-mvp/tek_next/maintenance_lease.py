"""限制独立实验同时只有一个增益输入实例。"""
import ctypes
import psutil
from ctypes import wintypes

class MaintenanceLease:
    def __init__(self,kernel=None,last_error=None):
        self.kernel=kernel or ctypes.WinDLL('kernel32',use_last_error=True)
        self.last_error=last_error or ctypes.get_last_error
        self.handle=None
        self.kernel.CreateMutexW.argtypes=(wintypes.LPVOID,wintypes.BOOL,wintypes.LPCWSTR)
        self.kernel.CreateMutexW.restype=wintypes.HANDLE
        self.kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
        self.kernel.CloseHandle.restype=wintypes.BOOL
    def acquire(self):
        if self.handle: return True
        if hasattr(ctypes,'set_last_error'): ctypes.set_last_error(0)
        handle=self.kernel.CreateMutexW(None,False,'Local\\TEKNextMaintenanceV1')
        if not handle: return False
        if self.last_error()==183:
            self.kernel.CloseHandle(handle); return False
        self.handle=handle; return True
    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle); self.handle=None


def formal_tek_clear():
    """只读检查固定正式程序名；无法检查时阻断实验输入。"""
    try:
        for process in psutil.process_iter(['name']):
            name=process.info.get('name')
            if isinstance(name,str) and name.lower()=='tek-tef.exe': return False
        return True
    except (psutil.Error,OSError,RuntimeError,AttributeError,TypeError): return False
