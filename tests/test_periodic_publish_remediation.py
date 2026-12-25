"""R5 合并发布回归（PER-04）：问题计数 1 秒发布 + 签名脏检查；保护路径仍同步。

Qt 运行在 GUI 主线程，不能像原版那样用后台线程直接改控件；
这里用 1 秒 QTimer 在主线程合并发布，视觉延迟 ≤1 秒，关键状态文本不受影响。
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


def test_issue_count_timer_is_one_second(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    assert w.issue_timer.interval() == 1000 and w.issue_timer.isActive()
    w.close()


def test_issue_count_publish_skips_redundant_widget_writes(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    w._last_issue_count_signature = None
    calls = []
    original_text = w.issue_button.setText
    original_tip = w.issue_button.setToolTip
    w.issue_button.setText = lambda text: (calls.append(('text', text)), original_text(text))[1]
    w.issue_button.setToolTip = lambda text: (calls.append(('tip', text)), original_tip(text))[1]

    w.update_issue_count()
    assert len(calls) == 2
    w.update_issue_count()  # 签名不变：不重复写控件
    assert len(calls) == 2

    w.issue_collector.ingest({'event': 'probe_attempt_unconfirmed', 'reason': '回执未知'})
    w.update_issue_count()  # 计数变化：下一次 1 秒 tick 立即反映
    assert len(calls) == 4
    assert any(kind == 'text' and '问题 1' in value for kind, value in calls)
    w.issue_button.setText = original_text
    w.issue_button.setToolTip = original_tip
    w.close()


def test_critical_state_text_is_not_deferred_by_publish_timer(app, tmp_path):
    w = Workbench(tmp_path, observe=False)
    w._last_state_text = None
    w._set_state_text('VALID · 公开观察有效')
    assert w.state.text() == 'VALID · 公开观察有效'  # 关键状态同步可见，不等待 1 秒
    w.close()
