import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from main import diagnostics_path, log_directory


def test_frozen_logs_survive_temporary_extraction(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "TEF-Next-MVP.exe"))
    assert log_directory() == tmp_path / "tef-next-mvp-data" / "logs"
    assert diagnostics_path() == tmp_path / "tef-next-mvp-data" / "diagnostics.json"


def test_source_logs_keep_existing_locations(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    root = Path(__file__).resolve().parents[1]
    assert log_directory() == root / "logs"
    assert diagnostics_path() == root / "tek_lab" / "diagnostics.json"
