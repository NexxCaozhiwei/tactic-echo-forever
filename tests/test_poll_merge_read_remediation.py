"""R3 轮询合并读与脏更新回归（PER-02/03）：一帧只读一次账本、状态文本不变不重绘。

纯呈现层断言；不改变任何派发、门禁、回执或保护判断结果。
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
pytest.importorskip('PySide6')
pytest.importorskip('win32api')

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tactic_echo_console'), str(root / 'tek_lab')]

from PySide6.QtWidgets import QApplication
from qt_prototype.workbench import Workbench


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


class _CountingJournal:
    """包装真实账本，仅统计 exists() 调用次数，保持原有行为。"""
    def __init__(self, inner):
        self.inner = inner
        self.exists_calls = 0

    def exists(self):
        self.exists_calls += 1
        return self.inner.exists()

    def __getattr__(self, name):
        return getattr(self.inner, name)


def test_sync_dispatch_toggle_reuses_local_journal_copy(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    journal = _CountingJournal(w.maintenance_journal)
    w.maintenance_journal = journal
    journal.exists_calls = 0
    w.sync_dispatch_toggle(journal_exists=False)
    assert journal.exists_calls == 0  # 传入本地副本后本帧不再重复读取
    w.sync_dispatch_toggle()  # 无参调用（其它既有入口）仍自行读取，行为兼容
    assert journal.exists_calls == 1
    w.close()


def test_poll_once_reads_journal_once_per_frame(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    journal = _CountingJournal(w.maintenance_journal)
    w.maintenance_journal = journal
    journal.exists_calls = 0
    # 无观察器时，_poll_once 走早退分支：顶部取一次 + sync 复用同一副本。
    w._poll_once()
    assert journal.exists_calls == 1
    w.close()


def test_state_text_dirty_check_skips_redundant_settext(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    w._last_state_text = None
    calls = []
    original = w.state.setText

    def spy(text):
        calls.append(text)
        return original(text)

    w.state.setText = spy
    text = 'INVALID · 最近一帧已过期 <N> 秒'
    w._set_state_text(text)
    w._set_state_text(text)  # 内容不变：不重复 setText
    assert calls == [text]
    different = 'VALID · 公开观察有效'
    w._set_state_text(different)
    assert calls == [text, different]
    w.close()
