"""更新与部署界面联动测试：本地项目插件比对后带进度条部署、更新后写入重启信标。"""
import os
import sys
import time
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
pytest.importorskip('PySide6')
pytest.importorskip('win32api')

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tactic_echo_console'), str(ROOT / 'tek_lab')]
from PySide6.QtWidgets import QApplication, QMessageBox
from qt_prototype import workbench as workbench_module
from qt_prototype.workbench import Workbench
from auto_update import read_restart_request
from plugin_deploy import PluginSnapshot, compare_plugin, plugin_target


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def test_prompt_and_deploy_local_plugin_from_workbench(tmp_path, app, monkeypatch):
    w = Workbench(tmp_path, observe=False)
    game_root = tmp_path / 'game'
    target = plugin_target(game_root)
    target.mkdir(parents=True)
    (target / 'Tactic Echo Forever.toc').write_bytes(b'old-toc')
    w.game_root = str(game_root)
    snapshot = PluginSnapshot(commit='d' * 40, version='3.0.0', files={
        'Tactic Echo Forever.toc': b'## Interface: 16001\nA.lua\n',
        'A.lua': b'-- newest\n',
    })
    monkeypatch.setattr(workbench_module, 'local_plugin_snapshot', lambda: snapshot)
    diff = type('Diff', (), {'equal': False, 'missing': ['A.lua'], 'changed': ['Tactic Echo Forever.toc'],
                             'extra': [], 'summary': lambda self: '缺失 1 个、内容不一致 1 个'})()
    monkeypatch.setattr(workbench_module, 'compare_plugin', lambda snap, dest: diff)
    questions = []
    monkeypatch.setattr(QMessageBox, 'question',
                        lambda *a, **kw: (questions.append(a), QMessageBox.StandardButton.Yes)[1])
    monkeypatch.setattr(QMessageBox, 'information', lambda *a, **kw: QMessageBox.StandardButton.Ok)
    dialogs = []
    closed = []
    original_open = Workbench._open_plugin_progress
    monkeypatch.setattr(Workbench, '_open_plugin_progress',
                        lambda self, title, total, label: (
                            dialogs.append(original_open(self, title, total, label)), dialogs[-1])[1])
    monkeypatch.setattr(Workbench, '_close_plugin_progress',
                        lambda self, d: (d.close(), closed.append(d.windowTitle())))
    w._start_plugin_check(startup=True)
    for _ in range(300):
        app.processEvents()
        if (target / 'A.lua').exists() and len(dialogs) == 1:
            break
        time.sleep(0.01)
    for _ in range(10):
        app.processEvents()
    assert len(questions) == 1 and '插件与本地项目不一致' in questions[0][1]
    assert compare_plugin(snapshot, target).equal is True
    assert [d.windowTitle() for d in dialogs] == ['部署插件 · 写入']
    assert closed == ['部署插件 · 写入']
    assert dialogs[0].maximum() == 6 and '完成（6/6）' in dialogs[0].labelText()
    backups = list((tmp_path / 'deploy-backups').iterdir())
    assert len(backups) == 1 and (backups[0] / 'Tactic Echo Forever.toc').read_bytes() == b'old-toc'
    w.close()


def test_manual_update_restart_signal_and_exit(tmp_path, app, monkeypatch):
    w = Workbench(tmp_path, observe=False)
    result = {'status': 'updated', 'updated': True, 'restart': True,
              'message': '已同步远端更新', 'from_commit': 'a' * 40, 'to_commit': 'b' * 40}
    monkeypatch.setattr(workbench_module, 'startup_sync', lambda *a, **kw: result)
    monkeypatch.setattr(QMessageBox, 'information', lambda *a, **kw: QMessageBox.StandardButton.Ok)
    exits = []
    monkeypatch.setattr(w, 'request_exit', lambda: exits.append(True))
    w.check_remote_updates()
    for _ in range(100):
        app.processEvents()
        if exits:
            break
    assert exits == [True]
    marker = read_restart_request(tmp_path)
    assert marker is not None and marker['to_commit'] == 'b' * 40
    w.close()


def test_offline_update_does_not_block_with_dialog(tmp_path, app, monkeypatch):
    result = {'status': 'offline', 'message': '远端网络暂不可达，稍后重试：Failed to connect',
              'updated': False, 'restart': False}
    monkeypatch.setattr(workbench_module, 'startup_sync', lambda *a, **kw: result)
    dialogs = []
    monkeypatch.setattr(QMessageBox, 'information', lambda *a, **kw: dialogs.append(a))
    w = Workbench(tmp_path, observe=False)
    w.check_remote_updates()
    for _ in range(100):
        app.processEvents()
        if '远端网络暂不可达' in w.statusBar().currentMessage():
            break
    assert not dialogs
    assert '远端网络暂不可达' in w.statusBar().currentMessage()
    w.close()
