"""Tactic Echo Console 独立软件设置的安全读写。"""
import json
import math
import os
import tempfile
from pathlib import Path


DEFAULTS = {
    "schema_version": 1,
    "diagnostic_manual_receipt_guard": False,
    "poll_interval_ms": 50,
    "capture_backend": "gdi",
    "auto_start_observation": True,
    "log_retention_days": 30,
    "log_file_size_mb": 2,
    "predispatch_lead": 0.3,
    "post_cast_min_interval": 1.5,
    "continue_dispatch_on_problem": True,
    "maintenance_priority_over_apl": False,
    "auto_update_enabled": True,
    "auto_deploy_enabled": True,
}


def normalize_settings(value):
    source = value if isinstance(value, dict) else {}
    result = dict(DEFAULTS)
    if type(source.get('diagnostic_manual_receipt_guard')) is bool:
        result['diagnostic_manual_receipt_guard']=source['diagnostic_manual_receipt_guard']
    if type(source.get('continue_dispatch_on_problem')) is bool:
        result['continue_dispatch_on_problem']=source['continue_dispatch_on_problem']
    if type(source.get('maintenance_priority_over_apl')) is bool:
        result['maintenance_priority_over_apl']=source['maintenance_priority_over_apl']
    if type(source.get('auto_update_enabled')) is bool:
        result['auto_update_enabled']=source['auto_update_enabled']
    if type(source.get('auto_deploy_enabled')) is bool:
        result['auto_deploy_enabled']=source['auto_deploy_enabled']
    poll = source.get("poll_interval_ms", DEFAULTS["poll_interval_ms"])
    if type(poll) is int and poll in (50, 100, 200, 300, 500):
        result["poll_interval_ms"] = poll
    backend = source.get("capture_backend")
    if backend in ("gdi", "pillow", "wgc"):
        result["capture_backend"] = backend
    auto = source.get("auto_start_observation")
    if type(auto) is bool:
        result["auto_start_observation"] = auto
    retention = source.get("log_retention_days")
    if type(retention) is int and retention in (7, 30, 90):
        result["log_retention_days"] = retention
    size = source.get("log_file_size_mb")
    if type(size) is int and 1 <= size <= 10:
        result["log_file_size_mb"] = size
    lead = source.get("predispatch_lead")
    if type(lead) in (int, float) and math.isfinite(lead):
        rounded = round(float(lead), 1)
        if 0.1 <= rounded <= 0.5 and abs(rounded - float(lead)) < 1e-9:
            result["predispatch_lead"] = rounded
    interval = source.get("post_cast_min_interval")
    if type(interval) in (int, float) and math.isfinite(interval):
        rounded = round(float(interval), 2)
        if 0.0 <= rounded <= 3.0 and abs(rounded - float(interval)) < 1e-9:
            result["post_cast_min_interval"] = rounded
    return result


class AppSettingsStore:
    def __init__(self, path):
        self.path = Path(path)
        self.load_error = None

    def load(self):
        if not self.path.exists():
            return dict(DEFAULTS)
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("设置文件根节点不是对象")
            return normalize_settings(data)
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            self.load_error = type(exc).__name__
            return dict(DEFAULTS)

    def save(self, value):
        settings = normalize_settings(value)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(settings, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
            self.load_error = None
            return settings
        except Exception:
            try:
                os.unlink(name)
            except OSError:
                pass
            raise
