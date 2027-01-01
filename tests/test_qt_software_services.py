import json
import os
import sys
import zipfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime, timezone, timedelta
from pathlib import Path
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tactic_echo_console" / "qt_prototype"))
from app_settings import AppSettingsStore, normalize_settings
from diagnostics_bundle import cleanup_old_logs, export_diagnostic_bundle
from software_settings import SoftwareSettingsDialog

APP = QApplication.instance() or QApplication([])


def test_settings_defaults_validation_and_atomic_roundtrip(tmp_path):
    path = tmp_path / "app-settings.json"
    store = AppSettingsStore(path)
    assert store.load()["poll_interval_ms"] == 50
    saved = store.save({"poll_interval_ms": 300, "capture_backend": "pillow",
                        "auto_start_observation": False, "log_retention_days": 90,
                        "log_file_size_mb": 5, "ignored_private_field": "discard"})
    assert saved["poll_interval_ms"] == 300
    assert "ignored_private_field" not in saved
    assert AppSettingsStore(path).load() == saved
    assert normalize_settings({"poll_interval_ms": True, "capture_backend": "unknown"})["poll_interval_ms"] == 50
    assert normalize_settings({"capture_backend": "wgc"})["capture_backend"] == "wgc"


def test_diagnostic_bundle_excludes_workspace_screenshots_and_external_data(tmp_path):
    root = tmp_path / "profile"
    logs = root / "logs"
    logs.mkdir(parents=True)
    (root / "workspace.json").write_text('{"secret":"strategy"}', encoding="utf-8")
    (logs / "observer.jsonl").write_text('{"event":"frame_quality","quality":"PUBLIC"}\n', encoding="utf-8")
    (logs / "capture.png").write_bytes(b"image-data")
    destination = tmp_path / "bundle.zip"
    export_diagnostic_bundle(root, {"poll_interval_ms": 200}, {"status": "OBSERVING"}, destination)
    with zipfile.ZipFile(destination) as archive:
        names = archive.namelist()
        assert "settings.json" in names and "status.json" in names
        assert "logs/logs/observer.jsonl" in names
        assert not any("workspace" in name or name.endswith(".png") for name in names)
        manifest = json.loads(archive.read("manifest.json"))
        assert manifest["不含策略工作区"] is True and manifest["不含截图"] is True


def test_log_cleanup_only_removes_expired_experiment_logs(tmp_path):
    root = tmp_path / "profile"
    logs = root / "logs"
    logs.mkdir(parents=True)
    old = logs / "old.jsonl"
    old.write_text("old", encoding="utf-8")
    image = logs / "old.png"
    image.write_bytes(b"not a log")
    stamp = (datetime.now(timezone.utc) - timedelta(days=40)).timestamp()
    os.utime(old, (stamp, stamp)); os.utime(image, (stamp, stamp))
    removed, errors = cleanup_old_logs(root, 30)
    assert removed == [old] and errors == []
    assert not old.exists() and image.exists()


def test_software_settings_window_exposes_eight_native_settings_pages():
    dialog = SoftwareSettingsDialog({"poll_interval_ms": 300, "capture_backend": "pillow",
        "auto_start_observation": False, "log_retention_days": 90, "log_file_size_mb": 5},
        {"运行环境": {"Python": "3.13"}, "构建": {"commit": "abc"}})
    assert dialog.tabs.count() == 9
    assert dialog.values() == {"poll_interval_ms": 300, "capture_backend": "pillow",
        "auto_start_observation": False, "log_retention_days": 90, "log_file_size_mb": 5,
            "diagnostic_manual_receipt_guard":False,"predispatch_lead":0.3,
            "post_cast_min_interval":1.5,"continue_dispatch_on_problem":True,
            "auto_update_enabled":True,"auto_deploy_enabled":True}
    assert dialog.capture_backend.findData("wgc") >= 0
    assert dialog.auto_update_enabled.isChecked() is True
    assert dialog.auto_deploy_enabled.isChecked() is True
