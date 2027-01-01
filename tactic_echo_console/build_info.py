"""构建期版本信息；冻结程序只读随产物分发的 build_info.json，不在运行时访问 git。

设计意图（对应 OBS-03）：
- 构建脚本在 EXE 生成后写出 sidecar JSON（含 commit、产物 SHA256 等）到 EXE 同目录；
- 冻结程序运行时只读该 sidecar，缺失时回落 UNKNOWN，绝不报错、绝不伪装成有效版本；
- 源码调试运行（无 sidecar）仍回退 git rev-parse，保持既有离线可追溯能力。
"""
import json
from pathlib import Path
import subprocess
import sys

UNKNOWN = '未知（构建信息未注入；冻结程序不含源码仓库）'

FIELDS = ('product', 'version', 'commit', 'build_time_utc', 'artifact_path',
          'artifact_sha256', 'protocol', 'schema', 'capture_backend', 'game_build')


def empty_build_info():
    return {key: UNKNOWN for key in FIELDS}


def _sidecar_paths():
    paths = []
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        paths.append(Path(meipass) / 'build_info.json')
    if getattr(sys, 'frozen', False):
        paths.append(Path(sys.executable).resolve().parent / 'build_info.json')
    paths.append(Path(__file__).resolve().parent / 'build_info.json')
    return paths


def read_build_info():
    """优先读构建期注入的 sidecar；返回 None 表示未注入。任何异常都静默降级。"""
    for path in _sidecar_paths():
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, TypeError, UnicodeError):
            continue
        if not isinstance(data, dict):
            continue
        info = empty_build_info()
        for key in FIELDS:
            if isinstance(data.get(key), str):
                info[key] = data[key]
        return info
    return None


def _repo_info(root):
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=root, capture_output=True,
                                text=True, timeout=2, check=True, creationflags=flags).stdout.strip()
        dirty = bool(subprocess.run(['git', 'status', '--porcelain'], cwd=root, capture_output=True,
                                    text=True, timeout=2, check=True, creationflags=flags).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        return {'commit': UNKNOWN, 'working_tree_dirty': None}
    return {'commit': commit, 'working_tree_dirty': dirty}


def build_info():
    """运行时唯一入口：冻结程序只读注入常量；源码调试才回退 git。"""
    injected = read_build_info()
    if injected is not None:
        return {**injected, 'source': '构建期注入', 'working_tree_dirty': None}
    root = Path(__file__).resolve().parents[1]
    try:
        from app_resources import repository_root
        root = repository_root()
    except ImportError:
        pass
    info = empty_build_info()
    info.update(_repo_info(root))
    info['source'] = '源码运行回退（无注入信息）'
    return info
