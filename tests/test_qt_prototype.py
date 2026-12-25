"""Qt 原型测试：可在未安装 PySide6 的旧环境中安全跳过。"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PySide6.QtWidgets import QApplication
except ImportError:
    QApplication=None
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
if QApplication:
    from qt_prototype.main_window import MainWindow

@unittest.skipUnless(QApplication,'未安装 PySide6')
class PrototypeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=QApplication.instance() or QApplication([])
    def test_three_panes_and_independent_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'layout.ini'; w=MainWindow(path)
            self.assertEqual(w.splitter.count(),3); self.assertEqual(w.tabs.count(),3)
            self.assertTrue(w.diag.isHidden()); self.assertFalse(hasattr(w,'observer'))
            w.resize(1100,700); w.close(); self.assertTrue(path.exists())
            restored=MainWindow(path); self.assertTrue(restored.settings.value('window/geometry')); self.assertTrue(restored.settings.value('window/splitter')); restored.close()

if __name__=='__main__': unittest.main()
