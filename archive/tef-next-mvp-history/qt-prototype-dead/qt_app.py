"""Tactic Echo Console 独立界面原型入口，不连接游戏或原工作区。"""
import argparse
import os
import sys
import tempfile
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from qt_prototype.main_window import MainWindow

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--smoke-test',action='store_true'); parser.add_argument('--screenshot')
    args=parser.parse_args()
    if args.smoke_test: os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    app=QApplication(sys.argv[:1]); app.setApplicationName('Tactic Echo Console 原型')
    root=Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'TEKNextQtPrototype'
    root.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() if (args.smoke_test or args.screenshot) else _NoTemporaryDirectory(root) as settings:
        window=MainWindow(Path(settings)/'layout.ini'); window.show()
        def finish():
            if args.screenshot and not window.grab().save(args.screenshot): app.exit(2); return
            window.close(); app.quit()
        if args.smoke_test or args.screenshot: QTimer.singleShot(450,finish)
        return app.exec()

class _NoTemporaryDirectory:
    def __init__(self,path): self.path=path
    def __enter__(self): return self.path
    def __exit__(self,*args): return False

if __name__=='__main__': raise SystemExit(main())
