"""Tactic Echo Console 单实例约束：离线验证互斥体与入口取消行为。"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tactic_echo_console'), str(ROOT / 'tek_lab')]

import qt_instance_guard
import qt_workbench


class Method:
    def __init__(self, func):
        self.func = func

    def __call__(self, *args):
        return self.func(*args)


def _kernel(handle=11, closed=None):
    return SimpleNamespace(
        CreateMutexW=Method(lambda *args: handle),
        CloseHandle=Method(lambda h: closed.append(h) if closed is not None else None),
    )


def test_guard_denies_second_instance_and_releases_on_exit():
    closed = []
    first = qt_instance_guard.QtInstanceGuard(_kernel(closed=closed), last_error=lambda: 0)
    with first:
        assert first.acquire()  # 幂等
    assert closed == [11]

    second = qt_instance_guard.QtInstanceGuard(_kernel(closed=closed), last_error=lambda: 183)
    with pytest.raises(RuntimeError, match='already-running'):
        with second:
            pass
    assert closed == [11, 11]  # 竞态失败的句柄也立即关闭


def test_guard_zero_handle_is_not_held():
    guard = qt_instance_guard.QtInstanceGuard(_kernel(handle=0), last_error=lambda: 0)
    assert not guard.acquire()
    guard.close()


def test_main_cancels_when_instance_already_running(monkeypatch):
    """已运行实例存在时：不构造 Workbench、不进入事件循环，返回非零。"""
    calls = []

    class FakeGuard:
        def acquire(self):
            calls.append('acquire')
            return False

        def close(self):
            calls.append('close')

    monkeypatch.setattr(qt_workbench, 'QtInstanceGuard', FakeGuard)
    monkeypatch.setattr(qt_workbench.sys, 'argv', ['qt_workbench.exe'])
    monkeypatch.setenv('QT_QPA_PLATFORM', 'offscreen')  # 已有实例分支不应弹出模态框阻塞测试

    def fail_workbench(*args, **kwargs):
        raise AssertionError('已有实例时不应创建工作台')

    monkeypatch.setitem(sys.modules, 'qt_prototype.workbench', SimpleNamespace(Workbench=fail_workbench))

    result = qt_workbench.main()
    assert result == 2
    assert calls == ['acquire']  # 未获得锁时不进入 try/finally，不调用 close
