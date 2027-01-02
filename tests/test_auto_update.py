"""远端同步内核测试：用受控 git 交互验证快进、脏工作树与重启信标。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tactic_echo_console'))

import auto_update  # noqa: E402


class FakeGit:
    """按命令序列模拟 git，返回 subprocess 风格结果。"""

    def __init__(self, *, head='a' * 40, remote='b' * 40, dirty='', branch='main',
                 is_repo=True, fetch_ok=True, merge_ok=True, merge_detail=''):
        self.head = head
        self.remote = remote
        self.dirty = dirty
        self.branch = branch
        self.is_repo = is_repo
        self.fetch_ok = fetch_ok
        self.merge_ok = merge_ok
        self.merge_detail = merge_detail
        self.calls = []

    def __call__(self, repo_root, *args, timeout=auto_update.GIT_TIMEOUT):
        self.calls.append(args)
        out, code = '', 0
        if args[:2] == ('rev-parse', '--is-inside-work-tree'):
            out = 'true\n' if self.is_repo else 'false\n'
            code = 0 if self.is_repo else 128
        elif args[:2] == ('rev-parse', '--show-toplevel'):
            out = str(repo_root) + '\n'
        elif args[:2] == ('rev-parse', 'HEAD'):
            out = self.head + '\n'
        elif args[:3] == ('rev-parse', '--abbrev-ref', 'HEAD'):
            out = self.branch + '\n'
        elif args[:1] == ('status',):
            out = self.dirty
        elif args[:1] == ('config',):
            out = 'https://github.com/NexxCaozhiwei/tactic-echo-forever.git\n'
        elif args[:1] == ('ls-remote',):
            out = self.remote + '\trefs/heads/main\n'
        elif args[:1] == ('fetch',):
            code = 0 if self.fetch_ok else 1
            out = '' if self.fetch_ok else 'fatal: Could not resolve host: github.com\n'
        elif args[:2] == ('rev-parse', 'FETCH_HEAD'):
            out = self.remote + '\n'
        elif args[:1] == ('merge',):
            if self.merge_ok:
                self.head = self.remote
            else:
                code = 1
                out = self.merge_detail or 'fatal: Not possible to fast-forward, aborting.\n'
        return type('Result', (), {'returncode': code, 'stdout': out, 'stderr': out})(), None


def test_startup_sync_fast_forwards_and_writes_restart_signal(tmp_path, monkeypatch):
    fake = FakeGit()
    monkeypatch.setattr(auto_update, '_git', fake)
    result = auto_update.startup_sync(tmp_path, tmp_path)
    assert result['status'] == 'updated' and result['updated'] is True and result['restart'] is True
    assert result['from_commit'] == 'a' * 40 and result['to_commit'] == 'b' * 40
    assert ('merge', '--ff-only', 'FETCH_HEAD') in fake.calls
    assert auto_update.read_last_status(tmp_path)['status'] == 'updated'
    auto_update.write_restart_request(tmp_path, {'from_commit': 'a' * 40})
    assert auto_update.read_restart_request(tmp_path)['from_commit'] == 'a' * 40
    assert auto_update.consume_restart_request(tmp_path) is not None
    assert auto_update.read_restart_request(tmp_path) is None


def test_startup_sync_status_records_duration(tmp_path, monkeypatch):
    """2027-01-02：状态文件记录同步总耗时与完成时间，便于诊断启动等待。"""
    monkeypatch.setattr(auto_update, '_git', FakeGit())
    result = auto_update.startup_sync(tmp_path, tmp_path)
    assert isinstance(result['duration_seconds'], float) and result['duration_seconds'] >= 0
    assert result['finished_at_utc']
    persisted = auto_update.read_last_status(tmp_path)
    assert persisted['duration_seconds'] == result['duration_seconds']
    assert persisted['finished_at_utc'] == result['finished_at_utc']


def test_startup_sync_skips_dirty_diverged_and_offline(tmp_path, monkeypatch):
    fake = FakeGit(dirty=' M tactic_echo_console/qt_prototype/hud.py\n')
    monkeypatch.setattr(auto_update, '_git', fake)
    result = auto_update.startup_sync(tmp_path, tmp_path)
    assert result['status'] == 'dirty' and result['restart'] is False
    assert not any(args[:1] == ('merge',) for args in fake.calls)

    fake = FakeGit(merge_ok=False, merge_detail='fatal: Not possible to fast-forward, aborting.\n')
    monkeypatch.setattr(auto_update, '_git', fake)
    assert auto_update.startup_sync(tmp_path, tmp_path)['status'] == 'diverged'

    fake = FakeGit(fetch_ok=False)
    monkeypatch.setattr(auto_update, '_git', fake)
    assert auto_update.startup_sync(tmp_path, tmp_path)['status'] == 'offline'


def test_git_network_falls_back_from_broken_proxy_to_direct(monkeypatch):
    """会话代理失效时自动回退直连；非网络命令仍只执行一次。"""
    monkeypatch.setenv('HTTPS_PROXY', 'http://127.0.0.1:9')
    monkeypatch.setenv('HTTP_PROXY', 'http://127.0.0.1:9')
    calls = []
    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        if '-c' in command or 'status' in command:
            return type('Result', (), {'returncode': 0, 'stdout': 'ok\n', 'stderr': ''})()
        return type('Result', (), {'returncode': 128, 'stdout': '',
                                   'stderr': 'CONNECT tunnel failed, response 504'})()
    monkeypatch.setattr(auto_update.subprocess, 'run', fake_run)
    result, error = auto_update._git(Path('C:/repo'), 'fetch', 'origin', 'main')
    assert error is None and result.returncode == 0
    assert len(calls) == 2 and '-c' in calls[1][0] and 'http.proxy=' in calls[1][0]
    assert 'HTTPS_PROXY' not in calls[1][1]['env']

    calls.clear()
    result, error = auto_update._git(Path('C:/repo'), 'status', '--porcelain')
    assert error is None and result.returncode == 0 and len(calls) == 1


def test_git_subprocess_suppresses_console_window(monkeypatch):
    calls = []
    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return type('Result', (), {'returncode': 0, 'stdout': 'true\n', 'stderr': ''})()
    monkeypatch.setattr(auto_update.subprocess, 'run', fake_run)
    auto_update._git(Path('C:/repo'), 'status', '--porcelain')
    assert len(calls) == 1
    assert calls[0][1].get('creationflags') == getattr(
        auto_update.subprocess, 'CREATE_NO_WINDOW', 0)


def test_startup_sync_no_repo_and_branch_mismatch(tmp_path, monkeypatch):
    fake = FakeGit(is_repo=False)
    monkeypatch.setattr(auto_update, '_git', fake)
    assert auto_update.startup_sync(tmp_path, tmp_path)['status'] == 'no_repo'

    fake = FakeGit(branch='feature')
    monkeypatch.setattr(auto_update, '_git', fake)
    assert auto_update.startup_sync(tmp_path, tmp_path)['status'] == 'branch_mismatch'

    fake = FakeGit()
    monkeypatch.setattr(auto_update, '_git', fake)
    assert auto_update.startup_sync(tmp_path, tmp_path, enabled=False)['status'] == 'disabled'
    assert not fake.calls
