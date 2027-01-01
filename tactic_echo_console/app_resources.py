"""Tactic Echo Console 资源路径解析：源码运行与 PyInstaller 冻结两种布局。

仓库根不再按固定目录层级数（parents[N]）推算：目录迁移或新增包装层时
固定层级会静默失效，导致内置图标包与共享资源缓存定位错误。这里改为
从本文件向上寻找同时包含 VERSION 与 tactic_echo_console 的目录作为根。
"""
import os
import shutil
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


def data_root(name: str, legacy_name: str | None = None) -> Path:
    """用户数据目录：新目录优先，首次使用时从旧目录完整迁移，旧目录保留供取证与回退。

    仅迁移目录，不改动 Windows 命名互斥体或其他兼容标识；首次迁移采用临时目录
    复制后改名，避免中断留下半份配置或丢失待核查记录。
    """
    base = Path(os.environ.get('LOCALAPPDATA', str(Path.home())))
    new = base / name
    legacy = (base / legacy_name) if legacy_name else None
    if new.exists():
        return new
    if legacy and legacy.is_dir():
        staging = base / f'{name}.migrating-{os.getpid()}'
        try:
            shutil.copytree(legacy, staging)
            staging.rename(new)
            return new
        except (OSError, shutil.Error):
            return legacy
    try:
        new.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return new
