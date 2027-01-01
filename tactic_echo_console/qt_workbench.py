"""独立 Qt 迁移候选；真实 AP 仅供观察。"""
import argparse
import faulthandler
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from app_resources import repository_root
from auto_update import startup_sync, write_restart_request
if not getattr(sys,'frozen',False):
    sys.path.insert(0,str(repository_root()/'tek_lab'))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget, QMessageBox
from qt_instance_guard import QtInstanceGuard

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--smoke-test',action='store_true'); args=parser.parse_args()
    if args.smoke_test: os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    _enable_crash_trace()
    app=QApplication.instance() or QApplication(sys.argv[:1])
    from qt_prototype.application_icon import application_icon
    icon=application_icon();app.setWindowIcon(icon)
    if args.smoke_test:
        # 同时导入真实工作台依赖，避免只启动空 Qt 窗口而漏掉打包缺失模块。
        from qt_prototype.workbench import Workbench
        if icon.isNull():raise RuntimeError('打包缺少正式TEK芙丽莲图标')
        from qt_prototype.tray import WorkbenchTray
        window=QWidget(); window.show(); QTimer.singleShot(400,app.quit)
        return app.exec()
    from qt_prototype.workbench import Workbench
    guard=QtInstanceGuard()
    if not guard.acquire():
        # 已有实例在运行：不创建第二个工作台，也不干扰其观察与派发状态。
        message='Tactic Echo Console 工作台已在运行；已取消本次启动。'
        print(message,file=sys.stderr)
        if os.environ.get('QT_QPA_PLATFORM')!='offscreen':
            box=QMessageBox(QMessageBox.Icon.Information,'已在运行',message)
            QTimer.singleShot(3000,box.close);box.exec()
        return 2
    try:
        with _Root() as root:
            notice=''
            if os.environ.get('TEF_AUTO_UPDATE_DISABLED')!='1':
                from qt_prototype.app_settings import AppSettingsStore
                enabled=AppSettingsStore(root/'app-settings.json').load().get('auto_update_enabled',True)
                result=startup_sync(repository_root(),root,enabled=enabled)
                notice=result.get('message','')
                if result.get('restart'):
                    write_restart_request(root,{'from_commit':result.get('from_commit',''),
                                               'to_commit':result.get('to_commit','')})
                    print('自动更新完成，请求启动器重新启动 TEC。',file=sys.stderr)
                    return 0
            window=Workbench(root,observe=True); window.show()
            if notice:
                QTimer.singleShot(0,lambda:window.statusBar().showMessage('自动更新：'+notice,12000))
            return app.exec()
    finally:
        guard.close()

_CRASH_TRACE_HANDLE=None

def _enable_crash_trace():
    # 原生崩溃（0xc0000005）无法被 Python 异常捕获；faulthandler 将崩溃时的
    # Python 线程栈写入工作区日志，便于区分控件生命周期问题与输入法兼容问题。
    # 句柄必须保持打开到进程结束，故保存为模块级引用；日志失败不影响启动。
    global _CRASH_TRACE_HANDLE
    try:
        root=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'TEKNextQtWorkspace'
        logs=root/'logs'; logs.mkdir(parents=True,exist_ok=True)
        _CRASH_TRACE_HANDLE=(logs/'qt-crash-trace.txt').open('a',encoding='utf-8',buffering=1)
        faulthandler.enable(file=_CRASH_TRACE_HANDLE)
    except (OSError,ValueError,TypeError):
        _CRASH_TRACE_HANDLE=None

class _Root:
    def __enter__(self):
        return Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'TEKNextQtWorkspace'
    def __exit__(self,*args): return False

if __name__=='__main__': raise SystemExit(main())
