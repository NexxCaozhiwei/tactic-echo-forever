"""有界、增量、按会话隔离的实验日志。"""
from datetime import datetime, timezone
from pathlib import Path
import json
import uuid


class SessionLog:
    def __init__(self, directory, max_bytes=8_000_000):
        self.path = None
        self.error = None
        self.max_bytes = max_bytes
        self.written = 0
        self.dropped = 0
        self.stopped = False
        self.session_id = uuid.uuid4().hex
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
        if self.written + size > self.max_bytes:
            self.stopped = True
            self.dropped += 1
            self.error = "LOG_CAPACITY_REACHED"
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
