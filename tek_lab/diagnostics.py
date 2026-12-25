"""有界、增量、按会话隔离的实验日志。"""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import os
import time
import uuid


class SessionLog:
    def __init__(self, directory, max_bytes=None, backup_count=4, retention_days=30):
        self.path = None
        self.error = None
        self.max_bytes = max_bytes
        self.backup_count = max(0, min(int(backup_count), 20))
        self.retention_days = max(1, min(int(retention_days), 365))
        self.written = 0
        self.dropped = 0
        self.stopped = False
        self.session_id = uuid.uuid4().hex
        self.directory = Path(directory)
        self.next_prune = 0.0
        try:
            directory = Path(directory)
            directory.mkdir(parents=True, exist_ok=True)
            self.path = directory / f"tef-lab-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{self.session_id[:8]}.jsonl"
            with self.path.open("x", encoding="utf-8"):
                pass
        except OSError as exc:
            self.error = type(exc).__name__

    def write(self, event, **details):
        if self.stopped:
            self.dropped += 1
            return False
        if not self.path or self.error:
            return False
        item = {"time_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                "session_id": self.session_id, "event": event, **details}
        line = json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n"
        size = len(line.encode("utf-8"))
        if self.max_bytes is not None and self.written + size > self.max_bytes:
            if size > self.max_bytes or self.backup_count == 0:
                self.stopped = True
                self.dropped += 1
                self.error = "LOG_RECORD_EXCEEDS_CAPACITY" if size > self.max_bytes else "LOG_CAPACITY_REACHED"
                return False
            if not self._rotate():
                self.stopped = True
                self.dropped += 1
                self.error = "LOG_ROTATION_FAILED"
                return False
        try:
            with self.path.open("a", encoding="utf-8", newline="") as stream:
                stream.write(line)
                stream.flush()
            self.written += size
            return True
        except (OSError, ValueError) as exc:
            self.error = type(exc).__name__
            return False

    def _backup_path(self, index):
        return self.path.with_name(self.path.stem + f".{index}" + self.path.suffix)

    def _rotate(self):
        """按会话保留有界滚动段；单文件达到上限后继续记录新事件。"""
        try:
            for index in range(self.backup_count, 1, -1):
                source = self._backup_path(index - 1)
                destination = self._backup_path(index)
                if destination.exists(): destination.unlink()
                if source.exists(): os.replace(source, destination)
            first = self._backup_path(1)
            if first.exists(): first.unlink()
            if self.path.exists(): os.replace(self.path, first)
            with self.path.open("x", encoding="utf-8"):
                pass
            self.written = 0
            return True
        except OSError:
            return False

    def prune(self, now=None):
        """仅按保留期删除本实验的旧会话日志，不改写日志内容。"""
        if not self.path:
            return
        now = now or datetime.now(timezone.utc)
        cutoff = now - timedelta(days=self.retention_days)
        prefix = self.path.stem.split(".", 1)[0]
        try:
            for path in self.directory.iterdir():
                if not path.is_file() or not path.name.startswith("tef-lab-") or path.suffix != ".jsonl":
                    continue
                if path.stem.startswith(prefix):
                    continue
                if path.stat().st_mtime < cutoff.timestamp():
                    path.unlink()
        except (OSError, UnicodeError) as exc:
            self.error = "LOG_PRUNE_" + type(exc).__name__

    def maintain(self):
        current=time.monotonic()
        if current>=self.next_prune:
            self.next_prune=current+3600
            self.prune()
