"""复用本仓库正式TEK的芙丽莲资源；不改正式程序。"""
from PySide6.QtGui import QIcon
from tek.app.app_paths import resource_path

def application_icon():
    for name in ('tray-frieren.ico','tray-frieren.png'):
        path=resource_path('tek/assets/'+name)
        icon=QIcon(str(path))
        if not icon.isNull():return icon
    return QIcon()
