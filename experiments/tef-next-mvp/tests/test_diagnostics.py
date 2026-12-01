import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from diagnostics import SessionLog


def test_incremental_separate_logs_and_utf8(tmp_path):
    first, second = SessionLog(tmp_path), SessionLog(tmp_path)
    assert first.path != second.path
    assert first.write("start", protocol=4)
    assert first.write("frame_state", status="INVALID", reason="颜色校验失败")
    records = [json.loads(line) for line in first.path.read_text(encoding="utf-8").splitlines()]
    assert [r["event"] for r in records] == ["start", "frame_state"]
    assert records[1]["reason"] == "颜色校验失败"
    assert all(r["session_id"] == first.session_id for r in records)


def test_log_cap_stops_and_reports(tmp_path):
    log = SessionLog(tmp_path, max_bytes=10)
    assert not log.write("oversize", value="文本")
    assert log.error == "LOG_CAPACITY_REACHED" and log.dropped == 1
    assert not log.write("again") and log.dropped == 2
