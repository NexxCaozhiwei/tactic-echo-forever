"""启动器重启信标联动测试：验证 TEC 干净退出后重新拉起新进程。"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_launcher_restarts_once_after_auto_update(tmp_path):
    launcher = tmp_path / 'qt_workbench_launcher.py'
    shutil.copy2(ROOT / 'tactic_echo_console' / 'qt_workbench_launcher.py', launcher)
    count_file = tmp_path / 'launch-count.txt'
    entry = tmp_path / 'qt_workbench.py'
    entry.write_text(
        'import os\nfrom pathlib import Path\n'
        'p = Path(os.environ["TEF_TEST_LAUNCH_COUNT"])\n'
        'p.write_text(str(int(p.read_text() if p.exists() else "0") + 1))\n'
        'raise SystemExit(0)\n',
        encoding='utf-8',
    )
    workspace = tmp_path / 'TEKNextQtWorkspace'
    workspace.mkdir()
    marker = workspace / 'auto-update-restart.json'
    marker.write_text(json.dumps({'from_commit': 'a' * 40, 'to_commit': 'b' * 40}), encoding='utf-8')
    env = os.environ.copy()
    env['LOCALAPPDATA'] = str(tmp_path)
    env['TEF_TEST_LAUNCH_COUNT'] = str(count_file)
    env.pop('TEF_AUTO_UPDATE_RESTARTED', None)
    env['PYTHONPATH'] = str(ROOT / 'tactic_echo_console')
    result = subprocess.run([sys.executable, str(launcher)], env=env,
                            cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if count_file.exists() and count_file.read_text(encoding='utf-8') == '2':
            break
        time.sleep(0.05)
    assert count_file.read_text(encoding='utf-8') == '2'
    assert not marker.exists()
