"""无控制台源码启动器：由 pythonw.exe 运行，保留依赖自检与崩溃日志。"""
import ctypes
import io
import os
import runpy
import subprocess
import sys
import traceback
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path: sys.path.insert(0, str(SCRIPT_DIR))
from app_resources import repository_root
from auto_update import consume_restart_request

ENTRY = SCRIPT_DIR / 'qt_workbench.py'
REPO = repository_root()
LOG = REPO / 'build' / 'tek-next-qt-launcher.log'
MODULES = ('PySide6', 'windows_capture', 'cv2', 'numpy', 'PIL')


def _alert(message):
    try:
        ctypes.windll.user32.MessageBoxW(0, message, 'Tactic Echo Console 工作台', 0x10)
    except (AttributeError, OSError):
        pass


def _open_log():
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        handle = LOG.open('w', encoding='utf-8', buffering=1)
        sys.stdout = handle
        sys.stderr = handle
        return handle
    except OSError:
        sys.stdout = sys.stderr = io.StringIO()
        return None


if __name__ == '__main__':
    _open_log()
    pythonpath = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = f'{REPO};{pythonpath}' if pythonpath else str(REPO)
    sys.path.insert(0, str(REPO))
    sys.path.insert(0, str(ENTRY.parent))
    try:
        for name in MODULES:
            __import__(name)
    except Exception:
        detail = traceback.format_exc()
        print(detail, file=sys.stderr)
        _alert('Qt 运行时依赖不完整，详见日志：\n' + str(LOG))
        raise SystemExit(1)
    sys.argv[0] = str(ENTRY)
    exit_code = 0
    try:
        runpy.run_path(str(ENTRY), run_name='__main__')
    except SystemExit as exc:
        exit_code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    except Exception:
        detail = traceback.format_exc()
        print(detail, file=sys.stderr)
        _alert('Tactic Echo Console 工作台启动失败，详见日志：\n' + str(LOG))
        raise SystemExit(1)
    # 自动更新完成后 TEC 已干净退出；由启动器重新拉起新进程加载同步后的源码。
    workspace = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'TEKNextQtWorkspace'
    if exit_code == 0 and os.environ.get('TEF_AUTO_UPDATE_RESTARTED') != '1' \
            and consume_restart_request(workspace):
        env = os.environ.copy()
        env['TEF_AUTO_UPDATE_RESTARTED'] = '1'
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]],
                         env=env, cwd=str(REPO), close_fds=True,
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    raise SystemExit(exit_code)
