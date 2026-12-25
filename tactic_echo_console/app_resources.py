"""Tactic Echo Console 资源路径解析：源码运行与 PyInstaller 冻结两种布局。"""
import sys
from pathlib import Path


def resource_path(relative_path: str) -> Path:
    base = getattr(sys, '_MEIPASS', None)
    if base:
        return Path(base) / relative_path
    return Path(__file__).resolve().parents[1] / relative_path
