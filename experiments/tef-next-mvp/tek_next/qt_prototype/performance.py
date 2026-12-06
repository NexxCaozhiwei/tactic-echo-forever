"""低频采集 TEK 实际进程资源及观察、解析、更新和 HUD 绘制耗时。"""
from __future__ import annotations

from collections import Counter, deque
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import threading
import time
import uuid

try:
    import psutil
except ImportError:  # 允许诊断组件缺失时工作台仍可只读启动。
    psutil = None


class RuntimePerformance:
    def __init__(self, directory: str | Path, *, sample_limit: int = 10_000):
        self.directory = Path(directory)
        self.sample_limit = max(100, min(int(sample_limit), 100_000))
        self.started_at = time.monotonic()
        self.started_utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._lock = threading.Lock()
        self._samples: dict[str, deque[float]] = {}
        self._totals: Counter[str] = Counter()
        self._counts: Counter[str] = Counter()
        self._last_frame: tuple[int, int, float] | None = None
        self._process = None
        self._last_process: tuple[float, float] | None = None
        self.environment: dict[str, object] = {"截图后端": "未知", "游戏客户端 UI Scale": "未提供"}
        self._psutil_error = None
        if psutil is not None:
            try:
                self._process = psutil.Process()
                self._last_process = self._process_cpu_sample()
            except (OSError, psutil.Error) as exc:
                self._psutil_error = type(exc).__name__

    def set_environment(self, **values: object) -> None:
        with self._lock:
            self.environment.update(values)

    def record(self, name: str, milliseconds: float) -> None:
        if not isinstance(name, str) or not name or type(milliseconds) not in (int, float):
            return
        value = float(milliseconds)
        if not math.isfinite(value) or value < 0:
            return
        with self._lock:
            samples = self._samples.setdefault(name, deque(maxlen=self.sample_limit))
            samples.append(value)
            self._totals[name] += value
            self._counts[name] += 1

    def count(self, name: str, amount: int = 1) -> None:
        if not isinstance(name, str) or not name or type(amount) is not int or amount < 0:
            return
        with self._lock:
            self._counts[name] += amount

    def observe_frame(self, status: str, session: object, tick: object, now: float) -> None:
        self.count("观察循环次数")
        if status == "OBSERVING":
            self.count("完整有效帧")
            if type(session) is int and type(tick) is int:
                with self._lock:
                    previous = self._last_frame
                    if previous is not None and session == previous[0] and tick == previous[1]:
                        self._counts["重复心跳"] += 1
                    elif previous is not None and session == previous[0]:
                        self._counts["AP帧递增"] += 1
                        self._samples.setdefault("AP帧更新间隔", deque(maxlen=self.sample_limit)).append(max(0.0, (now - previous[2]) * 1000))
                        self._counts["AP帧更新间隔"] += 1
                        self._totals["AP帧更新间隔"] += max(0.0, (now - previous[2]) * 1000)
                    else:
                        self._counts["AP会话基线"] += 1
                    self._last_frame = (session, tick, now)
        elif status in ("STALE", "REPLAY", "WAITING"):
            self.count("过期或等待帧")
            if status == "STALE": self.count("过期帧")
        elif status in ("INVALID", "INCOMPLETE"):
            self.count("无效帧")
        elif status == "DISCONNECTED":
            self.count("窗口不可见或断开")
        elif status == "SIMULATED":
            self.count("模拟帧")

    def _process_cpu_sample(self) -> tuple[float, float]:
        if self._process is None:
            raise RuntimeError("进程统计不可用")
        cpu = self._process.cpu_times()
        return time.monotonic(), float(cpu.user + cpu.system)

    def sample_process(self) -> None:
        if self._process is None or psutil is None:
            return
        try:
            current = self._process_cpu_sample()
            memory = float(self._process.memory_info().rss) / (1024 * 1024)
            with self._lock:
                previous = self._last_process
                self._last_process = current
            if previous is not None and current[0] > previous[0]:
                cpu_percent_single_core = max(0.0, (current[1] - previous[1]) / (current[0] - previous[0]) * 100.0)
                self.record("TEK单核当量CPU百分比", cpu_percent_single_core)
            self.record("TEK工作集MiB", memory)
        except (OSError, psutil.Error, RuntimeError):
            return

    @staticmethod
    def _metric(values: list[float], total: float, count: int) -> dict[str, float | int]:
        ordered = sorted(values)
        def percentile(p: float) -> float | None:
            if not ordered: return None
            return ordered[max(0, math.ceil(len(ordered) * p) - 1)]
        return {"样本数": count, "统计样本数": len(ordered), "平均": total / count if count else 0.0,
                "P50": percentile(0.50), "P95": percentile(0.95), "最大": max(ordered) if ordered else None}

    def snapshot(self) -> dict:
        with self._lock:
            metrics = {name: self._metric(list(values), self._totals[name], self._counts[name])
                       for name, values in self._samples.items()}
            counters = dict(self._counts)
            environment = dict(self.environment)
        screenshot_count = counters.get("桌面截图次数", 0)
        complete_count = counters.get("完整有效帧", 0)
        return {"schemaVersion": 1, "source": "TEK_PROCESS_AND_FORMAT10_OBSERVER", "startedAt": self.started_utc,
                "elapsedSeconds": max(0.0, time.monotonic() - self.started_at), "sampleLimit": self.sample_limit,
                "environment": environment, "processStatistics": "psutil" if self._process is not None else "不可用" + (":" + self._psutil_error if self._psutil_error else ""),
                "metrics": metrics, "counters": counters,
                "completeFrameRecognitionRate": complete_count / screenshot_count if screenshot_count else None,
                "recognitionRateDenominator": "完整有效帧/桌面截图次数；不代表语义真值"}

    def save(self) -> Path:
        snapshot = self.snapshot()
        self.directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = self.directory / f"tek-next-performance-{stamp}-{uuid.uuid4().hex[:8]}.json"
        temporary = target.with_suffix(target.suffix + ".tmp")
        try:
            with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                json.dump(snapshot, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        return target
