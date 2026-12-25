from pathlib import Path
from types import SimpleNamespace
import runpy

from tek.app.app_paths import AppPaths
from tek.app.worker_controller import WorkerController, WorkerOptions
from tek.runtime.status_store import StatusStore
import tek.app.worker_controller as module

ROOT = Path(__file__).resolve().parents[1]


def test_old_ap2_environment_cannot_wrap_formal_frame_source(monkeypatch, tmp_path):
    monkeypatch.setenv("TEF_AP2_MVP", "1")
    source, engine = object(), object()
    paths = AppPaths.from_root(tmp_path)
    paths.ensure()
    worker = WorkerController(paths=paths, status_store=StatusStore(paths.status_json))
    monkeypatch.setattr(worker, "_profile_path", lambda settings: tmp_path / "unused.json")
    monkeypatch.setattr(module.ProfileResolver, "from_file", lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(module, "TEKEngine", lambda *a, **kw: engine)
    monkeypatch.setattr(module, "WindowsForegroundDetector", lambda **kw: object())
    monkeypatch.setattr(module.AutoLocateFrameSource, "from_settings", lambda settings: source)
    runner = worker._build_runner(WorkerOptions(mode="dry_run", send_input=False))
    assert runner.frame_source is source
    assert runner.engine is engine


def test_formal_addon_excludes_ap2_but_experiment_sources_are_preserved():
    toc = (ROOT / "Tactic Echo Forever/Tactic Echo Forever.toc").read_text(encoding="utf-8")
    delivery = runpy.run_path(str(ROOT / "Tactic Echo Forever/scripts/deliver.py"))
    assert "AP2MVP.lua" not in toc
    assert "AP2MVP.lua" not in delivery["LOAD"]
    assert not (ROOT / "Tactic Echo Forever/AP2MVP.lua").exists()
    assert (ROOT / "experiments/AP2MVP/AP2MVP.lua").is_file()
    assert (ROOT / "experiments/AP2MVP/archive/ap2_mvp.py").is_file()
    assert (ROOT / "experiments/tef-next-mvp/TEF_State_Lab/ColorSignal.lua").is_file()
