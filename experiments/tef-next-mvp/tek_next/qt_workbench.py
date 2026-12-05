"""独立 Qt 迁移候选；真实 AP 仅供观察。"""
import argparse
import os
import sys
import tempfile
from pathlib import Path
if not getattr(sys,'frozen',False):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from qt_prototype.workbench import Workbench

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--smoke-test',action='store_true'); args=parser.parse_args()
    if args.smoke_test: os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    app=QApplication(sys.argv[:1])
    with tempfile.TemporaryDirectory() if args.smoke_test else _Root() as root:
        window=Workbench(root,observe=not args.smoke_test); window.show()
        if args.smoke_test: QTimer.singleShot(400,window.close)
        return app.exec()

class _Root:
    def __enter__(self):
        return Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'TEKNextQtWorkspace'
    def __exit__(self,*args): return False

if __name__=='__main__': raise SystemExit(main())
