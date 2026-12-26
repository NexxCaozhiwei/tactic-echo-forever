"""Tactic Echo Console 资源路径解析：源码运行与 PyInstaller 冻结两种布局。

仓库根不再按固定目录层级数（parents[N]）推算：目录迁移或新增包装层时
固定层级会静默失效，导致内置图标包与共享资源缓存定位错误。这里改为
从本文件向上寻找同时包含 VERSION 与 tactic_echo_console 的目录作为根。
"""
import sys
from pathlib import Path

_ROOT_MARKERS = ('VERSION', 'tactic_echo_console')


def repository_root() -> Path:
    """仓库根目录；冻结布局退化为解包目录（_MEIPASS）或可执行文件所在目录。"""
    if getattr(sys, 'frozen', False):
        base = getattr(sys, '_MEIPASS', None)
        return Path(base) if base else Path(sys.executable).resolve().parent
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if all((candidate / marker).exists() for marker in _ROOT_MARKERS):
            return candidate
    return here.parents[1]


def resource_path(relative_path: str) -> Path:
    base = getattr(sys, '_MEIPASS', None)
    if base:
        return Path(base) / relative_path
    return repository_root() / relative_path
