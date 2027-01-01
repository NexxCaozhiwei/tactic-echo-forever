# -*- mode: python ; coding: utf-8 -*-
"""Tactic Echo Console 单文件精简打包规格。

仅使用 QtCore/QtWidgets/QtGui、numpy(WGC 帧缓冲)、PIL 与 windows_capture.pyd；
通过 prepare_wgc_vendor.py 断掉 windows_capture 顶层 import cv2 的链路，再在
spec 级过滤 PyInstaller hook 保守收集的未用二进制、插件与翻译。
"""
import os


def _find_root(start):
    cur = os.path.abspath(start)
    for _ in range(8):
        if (os.path.isfile(os.path.join(cur, 'VERSION'))
                and os.path.isdir(os.path.join(cur, 'tactic_echo_console'))):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    raise RuntimeError('无法从 SPECPATH 定位仓库根目录')


ROOT = _find_root(SPECPATH)
PLUGIN_DIR = 'Tactic Echo Forever'
VENDOR = os.environ.get('TEF_WGC_VENDOR', '')
if not VENDOR or not os.path.isdir(VENDOR):
    raise RuntimeError('缺少精简版 windows_capture 供应目录；请先运行 prepare_wgc_vendor.py 并设置 TEF_WGC_VENDOR')

_DROP_BIN = ('cv2', 'qt6quick.dll', 'qt6qml.dll', 'qt6qmlmodels.dll', 'qt6pdf.dll',
             'qt6svg.dll', 'qt6opengl.dll', 'qt6virtualkeyboard.dll', 'opengl32sw.dll',
             'qt6network.dll', 'qtnetwork.pyd', 'libcrypto-3.dll', 'libssl-3.dll',
             '_avif.cp313')
_KEEP_PLUGIN = ('qwindows.dll', 'qmodernwindowsstyle.dll', 'qoffscreen.dll')

_datas = [
    (os.path.join(ROOT, PLUGIN_DIR), PLUGIN_DIR),
    (os.path.join(ROOT, 'assets', 'tray-frieren.ico'), 'assets'),
    (os.path.join(ROOT, 'assets', 'tray-frieren.png'), 'assets'),
    (os.path.join(ROOT, 'assets', 'attack_6603_default.png'), 'assets'),
    (os.path.join(ROOT, 'assets', 'shoot_5019_default.png'), 'assets'),
    (os.path.join(ROOT, 'assets', 'auto_shot_75_default.png'), 'assets'),
]
_wowf = os.path.join(ROOT, 'local-data', 'resource-cache', 'wowf')
if os.path.isdir(_wowf):
    _builds = sorted(d for d in os.listdir(_wowf)
                     if os.path.isfile(os.path.join(_wowf, d, 'resource-index.json')))
    if _builds:
        _datas.append((os.path.join(_wowf, _builds[-1]),
                       'bundled-resource-cache/wowf/' + _builds[-1]))

a = Analysis(
    [os.path.join(ROOT, 'tactic_echo_console', 'qt_workbench.py')],
    pathex=[ROOT, os.path.join(ROOT, 'tactic_echo_console'), os.path.join(ROOT, 'tek_lab'), VENDOR],
    binaries=[],
    datas=_datas,
    hiddenimports=['windows_capture', 'windows_capture.windows_capture'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['cv2', 'PIL._avif'],
    noarchive=False,
    optimize=0,
)
a.binaries = [b for b in a.binaries if not any(s in b[0].lower() for s in _DROP_BIN)]
a.pure = [p for p in a.pure if not any(s in p[0].lower() for s in ('cv2', 'pil._avif'))]
a.datas = [d for d in a.datas
           if ('translations' not in d[0].lower() or 'qtbase_zh_cn.qm' in d[0].lower())
           and ('plugins' not in d[0].lower() or any(k in d[0].lower() for k in _KEEP_PLUGIN))]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Tactic Echo Console',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=[os.path.join(ROOT, 'assets', 'tray-frieren.ico')],
)
