"""独立 Qt 迁移候选；真实 AP 仅供观察。"""
import argparse
import os
import sys
from pathlib import Path
if not getattr(sys,'frozen',False):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--smoke-test',action='store_true'); args=parser.parse_args()
    if args.smoke_test: os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    app=QApplication(sys.argv[:1])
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
    with _Root() as root:
        window=Workbench(root,observe=True); window.show()
        return app.exec()

class _Root:
    def __enter__(self):
        return Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'TEKNextQtWorkspace'
    def __exit__(self,*args): return False

if __name__=='__main__': raise SystemExit(main())
