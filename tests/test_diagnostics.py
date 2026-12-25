import json
import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
import os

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
    assert log.error == "LOG_RECORD_EXCEEDS_CAPACITY" and log.dropped == 1
    assert not log.write("again") and log.dropped == 2


def test_log_rolls_at_file_limit_and_keeps_writing(tmp_path):
    log = SessionLog(tmp_path, max_bytes=180, backup_count=2)
    for index in range(5):
        assert log.write("event", index=index)
    assert not log.stopped and log.error is None
    paths=[log._backup_path(index) for index in (1,2)] + [log.path]
    rows=[]
    for path in paths:
        if path.exists(): rows.extend(json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
    assert sorted(row["index"] for row in rows) == [2,3,4]


def test_prune_uses_long_retention_and_preserves_active_and_unrelated_files(tmp_path):
    now=datetime.now(timezone.utc)
    log=SessionLog(tmp_path,retention_days=30)
    old=now-timedelta(days=31)
    recent=now-timedelta(days=29)
    log.path.write_text(''.join(json.dumps({'time_utc':t.isoformat(),'event':'test'})+'\n' for t in (old,recent)),encoding='utf8')
    previous=tmp_path/'tef-lab-20260101-120000-1234abcd.jsonl'
    previous.write_text(json.dumps({'time_utc':old.isoformat()})+'\n',encoding='utf8')
    os.utime(previous,(old.timestamp(),old.timestamp()))
    unrelated=tmp_path/'other.jsonl'; unrelated.write_text('保留',encoding='utf8')
    log.prune(now)
    records=[json.loads(line) for line in log.path.read_text(encoding='utf8').splitlines()]
    assert len(records)==2 and records[0]['time_utc']==old.isoformat()
    assert not previous.exists() and unrelated.read_text(encoding='utf8')=='保留'
    assert log.write('after_prune')
