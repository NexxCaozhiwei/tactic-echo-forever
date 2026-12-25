"""职业图集回退与未知身份的离线验证。"""
import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tactic_echo_console'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tek_lab'))
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap,QPixmapCache,QColor,QIcon
from qt_prototype.assets import AssetService,CLASS_ATLAS_ID

def test_paladin_icon_crops_original_atlas_and_unknown_uses_placeholder(tmp_path):
    app=QApplication.instance() or QApplication([])
    service=AssetService(tmp_path)
    atlas=QPixmap(256,256); atlas.fill(QColor('red'))
    from PySide6.QtGui import QPainter
    painter=QPainter(atlas); painter.fillRect(0,128,64,64,QColor('yellow')); painter.end()
    key=f'tefqt:{service.cache}:{service.generation}:{CLASS_ATLAS_ID}:'
    QPixmapCache.insert(key,atlas)
    image=service.class_icon('PALADIN').pixmap(64,64).toImage()
    assert image.pixelColor(32,32)==QColor('yellow')
    requested=[]
    service.icon=lambda category,identity: requested.append((category,identity)) or QIcon()
    service.class_icon(None)
    assert requested==[('placeholder',0)]
    service.close()
