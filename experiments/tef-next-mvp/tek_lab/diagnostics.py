"""有界、增量、按会话隔离的实验日志。"""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import os
import re
import time
import uuid


class SessionLog:
    def __init__(self, directory, max_bytes=None):
        self.path = None
        self.error = None
        self.max_bytes = max_bytes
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

    def prune(self, now=None):
        """仅处理本程序的会话日志，按记录时间保留最近五分钟。"""
        if not self.path or self.error:
            return
        now = now or datetime.now(timezone.utc)
        cutoff = now - timedelta(minutes=5)
        pattern = re.compile(r"^tef-lab-\d{8}-\d{6}-[0-9a-f]{8}\.jsonl$")
        try:
            for path in self.directory.iterdir():
                if not pattern.fullmatch(path.name) or not path.is_file():
                    continue
                stat = path.stat()
                if path != self.path and stat.st_mtime < cutoff.timestamp():
                    path.unlink()
                    continue
                # 不改写近期被其他进程写入的文件。
                if path != self.path and stat.st_mtime > now.timestamp()-10:
                    continue
                lines=path.read_text(encoding="utf-8").splitlines(keepends=True)
                kept=[]
                for line in lines:
                    try:
                        stamp=datetime.fromisoformat(json.loads(line)["time_utc"])
                        if stamp.tzinfo is None: raise ValueError("naive timestamp")
                        if stamp >= cutoff: kept.append(line)
                    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                        # 格式异常时保留证据，避免误删不明内容。
                        kept.append(line)
                if len(kept)==len(lines): continue
                if path != self.path and not kept:
                    path.unlink()
                    continue
                temp=path.with_name(path.name+"."+self.session_id+".tmp")
                try:
                    temp.write_text("".join(kept),encoding="utf-8",newline="")
                    os.replace(temp,path)
                finally:
                    if temp.exists(): temp.unlink()
                if path == self.path: self.written=path.stat().st_size
        except (OSError, UnicodeError) as exc:
            self.error="LOG_PRUNE_"+type(exc).__name__

    def maintain(self):
        current=time.monotonic()
        if current>=self.next_prune:
            self.next_prune=current+5
            self.prune()
