import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tactic_echo_console'))
from qt_prototype.performance import RuntimePerformance


def test_runtime_performance_tracks_frame_quality_intervals_and_bounded_percentiles(tmp_path):
    performance=RuntimePerformance(tmp_path,sample_limit=100)
    performance.set_environment(**{"截图后端":"测试", "桌面分辨率":"1920×1080"})
    performance.count("桌面截图次数",3)
    performance.record("Format10解析毫秒",1.0)
    performance.record("Format10解析毫秒",2.0)
    performance.record("Format10解析毫秒",3.0)
    performance.observe_frame("OBSERVING",10,1,100.0)
    performance.observe_frame("OBSERVING",10,1,100.02)
    performance.observe_frame("OBSERVING",10,2,100.05)
    performance.observe_frame("STALE",10,2,100.08)
    snapshot=performance.snapshot()
    assert snapshot["completeFrameRecognitionRate"]==1.0
    assert snapshot["counters"]["重复心跳"]==1
    assert snapshot["counters"]["AP帧递增"]==1
    assert snapshot["counters"]["过期帧"]==1
    assert snapshot["metrics"]["Format10解析毫秒"]["P50"]==2.0
    assert snapshot["metrics"]["Format10解析毫秒"]["P95"]==3.0
    path=performance.save()
    assert json.loads(path.read_text(encoding="utf-8"))["source"]=="TEK_PROCESS_AND_FORMAT10_OBSERVER"


def test_runtime_performance_rejects_nonfinite_durations(tmp_path):
    performance=RuntimePerformance(tmp_path)
    performance.record("bad",float("nan")); performance.record("bad",-1)
    assert "bad" not in performance.snapshot()["metrics"]
